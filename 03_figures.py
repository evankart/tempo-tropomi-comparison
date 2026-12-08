"""

Step 3. Figures, saved to figures/ as 300-dpi PNGs.

    fig1_study_area         study area, with Louisiana locator
    fig2_annual_maps        TROPOMI | TEMPO | difference, with geography
    fig3_sensor_agreement   pixel scatter + bias by NO2 level
    fig4_diurnal_cycle      what hourly coverage adds
    fig5_aqs_comparison     each satellite vs EPA monitors, site by site
    fig6_distributions      NO2 distributions at concurrent hours, with JSD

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

    # Figs 1-4 are sized for the poster: each image is exactly its box (inches, at 300 dpi)
    # so all four place at 100% with matching text sizes.
    def study_area(size=(11, 11)):
        return plots.figure_study_area(context, size)

    def annual_maps(size=(18.5, 10)):
        return plots.figure_map(stats.load_map(), context, size)

    def sensor_agreement(size=(18, 8.2)):
        return plots.figure_sensor_agreement(
            pairs, tables['sensor_agreement'].iloc[0], tables['bias_by_level'], size)

    def diurnal_cycle(size=(12, 9)):
        return plots.figure_diurnal(tempo, aqs, stats.pass_hours(), size=size)

    def diurnal_cycle_daytime(size=(12, 9)):
        return plots.figure_diurnal(tempo, aqs, stats.pass_hours(), daytime_only=True,
                                    size=size)

    for name, make, box, fit_height in (
            ('fig1_study_area', study_area, (10, 12.5), True),
            ('fig2_annual_maps', annual_maps, (20.25, 12.5), True),
            ('fig3_sensor_agreement', sensor_agreement, (20.25, 11.25), False),
            ('fig4_diurnal_cycle', diurnal_cycle, (10.75, 12.5), True),
            ('fig4_diurnal_cycle_daytime', diurnal_cycle_daytime, (10.75, 12.5), True)):
        fig = plots.fit(make, box[0], box[1] if fit_height else None)
        plots.save(fig, name, box)

    # Fig 5: each satellite vs EPA monitors
    fig = plots.figure_ground_validation(
        tables['same_time_by_site'],
        tables['same_time_summary'].iloc[0])
    plots.save(fig, 'fig5_aqs_comparison')

    # Fig 6: distributions at concurrent hours
    fig = plots.figure_distributions(stats.match_at_monitors(tempo, tropomi, aqs))
    plots.save(fig, 'fig6_distributions')
