# *Podarcis raffonei*

Population-genomic variant calls for 21 *Podarcis raffonei* samples ([NCBI taxon 65483](https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id=65483)), produced by snpArcher against `GCA_027172205.1` and published on GenomeArk.

> [!IMPORTANT]
> **PASS** · validated 2026-09-10 · `GCA_027172205.1`
>
> Metadata agrees with the data published on GenomeArk.
>
> **Sample QC** · **Unreviewed: awaiting human review**. The default cohort, exclusions and source papers were prepared by AI review agents and may change. See [Sample QC](#sample-qc).
>
> Full report: [`VALIDATION.md`](VALIDATION.md) · check definitions: [`CHECKS.md`](../../../CHECKS.md) · baseline description: [`README.txt`](README.txt)

## Dataset

|  |  |
|---|---|
| Clade | reptiles |
| Reference assembly | [`GCA_027172205.1`](https://www.ncbi.nlm.nih.gov/datasets/genome/GCA_027172205.1/) — rPodRaf1.hap1, Chromosome |
| Variant caller | gatk 4.6.2.0 |
| Samples | 21, all from SRA runs |
| Pass sample QC | **19** of 21 · [`sample_qc.tsv`](sample_qc.tsv) |
| Default cohort | **16** of 21 · strict subset 15 · [`unrelated.tsv`](unrelated.tsv) |
| Sample QC review | **Unreviewed** · awaiting human review · [summary](sample_qc/README.md) |
| Variant sites | 9,439,207 |

<details>
<summary>Assembly and pipeline detail</summary>

|  |  |
|---|---|
| Assembly organism | Podarcis raffonei |
| Paired RefSeq/GenBank accession | `GCF_027172205.1` |
| NCBI taxon | 65483 |
| Contigs in the VCF | 24 |
| Ploidy / heterozygosity prior | 2 / 0.005 |
| Other tools recorded in the VCF header | bcftools 1.23.1 |

</details>

## Sample QC

> [!IMPORTANT]
> **Unreviewed: awaiting human review.** Prepared by AI review agents (Claude Opus) on 2026-12-21. No person has yet signed off on the species as a whole. Counts, exclusions and source papers may change when someone does.
>
> [Provenance](sample_qc/provenance.json)

**16 of 21** samples in the default cohort across 2 populations; **19 of 21** pass QC; **15** in the strict subset (default cohort with `dna_quality = pass`).

The **default cohort** is a suggested starting set for population genetic analyses, drawn from wild or possibly wild samples that pass QC without a DNA quality concern and pruned for close relatives. Some relatives may remain.

| Population | Samples | Pass QC | Wild, passing | Default cohort | Strict |
|---|---:|---:|---:|---:|---:|
| La Canna | 10 | 10 | 9 | 7 | 6 |
| Strombolicchio | 11 | 9 | 9 | 9 | 9 |
| **Total** | 21 | 19 | 18 | 16 | 15 |

Membership and the evidence for each population: [`populations.tsv`](populations.tsv).

**Outside the default cohort (5):** 2 QC failure · 1 DNA quality · 1 relatedness · 1 sample type. Each sample's reason is in the [summary](sample_qc/README.md).

> [!WARNING]
> **1 open decision.** It must be resolved before this species can be accepted; until then the interim decision applies.
>
> - [DEC9](sample_qc/decisions.md#dec9) · Is SAMN40540461 a recent hybrid? *interim: kept out of the cohort for DNA quality.* (1 sample)

> [!CAUTION]
> **DNA quality filtering is experimental.** The contamination screen draws on theory and simulated mixtures of sequencing reads. It has yet to be validated against known DNA mixtures prepared in the lab. A flag alone cannot establish contamination: low coverage and mapping errors can produce similar signals.
>
> DNA quality among samples that pass QC: 17 pass · 1 pass with notes · 1 pass with concern. The strict subset keeps default cohort members with `dna_quality = pass`.

[**Sample selection, figures and per-sample reasons**](sample_qc/README.md) · [Decisions](sample_qc/decisions.md) · [Source papers](sample_qc/papers.md) · [Working record](sample_qc/calls.md) · [Sample lists to download](#getting-the-data) · [How sample QC works](../../../SAMPLE_QC.md)

**Kinship** · [200 measured pairs](sample_qc/kinship.tsv) of 210 possible; an unmeasured pair is not evidence of unrelatedness · [plot](sample_qc/figures/relatedness.png) · [2 pairs reviewed individually](sample_qc/pairs.tsv)

<details>
<summary>Pipeline QC for the 19 samples that pass QC</summary>

**Mean depth 20.3×** (IQR 15.6–22.7), over mapped reads.

| Mean depth | Samples |  |
|---|---:|---|
| 5–10× | 1 | ███ |
| 10–15× | 2 | ██████ |
| 15–20× | 6 | ██████████████████ |
| 20–30× | 10 | ██████████████████████████████ |

| Pipeline metric | Median | Range |
|---|---|---|
| Mean depth | 20.3× | 9.9× `SAMN40540466` – 27.9× `SAMN40540461` |
| Reads mapped | 99.8% | 99.6% `SAMN40540471` – 99.9% `SAMN40540465` |
| Missingness F_MISS | 0.057 | 0.031 `SAMN40540461` – 0.109 `SAMN40540469` |
| Inbreeding coefficient F | 0.956 | 0.714 `SAMN40540469` – 0.960 `SAMN40540464` |

[`qc_report.tsv`][qc/qc_report.tsv] · [`individuals.imiss`][qc/individuals.imiss] · [`individuals.het`][qc/individuals.het] · [`qc_dashboard.html`][qc/qc_dashboard.html]

</details>

## References

These calls were produced by the VGP Conservation Genomics project and published on GenomeArk under `GCA_027172205.1`. The reads they were called from were generated by other people; please cite the studies that generated them, listed below by BioProject.

The species review links each BioProject to the study that generated its reads; the evidence is in [`papers.md`](sample_qc/papers.md). **These matches await human review.**

Source papers are recorded for 21 of 21 samples (2 of 2 BioProjects).

- **[PRJNA1089471](https://www.ncbi.nlm.nih.gov/bioproject/PRJNA1089471)** · 20 samples · PRJNA1089471 title
  - Gabrielli M et al. (2026) The relationship between genomic variation and genetic load. Heredity [doi:10.1038/s41437-026-00835-8](https://doi.org/10.1038/s41437-026-00835-8) · [evidence](sample_qc/papers.md#prjna1089471)
- **[PRJNA715201](https://www.ncbi.nlm.nih.gov/bioproject/PRJNA715201)** · 1 sample · PRJNA715201 title
  - Yang W et al. (2021) Extensive introgression and mosaic genomes. Nature Communications 12:2762 [doi:10.1038/s41467-021-22949-9](https://doi.org/10.1038/s41467-021-22949-9) · [evidence](sample_qc/papers.md#prjna715201)

Variants were called with snpArcher and GATK against a Vertebrate Genomes Project assembly. Citations for the pipeline and the reference assembly are not recorded yet (`references/tool_citations.yaml`).

## Getting the data

Everything below is under `s3://genomeark/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/`. The bucket is public and needs no credentials, but the AWS CLI needs `--no-sign-request` or it will try to sign the request and fail.

**Sample lists from the sample QC.** Fetch [`sample_qc.tsv`](sample_qc.tsv) and [`unrelated.tsv`](unrelated.tsv), then make the list you want:

```bash
base=https://raw.githubusercontent.com/vgp-congen/congen-metadata/main/species/reptiles/podarcis-raffonei
curl -sLO "$base/sample_qc.tsv"
curl -sLO "$base/unrelated.tsv"

# the default cohort (16 samples)
awk -F'\t' 'NR > 1 && $3 == "yes" { print $1 }' unrelated.tsv > default.txt

# the strict subset: default cohort with dna_quality = pass (15 samples)
awk -F'\t' 'NR == FNR { if (FNR > 1 && $3 == "yes") keep[$1] = 1; next } FNR > 1 && ($1 in keep) && $4 == "pass" { print $1 }' unrelated.tsv sample_qc.tsv > strict.txt

# every sample that passes QC (19 samples)
awk -F'\t' 'NR > 1 && $2 == "pass" { print $1 }' sample_qc.tsv > pass.txt

# wild or possibly wild samples that pass QC (18 samples)
awk -F'\t' 'NR > 1 && $2 == "pass" && ($5 == "wild" || $5 == "wild (possible)") { print $1 }' sample_qc.tsv > wild.txt

# the VCF with only the samples in one list; reads the whole 4.0 GiB file
bcftools view -S default.txt -Oz -o podarcis-raffonei.default.vcf.gz \
  https://genomeark.s3.amazonaws.com/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/vcfs/raw.vcf.gz

# alignments for the default cohort, 55.9 GiB
mkdir -p bams
while read -r s; do
  aws s3 cp --no-sign-request "s3://genomeark/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/bams/$s.bam" ./bams/
  aws s3 cp --no-sign-request "s3://genomeark/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/bams/$s.bam.csi" ./bams/
done < default.txt
```

|  | Size |  |
|---|---:|---|
| [`raw.vcf.gz`][vcfs/raw.vcf.gz] | 4.0 GiB | unfiltered joint-genotyped calls |
| [`raw.vcf.gz.tbi`][vcfs/raw.vcf.gz.tbi] | 1.2 MiB | index for the above |
| [`callable_sites.bed`][callable_sites/callable_sites.bed] | 9.4 MiB | the callable-sites mask |
| [`qc_dashboard.html`][qc/qc_dashboard.html] | 8.6 MiB | the snpArcher QC report — opens in a browser |
| `bams/` | 167.6 GiB | 6 objects — alignments and indexes |

This run did not produce `filtered.vcf.gz`.

```bash
# one region of the VCF, without downloading the whole thing
bcftools view -r <chr>:<start>-<end> \
  https://genomeark.s3.amazonaws.com/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/vcfs/raw.vcf.gz

# the alignments — check the size above first
aws s3 sync --no-sign-request \
  s3://genomeark/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/bams/ ./bams/

# the masks and QC tables, without the zarr stores
aws s3 sync --no-sign-request --exclude '*.zarr/*' \
  s3://genomeark/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/callable_sites/ ./callable_sites/
```

> [!WARNING]
> `callable_sites/` also holds `callable_loci.zarr/` and `depths.zarr/` — zarr stores of thousands of small objects each.
>
> Nothing here lists or sizes them, so the sizes above are a lower bound, and a recursive `sync` without the `--exclude` above will pull all of them.

<details>
<summary>The other 9 published files</summary>

|  | Size |
|---|---:|
| [`qc/qc_report.tsv`][qc/qc_report.tsv] | 2.1 KiB |
| [`qc/individuals.idepth`][qc/individuals.idepth] | 630 B |
| [`qc/individuals.het`][qc/individuals.het] | 1016 B |
| [`qc/individuals.imiss`][qc/individuals.imiss] | 886 B |
| [`qc/individuals.samps.txt`][qc/individuals.samps.txt] | 273 B |
| [`qc/contig_map.tsv`][qc/contig_map.tsv] | 806 B |
| [`callable_sites/coverage.bed`][callable_sites/coverage.bed] | 33.4 MiB |
| [`callable_sites/mappability.bed`][callable_sites/mappability.bed] | 4.8 MiB |
| [`callable_sites/coverage_thresholds.tsv`][callable_sites/coverage_thresholds.tsv] | 62 B |

</details>

[callable_sites/callable_sites.bed]: https://genomeark.s3.amazonaws.com/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/callable_sites/callable_sites.bed
[callable_sites/coverage.bed]: https://genomeark.s3.amazonaws.com/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/callable_sites/coverage.bed
[callable_sites/coverage_thresholds.tsv]: https://genomeark.s3.amazonaws.com/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/callable_sites/coverage_thresholds.tsv
[callable_sites/mappability.bed]: https://genomeark.s3.amazonaws.com/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/callable_sites/mappability.bed
[qc/contig_map.tsv]: https://genomeark.s3.amazonaws.com/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/qc/contig_map.tsv
[qc/individuals.het]: https://genomeark.s3.amazonaws.com/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/qc/individuals.het
[qc/individuals.idepth]: https://genomeark.s3.amazonaws.com/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/qc/individuals.idepth
[qc/individuals.imiss]: https://genomeark.s3.amazonaws.com/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/qc/individuals.imiss
[qc/individuals.samps.txt]: https://genomeark.s3.amazonaws.com/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/qc/individuals.samps.txt
[qc/qc_dashboard.html]: https://genomeark.s3.amazonaws.com/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/qc/qc_dashboard.html
[qc/qc_report.tsv]: https://genomeark.s3.amazonaws.com/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/qc/qc_report.tsv
[vcfs/raw.vcf.gz]: https://genomeark.s3.amazonaws.com/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/vcfs/raw.vcf.gz
[vcfs/raw.vcf.gz.tbi]: https://genomeark.s3.amazonaws.com/downstream_analyses/conservation_genomics/variant_calling/GCA_027172205.1/vcfs/raw.vcf.gz.tbi