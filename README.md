# congen-metadata-tools

Tools for processing VGP Conservation Genomics metadata — the species
metadata in [`congen-metadata`](https://github.com/vgp-congen/congen-metadata)
and the snpArcher outputs published on GenomeArk.

Design documents: [`docs/validator-design.md`](docs/validator-design.md) for the
shared architecture and `congen validate`;
[`docs/readme-design.md`](docs/readme-design.md) for `congen readme`.

## Status

Three tools.

| Tool | What it does | Writes |
|---|---|---|
| `congen validate` | cross-checks the metadata against GenomeArk. Checks over tiers 0–4, plus tier 5 behind `--check-sra`, and `G020`/`G021` at corpus level | validation reports, behind `--write-reports` |
| `congen readme` | harvests GenomeArk, NCBI, the QC tables and SRA into `dataset.json`, then renders a `README.md` per species | `dataset.json`, `README.md`, overview PNGs |
| `congen vgp-list` | refreshes the committed extract of the official VGP ordinal list, and reports how the corpus matches it | `references/vgp_ordinal_list.csv`, behind `--refresh` |

Every generated file is **idempotent**: regenerating without an input change
writes nothing. That is what makes the automatic rebuild in `congen-metadata`
readable — without it every push produced a 160-file diff of nothing but
timestamps.

| Module | What it does |
|---|---|
| `congen.core.http` | ranged GET with retry/backoff, per-host rate limits |
| `congen.core.cache` | ETag-aware JSON disk cache |
| `congen.core.findings` | severities, findings, the check registry |
| `congen.core.status` | publication state: absent / partial / complete |
| `congen.core.validation_record` | report schema, content digests, staleness |
| `congen.core.report` | human / JSON / GitHub-annotation renderers |
| `congen.core.metadata` | tolerant loaders, models, species discovery, VGP list |
| `congen.core.metadata.writers` | round-trip YAML, managed blocks, atomic writes |
| `congen.core.metadata.tool_citations` | pipeline and assembly credit, `references/tool_citations.yaml` |
| `congen.core.remote.headers` | VCF/BAM headers over HTTP Range, no htslib |
| `congen.core.remote.genomeark` | anonymous S3 listing, zarr-aware |
| `congen.core.remote.ncbi` | NCBI Datasets metadata and assembly reports |
| `congen.core.remote.qc` | snpArcher QC and callable-sites tables |
| `congen.core.remote.sra` | NCBI SRA runinfo, batched and rate-limited |

`congen citations` (the BioProject citation queue, registry and DOI checks) was
removed in 0.7.0. Which study generated each BioProject's reads is now
established in the species' sample review and published with its sample QC
package; see [Sample QC](#sample-qc) below.

## Usage

### Generating documents

```bash
congen readme --all --check     # offline: is any README.md out of date?
congen readme --all             # offline: rewrite them
congen readme --refresh --all   # network: re-harvest into dataset.json
congen readme --gate-report     # offline: which species render fully, and why not
```

The network pass and the render are separate commands on purpose, so the
offline one runs in a job with no egress at all. `--refresh` never renders and
a bare `readme` never fetches.

A README is rendered **in full** only when there is a complete, error-free
dataset to describe; otherwise it is truncated to a heading and a verdict. Its
References block is withheld separately, when the BioProject list is missing or
known to be wrong. See `docs/readme-design.md`.

### Sample QC

Sample QC is decided in the species review (sample-evidence-v2), whose exporter
writes a package into the species directory: `sample_qc.tsv`, `unrelated.tsv`,
`populations.tsv`, and `sample_qc/` with `README.md`, `decisions.md`,
`papers.md`, `calls.md`, the decision log, reviewed and measured kinship pairs,
figures, `publication.json` and `provenance.json`.

The species report combines the validated release with its sample QC package.
It shows the reference assembly, depth range, population assignments, review
status, exclusion categories, notes, open decisions and sources. Maps use
recorded coordinates. PCA panels use the exported scores. The renderer
never reclassifies samples. If there is no default cohort it explains why,
and distinguishes individual QC from pooled sequencing.

After harvesting, run `python -m congen.tools.readme.taxonomy` from the
metadata root to add missing NCBI Taxonomy records. Use `--fresh` to
refresh existing names. The offline build reads `references/taxonomy.json`.
It omits the common name if the assembly, scientific name and taxon disagree.
`congen readme --all --check` checks both Markdown and generated figures.

A package that is incomplete or inconsistent is an error, not a fallback: that
species' `README.md` is left as it was, the others are rendered, and the command
exits 1 with every problem listed.

### The VGP lists

```bash
congen vgp-list             # offline: how corpus accessions match the two lists
congen vgp-list --refresh   # network: re-extract the official ordinal Google Sheet
```

An accession is right when it exactly matches the ordinal list's main-haplotype
or RefSeq accession for the species. A match only on the older
`vgp_reference_genomes.csv` is accepted with a note (`F025`); anything else is an
`F020` error. The extract keeps five columns and drops the sheet's contact
details.

### Validation reports

`--write-reports` writes `VALIDATION.md` and `validation.json` into each species
directory, and a `VALIDATION.md` table at the repo root. Without the flag
`validate` is read-only.

```bash
congen validate --all   --write-reports --check-sra   # force: revalidate everything
congen validate --stale --write-reports --check-sra   # only what needs it
congen validate --check-stale                         # offline: what is out of date
congen validate --mark-stale                          # offline: stamp those STALE
```

A validation is a claim about specific inputs, so a report records SHA-256
digests of the metadata it validated and the S3 ETags of the data. Staleness is
then a pure function of the current files — content, not mtimes, because git does
not preserve mtimes.

A verdict that has not changed keeps the date it was established, so
re-validating writes nothing. `validated_at` means *when this verdict was
reached*, not *when we last looked* — which is also what the design doc always
claimed a validation was.

Tier 5 is opt-in: it is the only tier whose cost scales with sample count rather
than species count. Set `NCBI_API_KEY` to raise the eutils rate cap from 3/s to
10/s.

Exit codes: `0` clean or warnings only, `1` any error, `2` misuse.

The report has two parts. **Findings** are defects. **Publication status** is a
description — whether a species has data yet, which optional artifacts exist,
and which accession the data sits under. A species awaiting its run is a status
row, not a warning.

## Install

```bash
pip install -e '.[dev]'
```

The runtime uses `ruamel.yaml`, `click` and a pinned Matplotlib release for
headless report figures. Header reads use HTTP Range requests and S3
listings use anonymous `ListObjectsV2`. No GIS installation is required.

## Tests

```bash
pytest
```

The suite runs entirely offline against recorded fixtures. A handful of canary
tests check those fixtures still match live GenomeArk, and are deselected by
default:

```bash
pytest -m network
```

## A note on virtualenvs and Dropbox

If your checkout lives inside a Dropbox folder, **do not create the virtualenv
inside the repo.** Dropbox rewrites the symlinks in `.venv/bin` into conflict
copies (`python 2`, `python3 2`, …), which breaks the environment in a way that
looks like a missing interpreter. Put it somewhere unsynced instead:

```bash
python3 -m venv ~/.virtualenvs/congen && ~/.virtualenvs/congen/bin/pip install -e '.[dev]'
```

## Layout

```
src/congen/
  core/          shared: access to congen-metadata, GenomeArk, NCBI, SRA
  tools/         validate/ readme/ vgp_list/, registered via entry points
tests/
  fixtures/      real metadata files, 16 KiB header prefixes, golden documents
```

Core owns *access* to the data sources; tools own *interpretation*.

## What lands in congen-metadata

| File | Written by | Hand-edited? |
|---|---|---|
| `VALIDATION.md`, `validation.json` | `validate --write-reports` | no |
| `CHECKS.md` | `validate --write-reports` | no |
| `dataset.json` | `readme --refresh` | no |
| `README.md` | `readme` | only below the `congen:end` marker |
| `overview.png`, `genetic-structure.png` | `readme` | no |
| `references/taxonomy.json` | `python -m congen.tools.readme.taxonomy` | no |
| `references/tool_citations.yaml` | nobody | **yes** |
| `sample_qc.tsv`, `unrelated.tsv`, `populations.tsv`, `sample_qc/` | the sample-evidence-v2 exporter, copied in by hand | no — change the review and re-export |

A push to `congen-metadata` that touches source data rebuilds all of the "no"
rows automatically; see that repository's `.github/workflows/rebuild.yml`. It
pins a tagged version of this package, so a renderer change arrives there as a
deliberate bump rather than overnight.
