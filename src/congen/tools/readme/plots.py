"""Draw publication overviews from exported scores and recorded coordinates only."""

import json
import math
import textwrap
from collections import Counter
from functools import lru_cache
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator

from .report_data import position


def _axes(columns, size):
    fig = Figure(figsize=size)
    FigureCanvasAgg(fig)
    return fig, fig.subplots(1, columns, squeeze=False)


def _style(names):
    colors = [
        "#176dc4",
        "#cf5311",
        "#00826a",
        "#8046a3",
        "#99493a",
        "#5d6878",
        "#962b72",
        "#607517",
        "#318999",
        "#d69600",
        "#253a7c",
        "#854d17",
    ]
    return {name: (colors[i % len(colors)], "oDs^vP"[i % 6]) for i, name in enumerate(names)}


def _label(name):
    return textwrap.fill(name, width=23)


def _save(fig, handles, output, dpi):
    """Measure the wrapped legend to keep it inside the PNG at any group count."""
    fig.set_dpi(dpi)
    renderer = fig.canvas.get_renderer()
    for columns in (3, 2, 1):
        legend = fig.legend(
            handles=handles,
            loc="lower center",
            ncol=columns,
            frameon=False,
            handletextpad=0.3,
            columnspacing=1.6,
            fontsize=11,
        )
        box = legend.get_window_extent(renderer)
        if box.width < fig.bbox.width - 0.1 * dpi or columns == 1:
            break
        legend.remove()
    old = fig.get_figheight()
    params = fig.subplotpars
    top = (1 - params.top) * old
    bottom = (1 - params.bottom) * old
    height = bottom + 0.61 + box.height / dpi
    fig.set_figheight(height)
    fig.subplots_adjust(top=1 - top / height, bottom=1 - bottom / height)
    fig.savefig(output, format="png", dpi=dpi, metadata={"Software": None})
    fig.clear()


def overview(qc, selected, groups, pc, axes, output, unit="samples"):
    sites = Counter(
        (groups[s], *position(qc[s])) for s in sorted(selected) if position(qc[s]) is not None
    )
    if not sites and not pc:
        return False
    colors = _style(sorted({groups[s] for s in pc} | {s[0] for s in sites}))
    n = sum(sites.values())
    ink = "#1e3649"
    both = bool(n and pc)
    height = 4.75
    fig, axs = _axes(2 if both else 1, (11.6 if both else 7.4, height))
    fig.subplots_adjust(
        left=0.065 if both else 0.13,
        right=0.98,
        top=1 - 0.62 / height,
        bottom=1 - 3.705 / height,
        wspace=0.27,
    )
    ax, b = axs[0][0], axs[0][-1]

    def title(a, t, count):
        a.set_title(t, loc="left", weight="bold", fontsize=12.7, pad=11, color=ink)
        a.set_title(
            f"{count} {unit.removesuffix('s') if count == 1 else unit}",
            loc="right",
            fontsize=10.5,
            pad=11,
            color="#496073",
        )

    if sites:
        x, y = zip(*[(i, j) for g, i, j in sites])
        center = (max(y) + min(y)) / 2
        scale = max(0.25, math.cos(math.radians(center)))
        height = max(5, (max(y) - min(y)) * 1.19, (max(x) - min(x)) * scale * 0.85)
        width = height * 1.48 / scale
        mid = (max(x) + min(x)) / 2
        ax.set(
            xlim=(mid - width / 2, mid + width / 2),
            ylim=(max(-90, center - height / 2), min(90, center + height / 2)),
        )
        ax.set_facecolor("#f0f8fb")
        land = record_land()
        for f in land["features"]:
            xx, yy = zip(*f["geometry"]["coordinates"][0])
            if (
                min(yy) > ax.get_ylim()[1]
                or max(yy) < ax.get_ylim()[0]
                or min(xx) > ax.get_xlim()[1]
                or max(xx) < ax.get_xlim()[0]
            ):
                continue
            ax.fill(xx, yy, fc="#d8e2df", ec="#a5bcbf", lw=0.52)
        for (group, x, y), count in sites.most_common():
            c, m = colors[group]
            ax.scatter(
                x,
                y,
                fc=c,
                marker=m,
                s=37 + 17 * min(count, 20) + 10 * math.sqrt(max(0, count - 20)),
                ec="white",
                lw=0.9,
                alpha=0.96,
                zorder=3,
            )
        for axis, pair in [(ax.xaxis, "WE"), (ax.yaxis, "SN")]:
            axis.set_major_locator(MaxNLocator(5))
            axis.set_major_formatter(
                lambda x, pos, p=pair: f"{abs(x):g}°" + (p[int(x > 0)] if x else "")
            )
        title(ax, "Sampling locations", n)
    if pc:
        b.set(xlabel=f"PC1  ({axes['PC1']:.1%})", ylabel=f"PC2  ({axes['PC2']:.1%})")
        b.grid(True, color="#e2ebf0", lw=0.8)
        b.set_axisbelow(True)
        for group, (c, m) in colors.items():
            xy = [(float(p["PC1"]), float(p["PC2"])) for s, p in pc.items() if groups[s] == group]
            if xy:
                b.scatter(*zip(*xy), marker=m, fc=c, ec="white", s=49, lw=0.7, alpha=0.93)
        b.margins(0.12)
        b.xaxis.set_major_locator(MaxNLocator(5))
        b.yaxis.set_major_locator(MaxNLocator(5))
        title(b, "Genetic structure", len(pc))
    for a in {ax, b}:
        a.tick_params(colors="#496073", labelsize=10)
        for k, sp in a.spines.items():
            sp.set_color("#c3d5dd")
            sp.set_visible(k in ["left", "bottom"])
    h = [
        Line2D([], [], color=c, marker=m, lw=0, ms=8, label=_label(k))
        for k, (c, m) in colors.items()
    ]
    _save(fig, h, output, 170)
    return True


@lru_cache
def record_land():
    return json.loads((Path(__file__).with_name("ne_110m_land.geojson")).read_text())


def pca_plot(values, chart, groups, axes, output):
    ys = [
        pair.split("-")[-1]
        for pair in (chart.get("options") or "1-2").split()
        if pair.startswith("1-")
    ]
    ys = ["PC" + y for y in ys if "PC" + y in axes] or ["PC2"]
    names = sorted({groups[x["sample_id"]] for x in values}, key=lambda x: (x == "Unassigned", x))
    styles = _style(names)
    projected = any(x["fit"] == "no" for x in values)
    size = 4.25
    fig, axs = _axes(len(ys), (max(9, 5.3 * len(ys)), size))
    fig.subplots_adjust(
        left=0.08 if len(ys) > 1 else 0.16,
        right=0.978,
        bottom=1 - 3.04 / size,
        top=1 - 0.21 / size,
        wspace=0.25,
    )
    handles = []
    for name, (col, marker) in styles.items():
        members = [x for x in values if groups[x["sample_id"]] == name]
        handles.append(
            Line2D(
                [],
                [],
                marker=marker,
                ls="",
                ms=7,
                color=col,
                label=_label(f"{name} ({len(members)})"),
            )
        )
    if projected:
        handles.append(
            Line2D(
                [],
                [],
                marker="o",
                ls="",
                ms=8,
                mfc="white",
                mew=1.6,
                mec="#22384a",
                label="Projected",
            )
        )
    for ax, y in zip(axs[0], ys):
        for fit in ["yes", "no"]:
            for name, (col, marker) in styles.items():
                r = [x for x in values if x["fit"] == fit and groups[x["sample_id"]] == name]
                if not r:
                    continue
                ax.scatter(
                    [float(x["PC1"]) for x in r],
                    [float(x[y]) for x in r],
                    s=48 if fit == "yes" else 93,
                    marker=marker,
                    fc=col if fit == "yes" else "white",
                    ec="white" if fit == "yes" else col,
                    lw=0.65 if fit == "yes" else 1.7,
                    zorder=3 if fit == "yes" else 4,
                )
        ax.set(xlabel=f"PC1 ({axes['PC1']:.1%})", ylabel=f"{y} ({axes[y]:.1%})")
        ax.grid(color="#dfe9ef", lw=0.75)
        ax.set_axisbelow(True)
        ax.margins(0.09)
        ax.tick_params(colors="#435d70")
        for j, s in ax.spines.items():
            s.set_visible(j in ["left", "bottom"])
            s.set_color("#c2d4df")
    _save(fig, handles, output, 160)
