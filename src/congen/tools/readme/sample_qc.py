"""Read a species' sample QC: `sample_qc.tsv` and the files beside it.

Sample QC is decided by people and committed to congen-metadata, one
species at a time; the rules are in the repo's `SAMPLE_QC.md`. This
module only reads what was decided. It never decides anything itself,
and nothing here feeds validation: `validation.json` says whether
GenomeArk matches what was run, which is a different question from
whether the samples are usable.

Everything is local, so rendering stays offline. A species without
`sample_qc.tsv` simply has no sample QC yet, and the document says so.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

TABLE = "sample_qc.tsv"
EVIDENCE = "sample_qc_evidence.md"
#: A note on the species as a whole, written on review, shown in the banner.
NOTE = "sample_qc_note.md"
SOURCES = "sample_qc/sources.json"
KING = "sample_qc/genomeark/plink.king"
KING_ID = "sample_qc/genomeark/plink.king.id"
RULES_HREF = "../../../SAMPLE_QC.md"

COLUMNS = ("sample_id", "qc", "qc_reason", "sample_type", "latitude", "longitude", "location", "notes")

#: `qc_reason` prefixes, in the order the rules apply them. A sample can
#: fail for more than one, so these counts can sum to more than the fails.
FAIL_KINDS = (
    ("pool-seq", "pool-seq"),
    ("non-WGS", "non-WGS"),
    ("QC fail", "QC problem"),
    ("duplicate of", "duplicate"),
)

POSSIBLE = " (possible)"
#: The sample types the README counts as wild.
WILD = ("wild", "wild" + POSSIBLE)


@dataclass(frozen=True)
class SampleQcRow:
    sample_id: str
    qc: str
    qc_reason: str = ""
    sample_type: str = ""
    latitude: str = ""
    longitude: str = ""
    location: str = ""
    notes: str = ""

    @property
    def passes(self) -> bool:
        return self.qc == "pass"


@dataclass(frozen=True)
class SampleQc:
    rows: tuple[SampleQcRow, ...]
    #: GenomeArk object path -> ETag when the sample QC was made.
    copied_etags: dict[str, str] = field(default_factory=dict)
    #: KING kinship for every pair of passing samples; `None` when the
    #: matrix was not copied.
    king_pairs: tuple[float, ...] | None = None
    #: The species note (`sample_qc_note.md`) as one paragraph; empty when
    #: there is none. It is written on review, like everything else here.
    note: str = ""

    @property
    def sample_ids(self) -> list[str]:
        return [row.sample_id for row in self.rows]

    @property
    def passing(self) -> list[str]:
        return [row.sample_id for row in self.rows if row.passes]

    def fail_counts(self) -> list[tuple[str, int]]:
        counts: Counter[str] = Counter()
        for row in self.rows:
            if row.passes:
                continue
            kinds = {
                word
                for part in row.qc_reason.split("; ")
                for prefix, word in FAIL_KINDS
                if part.startswith(prefix)
            }
            counts.update(kinds)
        return [(word, counts[word]) for _, word in FAIL_KINDS if counts[word]]

    def types(self) -> list[tuple[str, int]]:
        """Sample types among passing samples: wild first, unknown last."""
        counts = Counter(row.sample_type or "unknown" for row in self.rows if row.passes)
        return sorted(counts.items(), key=lambda item: (_type_rank(item[0]), -item[1], item[0]))

    def wild(self) -> int:
        """Passing samples typed `wild` or `wild (possible)`: the ones we can say are wild."""
        return sum(1 for row in self.rows if row.passes and row.sample_type in WILD)

    def locations(self) -> tuple[int, int, int]:
        """Passing samples with coordinates, with a place name only, with neither."""
        passing = [row for row in self.rows if row.passes]
        coords = sum(1 for row in passing if row.latitude and row.longitude)
        place = sum(1 for row in passing if not (row.latitude and row.longitude) and row.location)
        return coords, place, len(passing) - coords - place

    def changed(self, objects: dict) -> list[str]:
        """Copied GenomeArk files whose ETag has moved since the copy."""
        return sorted(
            path
            for path, etag in self.copied_etags.items()
            if path in objects and objects[path].get("etag") != etag
        )


def _type_rank(kind: str) -> tuple[int, bool]:
    base = kind.removesuffix(POSSIBLE)
    return (0 if base == "wild" else 2 if base == "unknown" else 1, kind.endswith(POSSIBLE))


def load_sample_qc(species_dir: Path) -> SampleQc | None:
    path = species_dir / TABLE
    if not path.is_file():
        return None
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        rows = tuple(
            SampleQcRow(**{column: (record.get(column) or "").strip() for column in COLUMNS})
            for record in reader
            if (record.get("sample_id") or "").strip()
        )
    passing = {row.sample_id for row in rows if row.passes}
    return SampleQc(
        rows=rows,
        copied_etags=_copied_etags(species_dir / SOURCES),
        king_pairs=_king_pairs(species_dir / KING, species_dir / KING_ID, passing),
        note=_note(species_dir / NOTE),
    )


def _note(path: Path) -> str:
    """The species note as one paragraph: lines joined, whitespace collapsed."""
    try:
        text = path.read_text("utf-8")
    except OSError:
        return ""
    return " ".join(text.split())


def _copied_etags(path: Path) -> dict[str, str]:
    try:
        payload = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    files = (payload.get("genomeark") or {}).get("files") or {}
    return {
        name: entry["genomeark_etag"]
        for name, entry in files.items()
        if isinstance(entry, dict) and entry.get("genomeark_etag")
    }


def _king_pairs(matrix: Path, ids_path: Path, keep: set[str]) -> tuple[float, ...] | None:
    """Kinship for every pair within `keep`, from plink's `--make-king`.

    GenomeArk's matrices are square, but a lower triangle, with or without
    the diagonal, reads the same way: for each row, the values before the
    row's own column.
    """
    try:
        ids = [
            line.split()[-1]
            for line in ids_path.read_text("utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        ]
        lines = [line.split() for line in matrix.read_text("utf-8").splitlines() if line.strip()]
    except OSError:
        return None
    offset = 1 if len(lines) == len(ids) - 1 else 0
    pairs = []
    for index, values in enumerate(lines):
        i = index + offset
        if i >= len(ids) or ids[i] not in keep:
            continue
        for j, value in enumerate(values[:i]):
            if ids[j] in keep and value.lower() != "nan":
                pairs.append(float(value))
    return tuple(pairs)
