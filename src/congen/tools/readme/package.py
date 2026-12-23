"""Read a species' sample QC publication package.

The package is written by the exporter in sample-evidence-v2, where each
species' samples are reviewed, and copied into congen-metadata under the
species directory:

    sample_metadata.tsv  (schema 1 used separate QC, cohort and population tables)
    sample_qc/README.md  decisions.md  papers.md  calls.md  [notes.md]
    sample_qc/decisions.tsv  pairs.tsv  kinship.tsv  figures/  [pca/]
    sample_qc/publication.json  provenance.json

The package is the only authority for a species' sample QC, and the
README is rendered from it and from nothing else about sample QC. A
species without one shows no sample QC at all. The older rule-based files
(`sample_qc_evidence.md`, `sample_qc_note.md`, `sample_qc/sources.json`,
`sample_qc/genomeark/`, `qc_reason` prefixes) are not read by anything:
the code that read them was removed in 0.7.0.

A package that is incomplete or inconsistent is an error, never a reason
to fall back to the older view: falling back would publish exactly the
reasoning the package exists to replace. `load_package` raises
`PackageError` with every problem it found, so one run reports them all.

Like the rest of rendering this is local and offline. The renderer only
reports what the review decided; it decides nothing.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

#: Present means "this species is exported"; the switch for everything else.
PUBLICATION = "sample_qc/publication.json"
PROVENANCE = "sample_qc/provenance.json"

#: The `publication.json` / `provenance.json` schema this reader understands.
SCHEMA = 2
METADATA = "sample_metadata.tsv"

TABLE = "sample_qc.tsv"
UNRELATED = "unrelated.tsv"
POPULATIONS = "populations.tsv"
SUMMARY = "sample_qc/README.md"
DECISIONS = "sample_qc/decisions.md"
PAPERS = "sample_qc/papers.md"
CALLS = "sample_qc/calls.md"
NOTES = "sample_qc/notes.md"
PAIRS = "sample_qc/pairs.tsv"
KINSHIP = "sample_qc/kinship.tsv"

#: Every package has these, whatever else `provenance.json` lists. The
#: optional parts (`populations.tsv`, `notes.md`, `kinship.tsv`, figures,
#: `pca/`) are required exactly when `provenance.json` says they were
#: written.
REQUIRED = (
    SUMMARY,
    DECISIONS,
    PAPERS,
    CALLS,
    "sample_qc/decisions.tsv",
    PAIRS,
    PUBLICATION,
    PROVENANCE,
)

#: Columns the README and its download commands depend on. Located by
#: name, never by position, so the exporter may add columns freely.
TABLE_COLUMNS = ("sample_id", "qc", "dna_quality", "sample_type")
UNRELATED_COLUMNS = ("sample_id", "candidate", "in_set")

#: The sample types counted as wild, as the exporter counts them.
WILD = ("wild", "wild (possible)")

#: Paper statuses: a reviewed match, two reviewed non-matches, and not yet looked at.
MATCHED = "matched"
NONE_FOUND = "none found"
UNPUBLISHED = "unpublished"
NOT_REVIEWED = "not reviewed"


class PackageError(Exception):
    """A species has a package that cannot be rendered. Lists every problem."""

    def __init__(self, species_dir: Path, problems: list[str]):
        self.species_dir = species_dir
        self.problems = problems
        super().__init__(f"{species_dir}: sample QC package: " + "; ".join(problems))


@dataclass(frozen=True)
class Review:
    #: `accepted` or `unreviewed`. Anything else is read as not accepted.
    status: str
    state: str = ""
    lead: str = ""
    released_on: str = ""
    accepted_by: str = ""
    accepted_on: str = ""
    accepted_commit: str = ""
    #: Why an accepted species is published unreviewed, e.g. "changed since
    #: acceptance by Tim on 2026-12-23".
    note: str = ""

    @property
    def accepted(self) -> bool:
        return self.status == "accepted"


@dataclass(frozen=True)
class Population:
    #: `None` for the samples assigned to no population.
    name: str | None
    assigned: int
    pass_qc: int
    wild_pass: int
    selected: int
    strict: int


@dataclass(frozen=True)
class Exclusion:
    sample_id: str
    label: str
    population: str | None
    category: str
    reason: str
    decisions: tuple[str, ...] = ()


@dataclass(frozen=True)
class OpenDecision:
    id: str
    question: str
    interim: str
    affected_samples: int | None


@dataclass(frozen=True)
class Paper:
    """One row of the review's BioProject → source paper table.

    A BioProject can have several rows when different samples or runs in
    it came from different studies (`scope` is `samples` or `runs`).
    """

    bioproject: str
    status: str
    anchor: str = ""
    title: str = ""
    source: str = ""
    citation: str = ""
    doi: str = ""
    url: str = ""
    #: `project`, `samples` or `runs`.
    scope: str = "project"
    samples: tuple[str, ...] = ()
    n_samples: int = 0

    @property
    def matched(self) -> bool:
        return self.status == MATCHED


@dataclass(frozen=True)
class Package:
    species: str
    scientific_name: str
    assembly: str
    review: Review
    model: str
    counts: dict
    populations: tuple[Population, ...]
    excluded: tuple[Exclusion, ...]
    open_decisions: tuple[OpenDecision, ...]
    papers: tuple[Paper, ...]
    figures: tuple[dict, ...]
    kinship: dict
    evidence_commit: str
    #: Every file the package has, relative to the species directory.
    files: frozenset[str]
    #: Sample IDs in exported table order.
    sample_ids: tuple[str, ...]
    #: Sample sets derived from the exported decisions.
    passing: tuple[str, ...]
    wild_passing: tuple[str, ...]
    selected: tuple[str, ...]
    strict: tuple[str, ...]
    #: Column name -> 1-based position, for the awk commands.
    table_columns: dict[str, int] = field(default_factory=dict)
    unrelated_columns: dict[str, int] = field(default_factory=dict)
    #: Rows in `pairs.tsv`: the pairs the review looked at individually.
    reviewed_pairs: int = 0
    #: Optional leading warning from the exported species notes.
    species_warning: str = ""
    table_name: str = TABLE

    @property
    def merged(self) -> bool:
        return self.table_name == METADATA

    @property
    def cohort_table(self) -> str:
        return self.table_name if self.merged else UNRELATED

    @property
    def cohort_column(self) -> str:
        return "default_cohort" if self.merged else "in_set"

    def has(self, path: str) -> bool:
        return path in self.files

    def count(self, key: str) -> int:
        return int(self.counts.get(key) or 0)

    def dna_quality(self) -> dict[str, int]:
        """DNA quality among samples that pass QC: `pass` first."""
        found = dict(self.counts.get("dna_quality") or {})
        order = ("pass", "pass with notes", "pass with concern")
        ranked = [key for key in order if key in found] + sorted(k for k in found if k not in order)
        return {key: int(found[key]) for key in ranked}

    def papers_for(self, bioproject: str) -> list[Paper]:
        return [paper for paper in self.papers if paper.bioproject == bioproject]

    def exclusion_counts(self) -> list[tuple[str, int]]:
        """Samples outside the default cohort, by category, largest first."""
        counts: dict[str, int] = {}
        for row in self.excluded:
            counts[row.category] = counts.get(row.category, 0) + 1
        return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def has_package(species_dir: Path) -> bool:
    return (species_dir / PUBLICATION).is_file()


def load_package(species_dir: Path) -> Package | None:
    """The species' package; `None` when it has none.

    Raises `PackageError` when `publication.json` exists but the package
    cannot be rendered as it stands.
    """
    if not has_package(species_dir):
        return None
    problems: list[str] = []

    publication = _json(species_dir / PUBLICATION, problems)
    provenance = _json(species_dir / PROVENANCE, problems) if (species_dir / PROVENANCE).is_file() else {}
    for name, payload in (("publication.json", publication), ("provenance.json", provenance)):
        if payload and payload.get("schema") not in (1, SCHEMA):
            problems.append(f"{name} has schema {payload.get('schema')!r}; this renderer reads schemas 1 and {SCHEMA}")
    if problems:
        raise PackageError(species_dir, problems)

    if provenance and publication.get("schema") != provenance.get("schema"):
        problems.append(f"publication schema {publication.get('schema')} disagrees with provenance schema {provenance.get('schema')}")
    merged = publication.get("schema")==SCHEMA
    required = (METADATA,) if merged else (TABLE, UNRELATED)
    if publication.get("species") != species_dir.name:
        problems.append(
            f"publication.json is for {publication.get('species')!r}, not {species_dir.name!r}"
        )

    listed = [str(path) for path in provenance.get("files") or []]
    missing = [path for path in dict.fromkeys([*required, *REQUIRED, *listed]) if not (species_dir / path).is_file()]
    if missing:
        problems.append("missing " + ", ".join(missing))
        raise PackageError(species_dir, problems)

    if merged:
        columns = (*TABLE_COLUMNS, "label", "population", "default_cohort", "cohort_candidate",
                   "cohort_reason", "qc_reason", "latitude", "longitude", "location", "location_notes", "notes")
        table, table_columns = _tsv(species_dir / METADATA, columns, problems)
        unrelated_columns = table_columns
        unrelated = table
        if any(row.get("default_cohort") not in ("yes", "no") for row in table):
            problems.append("default_cohort must be yes or no")
        if len({row["sample_id"] for row in table}) != len(table):
            problems.append("duplicate sample_id in sample_metadata.tsv")
        if not problems:
            _check_membership(table, publication, problems)
    else:
        table, table_columns = _tsv(species_dir / TABLE, TABLE_COLUMNS, problems)
        unrelated, unrelated_columns = _tsv(species_dir / UNRELATED, UNRELATED_COLUMNS, problems)
    review = publication.get("review")
    counts = publication.get("counts")
    if not isinstance(review, dict) or not review.get("status"):
        problems.append("publication.json has no review status")
    if not isinstance(counts, dict):
        problems.append("publication.json has no counts")
    if problems:
        raise PackageError(species_dir, problems)

    sample_ids = tuple(row["sample_id"] for row in table)
    passing = tuple(row["sample_id"] for row in table if row["qc"] == "pass")
    wild = tuple(row["sample_id"] for row in table if row["qc"] == "pass" and row["sample_type"] in WILD)
    flag = "default_cohort" if merged else "in_set"
    in_set = {row["sample_id"] for row in unrelated if row[flag] == "yes"}
    quality = {row["sample_id"]: row["dna_quality"] for row in table}
    selected = tuple(sample for sample in sample_ids if sample in in_set)
    strict = tuple(sample for sample in selected if quality[sample] == "pass")

    stray = sorted(in_set - set(sample_ids))
    if stray:
        problems.append(f"{UNRELATED} selects samples not in {TABLE}: {', '.join(stray[:5])}")
    measured = {
        "sequenced": len(sample_ids),
        "pass_qc": len(passing),
        "wild_pass": len(wild),
        "selected": len(selected),
        "strict": len(strict),
    }
    for key, value in measured.items():
        if counts.get(key) != value:
            problems.append(f"publication.json counts {key} = {counts.get(key)!r}, but the tables give {value}")
    if problems:
        raise PackageError(species_dir, problems)

    files = frozenset(
        path.relative_to(species_dir).as_posix()
        for path in [species_dir / METADATA, species_dir / TABLE, species_dir / UNRELATED, species_dir / POPULATIONS]
        + list((species_dir / "sample_qc").rglob("*"))
        if path.is_file()
    )
    return Package(
        table_name=METADATA if merged else TABLE,
        species=publication["species"],
        scientific_name=str(publication.get("scientific_name") or ""),
        assembly=str(publication.get("assembly") or ""),
        review=Review(**{key: str(review.get(key) or "") for key in Review.__dataclass_fields__}),
        model=str(publication.get("model") or ""),
        counts=dict(counts),
        populations=tuple(_population(row) for row in publication.get("populations") or []),
        excluded=tuple(
            Exclusion(
                sample_id=str(row.get("sample_id") or ""),
                label=str(row.get("label") or ""),
                population=row.get("population"),
                category=str(row.get("category") or "unspecified"),
                reason=str(row.get("reason") or ""),
                decisions=tuple(row.get("decisions") or ()),
            )
            for row in publication.get("excluded") or []
        ),
        open_decisions=tuple(
            OpenDecision(
                id=str(row.get("id") or ""),
                question=str(row.get("question") or ""),
                interim=str(row.get("interim") or ""),
                affected_samples=row.get("affected_samples"),
            )
            for row in publication.get("open_decisions") or []
        ),
        papers=tuple(_paper(row) for row in publication.get("papers") or []),
        figures=tuple(row for row in publication.get("figures") or [] if isinstance(row, dict)),
        kinship=dict(publication.get("kinship") or {}),
        evidence_commit=str(provenance.get("evidence_commit") or ""),
        files=files,
        sample_ids=sample_ids,
        passing=passing,
        wild_passing=wild,
        selected=selected,
        strict=strict,
        table_columns=table_columns,
        unrelated_columns=unrelated_columns,
        reviewed_pairs=_count_rows(species_dir / PAIRS),
        species_warning=_species_warning(species_dir / NOTES) if NOTES in files else "",
    )


def _check_membership(table, publication, problems):
    """Protect against swaps that preserve the overall cohort count."""
    excluded = {r["sample_id"] for r in publication.get("excluded", [])}
    if excluded != {row["sample_id"] for row in table if row["default_cohort"] == "no"}:
        problems.append("default_cohort disagrees with publication exclusions")
    expected = {row.get("name") or "": row for row in publication.get("populations", [])}
    if {r["population"] for r in table if r["population"]} - expected.keys():
        problems.append("unknown population in sample_metadata.tsv")
    for name, pop in expected.items():
        members = [r for r in table if r["population"] == name]
        passing = [r for r in members if r["qc"] == "pass"]
        selected = [r for r in members if r["default_cohort"] == "yes"]
        actual = {
            "assigned": len(members),
            "pass_qc": len(passing),
            "selected": len(selected),
            "wild_pass": sum(r["sample_type"] in WILD for r in passing),
            "strict": sum(r["dna_quality"] == "pass" for r in selected),
        }
        for key, number in actual.items():
            if pop.get(key) != number:
                problems.append(f"population {name or 'unassigned'} disagrees on {key}")


def _species_warning(path: Path) -> str:
    """Only a WARNING at the start of the notes is intended for the species banner.

    Keep the banner text free of Markdown links and images. Their relative
    paths would change meaning in the parent directory.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "> [!WARNING]":
        return ""
    parts = []
    for line in lines[1:]:
        if not line.startswith("> "):
            break
        parts.append(line[2:].strip())
    message = " ".join(parts).strip()
    if not message or "](" in message:
        return "See the species warning before using this dataset."
    return message


def _json(path: Path, problems: list[str]) -> dict:
    try:
        payload = json.loads(path.read_text("utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        problems.append(f"{path.name} cannot be read: {exc}")
        return {}
    if not isinstance(payload, dict):
        problems.append(f"{path.name} is not a JSON object")
        return {}
    return payload


def _tsv(path: Path, required: tuple[str, ...], problems: list[str]) -> tuple[list[dict], dict[str, int]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        header = list(reader.fieldnames or [])
        absent = [column for column in required if column not in header]
        if absent:
            problems.append(f"{path.name} has no {', '.join(absent)} column")
            return [], {}
        rows = [
            {key: (value or "").strip() for key, value in record.items() if key}
            for record in reader
            if (record.get("sample_id") or "").strip()
        ]
    return rows, {column: header.index(column) + 1 for column in header}


def _count_rows(path: Path) -> int:
    with path.open(encoding="utf-8") as handle:
        return max(0, sum(1 for line in handle if line.strip()) - 1)


def _population(row: dict) -> Population:
    return Population(
        name=row.get("name") or None,
        **{key: int(row.get(key) or 0) for key in ("assigned", "pass_qc", "wild_pass", "selected", "strict")},
    )


def _paper(row: dict) -> Paper:
    return Paper(
        bioproject=str(row.get("bioproject") or ""),
        status=str(row.get("status") or NOT_REVIEWED),
        anchor=str(row.get("anchor") or ""),
        title=str(row.get("title") or ""),
        source=str(row.get("source") or ""),
        citation=str(row.get("citation") or ""),
        doi=str(row.get("doi") or ""),
        url=str(row.get("url") or ""),
        scope=str(row.get("scope") or "project"),
        samples=tuple(str(s) for s in row.get("samples") or []),
        n_samples=int(row.get("n_samples") or len(row.get("samples") or [])),
    )
