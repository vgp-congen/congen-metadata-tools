"""Sample QC in the banner and the Dataset table.

What the committed `sample_qc.tsv` says, reported and never decided
here. Two placements:

- **The Dataset table** always carries the summary: how many samples
  pass, why the rest fail, and the sample types and locations of the
  ones that pass.
- **The banner** carries a line only when it changes whether the data is
  usable. Sample QC and wildness are reported separately: no sample passes,
  or too few pass; and, among the passing samples, none is wild, too few are
  wild, or fewer than half are. "Wild" means typed `wild` or
  `wild (possible)`: what we can say is wild, not what might be. Also the
  table no longer matching the sheet, or GenomeArk's QC files having moved
  since the sample QC was made. A species with no sample QC yet gets a plain
  line saying so.

A species note (`sample_qc_note.md`), written on review about the species as a
whole, always goes in the banner as a warning, ahead of the counted lines.

The banner is presentation. None of this touches `validation.json`, which
answers a different question: whether GenomeArk matches what was run.
"""

from __future__ import annotations

from ..format import sentence_list
from ..sample_qc import EVIDENCE, RULES_HREF, TABLE
from . import Context

#: Fewer passing samples, or fewer wild ones, than this is worth a warning at the top.
SMALL = 10

#: Callout kinds, least to most severe.
SEVERITY = ("TIP", "NOTE", "IMPORTANT", "WARNING", "CAUTION")


def worst(*kinds: str | None) -> str:
    present = [kind for kind in kinds if kind]
    return max(present, key=SEVERITY.index)


def fail_phrase(qc) -> str:
    return ", ".join(f"{word} {count}" for word, count in qc.fail_counts())


def banner(context: Context) -> tuple[str | None, list[str]]:
    """The alert kind this asks for (`None`: no change), and its lines."""
    qc = context.sample_qc
    if qc is None:
        return None, ["**Sample QC** · not yet done for this species: no sample has been checked."]

    lines: list[tuple[str, str]] = []
    if qc.note:
        lines.append(("WARNING", f"**Sample QC** · {qc.note} See [`{EVIDENCE}`]({EVIDENCE})."))

    sheet = set(context.species.sheet.unique_sample_ids)
    rows = set(qc.sample_ids)
    unchecked, stray = len(sheet - rows), len(rows - sheet)
    if unchecked or stray:
        parts = []
        if unchecked:
            parts.append(f"{unchecked} sample{'s' if unchecked != 1 else ''} in the sheet "
                         f"{'have' if unchecked != 1 else 'has'} no row")
        if stray:
            parts.append(f"{stray} row{'s are' if stray != 1 else ' is'} not in the sheet")
        lines.append(
            ("WARNING", f"**Sample QC** · `{TABLE}` does not match the sheet: {sentence_list(parts)}.")
        )

    n, passing = len(qc.rows), len(qc.passing)
    if passing == 0:
        lines.append(
            (
                "CAUTION",
                f"**Sample QC** · no sample passes ({fail_phrase(qc)}). "
                f"See [`{EVIDENCE}`]({EVIDENCE}).",
            )
        )
    elif passing < SMALL:
        lines.append(
            (
                "WARNING",
                f"**Sample QC** · only {passing} of {n} samples pass ({fail_phrase(qc)}). "
                "See [Dataset](#dataset).",
            )
        )

    wild = qc.wild()
    if passing and wild == 0:
        lines.append(
            ("WARNING", f"**Wild** · none of the {passing} passing samples is wild. See [Dataset](#dataset).")
        )
    elif passing and wild < SMALL and wild < passing:
        # When every passing sample is wild, the count is the sample-QC line's.
        lines.append(
            ("WARNING", f"**Wild** · only {wild} of {passing} passing samples are wild. See [Dataset](#dataset).")
        )
    elif passing and wild * 2 < passing:
        lines.append(
            (
                "NOTE",
                f"**Wild** · fewer than half of the passing samples are wild ({wild} of {passing}). "
                "See [Dataset](#dataset).",
            )
        )

    moved = qc.changed(context.dataset.objects or {})
    if moved:
        names = sentence_list([f"`{path.rsplit('/', 1)[-1]}`" for path in moved])
        lines.append(
            (
                "WARNING",
                f"**Sample QC** · GenomeArk's {names} changed after this sample QC was made.",
            )
        )

    if not lines:
        return None, []
    return worst(*(kind for kind, _ in lines)), [text for _, text in lines]


def dataset_rows(context: Context) -> list[tuple[str, str]]:
    qc = context.sample_qc
    if qc is None:
        return []
    n, passing = len(qc.rows), len(qc.passing)
    links = (
        f"[`{TABLE}`]({TABLE}) · [evidence]({EVIDENCE}) · [rules]({RULES_HREF})"
    )
    fails = fail_phrase(qc)
    summary = f"**{passing}** of {n}"
    if fails:
        summary += f" · {n - passing} fail: {fails}"
    rows = [("Pass sample QC", f"{summary} · {links}")]
    if not passing:
        return rows
    rows.append(("Sample type, passing", " · ".join(f"{count} {kind}" for kind, count in qc.types())))
    coords, place, none = qc.locations()
    where = []
    if coords:
        where.append(f"{coords} with coordinates")
    if place:
        where.append(f"{place} with a place name only")
    if none:
        where.append(f"{none} with none")
    rows.append(("Location, passing", " · ".join(where)))
    return rows
