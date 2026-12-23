"""Synthetic sample QC packages, in the exporter's layout and schema 1.

Written for the 21 podarcis-raffonei samples in the fixture sheet, so a
package lines up with the sheet, the dataset record and the BioProjects
the fixture `README.txt` declares. Counts in `publication.json` are
computed from the tables written beside it, exactly as the exporter does,
so a package from here is internally consistent unless a test breaks it.
"""

from __future__ import annotations

import json
from pathlib import Path

from tests.conftest import METADATA_ROOT

SPECIES = "podarcis-raffonei"
SHEET = METADATA_ROOT / "species" / "reptiles" / SPECIES / "sample_sheet.csv"

FAIL = {"SAMN40540468": "QC fail: low depth (4.1×)", "SAMN40540470": "duplicate of SAMN40540471"}
TYPES = {"SAMN40540457": "captive breeding", "SAMN40540460": "wild (possible)"}
QUALITY = {"SAMN40540461": "pass with concern", "SAMN40540462": "pass with notes"}
#: Wild, passing and of good DNA, but left out for a kept relative.
RELATIVE = "SAMN40540463"

ACCEPTED = dict(
    state="done", status="accepted", lead="v2-r3", released_on="2026-12-21",
    accepted_by="Tim", accepted_on="2026-12-22",
    accepted_commit="25860db810be2d616be1c1a67336cf77a40d53cc", note=None,
)
UNREVIEWED = dict(
    state="review", status="unreviewed", lead="v2-r3", released_on="2026-12-21",
    accepted_by=None, accepted_on=None, accepted_commit=None, note=None,
)

OPEN = [
    {
        "id": "DEC9",
        "question": "Is SAMN40540461 a recent hybrid?",
        "interim": "interim: kept out of the cohort for DNA quality.",
        "affected_samples": 1,
    }
]


def sample_ids() -> list[str]:
    return [line.split(",")[0] for line in SHEET.read_text().splitlines()[1:] if line.strip()]


def write_package(
    species_dir: Path,
    *,
    review: dict | None = None,
    open_decisions: list | None = None,
    empty_cohort: bool = False,
    split_scope: bool = False,
    populations: bool = True,
    notes: bool = False,
    unpublished: bool = False,
) -> Path:
    """Write a package into `species_dir` (created) and return it."""
    ids = sample_ids()
    species_dir.mkdir(parents=True, exist_ok=True)
    qc_dir = species_dir / "sample_qc"
    (qc_dir / "figures").mkdir(parents=True, exist_ok=True)

    types = {s: TYPES.get(s, "wild") for s in ids}
    if empty_cohort:
        types = {s: "domesticated" for s in ids}
    passing = [s for s in ids if s not in FAIL]
    wild = [s for s in passing if types[s] in ("wild", "wild (possible)")]
    eligible = [s for s in wild if QUALITY.get(s) != "pass with concern"]
    selected = [s for s in eligible if s != RELATIVE]
    strict = [s for s in selected if QUALITY.get(s, "pass") == "pass"]

    _tsv(
        species_dir / "sample_qc.tsv",
        ["sample_id", "qc", "qc_reason", "dna_quality", "sample_type", "latitude", "longitude", "location", "location_notes", "notes"],
        [
            [s, "fail" if s in FAIL else "pass", FAIL.get(s, ""), "" if s in FAIL else QUALITY.get(s, "pass"),
             types[s], "38.6", "14.9", "Italy: Aeolian Islands", "", ""]
            for s in ids
        ],
    )
    _tsv(
        species_dir / "unrelated.tsv",
        ["sample_id", "candidate", "in_set", "reason"],
        [
            [s, "yes" if s in eligible else "no", "yes" if s in selected else "no",
             "selected by default" if s in selected else "not selected"]
            for s in ids
        ],
    )
    groups = {"La Canna": ids[:10], "Strombolicchio": ids[10:]} if populations else {}
    if populations:
        _tsv(
            species_dir / "populations.tsv",
            ["population", "samples", "evidence"],
            [[name, "; ".join(members), f"{name} islet."] for name, members in groups.items()],
        )

    def tally(members):
        return {key: len(set(members) & set(values)) for key, values in
                (("pass_qc", passing), ("wild_pass", wild), ("selected", selected), ("strict", strict))}

    population_of = {s: name for name, members in groups.items() for s in members}
    excluded = []
    for s in ids:
        if s in selected:
            continue
        if s in FAIL:
            category, reason = "QC failure", FAIL[s]
        elif types[s] not in ("wild", "wild (possible)"):
            category, reason = "sample type", f"type {types[s]}"
        elif QUALITY.get(s) == "pass with concern":
            category, reason = "DNA quality", "flag: DNA quality concern"
        else:
            category, reason = "relatedness", "Close relative of SAMN40540464. SAMN40540464 was kept"
        excluded.append(dict(sample_id=s, label=s, population=population_of.get(s), category=category,
                             reason=reason, retained=None, decisions=[]))

    big = [s for s in ids if s != "SAMN18355762"]
    papers = [
        _paper("PRJNA1089471", "prjna1089471", big, "P1",
               "Gabrielli M et al. (2026) The relationship between genomic variation and genetic load. Heredity",
               "10.1038/s41437-026-00835-8"),
        _paper("PRJNA715201", "prjna715201", ["SAMN18355762"], "P2",
               "Yang W et al. (2021) Extensive introgression and mosaic genomes. Nature Communications 12:2762",
               "10.1038/s41467-021-22949-9"),
    ]
    if split_scope:
        papers[0:1] = [
            _paper("PRJNA1089471", "prjna1089471-1", big[:2], "P3", "Early S et al. (2021) A first look. Mol Ecol",
                   "10.1111/early", scope="samples", heading="PRJNA1089471 1"),
            _paper("PRJNA1089471", "prjna1089471-2", big[2:], "P1",
                   "Gabrielli M et al. (2026) The relationship between genomic variation and genetic load. Heredity",
                   "10.1038/s41437-026-00835-8", scope="samples", heading="PRJNA1089471 2"),
        ]
    if unpublished:
        papers[-1] = dict(papers[-1], status="unpublished", source=None, citation=None, doi=None, url=None, link="none")

    quality = {}
    for s in passing:
        key = QUALITY.get(s, "pass")
        quality[key] = quality.get(key, 0) + 1
    publication = {
        "schema": 1,
        "species": species_dir.name,
        "scientific_name": "Podarcis raffonei",
        "group": "reptiles",
        "assembly": "GCA_027172205.1",
        "review": review or UNREVIEWED,
        "model": "Claude Opus",
        "counts": {
            "sequenced": len(ids), "individual_wgs": len(ids), "pass_qc": len(passing), "wild_pass": len(wild),
            "eligible": len(eligible), "selected": len(selected), "strict": len(strict),
            "dna_quality": dict(sorted(quality.items())),
        },
        "populations": [dict(name=name, assigned=len(members), evidence=f"{name} islet.", **tally(members))
                        for name, members in groups.items()],
        "excluded": excluded,
        "open_decisions": open_decisions or [],
        "papers": papers,
        "figures": [{"name": "relatedness", "file": "figures/relatedness.png", "caption": "KING against IBS0."}],
        "kinship": {"source": "kinship/pairs_stats.tsv", "samples": 21, "possible_pairs": 210,
                    "measured_pairs": 200, "excluded_samples": 0, "file": "kinship.tsv"},
    }

    files = ["sample_qc.tsv", "unrelated.tsv"] + (["populations.tsv"] if populations else [])
    for name, text in {
        "README.md": "# *Podarcis raffonei* · Sample QC\n",
        "decisions.md": "# Decisions\n",
        "papers.md": "# Source papers\n",
        "calls.md": "# Working record\n",
        **({"notes.md": "# Notes\n"} if notes else {}),
    }.items():
        (qc_dir / name).write_text(text)
        files.append(f"sample_qc/{name}")
    _tsv(qc_dir / "decisions.tsv", ["key", "status"], [["DEC1", "current"]])
    _tsv(qc_dir / "pairs.tsv", ["sample_a", "sample_b", "relationship"],
         [[RELATIVE, "SAMN40540464", "close relative"], ["SAMN40540470", "SAMN40540471", "same genome"]])
    _tsv(qc_dir / "kinship.tsv", ["sample_a", "sample_b", "king"], [[RELATIVE, "SAMN40540464", "0.2"]])
    (qc_dir / "figures" / "relatedness.png").write_bytes(b"\x89PNG\r\n")
    files += ["sample_qc/decisions.tsv", "sample_qc/pairs.tsv", "sample_qc/kinship.tsv",
              "sample_qc/figures/relatedness.png", "sample_qc/publication.json", "sample_qc/provenance.json"]

    (qc_dir / "publication.json").write_text(json.dumps(publication, indent=2) + "\n")
    (qc_dir / "provenance.json").write_text(json.dumps({
        "schema": 1, "species": species_dir.name, "assembly": "GCA_027172205.1",
        "evidence_repository": "sample-evidence-v2",
        "evidence_commit": "addb0b1b0b782a4a8469710ad6314aa547c445f7",
        "uncommitted_changes": False, "review": publication["review"], "model": "Claude Opus",
        "model_version": None, "exporter": {"version": "0.1.0", "commit": "addb0b1", "modified": False},
        "files": sorted(files),
    }, indent=2) + "\n")
    return species_dir


def _paper(bioproject, anchor, samples, source, citation, doi, *, scope="project", heading=None):
    return {
        "bioproject": bioproject, "heading": heading or bioproject, "anchor": anchor, "title": f"{bioproject} title",
        "status": "matched", "source": source, "citation": citation, "doi": doi, "url": f"https://doi.org/{doi}",
        "link": "data_availability", "scope": scope, "samples": sorted(samples), "runs": [],
        "n_samples": len(samples),
    }


def _tsv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    path.write_text("\t".join(header) + "\n" + "".join("\t".join(row) + "\n" for row in rows))


def sra_mapping() -> dict:
    """Every sheet sample mapped to its BioProject through SRA, as a harvest records it."""
    rows = [line.split(",") for line in SHEET.read_text().splitlines()[1:] if line.strip()]
    return {
        run: [{"run": run, "biosample": sample,
               "bioproject": "PRJNA715201" if sample == "SAMN18355762" else "PRJNA1089471"}]
        for sample, _, run in rows
    }
