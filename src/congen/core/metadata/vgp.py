"""The VGP reference-genome lists.

Two lists, with different standing:

* **The VGP ordinal list** — ``references/vgp_ordinal_list.csv``, a slim
  extract of the official VGP ordinal Google Sheet (refresh it with
  ``congen vgp-list --refresh``). The authority. Both its main-haplotype
  GenBank accession and its RefSeq accession are accepted.
* **The older congen list** — ``references/vgp_reference_genomes.csv``,
  the list this corpus was first built against, kept byte-identical to its
  source export. Still accepted, because several species were called
  against an assembly the ordinal list has since moved past, but a match
  only here is worth a note (`F025`).

The two are merged into one entry per species, by NCBI taxid where both
have one and by name otherwise. An accession is acceptable for a species
when it exactly matches any accession either list gives for it.
"""

from __future__ import annotations

import csv
import dataclasses
import enum
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

from congen.core.metadata.models import LoadIssue

#: The older congen list. ``DEFAULT_RELATIVE_PATH`` is its historical name.
LEGACY_RELATIVE_PATH = Path("references/vgp_reference_genomes.csv")
DEFAULT_RELATIVE_PATH = LEGACY_RELATIVE_PATH
ORDINAL_RELATIVE_PATH = Path("references/vgp_ordinal_list.csv")

#: The official VGP ordinal list, exported as CSV. Public; no credentials.
ORDINAL_SHEET_URL = (
    "https://docs.google.com/spreadsheets/d/"
    "1Jwjv6Kwc6VIn1UMMhnG6kvFCxjwGdC5b7p_HtbDOMOs/export?format=csv&gid=1380659438"
)

#: Sheet column -> extract column. Only what validation needs is kept: the
#: sheet also carries contact names and email addresses, which have no
#: business in a git history.
ORDINAL_SHEET_COLUMNS = {
    "Order #": "order",
    "Scientific Name": "scientific_name",
    "NCBI taxon ID": "ncbi_taxid",
    "Accession # for main haplotype": "accession",
    "RefSeq annotation main haplotype": "refseq_accession",
}
ORDINAL_COLUMNS = tuple(ORDINAL_SHEET_COLUMNS.values())

#: A whole assembly accession. The sheet's accession cells are not clean —
#: some hold a submission ID (``SUB15542102``), some an annotation label
#: (``GCA_009764595.1-GB_2025_08_09``) — so accessions are found as tokens
#: rather than taken as cell values.
ACCESSION_TOKEN = re.compile(r"GC[AF]_\d{9}\.\d+")

#: Source column name -> model field, for the older list. The export uses
#: R's ``make.names`` style, and ``QID`` is a misnomer: the values are NCBI
#: taxonomy IDs, not Wikidata QIDs. Verified against the NCBI datasets API
#: (65483 -> Podarcis raffonei, 91951 -> Catharus ustulatus, 9117 -> Grus
#: americana).
COLUMN_ALIASES = {
    "scientificname": "scientific_name",
    "qid": "ncbi_taxid",
    "accession.for.main.haplotype": "accession",
    "accession_for_main_haplotype": "accession",
    "accession": "accession",
}


class ListSource(enum.Enum):
    """Which list vouches for an accession."""

    ORDINAL = "ordinal"
    LEGACY = "legacy"

    def __str__(self) -> str:
        return self.value


def slugify(name: str) -> str:
    """Turn a scientific name into the repo's directory-slug form."""
    cleaned = re.sub(r"[’'.]", "", name.strip().lower())
    return re.sub(r"[^a-z0-9]+", "-", cleaned).strip("-")


def binomial_slug(name: str) -> str:
    """The genus-species slug, dropping any subspecies or qualifier.

    Repo directories are inconsistent about this: ``sus-scrofa-domesticus``
    keeps the trinomial while ``fringilla-coelebs`` drops the ``palmae``
    of *Fringilla coelebs palmae*. Lookups therefore try the full slug
    first and fall back to the binomial.
    """
    parts = slugify(name).split("-")
    return "-".join(parts[:2])


@dataclass(frozen=True)
class VgpEntry:
    scientific_name: str
    ncbi_taxid: int | None
    #: The preferred accession: the ordinal list's main haplotype when the
    #: species is on it, else the older list's.
    accession: str
    line: int | None = None
    #: Accessions the VGP ordinal list gives (main haplotype and RefSeq).
    ordinal_accessions: frozenset[str] = frozenset()
    #: Accessions the older congen list gives.
    legacy_accessions: frozenset[str] = frozenset()
    #: Other names the species goes by across the two lists.
    aliases: tuple[str, ...] = ()

    @property
    def ordinal(self) -> frozenset[str]:
        # An entry built with neither set (a bare ``VgpEntry(name, taxid,
        # accession)``) is treated as authoritative for its one accession.
        if self.ordinal_accessions or self.legacy_accessions:
            return self.ordinal_accessions
        return frozenset({self.accession})

    @property
    def accepted(self) -> frozenset[str]:
        return self.ordinal | self.legacy_accessions

    def source_of(self, accession: str | None) -> ListSource | None:
        """Which list accepts ``accession`` for this species, if either.

        An exact match only. The ordinal list wins when both name it.
        """
        if not accession:
            return None
        if accession in self.ordinal:
            return ListSource.ORDINAL
        if accession in self.legacy_accessions:
            return ListSource.LEGACY
        return None

    @property
    def names(self) -> tuple[str, ...]:
        return (self.scientific_name, *self.aliases)

    @property
    def slug(self) -> str:
        return slugify(self.scientific_name)

    @property
    def binomial_slug(self) -> str:
        return binomial_slug(self.scientific_name)

    @property
    def slugs(self) -> set[str]:
        return {slugify(n) for n in self.names}

    @property
    def binomial_slugs(self) -> set[str]:
        return {binomial_slug(n) for n in self.names}


@dataclass
class VgpReferenceList:
    path: Path | None
    entries: list[VgpEntry] = field(default_factory=list)
    issues: list[LoadIssue] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._by_accession: dict[str, VgpEntry] = {}
        self._by_slug: dict[str, list[VgpEntry]] = {}
        self._by_binomial: dict[str, list[VgpEntry]] = {}
        self._by_taxid: dict[int, VgpEntry] = {}
        for entry in self.entries:
            for accession in sorted(entry.accepted):
                self._by_accession.setdefault(accession, entry)
            for slug in entry.slugs:
                self._by_slug.setdefault(slug, []).append(entry)
            for slug in entry.binomial_slugs:
                self._by_binomial.setdefault(slug, []).append(entry)
            if entry.ncbi_taxid is not None:
                self._by_taxid[entry.ncbi_taxid] = entry

    def __len__(self) -> int:
        return len(self.entries)

    @property
    def accessions(self) -> set[str]:
        """Every accepted accession, from either list."""
        return set(self._by_accession)

    def by_accession(self, accession: str) -> VgpEntry | None:
        return self._by_accession.get(accession)

    def by_taxid(self, taxid: int) -> VgpEntry | None:
        return self._by_taxid.get(taxid)

    def by_slug(self, slug: str) -> VgpEntry | None:
        """Resolve a repo directory slug to its list entry.

        Returns ``None`` both when nothing matches and when the slug is
        ambiguous; use :meth:`candidates_for_slug` to tell those apart.
        """
        matches = self.candidates_for_slug(slug)
        return matches[0] if len(matches) == 1 else None

    def candidates_for_slug(self, slug: str) -> list[VgpEntry]:
        exact = self._by_slug.get(slug)
        if exact:
            return list(exact)
        return list(self._by_binomial.get(slug, []))

    def accession_for_slug(self, slug: str) -> str | None:
        entry = self.by_slug(slug)
        return entry.accession if entry else None


def load_vgp_list(path: Path) -> VgpReferenceList:
    """Load the older congen list, tolerating the export's blank trailing row."""
    try:
        text = path.read_bytes().decode("utf-8-sig", "replace")
    except FileNotFoundError:
        return VgpReferenceList(
            path=path,
            issues=[LoadIssue("missing_file", f"{path} not found", path)],
        )
    except OSError as exc:
        return VgpReferenceList(
            path=path,
            issues=[LoadIssue("unreadable", f"cannot read {path}: {exc}", path)],
        )

    reader = csv.reader(io.StringIO(text.replace("\r\n", "\n")))
    issues: list[LoadIssue] = []
    try:
        header = next(reader)
    except StopIteration:
        return VgpReferenceList(
            path=path, issues=[LoadIssue("parse_error", "file is empty", path, 1)]
        )

    index: dict[str, int] = {}
    for position, raw in enumerate(header):
        field_name = COLUMN_ALIASES.get(raw.strip().lower())
        if field_name:
            index[field_name] = position
    for required in ("scientific_name", "accession"):
        if required not in index:
            issues.append(
                LoadIssue(
                    "missing_column",
                    f"cannot find a column for {required!r} in {header}",
                    path,
                    1,
                )
            )
    if "scientific_name" not in index or "accession" not in index:
        return VgpReferenceList(path=path, issues=issues)

    entries: list[VgpEntry] = []
    for offset, row in enumerate(reader, start=2):
        if not row or all(not cell.strip() for cell in row):
            continue  # the export ends with a blank line; not worth reporting
        try:
            name = row[index["scientific_name"]].strip()
            accession = row[index["accession"]].strip()
        except IndexError:
            issues.append(LoadIssue("short_row", f"row has {len(row)} field(s)", path, offset))
            continue
        if not name or not accession:
            issues.append(
                LoadIssue("incomplete_row", "scientific name or accession is empty", path, offset)
            )
            continue

        taxid: int | None = None
        if "ncbi_taxid" in index and index["ncbi_taxid"] < len(row):
            raw_taxid = row[index["ncbi_taxid"]].strip()
            if raw_taxid.isdigit():
                taxid = int(raw_taxid)
            elif raw_taxid:
                issues.append(
                    LoadIssue("bad_taxid", f"taxid {raw_taxid!r} is not an integer", path, offset)
                )

        entries.append(
            VgpEntry(
                scientific_name=name,
                ncbi_taxid=taxid,
                accession=accession,
                line=offset,
                legacy_accessions=frozenset({accession}),
            )
        )

    duplicates = {a for a in (e.accession for e in entries) if
                  sum(1 for e in entries if e.accession == a) > 1}
    for accession in sorted(duplicates):
        issues.append(
            LoadIssue("duplicate_accession", f"{accession} appears more than once", path)
        )

    return VgpReferenceList(path=path, entries=entries, issues=issues)


def _taxid(raw: str, path: Path, line: int, issues: list[LoadIssue]) -> int | None:
    raw = raw.strip()
    if raw.isdigit():
        return int(raw)
    if raw:
        issues.append(LoadIssue("bad_taxid", f"taxid {raw!r} is not an integer", path, line))
    return None


def extract_ordinal_sheet(sheet_csv: str) -> str:
    """Reduce the ordinal Google Sheet export to the extract we commit.

    Keeps sheet order, so a refresh diffs line-for-line against the
    sheet's own edits, and drops rows with no assembly accession at all.
    Accession cells keep only well-formed accessions, space-separated.
    """
    reader = csv.DictReader(io.StringIO(sheet_csv.lstrip("\ufeff")))
    missing = [c for c in ORDINAL_SHEET_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"the ordinal sheet has no column(s) {missing}")

    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(ORDINAL_COLUMNS)
    for row in reader:
        accession = " ".join(ACCESSION_TOKEN.findall(row["Accession # for main haplotype"]))
        refseq = " ".join(ACCESSION_TOKEN.findall(row["RefSeq annotation main haplotype"]))
        name = row["Scientific Name"].strip()
        if not name or not (accession or refseq):
            continue
        writer.writerow(
            [row["Order #"].strip(), name, row["NCBI taxon ID"].strip(), accession, refseq]
        )
    return out.getvalue()


def load_ordinal_list(path: Path) -> VgpReferenceList:
    """Load the committed extract of the VGP ordinal list."""
    try:
        text = path.read_bytes().decode("utf-8-sig", "replace")
    except FileNotFoundError:
        return VgpReferenceList(
            path=path, issues=[LoadIssue("missing_file", f"{path} not found", path)]
        )
    except OSError as exc:
        return VgpReferenceList(
            path=path, issues=[LoadIssue("unreadable", f"cannot read {path}: {exc}", path)]
        )

    reader = csv.DictReader(io.StringIO(text))
    absent = [c for c in ORDINAL_COLUMNS if c not in (reader.fieldnames or [])]
    if absent:
        return VgpReferenceList(
            path=path,
            issues=[LoadIssue("missing_column", f"no column(s) {absent}", path, 1)],
        )

    entries: list[VgpEntry] = []
    issues: list[LoadIssue] = []
    for line, row in enumerate(reader, start=2):
        name = (row["scientific_name"] or "").strip()
        main = ACCESSION_TOKEN.findall(row["accession"] or "")
        refseq = ACCESSION_TOKEN.findall(row["refseq_accession"] or "")
        if not name or not (main or refseq):
            issues.append(
                LoadIssue("incomplete_row", "scientific name or accession is empty", path, line)
            )
            continue
        entries.append(
            VgpEntry(
                scientific_name=name,
                ncbi_taxid=_taxid(row["ncbi_taxid"] or "", path, line, issues),
                accession=(main or refseq)[0],
                line=line,
                ordinal_accessions=frozenset(main + refseq),
            )
        )
    return VgpReferenceList(path=path, entries=entries, issues=issues)


def merge_lists(ordinal: VgpReferenceList, legacy: VgpReferenceList) -> VgpReferenceList:
    """One entry per species, accepting every accession either list gives.

    Legacy rows join an ordinal entry by taxid, falling back to name —
    the lists disagree on some names (*Neovison vison* is *Neogale vison*
    on the ordinal list) but not on taxids. A legacy row matching nothing
    stays an entry of its own, accepted only as legacy.
    """
    entries = list(ordinal.entries)
    by_taxid = {e.ncbi_taxid: i for i, e in enumerate(entries) if e.ncbi_taxid is not None}
    by_slug = {e.slug: i for i, e in enumerate(entries)}

    for old in legacy.entries:
        index = by_taxid.get(old.ncbi_taxid) if old.ncbi_taxid is not None else None
        if index is None:
            index = by_slug.get(old.slug)
        if index is None:
            entries.append(old)
            continue
        target = entries[index]
        aliases = target.aliases
        if slugify(old.scientific_name) not in target.slugs:
            aliases = (*aliases, old.scientific_name)
        entries[index] = dataclasses.replace(
            target,
            legacy_accessions=target.legacy_accessions | old.legacy_accessions,
            aliases=aliases,
        )

    return VgpReferenceList(
        path=ordinal.path or legacy.path,
        entries=entries,
        issues=[*ordinal.issues, *legacy.issues],
    )


def load_vgp_lists(root: Path) -> VgpReferenceList:
    """Both lists under a congen-metadata checkout, merged.

    Either file may be absent; the merge then holds only the other. A
    missing ordinal extract is reported as an issue, since without it
    nothing can match the authority.
    """
    return merge_lists(
        load_ordinal_list(root / ORDINAL_RELATIVE_PATH),
        load_vgp_list(root / LEGACY_RELATIVE_PATH),
    )
