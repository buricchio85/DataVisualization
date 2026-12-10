"""Lettura via Spotify Web API (Authorization Code con PKCE: serve solo il Client ID, nessun secret).

Setup una tantum:
  1. https://developer.spotify.com/dashboard -> Create app (con il tuo account).
  2. Redirect URI da registrare: http://127.0.0.1:8888/callback
  3. export SPOTIFY_CLIENT_ID=<il tuo client id>

Uso:
  python -m spotify_stats.api sync   # login (la prima volta) e salva gli ultimi 50 ascolti nello store locale
  python -m spotify_stats.api top    # top artisti/brani (4 settimane, 6 mesi, ~1 anno)

Limiti dell'API: `recently-played` restituisce solo gli ultimi 50 ascolti, quindi va lanciato
spesso (es. ogni giorno) per costruire uno storico; non fornisce i ms realmente ascoltati
(si usa la durata del brano) né i podcast.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pandas as pd

AUTH_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1"
REDIRECT_HOST, REDIRECT_PORT = "127.0.0.1", 8888
REDIRECT_URI = f"http://{REDIRECT_HOST}:{REDIRECT_PORT}/callback"
SCOPES = "user-read-recently-played user-top-read"
TOKEN_PATH = Path.home() / ".config" / "spotify_stats" / "token.json"
STORE_PATH = Path("data") / "api_history.json"
TIME_RANGES = {"short_term": "ultime 4 settimane", "medium_term": "ultimi 6 mesi", "long_term": "ultimo anno circa"}


# ---------- HTTP (isolato per poterlo sostituire nei test) ----------
def _http(url: str, data: dict | None = None, headers: dict | None = None) -> dict:
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers or {})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:  # rate limit
                time.sleep(int(e.headers.get("Retry-After", "2")) + 1)
                continue
            detail = e.read().decode(errors="replace")
            raise RuntimeError(f"Errore HTTP {e.code} da {url}: {detail}") from None
    raise RuntimeError("troppi tentativi")


# ---------- OAuth PKCE ----------
def make_pkce() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(64)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def build_auth_url(client_id: str, challenge: str, state: str) -> str:
    q = {
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
        "code_challenge_method": "S256",
        "code_challenge": challenge,
        "state": state,
    }
    return f"{AUTH_URL}?{urllib.parse.urlencode(q)}"


def _wait_for_code(state: str, timeout: int = 300) -> str:
    result: dict = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h3>Autorizzazione completata. Puoi chiudere questa finestra.</h3>".encode())

        def log_message(self, *a):
            pass

    server = HTTPServer((REDIRECT_HOST, REDIRECT_PORT), Handler)
    server.timeout = timeout
    t = threading.Thread(target=server.handle_request)
    t.start()
    t.join(timeout)
    server.server_close()
    if result.get("state") != state or "code" not in result:
        raise RuntimeError(f"Autorizzazione non riuscita: {result.get('error', 'nessuna risposta')}")
    return result["code"]


def _save_token(tok: dict, old_refresh: str | None = None) -> dict:
    tok = dict(tok)
    tok["expires_at"] = time.time() + tok.get("expires_in", 3600) - 60
    tok.setdefault("refresh_token", old_refresh)  # il refresh può non essere restituito di nuovo
    TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_PATH.write_text(json.dumps(tok))
    TOKEN_PATH.chmod(0o600)
    return tok


def login(client_id: str) -> dict:
    verifier, challenge = make_pkce()
    state = secrets.token_urlsafe(16)
    url = build_auth_url(client_id, challenge, state)
    print("Apri questo link nel browser per autorizzare l'app:\n", url, "\n")
    webbrowser.open(url)
    code = _wait_for_code(state)
    tok = _http(
        TOKEN_URL,
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT_URI,
            "client_id": client_id,
            "code_verifier": verifier,
        },
    )
    return _save_token(tok)


def get_access_token(client_id: str) -> str:
    if TOKEN_PATH.exists():
        tok = json.loads(TOKEN_PATH.read_text())
        if tok["expires_at"] > time.time():
            return tok["access_token"]
        if tok.get("refresh_token"):
            new = _http(
                TOKEN_URL,
                {"grant_type": "refresh_token", "refresh_token": tok["refresh_token"], "client_id": client_id},
            )
            return _save_token(new, tok["refresh_token"])["access_token"]
    return login(client_id)["access_token"]


def _get(token: str, path: str, **params) -> dict:
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    return _http(url, headers={"Authorization": f"Bearer {token}"})


# ---------- Dati ----------
def fetch_recently_played(token: str) -> list[dict]:
    items = _get(token, "/me/player/recently-played", limit=50).get("items", [])
    out = []
    for it in items:
        t = it["track"]
        out.append(
            {
                "played_at": it["played_at"],
                "artist": t["artists"][0]["name"] if t.get("artists") else None,
                "track": t["name"],
                "album": (t.get("album") or {}).get("name"),
                "duration_ms": t.get("duration_ms", 0),
                "track_id": t.get("id"),
            }
        )
    return out


def merge_store(new: list[dict], path: Path = STORE_PATH) -> tuple[int, int]:
    """Aggiunge `new` allo store locale senza duplicati. Restituisce (aggiunti, totale)."""
    path = Path(path)
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    seen = {(r["played_at"], r["track_id"]) for r in old}
    added = [r for r in new if (r["played_at"], r["track_id"]) not in seen]
    merged = sorted(old + added, key=lambda r: r["played_at"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(merged, ensure_ascii=False, indent=0), encoding="utf-8")
    return len(added), len(merged)


def load_store(path: Path = STORE_PATH, tz: str = "Europe/Rome") -> pd.DataFrame:
    """Store locale -> DataFrame con le stesse colonne di loader.load_history()."""
    from .loader import COLUMNS

    path = Path(path)
    rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    if not rows:
        return pd.DataFrame(columns=COLUMNS)
    df = pd.DataFrame(rows)
    out = pd.DataFrame(
        {
            "ts": pd.to_datetime(df["played_at"], utc=True).dt.tz_convert(tz),
            "artist": df["artist"],
            "track": df["track"],
            "album": df["album"],
            "ms_played": df["duration_ms"],
            "skipped": False,
        }
    )
    return out[COLUMNS]


def fetch_top(token: str, kind: str, time_range: str, limit: int = 20) -> list[dict]:
    return _get(token, f"/me/top/{kind}", time_range=time_range, limit=limit).get("items", [])


# ---------- CLI ----------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="spotify_stats.api", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("command", choices=["sync", "top", "login"])
    ap.add_argument("--client-id", default=os.environ.get("SPOTIFY_CLIENT_ID"))
    ap.add_argument("--store", default=str(STORE_PATH))
    args = ap.parse_args(argv)
    if not args.client_id:
        ap.error("serve il Client ID: --client-id oppure variabile SPOTIFY_CLIENT_ID")

    if args.command == "login":
        login(args.client_id)
        print("Login eseguito.")
        return 0

    token = get_access_token(args.client_id)
    if args.command == "sync":
        added, total = merge_store(fetch_recently_played(token), Path(args.store))
        print(f"Ascolti nuovi: {added} — totale nello store ({args.store}): {total}")
    else:
        for tr, label in TIME_RANGES.items():
            print(f"\n== Top artisti, {label} ==")
            for i, a in enumerate(fetch_top(token, "artists", tr, 10), 1):
                print(f"{i:>2}. {a['name']}")
            print(f"\n== Top brani, {label} ==")
            for i, t in enumerate(fetch_top(token, "tracks", tr, 10), 1):
                print(f"{i:>2}. {t['name']} – {t['artists'][0]['name']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
