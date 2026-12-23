"""Report individual QC and available evidence when no default cohort exists."""

from collections import Counter

from .blocks.sample_qc import plural
from .blocks.stats import COHORT_DEFINITION
from .disclosures import caution, location_details, review
from .report_data import cell, position


def empty_sections(c, qc, pop, pcs, axes, chart, pooled, pcrows):
    n = len(qc)
    passed = set(c.package.passing)
    k = len(passed)
    all_pools = len(pooled) == n
    types = Counter(r["sample_type"] for r in qc.values())
    pass_types = Counter(qc[s]["sample_type"] for s in passed)
    out = []
    if all_pools:
        out.append(
            "> [!CAUTION]\n> **No default cohort.** Each VCF column represents a pool of animals. These calls cannot support individual kinship estimates, individual heterozygosity or individual PCA."
        )
    elif not k:
        out.append(
            "> [!CAUTION]\n> **No sample passes individual QC.** There is no default cohort. Review the [sample-level reasons](sample_qc/README.md#choosing-samples) before using these data."
        )
    elif not c.package.wild_passing:
        why = (
            f"All {n} samples are classified as **bred line**."
            if set(types) == {"bred line"}
            else "No passing sample is classified as wild or possibly wild."
        )
        out.append(f"> [!IMPORTANT]\n> **No default wild cohort.** {why}")
    else:
        wild = set(c.package.wild_passing)
        reasons = Counter(e.reason for e in c.package.excluded if e.sample_id in wild)
        lines = [
            "> [!IMPORTANT]\n> **No default cohort.** Wild or possibly wild samples passing QC were excluded for the following reasons."
        ]
        lines.extend(
            f"> - {plural(count, 'sample')} · {reason}" for reason, count in sorted(reasons.items())
        )
        lines.append(">\n> [Review exclusions](sample_qc/README.md#choosing-samples)")
        out.append("\n".join(lines))
    if not all_pools:
        out.append(COHORT_DEFINITION)
    mapped = {s for s, r in qc.items() if position(r) is not None}
    if all_pools:
        out.append("## Pools by population")
    elif pcs:
        out.append("## Sampling and genetic structure")
    else:
        out.append("## Sample composition")
    figinfo = {r["name"]: r for r in c.package.figures if r.get("file")}
    if mapped:
        chart(
            "overview.png",
            "overview",
            qc,
            set(qc),
            pop,
            {},
            {},
            unit="pools" if all_pools else "samples",
        )
        out.append("[![Sampling locations by population](overview.png)](overview.png)")
        if all_pools:
            text = f"**{len(mapped)} of {n} pools** have coordinates. Marker size reflects the number of pools at a location."
        else:
            text = f"The map covers **{len(mapped)} of {n} sequenced samples**, including samples outside QC. Larger symbols indicate more samples at a site."
        out.append(text)
    if pcs:
        chart("genetic-structure.png", "pca_plot", pcrows, figinfo.get("pca", {}), pop, axes)
        out.append(
            "[![Genetic structure by assigned population. Open symbols indicate projections.](genetic-structure.png)](genetic-structure.png)"
        )
        info = figinfo.get("pca", {})
        out.append(
            " ".join(
                s
                for s in (
                    info.get("note", ""),
                    "[PCA scores (TSV)](sample_qc/pca/pca.tsv) · [Sample roles (TSV)](sample_qc/pca/pca_cohort.tsv)",
                )
                if s
            )
        )
        if info.get("caption"):
            out.append(info["caption"])
    if len(mapped) < len(qc):
        out.append(location_details(qc, set(qc)))
    if not mapped:
        count = sum(bool(r["location_notes"]) for r in qc.values())
        names = sum(bool(r["location"]) for r in qc.values())
        geo = "No sample has coordinates for a map."
        if names:
            geo += f" {plural(names, 'sample')} {'has' if names == 1 else 'have'} a recorded place name."
        if count:
            geo += f" The sample table includes location notes for {plural(count, 'sample')}."
        out.append(geo)
    if all_pools:
        summary = ["| Population | Recorded localities | Pools |", "|---|---|---:|"]
        for group, count in sorted(
            Counter(pop.values()).items(),
            key=lambda item: (item[0] == "Unassigned", -item[1], item[0]),
        ):
            places = sorted(
                {qc[s]["location"] for s in qc if pop[s] == group and qc[s]["location"]}
            )
            summary.append(f"| {cell(group)} | {cell(', '.join(places) or 'Unknown')} | {count} |")
        summary.append(f"| **Total** | | **{n}** |")
        out.append("\n".join(summary))
        if figinfo.get("map", {}).get("caption"):
            out.append(
                "[Original sampling map and interpretation](sample_qc/README.md#sampling-locations)"
            )
    elif c.package.populations:
        summary = ["| Population | Sequenced | Pass QC |", "|---|---:|---:|"]
        for name in sorted(set(pop.values()), key=lambda name: (name == "Unassigned", name)):
            members = {s for s in qc if pop[s] == name}
            summary.append(f"| {cell(name)} | {len(members)} | {len(members & passed)} |")
        summary.append(f"| **Total** | **{n}** | **{k}** |")
        out.append("\n".join(summary))
    if c.package.populations:
        out.append("[How populations were assigned](sample_qc/README.md#populations)")
    out.append("## Sample quality and selection")
    if all_pools:
        origin = " from wild animals" if set(types) == {"wild"} else ""
        out.append(
            f"All {n} pools{origin} fail individual QC with the flag `pool-seq`. This flag describes the sampling design. It does not assess the quality of the pooled reads."
        )
        out.append(
            "For population allele frequencies, use methods that account for pooling and consult the [source study](sample_qc/papers.md) for the sampling design and pool sizes."
        )
    else:
        if set(types) != {"bred line"}:
            summary = ["| Sample type | Sequenced | Pass QC |", "|---|---:|---:|"]
            for t, cnt in sorted(types.items()):
                summary.append(f"| {cell(t)} | {cnt} | {pass_types[t]} |")
            out.append("\n".join(summary))
        dna = c.package.dna_quality()
        numbers = " · ".join(f"**{cnt}** {label}" for label, cnt in dna.items() if cnt)
        if numbers:
            out.append("DNA quality among samples passing QC · " + numbers)
        fails = [e for e in c.package.excluded if e.sample_id not in passed]
        if fails:
            why = Counter(
                qc[e.sample_id]["qc_reason"].split(" of ")[0]
                if qc[e.sample_id]["qc_reason"].startswith("duplicate of ")
                else qc[e.sample_id]["qc_reason"]
                for e in fails
            )
            ndup = why["duplicate"]
            msg = f"**{plural(len(fails), 'sample')} failed QC.**"
            if ndup:
                msg += f" These include {plural(ndup, 'duplicate record')}."
            out.append(msg + " [Sample-level reasons](sample_qc/README.md#choosing-samples)")
        if k:
            out.append(caution())
    out.append(review(c))
    if c.package.open_decisions:
        for dec in c.package.open_decisions:
            out.append(
                f"> [!NOTE]\n> **[Open question](sample_qc/decisions.md#{dec.id.lower()})** · {dec.question}\n>\n> Current decision — {dec.interim.removeprefix('interim: ')}"
            )
    links = [
        "[Detailed QC report](sample_qc/README.md)",
        "[Review decisions](sample_qc/decisions.md)",
    ]
    if c.package.kinship.get("measured_pairs"):
        links.append("[Kinship estimates (TSV)](sample_qc/kinship.tsv)")
    links.append("[How QC works](../../../SAMPLE_QC.md)")
    out.append(" · ".join(links))
    return out
