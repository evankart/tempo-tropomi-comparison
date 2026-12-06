"""

Step 2. Reads data/raw/ and writes statistics to results/.

"""

import pandas as pd

import config as C
import stats

if __name__ == '__main__':
    pd.set_option('display.width', 200, 'display.max_columns', 20,
                  'display.float_format',
                  lambda x: f'{x:.0f}' if float(x).is_integer() else f'{x:.3f}')  # counts without .000

    # Run stats on the loaded data and save as CSV files to results/
    tables = stats.run_all(
        stats.load_pairs(),
        stats.load_aqs(), 
        stats.load_at_monitors('tempo'), 
        stats.load_at_monitors('tropomi'))
    stats.save_tables(tables, C.RESULTS_DIR)

    # Print a summary of the key tables to the console
    sections = {
        'sensor_agreement':  'TEMPO vs TROPOMI (paired ~5.5 km cells, x1e14 molec/cm2)',
        'bias_by_level':     'Bias by NO2 level',
        'ground_summary':    'Each satellite vs AQS monitors',
        'same_time_summary': f'Same site, same time (TEMPO within {C.MATCH_WINDOW_MIN} min of TROPOMI)',
    }
    for name, title in sections.items():
        table = tables[name]
        if name != 'bias_by_level':       # wide tables read better turned on their side
            table = table.T
        header = name not in ('sensor_agreement', 'same_time_summary')   # one-row tables
        print(f'\n{title}\n{"-" * len(title)}\n{table.to_string(header=header)}')

    print('\nTables saved to results/. Next: python 03_poster_figures.py')