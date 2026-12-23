"""Reading a sample QC publication package.

A species with `sample_qc/publication.json` is exported: its package is
the only authority for its sample QC. These tests pin what the loader
reads, and that a broken package is an error rather than a fallback.
"""

from __future__ import annotations

import json

import pytest

from congen.tools.readme.package import PackageError, load_package

from tests.conftest_package import ACCEPTED, OPEN, write_package


@pytest.fixture
def species_dir(tmp_path):
    return tmp_path / "podarcis-raffonei"


class TestLoading:
    def test_no_publication_json_means_no_package(self, species_dir):
        species_dir.mkdir()
        (species_dir / "sample_qc.tsv").write_text("sample_id\tqc\n")
        assert load_package(species_dir) is None

    def test_counts_and_sample_lists(self, species_dir):
        package = load_package(write_package(species_dir))
        assert package.count("sequenced") == 21
        assert len(package.passing) == 19
        assert len(package.wild_passing) == 18
        assert len(package.selected) == 16
        assert len(package.strict) == 15
        assert package.dna_quality() == {"pass": 17, "pass with notes": 1, "pass with concern": 1}

    def test_review_state(self, species_dir):
        assert not load_package(write_package(species_dir)).review.accepted
        accepted = load_package(write_package(species_dir, review=ACCEPTED)).review
        assert accepted.accepted and accepted.accepted_by == "Tim"

    def test_populations_and_exclusions(self, species_dir):
        package = load_package(write_package(species_dir, open_decisions=OPEN))
        assert [p.name for p in package.populations] == ["La Canna", "Strombolicchio"]
        assert sum(p.selected for p in package.populations) == 16
        assert dict(package.exclusion_counts()) == {
            "QC failure": 2, "sample type": 1, "DNA quality": 1, "relatedness": 1,
        }
        assert package.open_decisions[0].id == "DEC9"

    def test_columns_are_found_by_name(self, species_dir):
        package = load_package(write_package(species_dir))
        assert package.table_columns["dna_quality"] == 4
        assert package.table_columns["sample_type"] == 5
        assert package.unrelated_columns["in_set"] == 3

    def test_papers_keep_their_scope(self, species_dir):
        package = load_package(write_package(species_dir, split_scope=True))
        split = package.papers_for("PRJNA1089471")
        assert [(p.scope, p.n_samples) for p in split] == [("samples", 2), ("samples", 18)]

    def test_optional_parts_are_optional(self, species_dir):
        package = load_package(write_package(species_dir, populations=False))
        assert package.populations == ()
        assert not package.has("populations.tsv")
        assert not package.has("sample_qc/notes.md")

    def test_reviewed_pairs_are_counted(self, species_dir):
        assert load_package(write_package(species_dir)).reviewed_pairs == 2


class TestBrokenPackages:
    """Never a fallback to the legacy view: that would publish what the package replaces."""

    def test_a_missing_required_file_is_an_error(self, species_dir):
        write_package(species_dir)
        (species_dir / "sample_qc" / "decisions.md").unlink()
        with pytest.raises(PackageError, match="missing sample_qc/decisions.md"):
            load_package(species_dir)

    def test_a_missing_listed_file_is_an_error(self, species_dir):
        write_package(species_dir)
        (species_dir / "populations.tsv").unlink()
        with pytest.raises(PackageError, match="missing populations.tsv"):
            load_package(species_dir)

    def test_a_missing_figure_is_an_error(self, species_dir):
        write_package(species_dir)
        (species_dir / "sample_qc" / "figures" / "relatedness.png").unlink()
        with pytest.raises(PackageError, match="relatedness.png"):
            load_package(species_dir)

    def test_an_unknown_schema_is_an_error(self, species_dir):
        write_package(species_dir)
        path = species_dir / "sample_qc" / "publication.json"
        payload = json.loads(path.read_text())
        path.write_text(json.dumps(dict(payload, schema=2)))
        with pytest.raises(PackageError, match="schema 2"):
            load_package(species_dir)

    def test_unreadable_json_is_an_error(self, species_dir):
        write_package(species_dir)
        (species_dir / "sample_qc" / "publication.json").write_text("{not json")
        with pytest.raises(PackageError, match="cannot be read"):
            load_package(species_dir)

    def test_a_package_for_another_species_is_an_error(self, tmp_path):
        write_package(tmp_path / "podarcis-raffonei")
        moved = tmp_path / "podarcis-muralis"
        (tmp_path / "podarcis-raffonei").rename(moved)
        with pytest.raises(PackageError, match="is for 'podarcis-raffonei'"):
            load_package(moved)

    def test_counts_that_disagree_with_the_tables_are_an_error(self, species_dir):
        write_package(species_dir)
        path = species_dir / "sample_qc" / "publication.json"
        payload = json.loads(path.read_text())
        payload["counts"]["selected"] = 99
        path.write_text(json.dumps(payload))
        with pytest.raises(PackageError, match="selected = 99, but the tables give 16"):
            load_package(species_dir)

    def test_a_missing_column_is_an_error(self, species_dir):
        write_package(species_dir)
        path = species_dir / "unrelated.tsv"
        path.write_text(path.read_text().replace("in_set", "chosen"))
        with pytest.raises(PackageError, match="unrelated.tsv has no in_set column"):
            load_package(species_dir)

    def test_every_problem_is_reported_at_once(self, species_dir):
        write_package(species_dir)
        (species_dir / "sample_qc" / "calls.md").unlink()
        (species_dir / "sample_qc" / "pairs.tsv").unlink()
        with pytest.raises(PackageError) as caught:
            load_package(species_dir)
        assert "sample_qc/calls.md" in str(caught.value) and "sample_qc/pairs.tsv" in str(caught.value)
