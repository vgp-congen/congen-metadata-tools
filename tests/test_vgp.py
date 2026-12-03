"""Tests for the VGP reference-genome list."""

from __future__ import annotations

import pytest

from congen.core.metadata.vgp import (
    ListSource,
    binomial_slug,
    extract_ordinal_sheet,
    load_ordinal_list,
    load_vgp_list,
    load_vgp_lists,
    merge_lists,
    slugify,
)

REL = "references/vgp_reference_genomes.csv"


class TestSlugs:
    def test_plain_binomial(self):
        assert slugify("Podarcis raffonei") == "podarcis-raffonei"

    def test_trinomial_keeps_all_parts(self):
        assert slugify("Sus scrofa domesticus") == "sus-scrofa-domesticus"

    def test_punctuation_is_dropped(self):
        assert slugify("Rhamphochromis sp. 'chilingali'") == "rhamphochromis-sp-chilingali"
        assert binomial_slug("Rhamphochromis sp. 'chilingali'") == "rhamphochromis-sp"

    def test_subspecies_is_dropped_by_binomial(self):
        assert binomial_slug("Fringilla coelebs palmae") == "fringilla-coelebs"
        assert binomial_slug("Aquila chrysaetos chrysaetos") == "aquila-chrysaetos"

    def test_curly_apostrophe(self):
        assert slugify("Rhamphochromis sp. ’x’") == "rhamphochromis-sp-x"


class TestLoad:
    def test_loads_and_normalizes_r_style_header(self, metadata_root):
        vgp = load_vgp_list(metadata_root / REL)
        assert vgp.issues == []
        assert len(vgp) == 7
        entry = vgp.by_accession("GCA_027172205.1")
        assert entry is not None
        assert entry.scientific_name == "Podarcis raffonei"

    def test_qid_column_is_an_ncbi_taxid(self, metadata_root):
        """The column is named QID but holds NCBI taxonomy IDs."""
        vgp = load_vgp_list(metadata_root / REL)
        assert vgp.by_accession("GCA_027172205.1").ncbi_taxid == 65483
        assert vgp.by_taxid(9117).scientific_name == "Grus americana"

    def test_trailing_blank_row_is_tolerated_silently(self, metadata_root):
        vgp = load_vgp_list(metadata_root / REL)
        assert vgp.issues == []
        assert all(e.scientific_name for e in vgp.entries)

    def test_missing_file(self, tmp_path):
        vgp = load_vgp_list(tmp_path / "nope.csv")
        assert {i.code for i in vgp.issues} == {"missing_file"}
        assert len(vgp) == 0

    def test_missing_required_column(self, tmp_path):
        path = tmp_path / "v.csv"
        path.write_text("ScientificName,QID\nX y,1\n")
        vgp = load_vgp_list(path)
        assert "missing_column" in {i.code for i in vgp.issues}

    def test_non_integer_taxid_is_reported_but_row_kept(self, tmp_path):
        path = tmp_path / "v.csv"
        path.write_text("ScientificName,QID,Accession.for.main.haplotype\nX y,abc,GCA_1.1\n")
        vgp = load_vgp_list(path)
        assert "bad_taxid" in {i.code for i in vgp.issues}
        assert vgp.by_accession("GCA_1.1").ncbi_taxid is None

    def test_duplicate_accession_is_reported(self, tmp_path):
        path = tmp_path / "v.csv"
        path.write_text(
            "ScientificName,QID,Accession.for.main.haplotype\n"
            "A b,1,GCA_1.1\nC d,2,GCA_1.1\n"
        )
        vgp = load_vgp_list(path)
        assert "duplicate_accession" in {i.code for i in vgp.issues}


class TestLookupBySlug:
    def test_exact_slug(self, metadata_root):
        vgp = load_vgp_list(metadata_root / REL)
        assert vgp.accession_for_slug("podarcis-raffonei") == "GCA_027172205.1"

    def test_unknown_slug(self, metadata_root):
        vgp = load_vgp_list(metadata_root / REL)
        assert vgp.accession_for_slug("nonexistent-species") is None
        assert vgp.candidates_for_slug("nonexistent-species") == []

    def test_binomial_fallback(self, tmp_path):
        path = tmp_path / "v.csv"
        path.write_text(
            "ScientificName,QID,Accession.for.main.haplotype\n"
            "Fringilla coelebs palmae,37598,GCA_963513975.1\n"
        )
        vgp = load_vgp_list(path)
        assert vgp.accession_for_slug("fringilla-coelebs") == "GCA_963513975.1"

    def test_ambiguous_binomial_returns_none_but_lists_candidates(self, tmp_path):
        path = tmp_path / "v.csv"
        path.write_text(
            "ScientificName,QID,Accession.for.main.haplotype\n"
            "Anser anser one,1,GCA_1.1\nAnser anser two,2,GCA_2.1\n"
        )
        vgp = load_vgp_list(path)
        assert vgp.by_slug("anser-anser") is None
        assert len(vgp.candidates_for_slug("anser-anser")) == 2


class TestAgainstTheRealList:
    """The committed list must actually resolve every species in the repo."""

    def test_every_repo_species_resolves_unambiguously(self):
        from congen.core.metadata import SpeciesRepo
        from congen.core.metadata.discovery import MetadataRootNotFound

        try:
            repo = SpeciesRepo.discover()
        except MetadataRootNotFound:
            import pytest

            pytest.skip("no congen-metadata checkout alongside this repo")

        vgp = repo.vgp_list
        assert vgp.issues == []
        unresolved = [
            directory.name
            for directory in repo.species_dirs()
            if vgp.by_slug(directory.name) is None
        ]
        assert unresolved == []


class TestOrdinalList:
    SHEET = (
        "Order #,Lineage,Scientific Name,NCBI taxon ID,Accession # for main haplotype,"
        "RefSeq annotation main haplotype,Primary contact\n"
        "m1,Mammals,Neogale vison,452646,GCA_964106545.1,,Someone <a@b.org>\n"
        "b1,Birds,Grus americana,9117,GCA_028858705.1,GCF_028858705.1,x\n"
        "b2,Birds,Pending bird,1,SUB15542102,,x\n"
        "b3,Birds,Annotated bird,2,,GCA_009764595.1-GB_2025_08_09,x\n"
    )

    def test_extract_keeps_only_the_needed_columns(self):
        extract = extract_ordinal_sheet(self.SHEET)
        assert extract.splitlines()[0] == "order,scientific_name,ncbi_taxid,accession,refseq_accession"
        assert "@" not in extract
        assert "Lineage" not in extract and "Mammals" not in extract

    def test_extract_pulls_accession_tokens_out_of_messy_cells(self):
        lines = extract_ordinal_sheet(self.SHEET).splitlines()
        assert "b3,Annotated bird,2,,GCA_009764595.1" in lines
        # A submission ID is not an accession, and a row with none is dropped.
        assert not any("Pending bird" in line for line in lines)

    def test_extract_is_stable(self):
        assert extract_ordinal_sheet(self.SHEET) == extract_ordinal_sheet(self.SHEET)

    def test_both_columns_are_ordinal_accessions(self, tmp_path):
        path = tmp_path / "o.csv"
        path.write_text(extract_ordinal_sheet(self.SHEET))
        vgp = load_ordinal_list(path)
        entry = vgp.by_accession("GCF_028858705.1")
        assert entry.scientific_name == "Grus americana"
        assert entry.source_of("GCA_028858705.1") is ListSource.ORDINAL
        assert entry.source_of("GCF_028858705.1") is ListSource.ORDINAL
        assert entry.source_of("GCA_028858705.2") is None

    def test_extract_refuses_a_sheet_missing_a_column(self):
        with pytest.raises(ValueError):
            extract_ordinal_sheet("Scientific Name,NCBI taxon ID\nX y,1\n")


class TestMerge:
    def _lists(self, tmp_path, legacy_rows):
        ordinal = tmp_path / "o.csv"
        ordinal.write_text(extract_ordinal_sheet(TestOrdinalList.SHEET))
        legacy = tmp_path / "l.csv"
        legacy.write_text("ScientificName,QID,Accession.for.main.haplotype\n" + legacy_rows)
        return merge_lists(load_ordinal_list(ordinal), load_vgp_list(legacy))

    def test_legacy_joins_by_taxid_across_a_name_change(self, tmp_path):
        vgp = self._lists(tmp_path, "Neovison vison,452646,GCA_964106545.1\n")
        entry = vgp.by_slug("neovison-vison")
        assert entry is not None and entry is vgp.by_slug("neogale-vison")
        assert entry.source_of("GCA_964106545.1") is ListSource.ORDINAL

    def test_an_accession_only_on_the_legacy_list_is_legacy(self, tmp_path):
        vgp = self._lists(tmp_path, "Grus americana,9117,GCA_000000042.1\n")
        entry = vgp.by_slug("grus-americana")
        assert entry.source_of("GCA_000000042.1") is ListSource.LEGACY
        assert entry.source_of("GCF_028858705.1") is ListSource.ORDINAL
        assert entry.accession == "GCA_028858705.1"  # the ordinal one is preferred
        assert vgp.by_accession("GCA_000000042.1") is entry

    def test_a_species_only_on_the_legacy_list_is_kept(self, tmp_path):
        vgp = self._lists(tmp_path, "Thunnus albacares,8236,GCA_914725855.1\n")
        entry = vgp.by_slug("thunnus-albacares")
        assert entry.source_of("GCA_914725855.1") is ListSource.LEGACY

    def test_the_fixture_repo_merges_both_files(self, metadata_root):
        vgp = load_vgp_lists(metadata_root)
        assert vgp.issues == []
        entry = vgp.by_slug("grus-americana")
        assert entry.source_of("GCF_028858705.1") is ListSource.ORDINAL

    def test_a_missing_ordinal_file_is_reported(self, tmp_path):
        (tmp_path / "references").mkdir()
        (tmp_path / "references" / "vgp_reference_genomes.csv").write_text(
            "ScientificName,QID,Accession.for.main.haplotype\nX y,1,GCA_000000001.1\n"
        )
        vgp = load_vgp_lists(tmp_path)
        assert "missing_file" in {i.code for i in vgp.issues}
        assert vgp.by_slug("x-y").source_of("GCA_000000001.1") is ListSource.LEGACY
