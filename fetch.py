"""

Step 1's code: everything that downloads data.

Each fetch_* function writes one file under data/raw/ and returns its
contents. If the file already exists it is read back instead. Delete a file to refetch it.

    Earth Engine (TEMPO, TROPOMI, map layers)   needs `earthengine authenticate`
    EPA AQS surface monitors                    needs aqs_config.json

"""
# Pylance flags ee.data / ee.batch as private; they are Earth Engine's documented API.
# pyright: reportPrivateImportUsage=false
import hashlib
import json
import time
from typing import Any

import ee
import numpy as np
import pandas as pd
import requests

import config as C
import stats

EE_PROJECT = 'applied-remote-sensing-485001'
EE_ASSET_FOLDER = f'projects/{EE_PROJECT}/assets/tempo_tropomi_cache'
AQS_CREDENTIALS = C.ROOT / 'aqs_config.json'   # {"email": ..., "key": ...}; never committed

# Per-sensor settings. NO2 is saved in units of 1e14 molec/cm2.
SENSORS = {
    'tempo':   {'collection': 'NASA/TEMPO/NO2_L3_V4_QA',               # 0.02° grid (~2 km)
                'band': 'vertical_column_troposphere',                # molec/cm2
                'to_1e14': 1 / 1e14},
    'tropomi': {'collection': 'COPERNICUS/S5P/OFFL/L3_NO2',            # 0.01° grid (~1.1 km)
                'band': 'tropospheric_NO2_column_number_density',     # mol/m2
                'to_1e14': 6.022e19 / 1e14},                          # mol/m2 -> molec/cm2 -> x1e14
}

# Common grid for comparing the sensors: TEMPO and TROPOMI pixels differ in size and
# position, so each is area-averaged into the same ~0.05° cells (~4.8 x 5.5 km here),
# about one TROPOMI pixel (3.5 x 5.5 km), the finest grid fair to both.
COMMON_SCALE_M = 5500


def init():
    """First run requires Earth Engine authentication: `earthengine authenticate`."""
    ee.Initialize(project=EE_PROJECT)


def _get(ee_object, tries=4) -> Any:
    """ee getInfo() with retries to avoid time out on long server-side jobs."""
    for attempt in range(tries):
        try:
            return ee_object.getInfo()
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(5 * 2 ** attempt)


def _months():
    """(start, end) of each month of the year; month-sized requests stay small."""
    for m in range(1, 13):
        start = ee.Date.fromYMD(C.STUDY_YEAR, m, 1)
        yield start, start.advance(1, 'month')


# ------------------------------------------------------------------ building blocks

# Study area geometry (a function, not a constant: ee objects need init() first)
def study_area():
    return ee.Geometry.Rectangle(list(C.BBOX))


# One sensor's images over the study box, with cloudy / low-quality pixels masked
def collection(sensor, start, end):
    def clear_sky(img):
        if sensor == 'tempo':
            ok = (img.select('main_data_quality_flag').eq(0)
                  .And(img.select('eff_cloud_fraction').lt(C.CLOUD_MAX)))
        else:
            ok = img.select('cloud_fraction').lt(C.CLOUD_MAX)
        return img.updateMask(ok).select(SENSORS[sensor]['band'])

    return (ee.ImageCollection(SENSORS[sensor]['collection']).filterDate(start, end)
            .filterBounds(study_area()).map(clear_sky))


# A sensor's original grid
def native_projection(sensor):
    s = SENSORS[sensor]
    return ee.ImageCollection(s['collection']).first().select(s['band']).projection()


# Comparison grid: TROPOMI's grid coarsened to COMMON_SCALE_M
def common_projection():
    return native_projection('tropomi').atScale(COMMON_SCALE_M)


# Regrid with reduceResolution: each target cell gets the area-weighted mean of the
# native pixels inside it (a plain reproject would take the nearest pixel instead)
def regrid(img, native_proj, target_proj):
    return (img.setDefaultProjection(native_proj)
            .reduceResolution(ee.Reducer.mean(), maxPixels=256)
            .reproject(target_proj))


# ------------------------------------------------------------ observation times
def fetch_scan_times(sensor):
    """Time window of every image that covers the study box (a TROPOMI orbit or a TEMPO
    scan) and its midpoint, used as the observation time. Level 3 data has no per-pixel
    time. Columns: start_ms (Earth Engine timestamp, joins other tables), time (UTC)."""
    cache = C.data_file(f'{sensor}_scan_times')
    if cache.exists():
        print(f'  already have {cache.name}, skipping')
        return pd.read_csv(cache, parse_dates=['time'])

    centre = study_area().centroid()

    def covers_centre(img):   # sun angle is stored wherever the image has data
        sza = img.select('solar_zenith_angle').reduceRegion(ee.Reducer.first(), centre, 1000)
        return img.set('sza', sza.get('solar_zenith_angle'))

    rows = []
    for start, end in _months():
        images = (ee.ImageCollection(SENSORS[sensor]['collection']).filterDate(start, end)
                  .filterBounds(centre).map(covers_centre).filter(ee.Filter.notNull(['sza'])))
        rows += _get(images.reduceColumns(ee.Reducer.toList(2),
                                          ['system:time_start', 'system:time_end']).get('list'))
        print(f'  {sensor} scan times: {len(rows)} so far')

    # Window end: the image's own end time, but no later than the next image's start or
    # one hour. (TEMPO's Earth Engine end time is a day after its start, not the scan end;
    # its scans run back to back every 40-60 min.)
    df = pd.DataFrame(rows, columns=pd.Index(['start_ms', 'end_ms'])).sort_values('start_ms')
    end_ms = pd.concat([df['end_ms'],                        # the image's own end
                        df['start_ms'].shift(-1),             # next image's start
                        df['start_ms'] + 3_600_000], axis=1   # one hour
                       ).min(axis=1)                          # earliest of the three
    df['time'] = pd.to_datetime((df['start_ms'] + end_ms) / 2, unit='ms', utc=True)
    df = df[['start_ms', 'time']]
    df.to_csv(cache, index=False)
    return df


# ------------------------------------------------------ satellite values at monitors
def fetch_at_monitors(sensor):
    """Every valid TEMPO scan / TROPOMI orbit: the value of the native pixel over each
    monitor. Columns: site_id, start_ms (joins fetch_scan_times), <sensor> (x1e14 molec/cm2)."""
    cache = C.data_file(f'{sensor}_monitors')
    if cache.exists():
        print(f'  already have {cache.name}, skipping')
        return pd.read_csv(cache)

    points = ee.FeatureCollection([
        ee.Feature(ee.Geometry.Point([m['lon'], m['lat']]), {'site_id': m['site_id']})
        for m in C.MONITORS])

    def extract(img):   # no scale given, so each image is read at its own pixel size
        fc = img.reduceRegions(points, ee.Reducer.mean())
        return fc.map(lambda f: f.set('time', img.get('system:time_start')))

    rows = []
    for start, end in _months():
        rows += _get(collection(sensor, start, end).map(extract).flatten()
                     .filter(ee.Filter.notNull(['mean']))
                     .reduceColumns(ee.Reducer.toList(3), ['site_id', 'time', 'mean'])
                     .get('list'))
        print(f'  {sensor} at monitors: {len(rows)} so far')

    df = pd.DataFrame(rows, columns=pd.Index(['site_id', 'start_ms', sensor]))
    df[sensor] *= SENSORS[sensor]['to_1e14']
    df.to_csv(cache, index=False)
    return df


# ------------------------------------------------------------- annual composites
def _matched():
    return stats.match_scans(fetch_scan_times('tropomi'), fetch_scan_times('tempo'))


def _fingerprint():
    m = _matched()
    ids = ','.join(map(str, sorted(m['tempo_start_ms']) + sorted(m['tropomi_start_ms'])))
    return hashlib.md5(f'{C.CLOUD_MAX}|{ids}'.encode()).hexdigest()[:8]


def annual_means():
    """{'tempo': image, 'tropomi': image}: each sensor's mean for the study year on its
    own grid, in native units. Only concurrent observations are used: every TROPOMI orbit
    with a concurrent TEMPO scan (see stats.match_scans), and those TEMPO scans."""
    start, end = f'{C.STUDY_YEAR}-01-01', f'{C.STUDY_YEAR + 1}-01-01'
    matched = _matched()
    means = {}
    for sensor in SENSORS:
        keep = ee.Filter.inList('system:time_start',
                                [int(v) for v in matched[f'{sensor}_start_ms']])
        means[sensor] = (collection(sensor, start, end).filter(keep).mean()
                         .setDefaultProjection(native_projection(sensor)))
    return means


def fetch_pairs():
    """Annual-mean TEMPO and TROPOMI for every common-grid cell, both area-averaged onto
    that grid. Columns: tempo, tropomi (x1e14 molec/cm2). The table behind the main R,
    RMSE, NMB and the bias by NO2 level."""
    cache = C.data_file('pairs_annual')
    if cache.exists():
        print(f'  already have {cache.name}, skipping')
        return pd.read_csv(cache)

    means = annual_means()
    both = ee.Image.cat([regrid(means[s], native_projection(s), common_projection()).rename(s)
                         for s in SENSORS])
    sample = both.sample(region=study_area(), projection=common_projection())  # every cell
    rows = _get(sample.reduceColumns(ee.Reducer.toList(2), list(SENSORS)).get('list'))

    df = pd.DataFrame(rows, columns=pd.Index(list(SENSORS)))
    for s in SENSORS:
        df[s] *= SENSORS[s]['to_1e14']
    df.to_csv(cache, index=False)
    return df


# ------------------------------------------------------------------------- maps


def _get_or_export(img, name, proj):
    """Annual means are too slow to compute on demand, so they are exported once to
    an Earth Engine asset (on the given grid) and reused afterwards."""
    asset_id = f'{EE_ASSET_FOLDER}/{name}'
    try:
        ee.data.getAsset(asset_id)
        return ee.Image(asset_id)
    except ee.EEException:
        pass
    grid = _get(proj)
    task = ee.batch.Export.image.toAsset(image=img.clip(study_area()), description=name,
                                         assetId=asset_id, region=study_area(),
                                         crs=grid['crs'], crsTransform=grid['transform'],
                                         maxPixels=1_000_000_000)
    task.start()
    print(f'  exporting {name} to an Earth Engine asset (one time, a few minutes)',
          end='', flush=True)
    while True:
        state = task.status()['state']
        if state == 'COMPLETED':
            print(' done')
            return ee.Image(asset_id)
        if state in ('FAILED', 'CANCELLED'):
            raise RuntimeError(f'Export {name} {state}: {task.status()}')
        print('.', end='', flush=True)
        time.sleep(10)


def _to_array(img, res_deg):
    """Download a one-band image as a NumPy array on a regular lon/lat grid
    with cells of res_deg degrees."""
    west, south, east, north = C.BBOX
    nx, ny = round((east - west) / res_deg), round((north - south) / res_deg)
    raw = ee.data.computePixels({
        'expression': ee.Image(img).select(0).rename('v').unmask(-9999).toFloat(),
        'fileFormat': 'NUMPY_NDARRAY',
        'grid': {'dimensions': {'width': nx, 'height': ny},
                 'affineTransform': {'scaleX': res_deg, 'shearX': 0, 'translateX': west,
                                     'shearY': 0, 'scaleY': -res_deg, 'translateY': north},
                 'crsCode': 'EPSG:4326'},
    })
    arr = raw['v'].astype(float)
    arr[arr == -9999] = np.nan
    return arr


def fetch_map():
    """Gridded annual-mean NO2 for the map figure.

    Returns a dict of 2-D arrays in x1e14 molec/cm2, both on TEMPO's 0.02° grid:
      tempo     TEMPO on its own grid
      tropomi   TROPOMI area-averaged onto TEMPO's grid
    """
    cache = C.data_file('map_annual', ext='npz')
    if cache.exists():
        print(f'  already have {cache.name}, skipping')
        return dict(np.load(cache))

    # Annual means are too slow to download directly, so they are exported to
    # Earth Engine assets on each sensor's own grid once, then read back.
    tempo_proj, tropomi_proj = native_projection('tempo'), native_projection('tropomi')
    means = annual_means()
    # Asset names carry a fingerprint of the cloud filter and the matched images, so
    # any change to either exports fresh assets instead of reusing stale ones.
    tag = f'{C.STUDY_YEAR}_{_fingerprint()}'
    tempo = _get_or_export(means['tempo'], f'tempo_annual_{tag}', tempo_proj)
    tropomi = _get_or_export(means['tropomi'], f'tropomi_annual_{tag}', tropomi_proj)

    arrays = {
        'tempo': _to_array(tempo, 0.02) * SENSORS['tempo']['to_1e14'],
        'tropomi': (_to_array(regrid(tropomi, tropomi_proj, tempo_proj), 0.02)
                    * SENSORS['tropomi']['to_1e14']),
    }
    np.savez(cache, **arrays)
    return arrays


def fetch_map_context():
    """Parish lines, major rivers, interstates and state outlines for the maps,
    as lists of [lon, lat] paths. Cached as JSON."""
    cache = C.DATA_DIR / 'map_context.json'
    if cache.exists():
        print(f'  already have {cache.name}, skipping')
        return json.loads(cache.read_text())

    west, south, east, north = C.BBOX
    view = ee.Geometry.Rectangle([west - 0.1, south - 0.1, east + 0.1, north + 0.1])

    def paths(fc, simplify_m=100):
        out = []

        def add(g):
            kind, coords = g['type'], g.get('coordinates')
            if kind == 'LineString':
                out.append(coords)
            elif kind in ('MultiLineString', 'Polygon'):
                out.extend(coords)
            elif kind == 'MultiPolygon':
                out.extend(ring for poly in coords for ring in poly)
            elif kind == 'GeometryCollection':
                for sub in g['geometries']:
                    add(sub)

        for f in _get(fc.map(lambda f: f.simplify(simplify_m)))['features']:
            add(f['geometry'])
        return [p for p in out if len(p) > 1]

    context = {
        'parishes': paths(ee.FeatureCollection('TIGER/2018/Counties')
                          .filter(ee.Filter.eq('STATEFP', '22')).filterBounds(view)),
        'rivers': paths(ee.FeatureCollection('WWF/HydroSHEDS/v1/FreeFlowingRivers')
                        .filterBounds(view).filter(ee.Filter.lte('RIV_ORD', 3))),
        'interstates': paths(ee.FeatureCollection('TIGER/2016/Roads')
                             .filterBounds(view).filter(ee.Filter.eq('rttyp', 'I'))),
        'states': paths(ee.FeatureCollection('TIGER/2018/States').filter(ee.Filter.inList(
            'NAME', ['Louisiana', 'Mississippi', 'Texas', 'Arkansas', 'Alabama'])),
            simplify_m=2000),
    }
    C.DATA_DIR.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(context))
    return context


# ============================================================ EPA AQS monitors
AQS_URL = 'https://aqs.epa.gov/data/api/sampleData/byBox'
NO2_PARAM = '42602'


def fetch_aqs():
    """Hourly surface NO2 (ppb) at the monitors in config.MONITORS.
    Columns: site_id, name, lat, lon, hour (UTC), aqs."""
    cache = C.DATA_DIR / f'aqs_{C.STUDY_YEAR}.csv'
    if cache.exists():
        print(f'  already have {cache.name}, skipping')
        return pd.read_csv(cache, parse_dates=['hour'])

    cred = json.loads(AQS_CREDENTIALS.read_text())
    west, south, east, north = C.BBOX
    frames = []
    for m in range(1, 13):
        first = pd.Timestamp(C.STUDY_YEAR, m, 1)
        r = requests.get(AQS_URL, timeout=120, params={
            'email': cred['email'], 'key': cred['key'], 'param': NO2_PARAM,
            'bdate': f'{first:%Y%m%d}', 'edate': f'{first + pd.offsets.MonthEnd(0):%Y%m%d}',
            'minlat': south, 'maxlat': north, 'minlon': west, 'maxlon': east})
        r.raise_for_status()
        frames.append(pd.DataFrame(r.json()['Data']))
        print(f'  AQS {C.STUDY_YEAR}-{m:02d}: {len(frames[-1])} rows')
        time.sleep(6)  # AQS allows 10 requests per minute

    df = pd.concat(frames, ignore_index=True)
    df['site_id'] = df['state_code'] + '-' + df['county_code'] + '-' + df['site_number']
    df['hour'] = pd.to_datetime(df['date_gmt'] + ' ' + df['time_gmt'], utc=True)
    df['aqs'] = pd.to_numeric(df['sample_measurement'], errors='coerce')
    df = df[['site_id', 'hour', 'aqs']].dropna().merge(pd.DataFrame(C.MONITORS), on='site_id')
    df = df[['site_id', 'name', 'lat', 'lon', 'hour', 'aqs']]
    C.DATA_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(cache, index=False)
    return df
