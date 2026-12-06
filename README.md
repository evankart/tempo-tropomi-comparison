# TEMPO vs TROPOMI NO₂ over Louisiana's Cancer Alley

Monitoring NO₂ Pollution with TEMPO and TROPOMI Instruments in Louisiana's Cancer Alley: A Ground-Validated Comparison*.

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
earthengine authenticate          # once per machine
```

EPA AQS needs a free API key ([sign up](https://aqs.epa.gov/aqsweb/documents/data_api.html#signup)).
Save it as `aqs_config.json` in the repo root (gitignored):

```json
{"email": "you@example.com", "key": "your-key"}
```

## Data

| Source | Earth Engine ID / endpoint |
|---|---|
| TEMPO NO₂ L3 V4 (standard) | `NASA/TEMPO/NO2_L3_V4_QA` |
| TROPOMI NO₂ L3 (offline) | `COPERNICUS/S5P/OFFL/L3_NO2` |
| EPA AQS hourly NO₂ | AQS Data API, `sampleData/byBox` |

## Outputs

- `data/` raw downloads
- `results/` stat tables
- `figures/` figures 

## How to run

```bash
python 01_fetch_data.py       # download to data/   (Earth Engine + EPA AQS logins)
python 02_headline_stats.py   # tables to results/ + check against the abstract
python 03_poster_figures.py   # figures to figures/
```

Step 1 skips files already in `data/`; delete one to refetch it. Steps 2 and 3 work offline.

## Files

| File | What it holds |
|---|---|
| `01_fetch_data.py`, `02_headline_stats.py`, `03_poster_figures.py` | The three steps that call the modules below |
| `config.py` | Basic settings: study bounding box, year, cloud filter threshold, monitors, map time periods |
| `fetch.py` | Download data from Earth Engine (TEMPO/TROPOMI) and EPA (AQS). Used in Step 1. |
| `stats.py` | Load the downloaded files and run stats |
| `plots.py` | Generate figures|
