"""Readers shared by the report and the graphics. No inference from free text."""

import csv
import json
import re

from .package import METADATA, PackageError


def rows(source, f):
    with (source.path / f).open(encoding="utf-8") as h:
        return list(
            csv.DictReader(
                h, delimiter="\t", quoting=csv.QUOTE_MINIMAL if f == METADATA else csv.QUOTE_NONE
            )
        )


def record(source, f):
    return json.loads((source.path / f).read_text("utf-8"))


def populations(source, qc, has_pop):
    if qc and "population" in next(iter(qc.values())):
        return {s: r["population"] or "Unassigned" for s, r in qc.items()}
    pop = {}
    for row in rows(source, "populations.tsv") if has_pop else ():
        for key in row["samples"].split("; "):
            if not key:
                continue
            if key in pop or key not in qc:
                raise PackageError(source.path, [f"Invalid or duplicate population member {key}"])
            pop[key] = row["population"]
    return {s: pop.get(s, "Unassigned") for s in qc}


def cell(text):
    return str(text).replace("|", "&#124;").replace("\n", " ")


def position(r):
    try:
        x, y = float(r["longitude"]), float(r["latitude"])
    except (ValueError, TypeError):
        return None
    return (x, y) if -180 <= x <= 180 and -90 <= y <= 90 else None


def location_counts(qc, ids):
    mapped = sum(position(qc[s]) is not None for s in ids)
    named = sum(position(qc[s]) is None and bool(qc[s]["location"].strip()) for s in ids)
    return mapped, named, len(ids) - mapped - named


# The export format uses SPEC 6.6 note clauses. Match its parser exactly.
_NOTE_TOKENS = re.compile(
    r'(?<!\w)"(?:[^"\\]|\\.)*"|“[^”]*”'
    r"|(?<!\w)'(?:[^']|'(?=\w))*'(?!\w)|‘(?:[^’]|’(?=\w))*’(?!\w)"
    r"|\[|\]|; "
)


def note_clauses(text):
    """SPEC 6.6. Keep quoted text and bracketed citations intact, including their punctuation."""
    if not text or not text.strip():
        return []
    # Only matched brackets protect separators. An unmatched opener must not hide a later flag.
    breaks, brackets = [], []
    for token in _NOTE_TOKENS.finditer(text):
        if token[0] == "[":
            brackets.append(len(breaks))
        elif token[0] == "]" and brackets:
            del breaks[brackets.pop() :]
        elif token[0] == "; ":
            breaks.append(token.start())
    # Preserve empty positions so evidence cannot shift silently to the next note.
    clauses, start = [], 0
    for end in breaks:
        clauses.append(text[start:end].strip())
        start = end + 2
    clauses.append(text[start:].strip())
    return clauses


def reference_role(row):
    # Exact, reserved SPEC 6.6 annotations. Do not interpret free text.
    flags = note_clauses(row["notes"])
    if "genome sample" in flags:
        return "Reference individual"
    if "genome sample (trio parent)" in flags:
        return "Parent of the reference individual"
    return None
