"""NCBI SRA lookups: run and experiment accessions to biosamples.

Uses eutils `runinfo`, which returns `Run`, `Experiment`, `BioSample` and
`BioProject` as named CSV columns. NCBI rather than ENA because the tool
already depends on NCBI, because NCBI is the authority of record for the
`SAMN`/`PRJNA` identifiers the sheets use, and because `Experiment`
arriving beside `Run` makes the experiment-expansion question free to
answer. The two services were checked against each other and agree
exactly, DDBJ `DRR` accessions included.

**Batching is not an optimization here, it is the difference between
usable and not.** The corpus holds 3,761 run accessions; at the 3/s
anonymous cap, one request each would take twenty minutes. `esearch`
accepts accessions OR'd into a single term and `efetch` takes the
resulting UID list by POST, so ~150 accessions cost two requests and the
whole corpus is well under a minute. `core.http` paces the calls.
"""

from __future__ import annotations

import csv
import io
import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Iterable, Sequence

from congen.core import http
from congen.core.cache import Cache

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
NAMESPACE = "sra-runinfo"
BIOSAMPLE_NAMESPACE = "biosample-bioprojects"

#: How long a cached *miss* is trusted, in seconds; hits never expire.
#: A run SRA does not know yet is often one that is simply not released
#: (`mammals/balaenoptera-ricei` has 24), and a permanent miss would keep
#: `E001` firing after release until someone cleared the cache.
MISS_TTL = 24 * 60 * 60.0

#: Accessions per esearch term. Large enough that the corpus is a handful
#: of round trips, small enough to stay inside eutils' term limits.
DEFAULT_BATCH_SIZE = 150


@dataclass(frozen=True)
class RunInfo:
    run: str
    experiment: str | None = None
    biosample: str | None = None
    bioproject: str | None = None
    sample_name: str | None = None

    def as_dict(self) -> dict:
        return {
            "run": self.run,
            "experiment": self.experiment,
            "biosample": self.biosample,
            "bioproject": self.bioproject,
            "sample_name": self.sample_name,
        }


@dataclass
class RunIndex:
    """Resolution of the accessions that were asked about."""

    #: Queried accession -> the runs it names. A run accession maps to
    #: itself; an experiment maps to every run it contains.
    resolved: dict[str, tuple[RunInfo, ...]] = field(default_factory=dict)
    #: Accessions SRA returned nothing for.
    missing: tuple[str, ...] = ()

    def runs_for(self, accession: str) -> tuple[RunInfo, ...]:
        return self.resolved.get(accession, ())

    def biosamples_for(self, accession: str) -> set[str]:
        return {r.biosample for r in self.runs_for(accession) if r.biosample}

    @property
    def all_runs(self) -> list[RunInfo]:
        seen: dict[str, RunInfo] = {}
        for runs in self.resolved.values():
            for run in runs:
                seen.setdefault(run.run, run)
        return list(seen.values())

    @property
    def bioprojects(self) -> set[str]:
        return {r.bioproject for r in self.all_runs if r.bioproject}

    #: For sheet rows whose input SRA does not know: biosample -> the
    #: bioprojects NCBI BioSample links it to. Filled by the gatherer, not
    #: by `Sra.lookup`, since it is keyed by the sheet's biosample.
    unresolved_biosample_bioprojects: dict[str, frozenset[str]] = field(default_factory=dict)

    @property
    def unresolved_bioprojects(self) -> set[str]:
        """Bioprojects reachable only through runs SRA cannot show."""
        out: set[str] = set()
        for projects in self.unresolved_biosample_bioprojects.values():
            out |= projects
        return out


def _batched(items: Sequence[str], size: int) -> Iterable[Sequence[str]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def parse_runinfo(text: str) -> list[RunInfo]:
    """Parse a `runinfo` CSV.

    Read by header name, not column position: the format has 47 columns
    and only the names are a stable contract.
    """
    rows: list[RunInfo] = []
    for row in csv.DictReader(io.StringIO(text)):
        run = (row.get("Run") or "").strip()
        if not run:
            continue

        def cell(name: str) -> str | None:
            value = (row.get(name) or "").strip()
            return value or None

        rows.append(
            RunInfo(
                run=run,
                experiment=cell("Experiment"),
                biosample=cell("BioSample"),
                bioproject=cell("BioProject"),
                sample_name=cell("SampleName"),
            )
        )
    return rows


class Sra:
    def __init__(
        self,
        cache: Cache | None = None,
        *,
        batch_size: int = DEFAULT_BATCH_SIZE,
    ) -> None:
        self.cache = cache or Cache()
        self.batch_size = batch_size

    def _api_key_params(self) -> dict[str, str]:
        key = http.ncbi_api_key()
        return {"api_key": key} if key else {}

    def _esearch(self, accessions: Sequence[str]) -> list[str]:
        params = {
            "db": "sra",
            "term": " OR ".join(accessions),
            "retmax": str(max(len(accessions) * 4, 500)),
            "retmode": "json",
            **self._api_key_params(),
        }
        payload = json.loads(http.post_text(f"{EUTILS}/esearch.fcgi", params))
        return list((payload.get("esearchresult") or {}).get("idlist") or [])

    def _efetch_runinfo(self, uids: Sequence[str]) -> list[RunInfo]:
        params = {
            "db": "sra",
            "id": ",".join(uids),
            "rettype": "runinfo",
            "retmode": "text",
            **self._api_key_params(),
        }
        return parse_runinfo(http.post_text(f"{EUTILS}/efetch.fcgi", params))

    def _fetch_batch(self, accessions: Sequence[str]) -> list[RunInfo]:
        uids = self._esearch(accessions)
        if not uids:
            return []
        return self._efetch_runinfo(uids)

    def biosample_bioprojects(self, biosamples: Iterable[str]) -> dict[str, frozenset[str]]:
        """Bioprojects each BioSample links to, via one `efetch` per batch.

        Used only for runs SRA cannot resolve — suppressed or not yet
        released — where the biosample is the remaining evidence of which
        project the reads came from.
        """
        return _biosample_links(self, biosamples)

    def lookup(self, accessions: Iterable[str]) -> RunIndex:
        """Resolve run and experiment accessions to their runs.

        Cached per queried accession, so a second species sharing a
        bioproject costs nothing.
        """
        wanted = sorted({a.strip() for a in accessions if a and a.strip()})
        index = RunIndex()
        pending: list[str] = []

        for accession in wanted:
            cached = self.cache.get(NAMESPACE, accession)
            if cached == []:
                cached = self.cache.get(NAMESPACE, accession, ttl=MISS_TTL)
            if cached is None:
                pending.append(accession)
            elif cached:
                index.resolved[accession] = tuple(RunInfo(**row) for row in cached)
            else:
                index.resolved[accession] = ()

        if pending:
            fetched: list[RunInfo] = []
            for batch in _batched(pending, self.batch_size):
                fetched.extend(self._fetch_batch(batch))

            by_run = {r.run: r for r in fetched}
            by_experiment: dict[str, list[RunInfo]] = {}
            for run in fetched:
                if run.experiment:
                    by_experiment.setdefault(run.experiment, []).append(run)

            for accession in pending:
                if accession in by_run:
                    runs = (by_run[accession],)
                elif accession in by_experiment:
                    runs = tuple(sorted(by_experiment[accession], key=lambda r: r.run))
                else:
                    runs = ()
                index.resolved[accession] = runs
                self.cache.set(NAMESPACE, accession, [r.as_dict() for r in runs])

        index.missing = tuple(a for a in wanted if not index.resolved.get(a))
        return index


def parse_biosample_links(xml_text: str) -> dict[str, frozenset[str]]:
    """BioSample accession -> the bioproject accessions it links to."""
    out: dict[str, frozenset[str]] = {}
    root = ET.fromstring(xml_text)
    for sample in root.iter("BioSample"):
        accession = sample.get("accession")
        if not accession:
            continue
        projects = {
            link.get("label")
            for link in sample.iter("Link")
            if link.get("target") == "bioproject" and link.get("label")
        }
        out[accession] = frozenset(projects)
    return out


def _biosample_links(sra: "Sra", biosamples: Iterable[str]) -> dict[str, frozenset[str]]:
    wanted = sorted({b.strip() for b in biosamples if b and b.strip()})
    out: dict[str, frozenset[str]] = {}
    pending: list[str] = []
    for biosample in wanted:
        cached = sra.cache.get(BIOSAMPLE_NAMESPACE, biosample)
        if cached == []:
            cached = sra.cache.get(BIOSAMPLE_NAMESPACE, biosample, ttl=MISS_TTL)
        if cached is None:
            pending.append(biosample)
        else:
            out[biosample] = frozenset(cached)
    for batch in _batched(pending, sra.batch_size):
        params = {"db": "biosample", "id": ",".join(batch), **sra._api_key_params()}
        found = parse_biosample_links(http.post_text(f"{EUTILS}/efetch.fcgi", params))
        for biosample in batch:
            projects = found.get(biosample, frozenset())
            out[biosample] = projects
            sra.cache.set(BIOSAMPLE_NAMESPACE, biosample, sorted(projects))
    return out
