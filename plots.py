"""Figures. Orange = TEMPO, blue = TROPOMI, dark grey = EPA ground monitors."""

import textwrap

import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch, Rectangle
from matplotlib.ticker import FuncFormatter

import config as C
import stats

TEMPO, TROPOMI, GROUND = "#FDC030", "#008DDE", '#333333'
MUTED = '#6b6b6b'
UNITS = '10¹⁴ molec cm⁻²'
FIGURES_DIR = C.ROOT / 'figures'

# Towns on the maps: lon, lat, label offset (points), alignment
TOWNS = {
    'Baton Rouge': (-91.187, 30.451, (8, 6), 'left'),
    'New Orleans': (-90.072, 29.951, (-6, -18), 'right'),
}


def use_figure_style():
    plt.rcParams.update({
        'font.size': 28, 'axes.titlesize': 28,
        'xtick.labelsize': 24, 'ytick.labelsize': 24, 'legend.fontsize': 24,
        'axes.titlelocation': 'left', 'axes.titlepad': 12,
        'axes.spines.top': False, 'axes.spines.right': False,
        'axes.linewidth': 1.5, 'lines.linewidth': 2.5,
        'xtick.major.width': 1.5, 'ytick.major.width': 1.5,
        'xtick.major.size': 7, 'ytick.major.size': 7,
        'legend.frameon': False, 'legend.handlelength': 1.6,
        'figure.dpi': 60, 'savefig.dpi': 300, 'savefig.bbox': 'tight', 'savefig.pad_inches': 0.4,
    })


def _title(fig, text, y):
    """Overall figure title, centred above the panels."""
    fig.text(0.5, y, text, ha='center', va='bottom', fontsize=28)


def _caption(fig, text, y, width):
    """Caption below the figure, wrapped to `width` characters."""
    fig.text(0.0, y, textwrap.fill(text, width), ha='left', va='top', fontsize=24)


def _degree_labels(ax):
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f'{abs(v):.1f}°W'))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f'{v:.1f}°N'))


def _halo(colour, width=3.5):
    return [pe.withStroke(linewidth=width, foreground=colour)]


def save(fig, name):
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    path = FIGURES_DIR / f'{name}.png'
    fig.savefig(path)
    plt.close(fig)
    print(f'  saved {path.relative_to(C.ROOT)}')


# Fig. 1: annual maps
def _draw_context(ax, context):
    """Parishes, interstates and rivers for the monitor map."""
    for p in context['parishes']:
        ax.plot(p[:, 0], p[:, 1], color='#444444', lw=0.7, alpha=0.4, zorder=3)
    for p in context['interstates']:
        ax.plot(p[:, 0], p[:, 1], color='#444444', lw=1.2, alpha=0.6, ls=(0, (4, 2)), zorder=3)
    for p in context['rivers']:
        ax.plot(p[:, 0], p[:, 1], color='#3d6f99', lw=2.2, alpha=0.95, zorder=4)


# Label offsets (points) and alignment for each monitor on the monitor map
MONITOR_LABELS = {
    'Pride': ((12, 0), 'left'),
    'Port Allen': ((-12, 4), 'right'),
    'Capitol': ((12, -4), 'left'),
    'French Settlement': ((12, 0), 'left'),
    'Bayou Plaquemine': ((0, -22), 'center'),
    'Dutchtown': ((12, -6), 'left'),
    'Kenner': ((0, 20), 'center'),
    'I-610': ((10, 14), 'left'),
}


def figure_map(m, context):
    """(a) TROPOMI, (b) TEMPO, (c) TEMPO − TROPOMI: annual means of concurrent observations
    on the 0.02° grid (m from fetch.fetch_map, 10¹⁴ molec cm⁻²). (a), (b) share a colour scale."""
    west, south, east, north = C.BBOX
    extent = [west, east, south, north]
    aspect = 1 / np.cos(np.deg2rad((south + north) / 2))
    diff = m['tempo'] - m['tropomi']
    vmin, vmax = np.nanpercentile(np.concatenate([m['tempo'].ravel(), m['tropomi'].ravel()]),
                                  [1, 99.5])
    dmax = np.ceil(np.nanpercentile(np.abs(diff), 99.5))

    fig, axes = plt.subplots(1, 3, figsize=(18.5, 10))
    fig.set_layout_engine('constrained', w_pad=0.05, wspace=0.0, h_pad=0.12)
    panels = [('(a) TROPOMI', m['tropomi'], 'viridis', vmin, vmax),
              ('(b) TEMPO', m['tempo'], 'viridis', vmin, vmax),
              ('(c) TEMPO − TROPOMI', diff, 'RdBu_r', -dmax, dmax)]
    grids = ['area-averaged to 0.02° grid', 'L3 product, 0.02° grid', '0.02° grid']
    _title(fig, f'Annual mean tropospheric NO₂ over Cancer Alley, {C.STUDY_YEAR}', 1.005)
    images = []
    for c, (ax, (title, arr, cmap, lo, hi)) in enumerate(zip(axes, panels)):
        images.append(ax.imshow(arr, extent=extent, origin='upper', interpolation='nearest',
                                cmap=cmap, vmin=lo, vmax=hi, zorder=1))
        line = '0.35' if c == 2 else 'white'
        for p in context['parishes']:
            ax.plot(p[:, 0], p[:, 1], color=line, lw=0.6, alpha=0.5, zorder=2)
        for p in context['rivers']:
            ax.plot(p[:, 0], p[:, 1], color='0.15' if c == 2 else 'white', lw=1.5, zorder=3)
        for name, (lon, lat, offset, align) in TOWNS.items():
            ax.plot(lon, lat, 'o', ms=8, mfc='white', mec='black', mew=1.5, zorder=4)
            ax.annotate(name, (lon, lat), xytext=offset, textcoords='offset points',
                        ha=align, va='center', fontsize=24, zorder=5,
                        path_effects=_halo('white', 4))
        ax.set(xlim=(west, east), ylim=(south, north), aspect=aspect)
        ax.set_title(title, pad=44)
        ax.text(0, 1.02, grids[c], transform=ax.transAxes, ha='left', va='bottom',
                fontsize=24)
        ax.set_xticks([-91.0, -90.5])
        ax.set_yticks([30.0, 30.5])
        _degree_labels(ax)
        ax.tick_params(labelleft=(c == 0))
        for spine in ax.spines.values():
            spine.set_visible(True)

    # Colorbars for the panels
    bar_ab = fig.colorbar(images[1], ax=axes[:2], location='bottom', fraction=0.05, pad=0.02,
                          shrink=0.7, aspect=30)
    bar_ab.set_label(f'NO₂ column\n({UNITS})', linespacing=1.2)
    bar = fig.colorbar(images[2], ax=axes[2], location='bottom', fraction=0.05, pad=0.02,
                       aspect=15)
    bar.set_label(f'Difference\n({UNITS})', linespacing=1.2)
    bar.set_ticks(np.linspace(-dmax, dmax, 5) if dmax % 2 == 0 else [-dmax, 0, dmax])
    bar.ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f'{v:+.0f}'.replace('-', '−') if v else '0'))

    # Locator inset: study box within Louisiana
    inset = axes[0].inset_axes([0.02, 0.02, 0.32, 0.30])
    inset.set_facecolor('#e6eef5')
    for p in context['states']:
        inset.fill(p[:, 0], p[:, 1], facecolor='white', edgecolor='0.4', lw=0.8)
    inset.add_patch(Rectangle((west, south), east - west, north - south,
                              fill=False, ec='#D62728', lw=2.5, zorder=5))
    inset.set(xlim=(-94.2, -88.6), ylim=(28.6, 33.2), aspect=aspect, xticks=[], yticks=[])
    for spine in inset.spines.values():
        spine.set(visible=True, linewidth=1)

    # Scale bar in (a)
    x0, y0, km = east - 0.45, south + 0.08, 25
    width = km / (111.32 * np.cos(np.deg2rad(y0)))
    axes[0].plot([x0, x0 + width], [y0, y0], color='white', lw=6, solid_capstyle='butt', zorder=6)
    axes[0].text(x0 + width / 2, y0 + 0.04, f'{km} km', ha='center', va='bottom',
                 fontsize=24, color='white', zorder=6)
    # Freeze the layout, then give both colour bars the same height and thickness
    fig.canvas.draw()
    fig.set_layout_engine('none')
    p_ab, p_c = bar_ab.ax.get_position(), bar.ax.get_position()
    y0, h = min(p_ab.y0, p_c.y0), max(p_ab.height, p_c.height)
    for b, p in ((bar_ab, p_ab), (bar, p_c)):
        b.ax.set_box_aspect(None)
        b.ax.set_position((p.x0, y0, p.width, h))

    caption = (
        'Annual means of concurrent TEMPO and TROPOMI observations, cloud fraction < 0.1. '
        'TROPOMI (native ~3.5\u00a0×\u00a05.5\u00a0km; Earth Engine L3 at 0.01°) is area-averaged onto the '
        'TEMPO L3 0.02° grid (native ~2\u00a0×\u00a04.75\u00a0km). In (c), positive values (red) '
        'indicate TEMPO exceeds TROPOMI; negative values (blue) indicate TROPOMI exceeds TEMPO.')
    _caption(fig, caption, -0.05, 108)
    return fig


def figure_monitor_map(context):
    """EPA AQS NO₂ monitor locations, named as in Fig. 3."""
    west, south, east, north = C.BBOX
    aspect = 1 / np.cos(np.deg2rad((south + north) / 2))
    fig, ax = plt.subplots(figsize=(9, 9), constrained_layout=True)
    ax.set_facecolor('#f7f7f5')
    _draw_context(ax, context)
    # Towns in grey italics, clear of the monitor labels
    for name, offset, align in (('Baton Rouge', (40, 30), 'left'),
                                ('New Orleans', (-6, -18), 'right')):
        lon, lat = TOWNS[name][:2]
        ax.plot(lon, lat, 'o', ms=6, color=MUTED, zorder=6)
        ax.annotate(name, (lon, lat), xytext=offset, textcoords='offset points', ha=align,
                    va='center', fontsize=16, style='italic', color=MUTED, zorder=7,
                    path_effects=_halo('white'),
                    arrowprops=dict(arrowstyle='-', color=MUTED, lw=1, shrinkA=2, shrinkB=4)
                    if name == 'Baton Rouge' else None)
    for m in C.MONITORS:
        offset, align = MONITOR_LABELS[m['name']]
        ax.scatter(m['lon'], m['lat'], marker='^', s=260, facecolor=GROUND,
                   edgecolor='white', linewidth=1.8, zorder=8)
        ax.annotate(m['name'], (m['lon'], m['lat']), xytext=offset, textcoords='offset points',
                    ha=align, va='center', fontsize=17, fontweight='bold', color=GROUND,
                    zorder=9, path_effects=_halo('white', 4))
    ax.set(xlim=(west, east), ylim=(south, north), aspect=aspect,
           title=f'EPA AQS NO₂ monitors ({len(C.MONITORS)})')
    ax.set_xticks(np.arange(west, east + 0.01, 0.5))
    ax.set_yticks(np.arange(south, north + 0.01, 0.5))
    _degree_labels(ax)
    ax.tick_params(labelsize=15)
    ax.grid(False)
    for spine in ax.spines.values():
        spine.set_visible(True)
    return fig


# Fig. 2: sensor agreement
def figure_sensor_agreement(pairs, agreement, bias):
    """(a) Annual-mean TEMPO vs TROPOMI per grid cell, with 1:1 line and orthogonal fit.
    (b) TEMPO's normalized mean bias vs TROPOMI, binned by the mean of both sensors."""
    fig, (left, right) = plt.subplots(1, 2, figsize=(18, 8.2), constrained_layout=True,
                                      gridspec_kw={'width_ratios': [1, 1.15]})

    lim = np.array([5, 45])
    slope, intercept = agreement['slope_TEMPO_per_TROPOMI'], agreement['intercept']
    left.scatter(pairs['tropomi'], pairs['tempo'], s=30, color='0.3', alpha=0.4, lw=0)
    left.plot(lim, lim, color='0.45', lw=2, ls='--')
    left.plot(lim, slope * lim + intercept, color='black', lw=2.5)
    left.text(0.97, 0.04, f"R = {agreement['R']:.2f}\nn = {agreement['n_pixels']}",
              transform=left.transAxes, ha='right', va='bottom', fontsize=24, linespacing=1.4)
    left.set(xlim=lim, ylim=lim, aspect='equal', title='(a) TEMPO vs. TROPOMI',
             xlabel=f'TROPOMI NO₂ ({UNITS})', ylabel=f'TEMPO NO₂ ({UNITS})')
    left.set_xticks(range(10, 45, 10))
    left.set_yticks(range(10, 45, 10))

    x = np.arange(len(bias))
    # Red = TEMPO higher, blue = TROPOMI higher (same colours as Fig. 1c)
    rdbu = plt.get_cmap('RdBu_r')
    right.bar(x, bias['NMB_%'], width=0.65,
              color=[rdbu(0.8) if v > 0 else rdbu(0.2) for v in bias['NMB_%']])
    right.axhline(0, color='black', lw=1.5)
    right.set_xticks(x, [f"{label.replace('-', '–')}\n({n})" for label, n in zip(bias.index, bias['n_pixels'])])
    right.set_yticks(range(-20, 21, 10))
    right.yaxis.grid(True, color='0.88', lw=1)
    right.set_axisbelow(True)
    right.set(ylim=(-25, 25), title='(b) TEMPO bias by NO₂ level',
              xlabel=f'Mean NO₂ of both sensors ({UNITS})',
              ylabel='NMB relative to TROPOMI (%)')
    left.xaxis.labelpad = right.xaxis.labelpad = 14
    _title(fig, f'Tropospheric NO₂ agreement over Cancer Alley, {C.STUDY_YEAR}', 1.06)
    caption = (
        '(a) Annual means per ~5\u00a0km grid cell; orthogonal fit '
        f"slope {slope:.2f}; RMSE\u00a0=\u00a0{agreement['RMSE']:.1f}\u00a0×\u00a010¹⁴\u00a0molec\u00a0cm⁻². "
        '(b) Normalized mean bias of TEMPO relative to TROPOMI, binned by the mean of both '
        'sensors (n cells). Red: TEMPO higher; blue: TROPOMI higher.')
    _caption(fig, caption, -0.08, 106)
    return fig


# Fig. 3: ground comparison
def figure_ground_validation(by_site, summary):
    """Pearson R of each satellite vs hourly EPA surface NO₂ per monitor, concurrent hours
    only. by_site: n, R_TEMPO, R_TROPOMI; summary: site means."""
    order = by_site.sort_values('R_TROPOMI')
    labels = ['Mean of sites'] + [f'{s} ({n})' for s, n in zip(order.index, order['n'])]
    r_tempo = [summary['site_mean_R_TEMPO']] + list(order['R_TEMPO'])
    r_tropomi = [summary['site_mean_R_TROPOMI']] + list(order['R_TROPOMI'])
    y = np.r_[0, np.arange(2, len(order) + 2)].astype(float)   # gap below the mean row

    fig, ax = plt.subplots(figsize=(12, 9), constrained_layout=True)
    # Both sensors on one row, joined by a line; hollow so overlaps stay visible
    ax.hlines(y, r_tempo, r_tropomi, color='0.7', lw=2, zorder=1)
    ax.scatter(r_tropomi, y, s=240, marker='s', facecolor='none', edgecolor=TROPOMI,
               linewidth=3, zorder=2, label='TROPOMI')
    ax.scatter(r_tempo, y, s=280, marker='o', facecolor='none', edgecolor=TEMPO,
               linewidth=3, zorder=3, label='TEMPO')
    # Value labels on the mean row, each on its outer side
    for value, other in ((r_tempo[0], r_tropomi[0]), (r_tropomi[0], r_tempo[0])):
        side = -1 if value < other else 1
        ax.text(value + 0.035 * side, 0, f'{value:.2f}', ha='right' if side < 0 else 'left',
                va='center', fontsize=24)
    ax.axhline(1, color='0.6', lw=1, ls=':')   # separates the mean from the sites
    ax.set_yticks(y, labels)
    ax.tick_params(axis='y', length=0)
    ax.xaxis.grid(True, color='0.88', lw=1)
    ax.set_axisbelow(True)
    ax.set(xlim=(0, 1), ylim=(-0.8, y.max() + 0.8), xlabel='R',
           title='Correlation with EPA surface NO₂')
    ax.legend(loc='upper left', handletextpad=0.2, borderaxespad=0.2)
    ax.xaxis.labelpad = 14
    caption = (
        'Pearson R between each satellite and hourly EPA surface NO₂ at each monitor, using only '
        'hours with concurrent TEMPO and TROPOMI observations (n hours). I-610 has no valid '
        'TROPOMI matches and is omitted.')
    _caption(fig, caption, -0.04, 72)
    return fig


# Fig. 4: diurnal cycle
def figure_diurnal(tempo, aqs, pass_hours):
    """TEMPO column and EPA surface NO₂ by local hour at the monitors, each as % of its mean
    over the hours TEMPO observes year round. Shading marks hours TEMPO covers only part
    of the year (light) or never (dark); blue band is the TROPOMI overpass window."""
    coverage = stats.tempo_coverage(tempo)
    hours = [h for h, c in coverage.items() if c == 'always']
    t = tempo.groupby(tempo['time'].dt.tz_convert(C.LOCAL_TZ).dt.hour)['tempo'].agg(['mean', 'size'])
    t = t[t['size'] >= 30]['mean']                 # hours with enough scans
    s = aqs.groupby(aqs['hour'].dt.tz_convert(C.LOCAL_TZ).dt.hour)['aqs'].mean()
    t_pct = 100 * t / t.loc[hours].mean()
    s_pct = 100 * s / s.loc[hours].mean()

    fig, ax = plt.subplots(figsize=(12, 9))
    fig.subplots_adjust(left=0.12, right=0.98, top=0.90, bottom=0.31)   # room for legends below
    shade = {'never': '0.84', 'sometimes': '0.94'}
    for h, c in coverage.items():
        if c in shade:
            ax.axvspan(h - 0.5, h + 0.5, color=shade[c], lw=0, zorder=0)
    lo, hi = np.percentile(pass_hours, [5, 95])
    ax.axvspan(lo, hi, color=TROPOMI, alpha=0.12, lw=0, zorder=0)
    ax.axhline(100, color='0.6', lw=1, ls=':')
    ax.plot(s_pct.index, s_pct.values, '-s', color=GROUND, ms=9, label='Surface NO₂ (EPA monitors)')
    ax.plot(t_pct.index, t_pct.values, '-o', color=TEMPO, ms=10, label='Column NO₂ (TEMPO)')
    # Band label: largest font (24 pt down) that fits inside the band
    label = ax.text((lo + hi) / 2, 0.97, 'TROPOMI\noverpass\nwindow', ha='center', va='top',
                    transform=ax.get_xaxis_transform(), color=TROPOMI, linespacing=1.1)
    band_px = abs(ax.transData.transform((hi, 0))[0] - ax.transData.transform((lo, 0))[0])
    for size in range(24, 13, -1):
        label.set_fontsize(size)
        if label.get_window_extent().width <= 0.92 * band_px:
            break
    lines = ax.legend(loc='upper center', bbox_to_anchor=(0.5, -0.21), ncol=2,
                      columnspacing=1.5)
    ax.add_artist(lines)
    # Coverage row: 'TEMPO coverage:' + three swatches, measured and centred as one line
    y, gap = -0.36, 0.012
    cov = ax.legend([Patch(facecolor=c, edgecolor='0.6') for c in
                     ('white', shade['sometimes'], shade['never'])],
                    ['Year round', 'Partial year', 'None'], loc='upper center',
                    bbox_to_anchor=(0.5, y), ncol=3, columnspacing=1.2, handletextpad=0.4)
    head = ax.text(0, y, 'TEMPO coverage:', fontsize=24, transform=ax.transAxes,
                   ha='right', va='center')
    fig.canvas.draw()
    to_axes = ax.transAxes.inverted()

    def width(artist):
        (x0, _), (x1, _) = to_axes.transform(artist.get_window_extent().get_points())
        return x1 - x0

    total = width(head) + gap + width(cov)
    left = 0.5 - total / 2
    cov.set_bbox_to_anchor((left + width(head) + gap + width(cov) / 2, y),
                           transform=ax.transAxes)
    fig.canvas.draw()
    (_, y0), (_, y1) = to_axes.transform(cov.get_window_extent().get_points())
    head.set_position((left + width(head), (y0 + y1) / 2))
    ax.set_xticks(range(0, 24, 3), [f'{h:02d}:00' for h in range(0, 24, 3)])
    ax.set(xlim=(-0.5, 23.5), xlabel='Local time (CST/CDT)',
           ylabel='% of daytime mean')
    ax.set_title('Diurnal cycle at the monitor sites, 2025', loc='center', pad=20)
    ax.xaxis.labelpad, ax.yaxis.labelpad = 14, 12
    return fig


# Fig. 5: distributions
def figure_distributions(matched):
    """Distributions of EPA, TEMPO and TROPOMI NO₂ at concurrent hours, each scaled 0–1,
    with each satellite's JSD vs EPA."""
    norm = {k: stats.normalize(matched[k]) for k in ('aqs', 'tempo', 'tropomi')}
    bins = np.linspace(0, 1, 21).tolist()
    fig, ax = plt.subplots(figsize=(12, 8), constrained_layout=True)
    for key, colour, name in (('aqs', GROUND, 'EPA surface'), ('tempo', TEMPO, 'TEMPO'),
                              ('tropomi', TROPOMI, 'TROPOMI')):
        label = name if key == 'aqs' else f"{name} (JSD {stats.jsd(norm[key], norm['aqs']):.2f})"
        ax.hist(norm[key], bins=bins, density=True, histtype='step', lw=3.5, color=colour,
                label=label)
    ax.set(xlim=(0, 1), xlabel='NO₂, scaled 0–1 within each dataset', ylabel='Density',
           title=f'Distributions at concurrent hours (n = {len(matched)})')
    ax.legend(loc='upper right')
    ax.xaxis.labelpad = 14
    return fig
