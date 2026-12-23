"""The README of an exported species: rendered from its sample QC package alone.

Covers the banner, the Dataset rows, the Sample QC section and the
download commands, for an accepted species, an unreviewed one with an
open decision, an empty cohort and a species with no package; and, at the
command line, that a broken package is an error which leaves the old
document alone and that legacy sample QC files are never read.
"""

from __future__ import annotations

import pytest

from congen.tools.readme.blocks import links as links_block
from congen.tools.readme.blocks import sample_qc as sample_qc_block
from congen.tools.readme.blocks import stats as stats_block
from congen.tools.readme.blocks import validation as validation_block
from congen.tools.readme.render import render_body

from tests.conftest_package import ACCEPTED, OPEN, sra_mapping, write_package
from tests.conftest_readme import context, dataset
from tests.test_readme_render import assert_golden, golden_dir  # noqa: F401


def text(rendered) -> str:
    return "\n".join(rendered.lines)


@pytest.fixture
def accepted(tmp_path):
    return context(package=write_package(tmp_path / "podarcis-raffonei", review=ACCEPTED), data=dataset(sra=sra_mapping()))


@pytest.fixture
def unreviewed(tmp_path):
    return context(package=write_package(tmp_path / "podarcis-raffonei", open_decisions=OPEN), data=dataset(sra=sra_mapping()))


@pytest.fixture
def empty(tmp_path):
    return context(package=write_package(tmp_path / "podarcis-raffonei", empty_cohort=True), data=dataset(sra=sra_mapping()))


class TestGolden:
    def test_an_accepted_species(self, golden_dir, accepted):  # noqa: F811
        assert_golden(golden_dir, "package_accepted.md", render_body(accepted))

    def test_an_unreviewed_species_with_an_open_decision(self, golden_dir, unreviewed):  # noqa: F811
        assert_golden(golden_dir, "package_unreviewed.md", render_body(unreviewed))

    def test_an_empty_cohort(self, golden_dir, empty):  # noqa: F811
        assert_golden(golden_dir, "package_empty_cohort.md", render_body(empty))


class TestNoPackage:
    def test_one_line_and_no_numbers(self):
        body = render_body(context())
        assert "**Sample QC** · not available for this species yet." in body
        assert "Sample QC is not available for this species yet." in body
        section = body.split("## Sample QC", 1)[1].split("## References", 1)[0]
        assert section.strip() == "Sample QC is not available for this species yet."

    def test_no_dataset_rows_and_no_sample_lists(self):
        body = render_body(context())
        assert "Pass sample QC" not in body
        assert "default.txt" not in body and "pass.txt" not in body


class TestReviewStatus:
    def test_accepted_names_who_when_and_the_commit(self, accepted):
        section = text(stats_block.render(accepted))
        assert "**Reviewed by Tim on 2026-12-22** at evidence commit `25860db`" in section
        assert "awaiting human review" not in section
        assert "[!IMPORTANT]" not in section

    def test_unreviewed_says_so_first(self, unreviewed):
        lines = stats_block.render(unreviewed).lines
        assert lines[2] == "> [!IMPORTANT]"
        assert lines[3].startswith("> **Unreviewed: awaiting human review.**")

    def test_changed_since_acceptance_says_why(self, tmp_path):
        review = dict(ACCEPTED, status="unreviewed", note="changed since acceptance by Tim on 2026-12-22")
        ctx = context(package=write_package(tmp_path / "podarcis-raffonei", review=review))
        section = text(stats_block.render(ctx))
        assert "Unreviewed: awaiting human review" in section
        assert "sign-off no longer covers these tables (changed since acceptance by Tim on 2026-12-22)" in section

    def test_the_dataset_rows(self, accepted, unreviewed):
        rows = dict(sample_qc_block.dataset_rows(accepted))
        assert rows["Pass sample QC"] == "**19** of 21 · [`sample_qc.tsv`](sample_qc.tsv)"
        assert rows["Default cohort"] == "**16** of 21 · strict subset 15 · [`unrelated.tsv`](unrelated.tsv)"
        assert rows["Sample QC review"].startswith("**Reviewed** by Tim on 2026-12-22")
        assert dict(sample_qc_block.dataset_rows(unreviewed))["Sample QC review"].startswith(
            "**Unreviewed** · awaiting human review"
        )


class TestSection:
    def test_counts_and_populations(self, accepted):
        section = text(stats_block.render(accepted))
        assert "**16 of 21** samples in the default cohort across 2 populations" in section
        assert "**19 of 21** pass QC; **15** in the strict subset" in section
        assert "| La Canna | 10 |" in section
        assert "| **Total** | 21 | 19 | 18 | 16 | 15 |" in section

    def test_the_selection_summary(self, accepted):
        section = text(stats_block.render(accepted))
        assert (
            "**Outside the default cohort (5):** 2 QC failure · 1 DNA quality · 1 relatedness · 1 sample type."
            in section
        )

    def test_links_to_the_package(self, accepted):
        section = text(stats_block.render(accepted))
        for target in ("sample_qc/README.md", "sample_qc/decisions.md", "sample_qc/papers.md", "sample_qc/calls.md"):
            assert f"]({target})" in section
        assert "sample_qc/notes.md" not in section

    def test_notes_are_linked_when_present(self, tmp_path):
        ctx = context(package=write_package(tmp_path / "podarcis-raffonei", notes=True))
        assert "[Notes](sample_qc/notes.md)" in text(stats_block.render(ctx))

    def test_leading_species_warning_in_banner(self, tmp_path):
        folder = write_package(tmp_path / "podarcis-raffonei", review=ACCEPTED, notes=True)
        path = folder / "sample_qc/notes.md"
        path.write_text("> [!WARNING]\n> **Check chromosome labels.**\n> Use the accessions.\n\nDetails below.")
        banner = render_body(context(package=folder, data=dataset(sra=sra_mapping()))).split("## Dataset")[0]
        assert "> [!WARNING]" in banner
        assert "**Check chromosome labels.** Use the accessions. [Species notes](sample_qc/notes.md)" in banner
        assert "Details below." not in banner

        path.write_text("# Notes\n\n> [!WARNING]\n> A local caveat.")
        assert not context(package=folder).package.species_warning
        path.write_text("> [!WARNING]\n> [Compare samples](figures/pca.png)")
        assert context(package=folder).package.species_warning == "See the species warning before using this dataset."

    def test_open_decisions_are_a_warning(self, unreviewed):
        section = text(stats_block.render(unreviewed))
        assert "> [!WARNING]\n> **1 open decision.**" in section
        assert "[DEC9](sample_qc/decisions.md#dec9) · Is SAMN40540461 a recent hybrid?" in section

    def test_the_dna_quality_caution(self, accepted):
        section = text(stats_block.render(accepted))
        assert "**DNA quality filtering is experimental.**" in section
        assert "17 pass · 1 pass with notes · 1 pass with concern" in section

    def test_kinship_coverage(self, accepted):
        section = text(stats_block.render(accepted))
        assert "[200 measured pairs](sample_qc/kinship.tsv) of 210 possible" in section
        assert "an unmeasured pair is not evidence of unrelatedness" in section
        assert "[plot](sample_qc/figures/relatedness.png)" in section
        assert "[2 pairs reviewed individually](sample_qc/pairs.tsv)" in section

    def test_pipeline_metrics_cover_passing_samples_only(self, accepted):
        section = text(stats_block.render(accepted))
        assert "Pipeline QC for the 19 samples that pass QC" in section
        assert "SAMN40540468" not in section  # the 9.7× sample fails in this package

    def test_no_populations_means_no_table(self, tmp_path):
        ctx = context(package=write_package(tmp_path / "podarcis-raffonei", populations=False))
        section = text(stats_block.render(ctx))
        assert "| Population |" not in section
        assert "across" not in section.split("\n\n")[2]

    def test_an_empty_cohort_is_a_caution(self, empty):
        section = text(stats_block.render(empty))
        assert "> **No sample is in the default cohort.** 19 samples pass QC, but none is wild or possibly wild." in section
        assert "Sample lists to download" in section


class TestBanner:
    def test_an_accepted_package_states_its_review_without_raising_severity(self, accepted):
        kind, lines = sample_qc_block.banner(accepted)
        assert kind == "TIP"
        assert len(lines) == 1
        assert lines[0].startswith("**Sample QC** · **Reviewed** by Tim on ")

    def test_an_unreviewed_package_is_important_in_the_banner(self, unreviewed):
        kind, lines = sample_qc_block.banner(unreviewed)
        assert kind == "IMPORTANT"
        assert lines[0].startswith("**Sample QC** · **Unreviewed: awaiting human review**")
        assert validation_block.render(unreviewed).lines[0] in ("> [!IMPORTANT]", "> [!WARNING]", "> [!CAUTION]")

    def test_an_empty_cohort_is_a_caution(self, empty):
        kind, lines = sample_qc_block.banner(empty)
        assert kind == "CAUTION"
        assert lines[-1] == "**Sample QC** · no sample is in the default cohort (19 of 21 pass QC). See [Sample QC](#sample-qc)."
        assert validation_block.render(empty).lines[0] == "> [!CAUTION]"

    def test_another_assembly_is_a_warning(self, tmp_path):
        directory = write_package(tmp_path / "podarcis-raffonei")
        ctx = context(package=directory, data=dataset(accession="GCA_000000001.1"))
        kind, lines = sample_qc_block.banner(ctx)
        assert kind == "WARNING"
        assert "reviewed against `GCA_027172205.1`" in lines[-1]

    def test_a_package_that_does_not_match_the_sheet_is_a_warning(self, tmp_path):
        directory = write_package(tmp_path / "podarcis-raffonei")
        table = directory / "sample_qc.tsv"
        table.write_text(table.read_text().replace("SAMN40540475", "SAMN00000001"))
        unrelated = directory / "unrelated.tsv"
        unrelated.write_text(unrelated.read_text().replace("SAMN40540475", "SAMN00000001"))
        kind, lines = sample_qc_block.banner(context(package=directory))
        assert kind == "WARNING"
        assert "1 sample in the sheet has no row and 1 row is not in the sheet" in lines[-1]


class TestDownloads:
    def test_four_lists_with_their_counts(self, accepted):
        block = text(links_block.render(accepted))
        assert 'curl -sLO "$base/sample_qc.tsv"' in block
        assert "base=https://raw.githubusercontent.com/vgp-congen/congen-metadata/main/species/reptiles/podarcis-raffonei" in block
        assert "# the default cohort (16 samples)\nawk -F'\\t' 'NR > 1 && $3 == \"yes\" { print $1 }' unrelated.tsv > default.txt" in block
        assert "# the strict subset: default cohort with dna_quality = pass (15 samples)" in block
        assert '($1 in keep) && $4 == "pass" { print $1 }\' unrelated.tsv sample_qc.tsv > strict.txt' in block
        assert "# every sample that passes QC (19 samples)\nawk -F'\\t' 'NR > 1 && $2 == \"pass\" { print $1 }' sample_qc.tsv > pass.txt" in block
        assert '($5 == "wild" || $5 == "wild (possible)")' in block
        assert "# wild or possibly wild samples that pass QC (18 samples)" in block

    def test_the_vcf_and_bams_use_the_default_cohort(self, accepted):
        block = text(links_block.render(accepted))
        assert "bcftools view -S default.txt -Oz -o podarcis-raffonei.default.vcf.gz" in block
        assert "done < default.txt" in block

    def test_empty_lists_get_no_command(self, empty):
        block = text(links_block.render(empty))
        assert "pass.txt" in block
        for name in ("default.txt", "strict.txt", "wild.txt"):
            assert name not in block
        assert "bcftools view -S pass.txt" in block

    def test_no_sample_passing_means_no_lists(self, tmp_path):
        from congen.tools.readme.package import load_package

        directory = write_package(tmp_path / "podarcis-raffonei")
        package = load_package(directory)
        package = type(package)(**{**package.__dict__, "passing": (), "wild_passing": (), "selected": (), "strict": ()})
        block = text(links_block.render(context(package=package)))
        assert "No sample passes sample QC, so there are no sample lists to fetch." in block
        assert "curl" not in block


class TestCommandLine:
    def _root(self, tmp_path):
        import shutil

        from tests.conftest import METADATA_ROOT

        root = tmp_path / "metadata"
        shutil.copytree(METADATA_ROOT, root)
        return root, root / "species" / "reptiles" / "podarcis-raffonei"

    def _run(self, args):
        from click.testing import CliRunner

        from congen.core.cli import main

        return CliRunner().invoke(main, args, catch_exceptions=False)

    def test_a_missing_package_file_is_an_error_and_leaves_the_document(self, tmp_path):
        root, species = self._root(tmp_path)
        write_package(species)
        (species / "sample_qc" / "papers.md").unlink()
        (species / "README.md").write_text("previous document\n")
        result = self._run(["readme", "--metadata-root", str(root), "reptiles/podarcis-raffonei"])
        assert result.exit_code == 1
        assert "missing sample_qc/papers.md" in result.output
        assert (species / "README.md").read_text() == "previous document\n"

    def test_other_species_still_render_beside_a_broken_package(self, tmp_path):
        root, species = self._root(tmp_path)
        write_package(species)
        (species / "sample_qc" / "papers.md").unlink()
        result = self._run(["readme", "--all", "--metadata-root", str(root)])
        assert result.exit_code == 1
        assert (root / "species" / "birds" / "grus-americana" / "README.md").exists()

    def test_legacy_sample_qc_files_are_never_read(self, tmp_path):
        from tests.conftest_readme import validation

        root, species = self._root(tmp_path)
        (species / "dataset.json").write_text(dataset().render_json())
        (species / "validation.json").write_text(validation().render_json())
        write_package(species, review=ACCEPTED)
        (species / "sample_qc_evidence.md").write_text("LEGACY EVIDENCE\n")
        (species / "sample_qc_note.md").write_text("LEGACY NOTE\n")
        (species / "sample_qc" / "genomeark").mkdir()
        (species / "sample_qc" / "genomeark" / "plink.king").write_text("0.5\n")
        (species / "sample_qc" / "sources.json").write_text("{}")
        result = self._run(["readme", "--metadata-root", str(root), "reptiles/podarcis-raffonei"])
        assert result.exit_code == 0
        document = (species / "README.md").read_text()
        assert "## Sample QC" in document
        for legacy in ("LEGACY", "sample_qc_evidence", "sample_qc_note", "plink.king", "sources.json"):
            assert legacy not in document
        # The rewritten repo-level SAMPLE_QC.md is linked; nothing is read from it.
        assert "[How sample QC works](../../../SAMPLE_QC.md)" in document
        assert "Reviewed by Tim" in document


class TestReferences:
    """The validated BioProjects, joined to the review's paper matches."""

    def _context(self, directory, *, sra=True, declared=None, **kw):
        ctx = context(package=write_package(directory, **kw), data=dataset(sra=sra_mapping() if sra else {}))
        if declared is not None:
            ctx.species.readme.bioprojects[:] = declared
        return ctx

    def render(self, ctx):
        from congen.tools.readme.blocks import references

        return "\n".join(references.render(ctx).lines)

    def test_each_project_credits_its_paper(self, tmp_path):
        block = self.render(self._context(tmp_path / "podarcis-raffonei", review=ACCEPTED))
        assert "- **[PRJNA1089471](https://www.ncbi.nlm.nih.gov/bioproject/PRJNA1089471)** · 20 samples · PRJNA1089471 title" in block
        assert (
            "  - Gabrielli M et al. (2026) The relationship between genomic variation and genetic load. Heredity "
            "[doi:10.1038/s41437-026-00835-8](https://doi.org/10.1038/s41437-026-00835-8) · "
            "[evidence](sample_qc/papers.md#prjna1089471)" in block
        )
        assert "Source papers are recorded for 21 of 21 samples (2 of 2 BioProjects)." in block
        assert "await human review" not in block

    def test_unreviewed_matches_say_they_await_review(self, tmp_path):
        block = self.render(self._context(tmp_path / "podarcis-raffonei"))
        assert "**These matches await human review.**" in block

    def test_a_split_bioproject_credits_both_studies_with_their_counts(self, tmp_path):
        block = self.render(self._context(tmp_path / "podarcis-raffonei", split_scope=True))
        assert "Early S et al. (2021) A first look. Mol Ecol" in block
        assert "· 2 samples of this BioProject (matched by sample) · [evidence](sample_qc/papers.md#prjna1089471-1)" in block
        assert "· 18 samples of this BioProject (matched by sample) · [evidence](sample_qc/papers.md#prjna1089471-2)" in block
        assert "Source papers are recorded for 21 of 21 samples" in block

    def test_unpublished_none_found_and_not_reviewed_read_differently(self, tmp_path):
        import json

        directory = tmp_path / "podarcis-raffonei"
        ctx = self._context(directory, unpublished=True)
        block = self.render(ctx)
        assert "*unpublished: the BioProject describes the data as unpublished, and no paper was found*" in block
        assert "Source papers are recorded for 20 of 21 samples (1 of 2 BioProjects)." in block

        path = directory / "sample_qc" / "publication.json"
        payload = json.loads(path.read_text())
        payload["papers"][-1]["status"] = "none found"
        path.write_text(json.dumps(payload))
        assert "*no publication found*" in self.render(self._context_from(directory))
        payload["papers"][-1]["status"] = "not reviewed"
        path.write_text(json.dumps(payload))
        assert "*source not yet reviewed*" in self.render(self._context_from(directory))

    def _context_from(self, directory):
        return context(package=directory, data=dataset(sra=sra_mapping()))

    def test_a_paper_match_cannot_add_a_project(self, tmp_path):
        """Only the validated list decides which BioProjects appear."""
        from congen.tools.readme.blocks import references

        ctx = self._context(tmp_path / "podarcis-raffonei", sra=False, declared=["PRJNA1089471"])
        block = self.render(ctx)
        assert "PRJNA715201" not in block
        assert "Extensive introgression" not in block
        assert references.unlisted(ctx) == ["PRJNA715201"]

    def test_a_validated_project_the_review_missed_says_so(self, tmp_path):
        ctx = self._context(tmp_path / "podarcis-raffonei", sra=False, declared=["PRJNA1089471", "PRJNA999"])
        block = self.render(ctx)
        assert "[PRJNA999]" in block
        assert "*not covered by the species review*" in block

    def test_gate_b_still_withholds_everything(self, tmp_path):
        from tests.conftest_readme import validation

        directory = write_package(tmp_path / "podarcis-raffonei", review=ACCEPTED)
        ctx = context(
            package=directory,
            record=validation(findings=[{"id": "E002", "severity": "warn", "message": "x"}]),
        )
        block = self.render(ctx)
        assert "cannot yet be cited" in block
        assert "PRJ" not in block and "doi" not in block
