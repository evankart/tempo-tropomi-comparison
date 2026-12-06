from pathlib import Path

STUDY_YEAR = 2025                     
BBOX = (-91.5, 29.5, -90.0, 31.0)      # Baton Rouge to New Orleans
CLOUD_MAX = 0.1                        # cloud fracton threshold - keep pixels with cloud fraction below this
LOCAL_TZ = 'America/Chicago'
MATCH_WINDOW_MIN = 30                  # TEMPO scan and TROPOMI orbit count as concurrent if their
                                       # midpoints are this close (~1 h windows overlapping by half or more)

# EPA AQS NO2 monitors inside the study box
MONITORS = [
    {'site_id': '22-005-0004', 'name': 'Dutchtown', 'lat': 30.229653, 'lon': -90.965628},
    {'site_id': '22-033-0009', 'name': 'Capitol', 'lat': 30.461981, 'lon': -91.179219},
    {'site_id': '22-033-0013', 'name': 'Pride', 'lat': 30.700895, 'lon': -91.056068},
    {'site_id': '22-047-0009', 'name': 'Bayou Plaquemine', 'lat': 30.221255, 'lon': -91.315418},
    {'site_id': '22-051-1001', 'name': 'Kenner', 'lat': 30.041238, 'lon': -90.272826},
    {'site_id': '22-063-0002', 'name': 'French Settlement', 'lat': 30.315406, 'lon': -90.811383},
    {'site_id': '22-071-0021', 'name': 'I-610', 'lat': 29.996013, 'lon': -90.118190},
    {'site_id': '22-121-0001', 'name': 'Port Allen', 'lat': 30.500642, 'lon': -91.213556},
]

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / 'data' / 'raw'
RESULTS_DIR = ROOT / 'results'


def data_file(name, ext='csv'):
    """Where file is saved in step 1 anb read in steps 2-3, e.g. data/raw/pairs_annual_cf01_2025.csv"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / f'{name}_cf{round(CLOUD_MAX * 10):02d}_{STUDY_YEAR}.{ext}'
