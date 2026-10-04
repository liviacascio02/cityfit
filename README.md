# CityFit — Fase 0: fondamenta dei dati

Obiettivo della fase: una tabella `cities` globale e affidabile, e uno schema in cui
**ogni numero ha fonte, licenza, data e metodo**. Tutto il resto (clima, costi, tasse, visti)
si appoggerà qui sopra.

## Struttura
```
config/sources.yaml       registro delle fonti e delle licenze
config/ucdb_columns.yaml  mappatura colonne UCDB -> CityFit (verificata sul file Europa)
config/countries.yaml     nomi paese UCDB -> codici ISO3
db/schema.sql             schema DuckDB (sources, snapshots, cities, variables, observations)
src/cityfit/ucdb.py       ispezione e costruzione della tabella cities
src/cityfit/climate.py    variabili climatiche UCDB -> observations
config/climate_columns.yaml  foglio e colonne del clima UCDB
src/cityfit/era5.py       temperatura e pioggia mese per mese (ERA5-Land, 1991-2020)
config/era5.yaml          periodo, riquadri e controlli per ERA5-Land
src/cityfit/coast.py      distanza dal mare (Natural Earth, pubblico dominio)
src/cityfit/osm.py        locali e trasporti da OpenStreetMap (Overpass, ODbL)
config/osm.yaml           categorie OSM, server, controlli
config/environment_columns.yaml  verde e PM2.5 dall'UCDB (da verificare sul file vero)
tests/                    test su dati sintetici
data/raw/                 file scaricati (non versionati)
data/processed/           output (non versionati)
```

## Setup (Windows, PowerShell)
```powershell
cd $HOME\Documents\cityfit        # o dove hai estratto il progetto
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest                              # devono passare tutti
```
Su Mac/Linux: `source .venv/bin/activate` al posto di `Activate.ps1`.

## Build della tabella città
Metti in `data/raw/` sia l'`.xlsx` sia il `.gpkg` di ogni regione (le coordinate
stanno solo nel `.gpkg`), poi `python -m cityfit.ucdb build` senza argomenti le legge tutte.
Per una sola regione:
```powershell
$env:PYTHONPATH = "src"
python -m cityfit.ucdb build data\raw\GHS_UCDB_REGION_EUROPE_R2024A.xlsx --gpkg data\raw\GHS_UCDB_REGION_EUROPE_R2024A.gpkg
```
Controlla poi `data/processed/cities.csv`.

## Clima
Il `build` ricrea il database da zero, quindi dopo va sempre rilanciato il clima:
```powershell
python -m cityfit.climate inspect data\raw\GHS_UCDB_REGION_EUROPE_R2024A.xlsx   # solo la prima volta
python -m cityfit.climate load data\raw\GHS_UCDB_REGION_EUROPE_R2024A.xlsx
python -m cityfit.climate report
```
`inspect` mostra i fogli e le colonne che sembrano climatiche: copiali in
`config/climate_columns.yaml`. Finché lì c'è un campo `null`, `load` si ferma.

## Clima mese per mese (ERA5-Land)
Serve un account gratuito su cds.climate.copernicus.eu, la licenza accettata sulla pagina del
dataset e la chiave in `~/.cdsapirc` (mai nel repo). Poi:
```powershell
python -m cityfit.era5 download   # lungo: si può interrompere e rilanciare, riparte da dove era
python -m cityfit.era5 load
```
I file vanno in `data/raw/era5_land/` con un `manifest.json` (sha256 di ogni file).

## Stile di vita
```powershell
python -m cityfit.coast download ; python -m cityfit.coast load      # distanza dal mare
python -m cityfit.osm download                                       # lungo, riprende se interrotto
python -m cityfit.osm load                                           # locali e trasporti
python -m cityfit.climate load data\raw\GHS_UCDB_REGION_EUROPE_R2024A.xlsx --config environment_columns.yaml
```
Dati OSM © OpenStreetMap contributors (ODbL): i valori derivati hanno `source_id = openstreetmap`
e la loro tabella va resa disponibile con la stessa licenza se usata pubblicamente.

## Regole del progetto
- Nessuna fonte con `commercial_use: unknown` finisce in produzione.
- Valori `modelled`/`estimated` devono avere un intervallo (`value_low`, `value_high`): lo impone lo schema.
- Gli scarti di dati si contano e si stampano, mai silenziosi.
