"""Sample QC in the README: reading `sample_qc.tsv`, and reporting it.

The renderer reports what people decided and committed; it decides
nothing. These tests pin what it reads, where each fact lands (the
banner only for what changes usability, the Dataset table always), and
that the QC section and the download recipe cover passing samples only.
"""

from __future__ import annotations

import json

import pytest

from congen.tools.readme.blocks import links as links_block
from congen.tools.readme.blocks import sample_qc as sample_qc_block
from congen.tools.readme.blocks import stats as stats_block
from congen.tools.readme.blocks import validation as validation_block
from congen.tools.readme.format import kinship_histogram
from congen.tools.readme.render import render_body
from congen.tools.readme.sample_qc import SampleQcRow, load_sample_qc

from tests.conftest_readme import context, sample_qc
from tests.test_readme_render import assert_golden, golden_dir  # noqa: F401

HEADER = "sample_id\tqc\tqc_reason\tsample_type\tlatitude\tlongitude\tlocation\tnotes\n"


def write_species(tmp_path, rows, *, king=None, sources=None):
    (tmp_path / "sample_qc.tsv").write_text(HEADER + "".join("\t".join(r) + "\n" for r in rows))
    if king is not None:
        ids, matrix = king
        directory = tmp_path / "sample_qc" / "genomeark"
        directory.mkdir(parents=True)
        (directory / "plink.king.id").write_text("#IID\n" + "".join(f"{i}\n" for i in ids))
        (directory / "plink.king").write_text("".join("\t".join(map(str, row)) + "\n" for row in matrix))
    if sources is not None:
        (tmp_path / "sample_qc" ).mkdir(exist_ok=True)
        (tmp_path / "sample_qc" / "sources.json").write_text(json.dumps(sources))
    return tmp_path


ROWS = [
    ("A", "pass", "", "wild", "1.0", "2.0", "X", ""),
    ("B", "pass", "", "captive breeding", "", "", "Y", ""),
    ("C", "fail", "pool-seq; QC fail: low depth (2×)", "wild", "", "", "", ""),
    ("D", "fail", "duplicate of A (KING 0.5)", "wild", "", "", "", ""),
    ("E", "pass", "", "", "", "", "", ""),
]


class TestLoading:
    def test_no_table_means_no_sample_qc(self, tmp_path):
        assert load_sample_qc(tmp_path) is None

    def test_rows_and_what_passes(self, tmp_path):
        qc = load_sample_qc(write_species(tmp_path, ROWS))
        assert qc.sample_ids == ["A", "B", "C", "D", "E"]
        assert qc.passing == ["A", "B", "E"]

    def test_a_sample_counts_once_per_kind_of_failure(self, tmp_path):
        qc = load_sample_qc(write_species(tmp_path, ROWS))
        assert qc.fail_counts() == [("pool-seq", 1), ("QC problem", 1), ("duplicate", 1)]

    def test_types_are_wild_first_and_unknown_last(self, tmp_path):
        qc = load_sample_qc(write_species(tmp_path, ROWS))
        assert qc.types() == [("wild", 1), ("captive breeding", 1), ("unknown", 1)]

    def test_wild_counts_wild_and_wild_possible_among_passing_samples(self, tmp_path):
        rows = ROWS + [
            ("F", "pass", "", "wild (possible)", "", "", "", ""),
            ("G", "pass", "", "hatchery/farmed stock (possible)", "", "", "", ""),
        ]
        qc = load_sample_qc(write_species(tmp_path, rows))
        # A and F; C is wild but fails, and B, E (no type) and G are not wild.
        assert qc.wild() == 2

    def test_locations_split_coordinates_from_place_names(self, tmp_path):
        qc = load_sample_qc(write_species(tmp_path, ROWS))
        assert qc.locations() == (1, 1, 1)

    def test_king_pairs_are_among_passing_samples_only(self, tmp_path):
        ids = ["A", "B", "C", "E"]
        matrix = [
            [0.5, 0.25, 0.4, 0.01],
            [0.25, 0.5, 0.1, 0.02],
            [0.4, 0.1, 0.5, 0.03],
            [0.01, 0.02, 0.03, 0.5],
        ]
        qc = load_sample_qc(write_species(tmp_path, ROWS, king=(ids, matrix)))
        assert sorted(qc.king_pairs) == [0.01, 0.02, 0.25]

    def test_a_lower_triangle_without_the_diagonal_reads_the_same(self, tmp_path):
        ids = ["A", "B", "E"]
        qc = load_sample_qc(write_species(tmp_path, ROWS, king=(ids, [[0.25], [0.01, 0.02]])))
        assert sorted(qc.king_pairs) == [0.01, 0.02, 0.25]

    def test_no_matrix_means_no_pairs(self, tmp_path):
        assert load_sample_qc(write_species(tmp_path, ROWS)).king_pairs is None

    def test_no_note_file_means_no_note(self, tmp_path):
        assert load_sample_qc(write_species(tmp_path, ROWS)).note == ""

    def test_the_note_is_read_as_one_paragraph(self, tmp_path):
        write_species(tmp_path, ROWS)
        (tmp_path / "sample_qc_note.md").write_text("Rerun this species.\nHalf the runs\n  were left out.\n")
        assert load_sample_qc(tmp_path).note == "Rerun this species. Half the runs were left out."

    def test_changed_etags_are_reported(self, tmp_path):
        sources = {"genomeark": {"files": {
            "qc/qc_report.tsv": {"genomeark_etag": "old"},
            "qc/plink.king": {"genomeark_etag": "same"},
        }}}
        qc = load_sample_qc(write_species(tmp_path, ROWS, sources=sources))
        objects = {"qc/qc_report.tsv": {"etag": "new"}, "qc/plink.king": {"etag": "same"}}
        assert qc.changed(objects) == ["qc/qc_report.tsv"]


class TestKinshipHistogram:
    def test_the_standard_cutoffs_are_bin_edges(self):
        rows, below, floor = kinship_histogram([0.0884, 0.1768, 0.3536])
        labels = [label for label, *_ in rows]
        assert labels[1].startswith("0.088") and labels[3].startswith("0.177") and labels[7].startswith("0.354")
        assert [count for _, count, *_ in rows] == [0, 1, 0, 1, 0, 0, 0, 1]
        assert below == 0 and round(floor, 4) == 0.0442

    def test_cutoffs_are_marked_and_trailing_empties_trimmed(self):
        rows, below, _ = kinship_histogram([-0.3, 0.01, 0.05, 0.27])
        assert below == 2
        assert len(rows) == 6
        assert rows[1][3] == "second degree from here"
        assert rows[3][3] == "first degree from here"

    def test_the_last_bin_is_open(self):
        rows, _, _ = kinship_histogram([0.51, 0.62])
        assert rows[-1][0].endswith("+") and rows[-1][1] == 2

    def test_nothing_above_the_floor_gives_no_rows(self):
        assert kinship_histogram([-0.1, 0.0])[0] == []


class TestBanner:
    def test_no_sample_qc_is_a_plain_line(self):
        kind, lines = sample_qc_block.banner(context())
        assert kind is None
        assert lines == ["**Sample QC** · not yet done for this species: no sample has been checked."]

    def test_a_clean_sample_qc_adds_nothing(self):
        assert sample_qc_block.banner(context(qc=sample_qc())) == (None, [])

    def test_no_sample_passing_is_a_caution(self):
        qc = sample_qc(fail={s: "pool-seq" for s in sample_qc().sample_ids})
        kind, lines = sample_qc_block.banner(context(qc=qc))
        assert kind == "CAUTION"
        assert "no sample passes (pool-seq 21)" in lines[0]

    def test_few_passing_is_a_warning(self):
        ids = sample_qc().sample_ids
        qc = sample_qc(fail={s: "pool-seq" for s in ids[:13]})
        kind, lines = sample_qc_block.banner(context(qc=qc))
        assert kind == "WARNING"
        assert "only 8 of 21 samples pass (pool-seq 13)" in lines[0]

    def test_no_wild_sample_is_a_warning(self):
        ids = sample_qc().sample_ids
        qc = sample_qc(fail={}, types={s: "hatchery/farmed stock (possible)" for s in ids})
        kind, lines = sample_qc_block.banner(context(qc=qc))
        assert kind == "WARNING"
        assert lines == ["**Wild** · none of the 21 passing samples is wild. See [Dataset](#dataset)."]

    def test_few_wild_samples_is_a_warning(self):
        ids = sample_qc().sample_ids
        qc = sample_qc(fail={}, types={s: "domesticated" for s in ids[:15]})
        kind, lines = sample_qc_block.banner(context(qc=qc))
        assert kind == "WARNING"
        assert lines == ["**Wild** · only 6 of 21 passing samples are wild. See [Dataset](#dataset)."]

    def test_fewer_than_half_wild_is_a_note(self):
        ids = sample_qc().sample_ids
        qc = sample_qc(fail={}, types={s: "unknown" for s in ids[:11]})
        kind, lines = sample_qc_block.banner(context(qc=qc))
        assert kind == "NOTE"
        assert lines == [
            "**Wild** · fewer than half of the passing samples are wild (10 of 21). See [Dataset](#dataset)."
        ]

    def test_wild_possible_counts_as_wild(self):
        ids = sample_qc().sample_ids
        qc = sample_qc(fail={}, types={s: "wild (possible)" for s in ids[:15]})
        assert sample_qc_block.banner(context(qc=qc)) == (None, [])

    def test_few_passing_all_wild_gives_only_the_sample_qc_line(self):
        ids = sample_qc().sample_ids
        qc = sample_qc(fail={s: "pool-seq" for s in ids[:13]}, types={})
        kind, lines = sample_qc_block.banner(context(qc=qc))
        assert kind == "WARNING"
        assert len(lines) == 1 and "only 8 of 21 samples pass" in lines[0]

    def test_few_passing_and_few_wild_gives_both_lines(self):
        ids = sample_qc().sample_ids
        qc = sample_qc(fail={s: "pool-seq" for s in ids[:14]}, types={s: "captive breeding" for s in ids[14:17]})
        kind, lines = sample_qc_block.banner(context(qc=qc))
        assert kind == "WARNING"
        assert "only 7 of 21 samples pass" in lines[0]
        assert lines[1] == "**Wild** · only 4 of 7 passing samples are wild. See [Dataset](#dataset)."

    def test_a_species_note_is_a_warning_and_comes_first(self):
        ids = sample_qc().sample_ids
        qc = sample_qc(fail={s: "pool-seq" for s in ids[:13]}, note="Rerun this species.")
        kind, lines = sample_qc_block.banner(context(qc=qc))
        assert kind == "WARNING"
        assert lines[0] == "**Sample QC** · Rerun this species. See [`sample_qc_evidence.md`](sample_qc_evidence.md)."
        assert "only 8 of 21 samples pass" in lines[1]

    def test_a_species_note_alone_still_shows(self):
        kind, lines = sample_qc_block.banner(context(qc=sample_qc(note="Rerun this species.")))
        assert kind == "WARNING" and len(lines) == 1

    def test_moved_genomeark_files_are_a_warning(self):
        qc = sample_qc(etags={"qc/qc_report.tsv": "something older"})
        kind, lines = sample_qc_block.banner(context(qc=qc))
        assert kind == "WARNING"
        assert "GenomeArk's `qc_report.tsv` changed after this sample QC was made" in lines[0]

    def test_a_table_that_does_not_match_the_sheet_is_a_warning(self):
        qc = sample_qc()
        qc = type(qc)(rows=qc.rows[1:] + (SampleQcRow("SAMN00000001", "pass"),), copied_etags=qc.copied_etags)
        kind, lines = sample_qc_block.banner(context(qc=qc))
        assert kind == "WARNING"
        assert "1 sample in the sheet has no row and 1 row is not in the sheet" in lines[0]

    def test_it_raises_the_callout_but_not_the_verdict(self):
        ids = sample_qc().sample_ids
        qc = sample_qc(fail={s: "pool-seq" for s in ids})
        lines = validation_block.render(context(qc=qc)).lines
        assert lines[0] == "> [!CAUTION]"
        assert lines[1].startswith("> **PASS** · validated")

    def test_a_truncated_document_carries_no_sample_qc(self):
        from tests.test_readme_render import truncated_context

        assert "Sample QC" not in render_body(truncated_context())


class TestDatasetRows:
    def test_the_summary_rows(self):
        rows = dict(sample_qc_block.dataset_rows(context(qc=sample_qc())))
        assert rows["Pass sample QC"].startswith(
            "**18** of 21 · 3 fail: pool-seq 1, QC problem 1, duplicate 1 · [`sample_qc.tsv`](sample_qc.tsv)"
        )
        assert rows["Sample type, passing"] == "14 wild · 1 wild (possible) · 2 captive breeding · 1 unknown"
        assert rows["Location, passing"] == "9 with coordinates · 4 with a place name only · 5 with none"

    def test_no_sample_qc_adds_no_rows(self):
        assert sample_qc_block.dataset_rows(context()) == []


class TestQcSection:
    def test_figures_cover_passing_samples_only(self):
        text = "\n".join(stats_block.render(context(qc=sample_qc())).lines)
        assert "The 18 of 21 samples that pass sample QC." in text
        assert "SAMN40540468" not in text  # the 9.7× sample, failed above

    def test_the_kinship_table_is_there(self):
        text = "\n".join(stats_block.render(context(qc=sample_qc())).lines)
        assert "10 pairs, 4 of them below 0.044 and not shown" in text
        assert "| 0.177–0.221 | 1 |" in text

    def test_no_passing_sample_points_at_the_evidence(self):
        qc = sample_qc(fail={s: "pool-seq" for s in sample_qc().sample_ids})
        lines = stats_block.render(context(qc=qc)).lines
        assert lines[-1] == "No sample passes sample QC; see [`sample_qc_evidence.md`](sample_qc_evidence.md)."


class TestRecipe:
    def test_it_fetches_passing_samples_only(self):
        text = "\n".join(links_block.render(context(qc=sample_qc())).lines)
        assert "**Only the samples that pass sample QC** (18 of 21):" in text
        assert (
            "https://raw.githubusercontent.com/vgp-congen/congen-metadata/main/species/"
            "reptiles/podarcis-raffonei/sample_qc.tsv" in text
        )
        assert "awk -F'\\t' 'NR > 1 && $2 == \"pass\" { print $1 }' > pass.txt" in text
        assert "bcftools view -S pass.txt -Oz -o podarcis-raffonei.pass.vcf.gz" in text
        assert "bams/$s.bam.csi ./bams/" in text

    def test_no_recipe_without_sample_qc(self):
        assert "pass.txt" not in "\n".join(links_block.render(context()).lines)


class TestGoldenWithSampleQc:
    def test_a_full_document_with_sample_qc(self, golden_dir):  # noqa: F811
        assert_golden(golden_dir, "full_sample_qc.md", render_body(context(qc=sample_qc())))
