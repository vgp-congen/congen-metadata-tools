"""Sample QC in the banner and the Dataset table, from the species' package.

Sample QC is decided in the species review (sample-evidence-v2) and
published as a package beside the metadata; see `..package`. This module
reports what the package says and decides nothing. A species without a
package has no sample QC to report, and the document says so in one line.

Two placements:

- **The Dataset table** carries the counts — how many samples pass QC,
  how many are in the default cohort and the strict subset — and the
  review status.
- **The banner** always carries the review status, so a reader cannot
  miss that a species' sample QC is unreviewed: an unreviewed package makes
  the callout at least IMPORTANT. It also carries a line when something
  changes whether the data is usable: an empty or small default cohort, a
  package that does not match the sheet, or a package reviewed against
  another assembly.

None of this touches `validation.json`, which answers a different
question: whether GenomeArk matches what was run.
"""

from __future__ import annotations

from ..format import sentence_list
from ..package import NOTES, SUMMARY
from . import Context

#: A default cohort smaller than this is worth a warning at the top.
SMALL = 10

#: Callout kinds, least to most severe.
SEVERITY = ("TIP", "NOTE", "IMPORTANT", "WARNING", "CAUTION")

#: What a species without a package shows, in the banner and the section.
NOT_AVAILABLE = "**Sample QC** · not available for this species yet."
NOT_AVAILABLE_SECTION = "Sample QC is not available for this species yet."


def worst(*kinds: str | None) -> str:
    present = [kind for kind in kinds if kind]
    return max(present, key=SEVERITY.index)


def plural(count: int, noun: str, many: str | None = None) -> str:
    return f"{count} {noun if count == 1 else (many or noun + 's')}"


def review_phrase(context: Context) -> str:
    """`**Reviewed** by Tim on 2026-12-23`, or `**Unreviewed** · awaiting human review`."""
    review = context.package.review
    if review.accepted:
        who = f" by {review.accepted_by}" if review.accepted_by else ""
        when = f" on {review.accepted_on}" if review.accepted_on else ""
        return f"**Reviewed**{who}{when}"
    return "**Unreviewed** · awaiting human review"


def banner(context: Context) -> tuple[str | None, list[str]]:
    """The alert kind this asks for (`None`: no change), and its lines."""
    package = context.package
    if package is None:
        return None, [NOT_AVAILABLE]

    lines: list[tuple[str, str]] = [review_line(context)]
    if package.species_warning:
        lines.append(("WARNING", f"{package.species_warning} [Species notes]({NOTES})"))
    selected, passing = len(package.selected), len(package.passing)
    if selected == 0:
        lines.append(
            (
                "CAUTION",
                f"**Sample QC** · no sample is in the default cohort ({passing} of "
                f"{len(package.sample_ids)} pass QC). See [Sample QC](#sample-qc).",
            )
        )
    elif selected < SMALL:
        lines.append(
            (
                "WARNING",
                f"**Sample QC** · only {plural(selected, 'sample')} "
                f"{'is' if selected == 1 else 'are'} in the default cohort. "
                "See [Sample QC](#sample-qc).",
            )
        )

    sheet = set(context.species.sheet.unique_sample_ids)
    rows = set(package.sample_ids)
    unchecked, stray = len(sheet - rows), len(rows - sheet)
    if unchecked or stray:
        parts = []
        if unchecked:
            parts.append(f"{plural(unchecked, 'sample')} in the sheet "
                         f"{'have' if unchecked != 1 else 'has'} no row")
        if stray:
            parts.append(f"{plural(stray, 'row')} {'are' if stray != 1 else 'is'} not in the sheet")
        lines.append(
            ("WARNING", f"**Sample QC** · `{package.table_name}` does not match the sheet: {sentence_list(parts)}.")
        )

    accession = context.dataset.accession
    if package.assembly and accession and package.assembly != accession:
        lines.append(
            (
                "WARNING",
                f"**Sample QC** · reviewed against `{package.assembly}`, but the data "
                f"is published under `{accession}`.",
            )
        )

    return worst(*(kind for kind, _ in lines)), [text for _, text in lines]


def review_line(context: Context) -> tuple[str, str]:
    """The banner's review-status line. Unreviewed is IMPORTANT; reviewed changes nothing (TIP)."""
    review = context.package.review
    if review.accepted:
        return "TIP", f"**Sample QC** · {review_phrase(context)}. See [Sample QC](#sample-qc)."
    why = f" ({review.note})" if review.note else ""
    return (
        "IMPORTANT",
        f"**Sample QC** · **Unreviewed: awaiting human review**{why}. The default cohort, exclusions "
        "and source papers were prepared by AI review agents and may change. See [Sample QC](#sample-qc).",
    )


def dataset_rows(context: Context) -> list[tuple[str, str]]:
    package = context.package
    if package is None:
        return []
    total = len(package.sample_ids)
    cohort = f"**{len(package.selected)}** of {total}"
    if package.selected:
        cohort += f" · strict subset {len(package.strict)}"
    return [
        ("Pass sample QC", f"**{len(package.passing)}** of {total} · [`{package.table_name}`]({package.table_name})"),
        ("Default cohort", f"{cohort} · [`{package.cohort_table}`]({package.cohort_table})"),
        ("Sample QC review", f"{review_phrase(context)} · [summary]({SUMMARY})"),
    ]
