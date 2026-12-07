"""

Step 3. Figures, saved to figures/ as 300-dpi PNGs.

    fig1_annual_maps        TROPOMI | TEMPO | difference, with geography
    fig2_sensor_agreement   pixel scatter + bias by NO2 level
    fig3a_aqs_comparison    each satellite vs EPA monitors, site by site
    fig3b_aqs_monitors      where those monitors are
    fig4_diurnal_cycle      what hourly coverage adds
    fig5_distributions      NO2 distributions at concurrent hours, with JSD

"""
import plots
import stats

if __name__ == '__main__':
    plots.use_figure_style()

    # Load data and compute the stats for figures
    pairs = stats.load_pairs()
    aqs = stats.load_aqs()
    tempo = stats.load_at_monitors('tempo')
    tropomi = stats.load_at_monitors('tropomi')
    tables = stats.run_all(pairs, aqs, tempo, tropomi)
    context = stats.load_map_context()

    # Fig 1
    fig = plots.figure_map(stats.load_map(), context)
    plots.save(fig, 'fig1_annual_maps')

    # Fig 2
    fig = plots.figure_sensor_agreement(
        pairs,
        tables['sensor_agreement'].iloc[0],
        tables['bias_by_level'])
    plots.save(fig, 'fig2_sensor_agreement')

    # Fig 3: each satellite vs EPA monitors, and where the monitors are
    fig = plots.figure_ground_validation(
        tables['same_time_by_site'],
        tables['same_time_summary'].iloc[0])
    plots.save(fig, 'fig3a_aqs_comparison')

    fig = plots.figure_monitor_map(context)
    plots.save(fig, 'fig3b_aqs_monitors')

    # Fig 4: diurnal cycle
    fig = plots.figure_diurnal(tempo, aqs, stats.pass_hours())
    plots.save(fig, 'fig4_diurnal_cycle')

    # Fig 5: distributions at concurrent hours
    fig = plots.figure_distributions(stats.match_at_monitors(tempo, tropomi, aqs))
    plots.save(fig, 'fig5_distributions')
