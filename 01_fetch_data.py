"""

Step 1. Download everything to data/raw/. Files that already exist are skipped.

API Logins:
  Earth Engine:   run `earthengine authenticate` once on this machine
  EPA AQS:        email + key in aqs_config.json

"""
import config as C
import fetch

if __name__ == '__main__':
    fetch.init()

    # Fetch TEMPO and TROPOMI observation times over Louisiana
    fetch.fetch_scan_times('tropomi')
    fetch.fetch_scan_times('tempo')

    # Tables behind the statistics
    fetch.fetch_aqs()                   # hourly NO2 from the EPA AQS monitors
    fetch.fetch_at_monitors('tempo')    # satellite NO2 over each monitor
    fetch.fetch_at_monitors('tropomi')
    fetch.fetch_pairs()                 # matched annual means for each grid cell

    # Fetch map context and gridded NO2 for the map figure
    fetch.fetch_map_context()   # parish lines, river, interstates
    fetch.fetch_map()           # TEMPO and TROPOMI annual averages on the 0.02° grid

    print('Done. Next: python 02_headline_stats.py')
