"""The sample-QC block — what do the usable samples look like?

Over the samples that pass sample QC, when the species has it; over all
samples, said plainly, when it does not. Which samples pass is decided by
people and committed as `sample_qc.tsv` (rules in the repo's
`SAMPLE_QC.md`); this block reports the distributions of what passed and
draws no lines of its own. The thresholds published beside the data
(`coverage_thresholds.tsv`) bound *site* depth for the callable-sites
mask and say nothing about samples, so they are not restated here.

This block links the tables it summarises. They are kilobytes, and a
reader of a summary wants the originals to hand — which is also why the
download block does not carry them.
"""

from __future__ import annotations

from ..format import histogram, kinship_histogram, quantiles, table, thousands
from ..sample_qc import EVIDENCE, KING
from . import Context, Rendered

DASHBOARD = "qc/qc_dashboard.html"
QC_REPORT = "qc/qc_report.tsv"
HET = "qc/individuals.het"
IMISS = "qc/individuals.imiss"

#: The depth this block reports, and why. `qc_report.tsv` measures over
#: mapped reads and is what the QC dashboard plots;
#: `individuals.idepth` measures over called sites. They disagree by a
#: few × per sample, so the document names its source rather than
#: leaving a reader to rediscover the discrepancy.
DEPTH_METRIC = "mean_depth"

#: The rows of the summary table: label, metric, unit, decimal places.
METRICS = (
    ("Mean depth", DEPTH_METRIC, "×", 1),
    ("Reads mapped", "percent_mapped", "%", 1),
    ("Properly paired", "percent_properly_paired", "%", 1),
    ("Missingness F_MISS", "f_missing", "", 3),
    ("Inbreeding coefficient F", "f_inbreeding", "", 3),
)


def render(context: Context) -> Rendered:
    dataset = context.dataset
    everyone = dataset.metric(DEPTH_METRIC)
    if not everyone:
        return Rendered(
            [
                "## Sample QC",
                "",
                "No QC tables are published for this accession.",
            ]
        )

    qc = context.sample_qc
    if qc is not None and not qc.passing:
        return Rendered(
            ["## Sample QC", "", f"No sample passes sample QC; see [`{EVIDENCE}`]({EVIDENCE})."]
        )
    keep = set(qc.passing) if qc is not None else set(everyone)
    depths = {sample: value for sample, value in everyone.items() if sample in keep}

    total = len(qc.rows) if qc is not None else len(everyone)
    lines = ["## Sample QC", "", _lead(context, len(keep), total), ""]
    if depths:
        lines += [_headline(depths), ""]
        lines += table(("mean depth", "samples", ""), histogram(sorted(depths.values())), align="lr")

    rows = []
    for label, metric, unit, places in METRICS:
        values = {s: v for s, v in dataset.metric(metric).items() if s in keep}
        if values:
            rows.append((label, *_spread(values, unit, places)))
    if rows:
        lines += ["", *table(("", "median", "range"), rows)]

    if qc is not None and qc.king_pairs:
        lines += ["", *_kinship(qc.king_pairs)]
    return Rendered(lines)


def _lead(context: Context, kept: int, total: int) -> str:
    sources = [context.link(path) for path in (QC_REPORT, IMISS, HET) if context.has(path)]
    where = ""
    if sources:
        joined = ", ".join(sources[:-1]) + (" and " if len(sources) > 1 else "") + sources[-1]
        where = f" Per-sample values are in {joined}"
        if context.has(DASHBOARD):
            where += f"; plots in {context.link(DASHBOARD, 'the snpArcher QC dashboard')}"
        where += "."
    elif context.has(DASHBOARD):
        where = f" Plots: {context.link(DASHBOARD, 'the snpArcher QC dashboard')}."
    if context.sample_qc is None:
        return f"All {total} samples: sample QC has not been done for this species.{where}"
    if kept == 1:
        return f"The one sample of {total} that passes sample QC.{where}"
    return f"The {kept} of {total} samples that pass sample QC.{where}"


def _headline(depths: dict[str, float]) -> str:
    values = sorted(depths.values())
    if len(values) == 1:
        return f"**Mean depth {values[0]:.1f}×**, over mapped reads."
    _, q1, median, q3, _ = quantiles(values)
    return f"**Mean depth {median:.1f}×** (IQR {q1:.1f}–{q3:.1f}), over mapped reads."


def _spread(values: dict[str, float], unit: str, places: int) -> tuple[str, str]:
    """Median, and the range with the sample at each end named.

    Naming an extreme is not a judgement about it: it is the first thing
    anyone looking at a wide range wants.
    """
    def f(x: float) -> str:
        return f"{x:.{places}f}{unit}"

    ordered = sorted(values.values())
    if len(ordered) == 1:
        only = next(iter(values))
        return f(ordered[0]), f"`{only}`"
    lowest = min(values, key=lambda sample: (values[sample], sample))
    highest = max(values, key=lambda sample: (values[sample], sample))
    _, _, median, _, _ = quantiles(ordered)
    return f(median), f"{f(values[lowest])} `{lowest}` – {f(values[highest])} `{highest}`"


def _kinship(pairs: tuple[float, ...]) -> list[str]:
    rows, below, floor = kinship_histogram(pairs)
    lead = (
        f"**Kinship between these samples** (KING, [`plink.king`]({KING})): "
        f"{thousands(len(pairs))} pairs, {thousands(below)} of them below {floor:.3f} and not shown. "
        "Bin edges fall on the standard KING cutoffs."
    )
    if not rows:
        return [lead]
    return [lead, "", *table(("KING", "pairs", "", ""), rows, align="lr")]
