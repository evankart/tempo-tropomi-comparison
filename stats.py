"""

Steps 2 and 3: load the downloaded files and compute the statistics.

"""
import json

import numpy as np
import pandas as pd
from scipy.spatial.distance import jensenshannon

import config as C


# ============================================== loading the files from step 1
def _require(path):
    if not path.exists():
        raise FileNotFoundError(f'{path.relative_to(C.ROOT)} not found. '
                                'Run: python 01_fetch_data.py')
    return path


def _table(name):
    df = pd.read_csv(_require(C.data_file(name)))
    if 'time' in df:
        df['time'] = pd.to_datetime(df['time'], utc=True)
    return df


def load_aqs():
    """Hourly surface NO2: site_id, name, lat, lon, hour, aqs (ppb)."""
    df = pd.read_csv(_require(C.DATA_DIR / f'aqs_{C.STUDY_YEAR}.csv'))
    df['hour'] = pd.to_datetime(df['hour'], utc=True)
    return df


def load_scan_times(sensor):
    """Each TEMPO scan / TROPOMI orbit: start_ms, time (midpoint of its time window)."""
    return _table(f'{sensor}_scan_times')


def pass_hours():
    """Local clock time of each TROPOMI orbit midpoint, as fractional hours (13.5 = 1:30 pm)."""
    t = load_scan_times('tropomi')['time'].dt.tz_convert(C.LOCAL_TZ)
    return t.dt.hour + t.dt.minute / 60


def load_at_monitors(sensor):
    """Satellite column at each monitor, with its observation time (image midpoint):
    site_id, time (UTC), hour (time floored to the hour, for AQS), <sensor>."""
    df = _table(f'{sensor}_monitors').merge(load_scan_times(sensor), on='start_ms')
    df['hour'] = df['time'].dt.floor('h')
    return df[['site_id', 'time', 'hour', sensor]]


def load_pairs():
    """Paired annual-mean pixels on the TROPOMI grid: tempo, tropomi."""
    return _table('pairs_annual')


def load_map():
    """Gridded annual-mean NO2 for the map: tempo and tropomi, both on TEMPO's 0.02° grid."""
    return dict(np.load(_require(C.data_file('map_annual', ext='npz'))))


def load_map_context():
    """Parish lines, rivers, interstates, state outlines as lon/lat paths."""
    text = _require(C.DATA_DIR / 'map_context.json').read_text()
    return {k: [np.asarray(p) for p in v] for k, v in json.loads(text).items()}


# ===================================================================== metrics
def pearson_r(x, y):
    """Pearson correlation coefficient R."""
    return float(np.corrcoef(x, y)[0, 1])


def rmse(a, b):
    return float(np.sqrt(np.mean((np.asarray(a) - np.asarray(b)) ** 2)))


def nmb(test, reference):
    """Normalized mean bias (%). Positive: `test` reads higher than `reference`."""
    test, reference = np.asarray(test), np.asarray(reference)
    return float((test - reference).sum() / reference.sum() * 100)


def jsd(a, b, bins=20):
    """Jensen-Shannon divergence between two histograms on shared bins.
    0 = identical distributions, 1 = no overlap. Note: the value depends on `bins`."""
    a, b = np.asarray(a), np.asarray(b)
    edges = np.linspace(min(a.min(), b.min()), max(a.max(), b.max()), bins + 1)
    p, _ = np.histogram(a, bins=edges)
    q, _ = np.histogram(b, bins=edges)
    return float(jensenshannon(p / p.sum(), q / q.sum(), base=2) ** 2)


def normalize(x, lo=0.01, hi=0.99):
    """Scale a series to 0-1 between its 1st and 99th percentiles (clipped)."""
    a, b = x.quantile(lo), x.quantile(hi)
    return ((x - a) / (b - a)).clip(0, 1)


def orthogonal_fit(x, y):
    """Slope and intercept of y on x allowing for error in both (Deming, equal
    variances). Ordinary least squares would understate the slope here."""
    x, y = np.asarray(x), np.asarray(y)
    sxx, syy, sxy = x.var(ddof=1), y.var(ddof=1), np.cov(x, y)[0, 1]
    slope = (syy - sxx + np.sqrt((syy - sxx) ** 2 + 4 * sxy ** 2)) / (2 * sxy)
    return float(slope), float(y.mean() - slope * x.mean())


# -------------------------------------------------- 1. TEMPO vs TROPOMI (pixels)
def sensor_agreement(pairs):
    """Headline satellite-vs-satellite numbers from the paired pixel table."""
    tempo, tropomi = pairs['tempo'], pairs['tropomi']
    slope, intercept = orthogonal_fit(tropomi, tempo)
    return {
        'n_pixels': len(pairs),
        'R': pearson_r(tempo, tropomi),
        'RMSE': rmse(tempo, tropomi),
        'NMB_%': nmb(tempo, tropomi),
        'JSD': jsd(tempo, tropomi),
        'mean_TEMPO': tempo.mean(),
        'mean_TROPOMI': tropomi.mean(),
        'range_TEMPO': f'{tempo.min():.1f}-{tempo.max():.1f}',
        'range_TROPOMI': f'{tropomi.min():.1f}-{tropomi.max():.1f}',
        'slope_TEMPO_per_TROPOMI': slope,
        'intercept': intercept,
        'crossover': intercept / (1 - slope),   # where the fit meets the 1:1 line
    }


def bias_by_level(pairs, edges=(15, 20, 25, 30, 35)):
    """NMB of TEMPO relative to TROPOMI within NO2 bins (edges in x1e14 molec/cm2).
    Pixels are binned on the average of the two sensors, so neither one's own
    noise decides which bin a pixel lands in."""
    level = (pairs['tempo'] + pairs['tropomi']) / 2
    labels = ([f'<{edges[0]}'] + [f'{a}-{b}' for a, b in zip(edges, edges[1:])]
              + [f'>{edges[-1]}'])
    bins = pd.cut(level, [-np.inf, *edges, np.inf], labels=labels)
    rows = []
    for label, g in pairs.groupby(bins, observed=True):
        rows.append({'NO2_bin': label, 'n_pixels': len(g),
                     'mean_TEMPO': g['tempo'].mean(), 'mean_TROPOMI': g['tropomi'].mean(),
                     'NMB_%': nmb(g['tempo'], g['tropomi'])})
    return pd.DataFrame(rows).set_index('NO2_bin')


# --------------------------------------------- 2. each satellite vs AQS monitors
MATCHED = 'TEMPO, concurrent with TROPOMI'


def pair_with_aqs(satellite, aqs, sensor):
    """Match satellite values to the AQS hourly reading that contains each
    observation (AQS hours are labelled by their start). If two TEMPO scans fall in
    one hour they are averaged, so no AQS reading is counted twice."""
    hourly = satellite.groupby(['site_id', 'hour'], as_index=False)[sensor].mean()
    return hourly.merge(aqs, on=['site_id', 'hour'])


def match_scans(tropomi_scans, tempo_scans, window_min=C.MATCH_WINDOW_MIN):
    """Pair each TROPOMI orbit with the concurrent TEMPO scan: the one whose time window
    overlaps it most, i.e. nearest midpoint, if within window_min. Used for the annual
    means (map and pixel statistics)."""
    m = pd.merge_asof(tropomi_scans.sort_values('time'),
                      tempo_scans.sort_values('time').rename(columns={'time': 'tempo_time'}),
                      left_on='time', right_on='tempo_time', direction='nearest',
                      tolerance=pd.Timedelta(minutes=window_min),
                      suffixes=('', '_tempo')).dropna(subset=['tempo_time'])
    return m.rename(columns={'start_ms': 'tropomi_start_ms', 'start_ms_tempo': 'tempo_start_ms'})


def match_at_monitors(tempo, tropomi, aqs, window_min=C.MATCH_WINDOW_MIN):
    """At each monitor, pair each valid TROPOMI value with the concurrent valid TEMPO
    value (nearest midpoint within window_min), and with the AQS hour containing the
    TROPOMI orbit's midpoint.
    Both sensors are then judged against the same AQS reading."""
    m = pd.merge_asof(tropomi.sort_values('time'),
                      tempo[['site_id', 'time', 'tempo']].sort_values('time')
                      .rename(columns={'time': 'tempo_time'}),
                      left_on='time', right_on='tempo_time', by='site_id',
                      direction='nearest', tolerance=pd.Timedelta(minutes=window_min))
    m = m.dropna(subset=['tempo'])
    return m.merge(aqs, on=['site_id', 'hour'])


def site_agreement(paired, sensor, match_n=None, draws=200):
    """Per-site agreement between one satellite and AQS.

    JSD is inflated by small samples. TEMPO has several times more matchups per
    site than TROPOMI, so pass match_n={site_id: n} to subsample TEMPO down to
    TROPOMI's n (averaged over `draws` random subsamples) for a fair comparison.
    """
    rows = []
    for site_id, g in paired.groupby('site_id'):
        def site_jsd(d):
            return jsd(normalize(d[sensor]), normalize(d['aqs']))
        n_target = match_n.get(site_id) if match_n else None
        if n_target and len(g) > n_target:
            j = np.mean([site_jsd(g.sample(n_target, random_state=i)) for i in range(draws)])
        else:
            j = site_jsd(g)
        rows.append({'site': g['name'].iloc[0], 'n': len(g),
                     'R': pearson_r(g[sensor], g['aqs']),
                     'RMSE_normalized': rmse(normalize(g[sensor]), normalize(g['aqs'])),
                     'JSD_normalized': j})
    return pd.DataFrame(rows).set_index('site')


def summarize_sites(label, site_table, paired, sensor):
    """One summary row: site-mean statistics plus the all-sites-pooled R."""
    return {'comparison': label, 'n': len(paired), 'sites': len(site_table),
            'site_mean_R': site_table['R'].mean(),
            'pooled_R': pearson_r(paired[sensor], paired['aqs']),
            'site_mean_RMSE_normalized': site_table['RMSE_normalized'].mean(),
            'site_mean_JSD_normalized': site_table['JSD_normalized'].mean()}


def same_time_comparison(both, draws=1000, seed=0):
    """Head-to-head on matched observations (match_at_monitors): both satellites
    judged against the same AQS readings.

    Returns (per-site table, summary dict with a bootstrap 95% interval for the
    site-mean difference in R, TEMPO minus TROPOMI).
    """

    def site_rs(g):
        return (pearson_r(g['tempo'], g['aqs']),
                pearson_r(g['tropomi'], g['aqs']))

    rows = []
    for _, g in both.groupby('site_id'):
        r_tempo, r_tropomi = site_rs(g)
        rows.append({'site': g['name'].iloc[0], 'n': len(g),
                     'R_TEMPO': r_tempo, 'R_TROPOMI': r_tropomi})
    table = pd.DataFrame(rows).set_index('site')

    rng = np.random.default_rng(seed)
    groups = [g for _, g in both.groupby('site_id')]
    diffs = []
    for _ in range(draws):
        d = []
        for g in groups:   # resample each site's hours with replacement
            r_tempo, r_tropomi = site_rs(g.iloc[rng.integers(0, len(g), len(g))])
            d.append(r_tempo - r_tropomi)
        diffs.append(np.mean(d))
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    summary = {'n': len(both), 'site_mean_R_TEMPO': table['R_TEMPO'].mean(),
               'site_mean_R_TROPOMI': table['R_TROPOMI'].mean(),
               'difference': table['R_TEMPO'].mean() - table['R_TROPOMI'].mean(),
               'difference_95ci_low': lo, 'difference_95ci_high': hi,
               'sites_where_TROPOMI_higher': int((table['R_TROPOMI'] > table['R_TEMPO']).sum())}
    return table, summary


# --------------------------------------------------------------- 3. diurnal cycle
def diurnal_cycle(aqs, tempo_paired, min_scans=100):
    """Mean NO2 by local hour: AQS at all 24 hours, TEMPO for daylight hours with
    at least `min_scans` matchups. Both are averaged over the same monitor sites."""
    def local_hour(s):
        return s.dt.tz_convert(C.LOCAL_TZ).dt.hour

    surface = aqs.groupby(local_hour(aqs['hour']))['aqs'].mean().rename('aqs_ppb')
    tempo = tempo_paired.groupby(local_hour(tempo_paired['hour']))['tempo'].agg(['mean', 'size'])
    tempo = tempo[tempo['size'] >= min_scans]
    out = pd.concat([surface, tempo['mean'].rename('tempo_column'),
                     tempo['size'].rename('tempo_n')], axis=1)
    return out.rename_axis('local_hour')


# ------------------------------------------------------- everything in one call
def run_all(pairs, aqs, tempo, tropomi):
    """Run the full analysis and return its tables as a dict.

      sensor_agreement   TEMPO vs TROPOMI on paired annual-mean pixels (1 row)
      bias_by_level      NMB by NO2 bin
      ground_by_site     each satellite vs AQS at every monitor
      ground_summary     site-mean and pooled statistics (3 rows)
      same_time_by_site  both satellites on matched observations, same AQS readings
      same_time_summary  ... and the site-mean difference with its 95% interval
      diurnal_cycle      mean AQS and TEMPO NO2 by local hour
    """
    tempo_aqs = pair_with_aqs(tempo, aqs, 'tempo')
    tropomi_aqs = pair_with_aqs(tropomi, aqs, 'tropomi')
    matched = match_at_monitors(tempo, tropomi, aqs)
    tropomi_n = tropomi_aqs.groupby('site_id').size().to_dict()

    by_site = {
        'TEMPO, all hours': site_agreement(tempo_aqs, 'tempo', tropomi_n),
        MATCHED: site_agreement(matched, 'tempo'),
        'TROPOMI': site_agreement(tropomi_aqs, 'tropomi'),
    }
    paired = {'TEMPO, all hours': (tempo_aqs, 'tempo'),
              MATCHED: (matched, 'tempo'),
              'TROPOMI': (tropomi_aqs, 'tropomi')}
    summary = pd.DataFrame([summarize_sites(k, by_site[k], *paired[k]) for k in by_site])
    same_time_table, same_time_summary = same_time_comparison(matched)

    return {
        'sensor_agreement': pd.DataFrame([sensor_agreement(pairs)]),
        'bias_by_level': bias_by_level(pairs),
        'ground_by_site': pd.concat(by_site, names=['comparison']),
        'ground_summary': summary.set_index('comparison'),
        'same_time_by_site': same_time_table,
        'same_time_summary': pd.DataFrame([same_time_summary]),
        'diurnal_cycle': diurnal_cycle(aqs, tempo_aqs),
        # kept for the figure scripts
        '_tempo_aqs': tempo_aqs, '_tropomi_aqs': tropomi_aqs,
    }


def save_tables(tables, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        if not name.startswith('_'):
            table.round(4).to_csv(folder / f'{name}.csv')
