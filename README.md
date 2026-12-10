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
