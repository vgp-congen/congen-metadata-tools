"""Species reports for full, citable datasets with matching QC packages.

Pass an asset dictionary for a complete build. Markdown-only callers can
skip rasterization. No filesystem changes take place during rendering.
"""

import re
import statistics
from io import BytesIO
from shlex import quote

from congen.core.validation_record import ReportState

from .blocks import references, sample_qc, stats, validation
from .blocks.stats import COHORT_DEFINITION
from .disclosures import caution, fill_tags, location_details, review, subset_warning
from .empty_cohort import empty_sections
from .package import PackageError
from .report_data import (
    cell,
    location_counts,
    note_clauses,
    populations,
    record,
    reference_role,
    rows,
)
from .taxonomy import common_name, load


def eligible(c):
    ds = c.dataset
    return bool(
        c.verdict.is_full
        and c.verdict.cited
        and c.record
        and c.record.state
        in {ReportState.PASS, ReportState.PASS_WITH_NOTES, ReportState.PASS_WITH_WARNINGS}
        and not c.record.is_partial_selection
        and not validation._sample_disagreement(c.record.status or {})
        and c.package
        and c.package.assembly == ds.accession
        and ds.accession
        and ds.assembly
        and set(c.package.sample_ids) == set(c.species.sheet.unique_sample_ids)
        and ds.samples
        and ds.vcf.get("samples")
        and ds.cohort.get("n_sites")
        and all(v.get("mean_depth") is not None for v in ds.samples.values())
    )


def render_report(c, assets=None):
    try:
        return _report(c, assets)
    except (ValueError, TypeError, KeyError, OSError, IndexError) as error:
        raise PackageError(c.species.path, [f"Cannot build report: {error}"]) from error


def _depth_summary(c, all_pools):
    """Use the same individuals as the download example. Pools have their own unit."""
    ids = c.package.selected or c.package.passing
    if all_pools:
        ids = c.package.sample_ids
        label, scope = "pool depth", sample_qc.plural(len(ids), "pool")
    elif c.package.selected:
        label = "cohort depth"
        scope = f"{sample_qc.plural(len(ids), 'sample')} in the default cohort"
    elif ids:
        label = "depth among samples passing QC"
        scope = f"{sample_qc.plural(len(ids), 'sample')} passing individual QC"
    else:
        return "", "No individuals pass QC"

    depths = [c.dataset.samples[sid][stats.DEPTH_METRIC] for sid in ids]
    if len(depths) == 1:
        return f" · **{depths[0]:.1f}×** {label}", f"Mean mapped read depth for {scope}"
    headline = (
        f" · **{statistics.median(depths):.1f}×** median {label}"
        f" ({min(depths):.1f}–{max(depths):.1f}×)"
    )
    return headline, f"Median and range of mean mapped read depth across {scope}"


def _report(c, assets):
    def chart(filename, kind, *args, **kwargs):
        if assets is not None:
            from . import plots

            output = BytesIO()
            getattr(plots, kind)(*args, output=output, **kwargs)
            assets[filename] = output.getvalue()

    source = c.species
    ds = c.dataset
    title = title_for(c, load(source.path.parents[2]))
    data = vars(ds)
    qc = {r["sample_id"]: r for r in rows(source, c.package.table_name)}
    if (
        len(data["vcf"]["samples"]) != len(qc)
        or len(qc) != len(c.package.sample_ids)
        or set(qc) != set(data["samples"])
        or set(qc) != set(data["vcf"]["samples"])
    ):
        raise ValueError("Inconsistent sample IDs")
    has_pop = bool(c.package.populations)
    pop = populations(source, qc, has_pop)
    pcrows = []
    sel = set(c.package.selected)
    pooled = {sid for sid, r in qc.items() if "pool-seq" in note_clauses(r["qc_reason"])}
    all_pools = len(pooled) == len(qc)
    if pooled.intersection(c.package.passing):
        raise ValueError("Pooled samples cannot pass individual QC")
    if set(c.package.selected) - set(c.package.passing):
        raise ValueError("A selected sample failed QC")
    pcs = {}
    axes = {}
    projected = 0
    if not all_pools and c.package.has("sample_qc/pca/pca.tsv"):
        meta = record(source, "sample_qc/pca/pca_meta.json")
        axes = {
            r["axis"]: float(r["variance_share"])
            for r in rows(source, "sample_qc/pca/pca_axes.tsv")
        }
        if not meta.get("unavailable") and {"PC1", "PC2"} <= axes.keys():
            pcrows = rows(source, "sample_qc/pca/pca.tsv")
            members = [r["sample_id"] for r in pcrows]
            if len(members) != len(set(members)) or not set(members) <= qc.keys():
                raise ValueError("PCA has unknown or duplicate samples")
            if any(r["fit"] not in ("yes", "no") for r in pcrows):
                raise ValueError("Unrecognized PCA fit role")
            pcs = {r["sample_id"]: r for r in pcrows if r["fit"] == "yes"}
            projected = sum(r["fit"] == "no" for r in pcrows)
    a = ds.accession
    n = len(qc)
    unit = (
        "pools"
        if all_pools
        else "wild samples"
        if all(r["sample_type"] == "wild" for r in qc.values())
        else "samples"
    )
    depth, depth_detail = _depth_summary(c, all_pools)
    summary = (
        f"**{len(sel)}** in the default cohort"
        if sel
        else f"**{len(c.package.passing)}** {'passes' if len(c.package.passing) == 1 else 'pass'} individual QC"
        if not all_pools
        else "**0** individual genomes"
    )
    passed = c.record.state == ReportState.PASS
    state = "✅" if passed else "⚠️"
    result = "passed" if passed else c.record.state.value.lower()
    out = [
        title,
        f"**Reference assembly**  [{a}](https://www.ncbi.nlm.nih.gov/datasets/genome/{a}/) · **{ds.assembly['assembly_name']}** · {ds.assembly['assembly_level']} level &nbsp; · &nbsp; {state} [GenomeArk validation {result}](VALIDATION.md)",
        f"**{n} {unit}** · {summary}{depth}",
        f"[Download data](#getting-the-data) · [Sample metadata (TSV)]({c.package.table_name}) · [Detailed QC report](sample_qc/README.md) · [Citations](#data-sources-and-citations)",
    ]
    if not passed:
        messages = [
            f"- [{f['id']}](../../../CHECKS.md#{f['id'].lower()}) · {f['message']}"
            for f in c.record.findings
            if f["severity"] in ("warn", "info")
        ]
        kind = "WARNING" if c.record.state == ReportState.PASS_WITH_WARNINGS else "NOTE"
        out.append(
            f"> [!{kind}]\n> **GenomeArk validation · {c.record.state.value}**\n> "
            + "\n> ".join(messages + ["[Full report](VALIDATION.md)"])
        )
    if c.package.species_warning:
        out.append(
            "> [!WARNING]\n> " + c.package.species_warning + " [Evidence](sample_qc/notes.md)"
        )
    if not sel:
        out.extend(empty_sections(c, qc, pop, pcs, axes, chart, pooled, pcrows))
    else:
        if len(sel) < sample_qc.SMALL:
            out.append(
                f"> [!WARNING]\n> Only {sample_qc.plural(len(sel), 'sample')} {'is' if len(sel) == 1 else 'are'} in the default cohort."
            )
        if c.package.open_decisions:
            out.append("\n".join(stats._open_decisions(c)))
        out.append("## Sampling and population structure")
        m, named, u = location_counts(qc, sel)
        if m or pcs:
            chart("overview.png", "overview", qc, sel, pop, pcs, axes)
            label = " and ".join(
                t for t, enabled in [("Sampling locations", m), ("PCA", pcs)] if enabled
            )
            out.append(f"[![{label}](overview.png)](overview.png)")
        geo = (
            f"The map shows **{m} of {len(sel)}** default samples. Larger symbols indicate more samples at a site."
            if m
            else "No default samples have coordinates."
        )
        if named:
            geo += f" **{named}** {'has' if named == 1 else 'have'} only a place name."
        if u:
            geo += f" **{u}** {'has' if u == 1 else 'have'} no reported location."
        if pcs:
            geo += f" The PCA uses **{len(pcs)} fitted samples** and {meta['sites']:,} SNPs."
            if projected:
                geo += f" The detailed report includes {sample_qc.plural(projected, 'additional projection')}."
            if set(pcs) != sel:
                geo += " The PCA fit and default cohort differ. [PCA membership (TSV)](sample_qc/pca/pca_cohort.tsv)"
        out.append(geo)
        if pcs:
            cap = next(
                (
                    v.get("caption")
                    for v in c.package.figures
                    if v["name"] == "pca" and v.get("caption")
                ),
                "",
            )
            if cap:
                out.append(cap)
            out.append(
                "[Full PCA and interpretation](sample_qc/README.md#population-structure) · [PCA scores (TSV)](sample_qc/pca/pca.tsv)"
            )
        table = [
            "| Population | Recorded origins | Sequenced | Default cohort | Mapped in cohort |",
            "|---|---|---:|---:|---:|",
        ]
        for g in sorted(set(pop.values())):
            ids = {s for s in qc if pop[s] == g}
            origins = sorted({qc[s]["location"].split(":")[0] for s in ids if qc[s]["location"]})
            shown = (
                ", ".join(origins[:5]) + (" …" if len(origins) > 5 else "")
                if origins
                else "Unknown"
            )
            if not all(qc[s]["location"] for s in ids) and origins:
                shown += ", unknown"
            table.append(
                f"| {cell(g)} | {cell(shown)} | {len(ids)} | {len(ids & sel)} | {location_counts(qc, sel & ids)[0]} |"
            )
        table.append(f"| **Total** | | **{n}** | **{len(sel)}** | **{m}** |")
        out.append("\n".join(table))
        if has_pop:
            out.append("[How populations were assigned](sample_qc/README.md#populations)")
        if named or u:
            out.append(location_details(qc, sel))
        out.append("## Sample quality and selection")
        strict = (
            "The strict DNA filter retains the same samples."
            if set(c.package.strict) == sel
            else f"{len(c.package.strict)} remain with the strict DNA filter."
        )
        out.append(
            f"**{len(c.package.passing)} of {n}** pass sample QC. **{len(sel)}** {'enters' if len(sel) == 1 else 'enter'} the default cohort. {strict}"
        )
        out.append(COHORT_DEFINITION)
        out.append(review(c))
        lines = ["| Sample | Population | Reason for exclusion |", "|---|---|---|"]
        roles = []
        for e in c.package.excluded:
            sid = e.sample_id
            role = reference_role(qc[sid])
            # POLICY 38 exclusions are a separate group. Do not relabel a DNA category.
            if role:
                roles.append(f"[{sid}](sample_qc/README.md#choosing-samples) · {role}")
                continue
            label = e.label or sid
            link = (
                "sample_qc/decisions.md#" + e.decisions[0].lower()
                if len(e.decisions) == 1
                else "sample_qc/README.md#choosing-samples"
            )
            why = e.category
            lines.append(
                f"| [{label.replace('|', '&#124;')}]({link}) | {cell(pop[sid])} | {cell(why)} |"
            )
        if len(lines) > 2:
            body = "\n".join(lines)
            if len(lines) - 2 > 10:
                body = f"<details>\n<summary>Other exclusions ({len(lines) - 2})</summary>\n\n{body}\n\n</details>"
            out.append(body)
        if roles:
            out.append(
                "**Excluded by design** · "
                + " · ".join(roles)
                + f". The default cohort always omits the reference individual and its identified parents. See [individual results (TSV)]({c.package.table_name})."
            )
        out.append(caution())
        links = ["[Individual QC results and plots](sample_qc/README.md)"]
        if c.package.has("sample_qc/kinship.tsv"):
            links.append("[Kinship estimates (TSV)](sample_qc/kinship.tsv)")
        links.append("[How QC works](../../../SAMPLE_QC.md)")
        out.append(" · ".join(links))
    if c.package.has("sample_qc/notes.md"):
        out.extend(
            [
                notes_links((source.path / "sample_qc/notes.md").read_text("utf-8")),
            ]
        )
    out.extend(download(data, c, all_pools))
    out.append("## Data sources and citations")
    out.append(
        "The VGP Conservation Genomics project called variants from public reads and published them on GenomeArk. Please cite the studies that generated the reads you use."
    )
    counts = c.bioprojects()
    citations = []
    for project in sorted(counts, key=lambda v: (-counts[v], v)):
        count = counts[project]
        entries = c.package.papers_for(project)
        citations.append(
            f"- **{sample_qc.plural(count, 'sample')}** · [{project}](https://www.ncbi.nlm.nih.gov/bioproject/{project})"
        )
        if not entries:
            citations.append("  - No source match recorded.")
        for entry in entries:
            citations.append("  - " + references._paper_line(entry))
    cite_text = "\n".join(citations)
    if len(counts) > 5:
        cite_text = f"<details>\n<summary><strong>Studies and source matches for {len(counts)} BioProjects</strong></summary>\n\n{cite_text}\n\n</details>"
    out.append(cite_text)
    out.append(
        "[Study matches and evidence](sample_qc/papers.md) · [Sequencing runs (CSV)](sample_sheet.csv)"
    )
    out.append(references._pipeline(c))
    out.append("## Technical details and validation")
    out.append(
        f"GenomeArk validation · {result} on {c.record.validated_at[:10]}. This checks consistency between metadata and published files. [Validation report](VALIDATION.md) · [Checks performed](../../../CHECKS.md)"
    )
    v = data["vcf"]
    tax = ds.assembly.get("tax_id")
    taxlink = (
        f"[NCBI Taxonomy {tax}](https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id={tax})"
        if tax
        else "Unavailable"
    )
    paired = (
        f" · paired RefSeq `{ds.assembly['paired_accession']}`"
        if ds.assembly.get("paired_accession")
        else ""
    )
    pair_info = (
        " · [Pair reviews (TSV)](sample_qc/pairs.tsv)"
        if c.package.kinship.get("measured_pairs")
        else ""
    )
    out.append(f"""<details>
<summary>Assembly, pipeline and review records</summary>

| Item | Details |
|---|---|
| Taxonomy | {taxlink} |
| Reference | {ds.assembly["assembly_name"]} · `{a}`{paired} |
| Pipeline | snpArcher · {" · ".join(f"{k.upper()} {v['tool_versions'].get(k, '')}" for k in v["callers"])} · ploidy {v["ploidy"]} · heterozygosity prior {v["het_prior"]} |
| Dataset | {len(source.sheet.rows)} sheet rows · {n} samples · {v["n_contigs"]} contigs |
| Depth | {depth_detail} |
| Evidence | [Decisions](sample_qc/decisions.md){pair_info} · [Working record](sample_qc/calls.md) · [Dataset description](README.txt) |

</details>""")
    return "\n\n".join(out)


def download(data, c, all_pools):
    prefix = data["prefix"]
    base = "https://genomeark.s3.amazonaws.com/" + prefix
    ids = c.package.selected or c.package.passing
    n = len(ids)
    objects = data["objects"]

    def size(key):
        size = objects[key]["size"]
        return f"{size / 2**30:,.1f} GiB" if size >= 2**30 else f"{size / 2**20:,.1f} MiB"

    table = ["| File | Size | Contents |", "|---|---:|---|"]
    for name, path, idx, desc in [
        (
            "Filtered VCF",
            "vcfs/filtered.vcf.gz",
            ".tbi",
            "Joint variant calls after site filtering",
        ),
        ("Raw VCF", "vcfs/raw.vcf.gz", ".tbi", "Joint calls before site filtering"),
        ("Callable sites", "callable_sites/callable_sites.bed", "", "BED mask"),
        ("QC VCF", "qc/plink_input.vcf.gz", ".csi", "Thinned panel for sample QC"),
    ]:
        if path not in objects:
            continue
        link = f"[{name}]({base}/{path})"
        if idx and path + idx in objects:
            link += f" · [Index]({base}/{path}{idx})"
        table.append(f"| {link} | {size(path)} | {desc} |")
    metadata = [f"[Sample metadata (TSV)]({c.package.table_name})"]
    if c.package.selected and not c.package.merged:
        metadata.append("[Cohort (TSV)](unrelated.tsv)")
    table.append(
        "| " + " · ".join(metadata) + " | TSV | Population, location, QC and cohort selection |"
    )
    selected = sorted(
        s
        for s in (ids or c.package.sample_ids)
        if f"bams/{s}.bam" in objects and f"bams/{s}.bam.csi" in objects
    )
    extra = [
        f"[{name}]({base}/{path})"
        for name, path in [
            ("Coverage mask", "callable_sites/coverage.bed"),
            ("Mappability mask", "callable_sites/mappability.bed"),
            ("Pipeline QC (TSV)", "qc/qc_report.tsv"),
        ]
        if path in objects
    ]
    extra.append("[File inventory (JSON)](dataset.json)")
    slug = c.species.slug
    bams = sum(x["size"] for k, x in objects.items() if k.startswith("bams/"))
    if c.package.selected:
        idx = c.package.unrelated_columns
        selection = "default cohort"
        source_table = c.package.cohort_table
        short = "default"
        selector, match = c.package.cohort_column, "yes"
        intro = f"The VCFs contain **all {len(c.package.sample_ids)} samples**. Select `{selector} = yes` in the [sample table (TSV)]({source_table}) to get the **{n} default samples**. The `sample_id` column matches the VCF."
    elif n:
        idx = c.package.table_columns
        selection = "samples passing QC"
        source_table = c.package.table_name
        short = "pass"
        selector, match = "qc", "pass"
        intro = f"The VCFs contain **all {len(c.package.sample_ids)} samples**. Select `qc = pass` in the [sample table (TSV)]({source_table}) to obtain the {n} passing samples. This selection can include relatives and individuals with ancestry flags."
    elif all_pools:
        intro = (
            "The VCFs contain pooled samples called with ploidy "
            + str(data["vcf"]["ploidy"])
            + ". Use the [sequencing runs (CSV)](sample_sheet.csv) or the alignments below for analyses that require read counts."
        )
    else:
        intro = "No individual sample passed QC. Review the sample table before using these files."
    if "vcfs/filtered.vcf.gz" not in objects:
        intro += " The file inventory lists no filtered whole-genome VCF."
    sections = ["## Getting the data", intro]
    if not all_pools:
        sections.append(subset_warning())
    sections.append("\n".join(table))
    if n:
        heading = f"List the {selection}"
        description = f"Run from this species directory with `{source_table}` available locally."
        command = f"""awk -F '\\t' 'NR > 1 && ${idx[selector]} == "{match}" {{print ${idx["sample_id"]}}}' {source_table} > {short}.txt
wc -l {short}.txt   # expected {n}"""
        if "vcfs/filtered.vcf.gz" in objects:
            heading = f"Extract the {selection} across the whole genome with bcftools"
            description += f" This reads the entire **{size('vcfs/filtered.vcf.gz')}** filtered VCF and keeps every chromosome."
            command += f"""

set -o pipefail
base={base}
bcftools view -S {short}.txt -Ou "$base/vcfs/filtered.vcf.gz" | {fill_tags(f"{slug}.{short}.vcf.gz")}
bcftools index {slug}.{short}.vcf.gz"""
        sections.append(f"""<details>
<summary><strong>{heading}</strong></summary>

{description}

```bash
{command}
```

</details>""")
    if selected:
        sections.append(f"""<details>
<summary><strong>Download alignments and other files from GenomeArk</strong></summary>

Alignments and indexes total **{bams / 2**30:,.1f} GiB**. To download one sample, set `sample` to its BioSample accession.

```bash
prefix=s3://genomeark/{prefix}
sample={quote(selected[0])}
aws s3 cp --no-sign-request "$prefix/bams/$sample.bam" .
aws s3 cp --no-sign-request "$prefix/bams/$sample.bam.csi" .
```

{" · ".join(extra)}

A recursive copy of `callable_sites/` can also download thousands of objects in large stores.

</details>""")
    return sections


def title_for(c, snapshot):
    assembly = c.dataset.assembly or {}
    scientific = (
        c.package.scientific_name if c.package else c.species.slug.replace("-", " ").capitalize()
    )
    title = f"# *{scientific}*"
    name = common_name(assembly, scientific, snapshot)
    if name:
        title += " · " + name[:1].upper() + name[1:]
    return title


def notes_links(notes):
    """Display actual titles. Multiple notes can share a single Markdown file."""
    headings = re.findall(r"^## (.+)$", notes, re.MULTILINE)
    if not headings:
        title = re.search(r"^# (.+)$", notes, re.MULTILINE)
        return (
            "**Additional findings** · ["
            + (title[1] if title else "Additional findings")
            + "](sample_qc/notes.md)"
        )
    links = []
    for heading in headings:
        anchor = re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-")
        links.append(f"- [{heading}](sample_qc/notes.md#{anchor})")
    return "**Additional findings**\n\n" + "\n".join(links)
