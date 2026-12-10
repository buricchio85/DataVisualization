# DataVisualization – statistiche di ascolto Spotify

Legge l'esportazione dati di Spotify (anche con account free) e genera grafici.

## Ottenere i dati
spotify.com → Account → Privacy → "Scarica i tuoi dati" → *Extended streaming history*.
Spotify invia via email uno ZIP (può richiedere fino a ~30 giorni). Estrailo in una cartella.

## Uso
```bash
pip install -r requirements.txt
python -m spotify_stats "<cartella_estratta>" --out output
python -m spotify_stats --sample          # prova con dati fittizi
pytest                                    # test
```
Grafici prodotti in `output/`: top artisti, top brani, ore per mese, ascolti per ora, mappa giorno × ora.
Gli ascolti nei grafici di ora/giorno sono nel fuso `Europe/Rome` (cambiabile con `--tz`).
I file dell'export contengono dati personali: sono esclusi da git via `.gitignore`.

## Dati recenti via Web API (account free ok)
1. Su https://developer.spotify.com/dashboard crea un'app e registra il Redirect URI `http://127.0.0.1:8888/callback`.
2. Esporta il Client ID (nessun secret: si usa OAuth PKCE):
```bash
export SPOTIFY_CLIENT_ID=<client_id>
```
3. Raccogli gli ascolti (la prima volta si apre il browser per l'autorizzazione; il token è in `~/.config/spotify_stats/token.json`):
```bash
python -m spotify_stats.api sync     # ultimi 50 ascolti -> data/api_history.json (senza duplicati)
python -m spotify_stats.api top      # top artisti/brani: 4 settimane, 6 mesi, ~1 anno
```
4. Genera i grafici unendo export e dati API (i doppioni vengono eliminati):
```bash
python -m spotify_stats "<cartella_export>" --api
```
Limiti dell'API: `recently-played` dà solo gli ultimi 50 ascolti, quindi lancia `sync` spesso (es. ogni giorno)
per costruire lo storico. Non fornisce i ms realmente ascoltati (si usa la durata del brano), quindi gli ore
dei brani saltati sono sovrastimate. Le regole per gli sviluppatori cambiano: verifica sul portale.

## Ascolti globali: CSV di Spotify Charts
Spotify non offre via API i dati globali (stream, ascoltatori mensili). L'unica fonte con numeri di stream reali
sono le classifiche di https://charts.spotify.com (login anche con account free): scarica i CSV (pulsante di download,
giornalieri o settimanali, per paese o globali) e mettili in una cartella.
```bash
python -m spotify_stats --charts "<cartella_csv>" --out output
```
Grafici: top brani, top artisti, andamento nel tempo dei top 5 brani (serve più di una data). Paese, periodo e data
sono ricavati dal nome file `regional-<paese>-<daily|weekly>-<AAAA-MM-GG>.csv`.
Gli stream sono sommati tra tutti i file caricati: confronta file della stessa durata (non mischiare daily e weekly).
Le collaborazioni contano per ogni artista citato.

## Ascolti globali automatici: ListenBrainz
```bash
python -m spotify_stats --global --range this_week --count 25 --out output
```
Nessun account, chiave o download: legge le classifiche globali (artisti, brani) e l'andamento degli ascolti dall'API pubblica
di ListenBrainz. Sono ascolti della community ListenBrainz, **non** di Spotify. Intervalli: this_week, this_month, this_year,
week, month, quarter, half_yearly, year, all_time. Se il sito risponde con una pagina di verifica anti-bot invece del JSON,
il programma lo segnala: riprova più tardi o da un'altra rete.

## Classifiche Spotify globali automatiche: Kworb
```bash
python -m spotify_stats --kworb                                   # Global, giornaliera
python -m spotify_stats --kworb --country it --period weekly --count 20
```
Legge da kworb.net (aggregatore pubblico delle classifiche di Spotify Charts) gli **stream reali** per brano
(giorno/settimana e totale storico) e gli **ascoltatori mensili** degli artisti. Grafici: top brani, top artisti per stream
in classifica, top artisti per ascoltatori mensili. Codici paese: `global`, `it`, `us`, `gb`, ecc.
Non è un'API ufficiale: il layout può cambiare o il sito può bloccare i client automatici (il programma lo segnala).
Per rispetto del sito usa un User-Agent identificabile, pausa di 2 s tra le richieste e cache di 3 ore in `data/kworb_cache`
(`--refresh` la ignora). La classifica contiene solo i primi 200 brani di Spotify Charts.

## Query per genere: top artisti per ascoltatori mensili
```bash
python -m spotify_stats --genre "heavy metal" --count 10
python -m spotify_stats --genre "heavy metal,thrash metal" --count 10   # più tag insieme
```
I tag di genere vengono da MusicBrainz (gratuito, senza chiave): artisti con quel tag votato almeno `--min-votes` volte
(default 10: con 5 entrano anche artisti hard rock e grunge; i tag con pochi voti sono rumorosi). Si incrociano per nome con gli ascoltatori mensili di Kworb (primi 5.000
artisti, `--pages`) e ogni candidato viene verificato tramite il suo ID Spotify su MusicBrainz, così gli omonimi vengono scartati.
`verified=False` indica che MusicBrainz non ha il link Spotify di quell'artista: il nome coincide ma non è verificato.
Limiti: la lista dipende dai tag della community e dai primi 500 risultati della ricerca per tag (limite di MusicBrainz);
per allargarla abbassa `--min-votes` o aggiungi tag affini separati da virgola. MusicBrainz consente 1 richiesta al secondo: le risposte
sono in cache 7 giorni in `data/musicbrainz_cache`, quindi la prima esecuzione è la più lenta.
