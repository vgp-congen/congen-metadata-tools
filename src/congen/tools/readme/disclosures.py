"""Shared QC disclosures for species reports."""

from .blocks import sample_qc, stats
from .report_data import cell, position


def review(c):
    package = c.package
    credit = "AI review agents" + (f" ({package.model})" if package.model else "")
    status = sample_qc.review_phrase(c)
    note = package.review.note
    extra = f" {note}" if note and not package.review.accepted else ""
    return f"**Review status** · {credit} prepared sample selections and paper matches. {status}.{extra} [Review history](sample_qc/README.md#evidence-and-history)"


def caution():
    return "> [!CAUTION]\n> " + stats.DNA_QUALITY_CAUTION


def location_details(qc, ids):
    missing = [(qc[s].get("label") or s, s) for s in sorted(ids) if position(qc[s]) is None]
    if not missing:
        return ""
    lines = ["| Sample | Recorded origin | Location notes |", "|---|---|---|"]
    for label, sid in sorted(missing):
        row = qc[sid]
        origin = cell(row.get("location") or "Unknown")
        note = cell(row.get("location_notes") or "—")
        lines.append(
            f"| [{cell(label)}](https://www.ncbi.nlm.nih.gov/biosample/{sid}/) | {origin} | {note} |"
        )
    table = "\n".join(lines)
    if len(missing) > 5:
        return f"<details>\n<summary>Samples without coordinates ({len(missing)})</summary>\n\n{table}\n\n</details>"
    return "**Samples without coordinates**\n\n" + table


def fill_tags(output, source=""):
    return f"bcftools +fill-tags {source + ' ' if source else ''}-Oz -o {output} -- -t AC,AN,AF,NS,F_MISSING"


def subset_warning():
    return f"""> [!WARNING]
> **Recalculate allele frequencies after changing samples or masking genotypes.** The original `INFO/AF` and other site statistics can still describe the full release. Run [bcftools +fill-tags](https://samtools.github.io/bcftools/howtos/plugin.fill-tags.html) on the final genotypes before filtering by frequency or missingness.
>
> For an existing subset, run
> ```bash
> {fill_tags("subset.updated.vcf.gz", "subset.vcf.gz")}
> bcftools index subset.updated.vcf.gz
> ```
>
> This updates allele counts, allele number, allele frequencies, called sample count and missing fraction. Other annotations such as `INFO/DP`, genotype likelihoods and site quality are unchanged. Check their meaning before reuse."""
