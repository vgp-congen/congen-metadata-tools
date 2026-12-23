"""The sample-QC section — which samples should I use?

Rendered solely from the species' sample QC package (`..package`), which
the species review exports; nothing here decides anything. Concise on
purpose: who reviewed it, the counts, the populations, what was left out
and why in one line, the warnings that matter, and prominent links to
`sample_qc/README.md`, where the per-sample reasons, figures and history
live.

A species without a package gets one line saying sample QC is not
available yet, and nothing else: no distributions over unreviewed
samples, which a reader would take as a judgement.

The pipeline's own per-sample metrics (`dataset.json`, harvested from
snpArcher's QC tables on GenomeArk) are descriptive, not a review, and go
in a collapsed table over the samples that pass QC.
"""

from __future__ import annotations

from ..format import alert, details, histogram, quantiles, table, thousands
from ..package import CALLS, DECISIONS, KINSHIP, NOTES, PAIRS, PAPERS, POPULATIONS, PROVENANCE, SUMMARY
from . import Context, Rendered
from .sample_qc import NOT_AVAILABLE_SECTION, plural

HEADING = "## Sample QC"
#: The repository's description of sample QC, from a species README.
SAMPLE_QC_METHODS = "../../../SAMPLE_QC.md"

DASHBOARD = "qc/qc_dashboard.html"
QC_REPORT = "qc/qc_report.tsv"
HET = "qc/individuals.het"
IMISS = "qc/individuals.imiss"

#: The depth this section reports, and why. `qc_report.tsv` measures over
#: mapped reads and is what the QC dashboard plots;
#: `individuals.idepth` measures over called sites. They disagree by a
#: few × per sample, so the document names its source rather than
#: leaving a reader to rediscover the discrepancy.
DEPTH_METRIC = "mean_depth"

#: The rows of the pipeline table: label, metric, unit, decimal places.
METRICS = (
    ("Mean depth", DEPTH_METRIC, "×", 1),
    ("Reads mapped", "percent_mapped", "%", 1),
    ("Properly paired", "percent_properly_paired", "%", 1),
    ("Missingness F_MISS", "f_missing", "", 3),
    ("Inbreeding coefficient F", "f_inbreeding", "", 3),
)

#: The cohort's definition, as the package's own summary page words it.
COHORT_DEFINITION = (
    "The **default cohort** is a suggested starting set for population genetic "
    "analyses, drawn from wild or possibly wild samples that pass QC without a DNA "
    "quality concern and pruned for close relatives. Some relatives may remain."
)

DNA_QUALITY_CAUTION = (
    "**DNA quality filtering is experimental.** The contamination screen draws on "
    "theory and simulated mixtures of sequencing reads. It has yet to be validated "
    "against known DNA mixtures prepared in the lab. A flag alone cannot establish "
    "contamination: low coverage and mapping errors can produce similar signals."
)


def render(context: Context) -> Rendered:
    package = context.package
    if package is None:
        return Rendered([HEADING, "", NOT_AVAILABLE_SECTION])

    lines = [HEADING, "", *_status(context), ""]
    lines += _lead(context)
    populations = _populations(context)
    if populations:
        lines += ["", *populations]
    outside = _outside(context)
    if outside:
        lines += ["", outside]
    for warning in (_open_decisions(context), _dna_quality(context)):
        if warning:
            lines += ["", *warning]
    lines += ["", _links(context)]
    kinship = _kinship(context)
    if kinship:
        lines += ["", kinship]
    pipeline = _pipeline(context)
    if pipeline:
        lines += ["", *pipeline]
    return Rendered(lines)


def _status(context: Context) -> list[str]:
    """Who stands behind these numbers: a person, or nobody yet.

    Worded as the package's own summary page words it.
    """
    package = context.package
    review = package.review
    prepared = "Prepared by AI review agents"
    if package.model:
        prepared += f" ({package.model})"
    if review.released_on:
        prepared += f" on {review.released_on}"
    if review.accepted:
        who = f" by {review.accepted_by}" if review.accepted_by else ""
        when = f" on {review.accepted_on}" if review.accepted_on else ""
        commit = f" at evidence commit `{review.accepted_commit[:7]}`" if review.accepted_commit else ""
        return [f"**Reviewed{who}{when}**{commit}. {prepared}. [Provenance]({PROVENANCE})"]
    if review.note:
        why = (
            "The species changed after a person signed it off, so that sign-off no longer "
            f"covers these tables ({review.note})."
        )
    else:
        why = "No person has yet signed off on the species as a whole."
    return alert(
        "IMPORTANT",
        [
            f"**Unreviewed: awaiting human review.** {prepared}. {why} Counts, exclusions "
            "and source papers may change when someone does.",
            "",
            f"[Provenance]({PROVENANCE})",
        ],
    )


def _lead(context: Context) -> list[str]:
    package = context.package
    total = len(package.sample_ids)
    selected, passing = len(package.selected), len(package.passing)
    named = [p for p in package.populations if p.name]
    where = f" across {plural(len(named), 'population')}" if named else ""
    if selected == 0:
        return alert("CAUTION", [f"**No sample is in the default cohort.** {_why_empty(context)}"]) + [
            "",
            f"**{passing} of {total}** pass QC. {COHORT_DEFINITION}",
        ]
    return [
        f"**{selected} of {total}** samples in the default cohort{where}; "
        f"**{passing} of {total}** pass QC; **{len(package.strict)}** in the strict subset "
        "(default cohort with `dna_quality = pass`).",
        "",
        COHORT_DEFINITION,
    ]


def _why_empty(context: Context) -> str:
    package = context.package
    passing, wild = len(package.passing), len(package.wild_passing)
    if passing == 0:
        return "No sample passes QC."
    if wild == 0:
        return (
            f"{plural(passing, 'sample')} {'passes' if passing == 1 else 'pass'} QC, but none "
            "is wild or possibly wild."
        )
    return f"{wild} wild or possibly wild {'sample passes' if wild == 1 else 'samples pass'} QC, but none was selected."


def _populations(context: Context) -> list[str]:
    package = context.package
    if not package.populations:
        return []
    rows = [
        (
            p.name or "*Unassigned*",
            str(p.assigned),
            str(p.pass_qc),
            str(p.wild_pass),
            str(p.selected),
            str(p.strict),
        )
        for p in package.populations
    ]
    if len(rows) > 1:
        rows.append(
            (
                "**Total**",
                str(sum(p.assigned for p in package.populations)),
                str(len(package.passing)),
                str(len(package.wild_passing)),
                str(len(package.selected)),
                str(len(package.strict)),
            )
        )
    head = ("Population", "Samples", "Pass QC", "Wild, passing", "Default cohort", "Strict")
    out = table(head, rows, align="lrrrrr")
    if package.has(POPULATIONS):
        out += ["", f"Membership and the evidence for each population: [`{POPULATIONS}`]({POPULATIONS})."]
    return out


def _outside(context: Context) -> str:
    package = context.package
    counts = package.exclusion_counts()
    if not counts:
        return ""
    total = sum(count for _, count in counts)
    reasons = " · ".join(f"{count} {category}" for category, count in counts)
    return f"**Outside the default cohort ({total}):** {reasons}. Each sample's reason is in the [summary]({SUMMARY})."


def _open_decisions(context: Context) -> list[str]:
    decisions = context.package.open_decisions
    if not decisions:
        return []
    count = len(decisions)
    body = [
        f"**{plural(count, 'open decision')}.** "
        f"{'It' if count == 1 else 'They'} must be resolved before this species can be "
        "accepted; until then the interim decision applies.",
        "",
    ]
    for decision in decisions:
        line = f"- [{decision.id}]({DECISIONS}#{decision.id.lower()}) · {decision.question}"
        if decision.interim:
            line += f" *{decision.interim.rstrip('.')}.*"
        if decision.affected_samples:
            line += f" ({plural(decision.affected_samples, 'sample')})"
        body.append(line)
    return alert("WARNING", body)


def _dna_quality(context: Context) -> list[str]:
    """The experimental screen's caution, whenever it flagged anything."""
    quality = context.package.dna_quality()
    if set(quality) <= {"pass"}:
        return []
    tally = " · ".join(f"{count} {label}" for label, count in quality.items())
    return alert(
        "CAUTION",
        [
            DNA_QUALITY_CAUTION,
            "",
            f"DNA quality among samples that pass QC: {tally}."
            + (
                " The strict subset keeps default cohort members with `dna_quality = pass`."
                if context.package.selected
                else ""
            ),
        ],
    )


def _links(context: Context) -> str:
    package = context.package
    links = [
        f"[**Sample selection, figures and per-sample reasons**]({SUMMARY})",
        f"[Decisions]({DECISIONS})",
        f"[Source papers]({PAPERS})",
        f"[Working record]({CALLS})",
    ]
    if package.has(NOTES):
        links.append(f"[Notes]({NOTES})")
    if package.passing:
        links.append("[Sample lists to download](#getting-the-data)")
    links.append(f"[How sample QC works]({SAMPLE_QC_METHODS})")
    return " · ".join(links)


def _kinship(context: Context) -> str:
    package = context.package
    kinship = package.kinship
    parts = []
    measured, possible = kinship.get("measured_pairs"), kinship.get("possible_pairs")
    if package.has(KINSHIP) and measured is not None:
        text = f"[{thousands(int(measured))} measured pairs]({KINSHIP})"
        if possible and possible != measured:
            text += f" of {thousands(int(possible))} possible; an unmeasured pair is not evidence of unrelatedness"
        parts.append(text)
    else:
        parts.append("not measured for this package")
    figure = next(
        (f for f in package.figures if f.get("name") == "relatedness" and package.has(f"sample_qc/{f.get('file')}")),
        None,
    )
    if figure:
        parts.append(f"[plot](sample_qc/{figure['file']})")
    if package.reviewed_pairs:
        parts.append(f"[{plural(package.reviewed_pairs, 'pair')} reviewed individually]({PAIRS})")
    return "**Kinship** · " + " · ".join(parts)


def _pipeline(context: Context) -> list[str]:
    """snpArcher's per-sample metrics over the samples that pass QC, collapsed."""
    dataset = context.dataset
    keep = set(context.package.passing)
    depths = {s: v for s, v in dataset.metric(DEPTH_METRIC).items() if s in keep}
    if not depths:
        return []
    body = [_headline(depths), ""]
    body += table(("Mean depth", "Samples", ""), histogram(sorted(depths.values())), align="lr")
    rows = []
    for label, metric, unit, places in METRICS:
        values = {s: v for s, v in dataset.metric(metric).items() if s in keep}
        if values:
            rows.append((label, *_spread(values, unit, places)))
    if rows:
        body += ["", *table(("Pipeline metric", "Median", "Range"), rows)]
    sources = [context.link(path) for path in (QC_REPORT, IMISS, HET, DASHBOARD) if context.has(path)]
    if sources:
        body += ["", " · ".join(sources)]
    return details(f"Pipeline QC for the {plural(len(depths), 'sample')} that pass QC", body)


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
