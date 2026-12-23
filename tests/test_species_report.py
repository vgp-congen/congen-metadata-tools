"""Complete reports, with partial and blocked records kept behind the existing gates."""

import csv
import json
from dataclasses import replace
from io import BytesIO

import pytest

from congen.core.validation_record import ReportState
from congen.tools.readme import taxonomy
from congen.tools.readme.package import PackageError, load_package
from congen.tools.readme.render import (
    render_body,
    would_change_document,
    write_document,
)
from congen.tools.readme.report import eligible
from congen.tools.readme.report_data import location_counts, reference_role
from tests.conftest_package import ACCEPTED, write_package
from tests.conftest_readme import context, validation


def complete(tmp_path, **kwargs):
    folder = write_package(tmp_path / "species/reptiles/podarcis-raffonei", **kwargs)
    ctx = context(package=folder, record=validation(checks_available=6))
    ctx.species.path = folder
    ctx.dataset.objects["vcfs/filtered.vcf.gz"] = {"size": 4294967296}
    assert eligible(ctx)
    return ctx


def test_report_and_figure_converge(tmp_path):
    c = complete(tmp_path, review=ACCEPTED, notes=True)
    d = c.species.path
    (d / "sample_qc/notes.md").write_text(
        "> [!WARNING]\n> Check chromosome labels.\n\n## New finding\n"
    )
    c = replace(c, package=load_package(d))
    dest = d / "README.md"
    assert would_change_document(c, dest)
    plot = d / "overview.png"
    assert not plot.exists() and not dest.exists()
    assert write_document(c, dest)
    text = dest.read_text()
    assert "✅" in text and "Check chromosome labels." in text
    assert "sample_qc/notes.md#new-finding" in text
    assert "Reviewed** by Tim" in text and "awaiting human" not in text
    assert (
        "awk -F" in text
        and "default.txt" in text
        and "bcftools view -S" in text
        and " -r " not in text
    )
    assert "DNA quality filtering is experimental" in text
    assert plot.read_bytes().startswith(b"\x89PNG")
    assert not would_change_document(c, dest)
    plot.write_bytes(b"bad")
    assert would_change_document(c, dest) and plot.read_bytes() == b"bad"
    assert write_document(c, dest) and not write_document(c, dest)


def test_notes_visible_and_failed_or_partial_never_green(tmp_path):
    c = complete(tmp_path)
    c.record.state = ReportState.PASS_WITH_NOTES
    c.record.findings = [{"id": "R017", "severity": "info", "message": "One run per experiment"}]
    text = render_body(c)
    assert "PASS WITH NOTES" in text and "One run per experiment" in text and "✅" not in text
    c.record.state = ReportState.FAIL
    assert not eligible(c) and "✅" not in render_body(c)
    c.record.state = ReportState.PASS
    c.record.checks_available += 1
    assert not eligible(c)


def test_depth_uses_default_cohort_only(tmp_path):
    c = complete(tmp_path)
    for sid, values in c.dataset.samples.items():
        values["mean_depth"] = 900 if sid in c.package.passing else 0.4
    for depth, sid in enumerate(c.package.selected, 1):
        c.dataset.samples[sid]["mean_depth"] = depth
    text = render_body(c)
    assert "**16** in the default cohort · **8.5×** median cohort depth (1.0–16.0×)" in text
    assert "mean mapped read depth across 16 samples in the default cohort" in text
    assert f"{c.dataset.cohort['n_sites']:,}" not in text


def test_no_default_uses_passing_ids_only(tmp_path):
    c = complete(tmp_path, empty_cohort=True)
    for sid, values in c.dataset.samples.items():
        values["mean_depth"] = 0.4
    for depth, sid in enumerate(c.package.passing, 1):
        c.dataset.samples[sid]["mean_depth"] = depth
    text = render_body(c)
    assert "**10.0×** median depth among samples passing QC (1.0–19.0×)" in text
    assert "mean mapped read depth across 19 samples passing individual QC" in text
    assert "No default wild cohort" in text and "awaiting human review" in text
    assert "awk -F" in text and "pass.txt" in text and "default.txt" not in text
    assert "can include relatives" in text
    c.dataset.objects.pop("vcfs/filtered.vcf.gz")
    text = render_body(c)
    assert "awk -F" in text and "pass.txt" in text and "bcftools view" not in text


def test_depth_with_one_or_no_passing_individuals(tmp_path):
    c = complete(tmp_path, empty_cohort=True)
    sid = c.package.passing[0]
    c.dataset.samples[sid]["mean_depth"] = 7.5
    c = replace(c, package=replace(c.package, passing=(sid,)))
    text = render_body(c)
    assert "**7.5×** depth among samples passing QC" in text
    assert "7.5–7.5" not in text
    c = replace(c, package=replace(c.package, passing=()))
    text = render_body(c)
    assert "No individuals pass QC" in text and "median depth" not in text


def test_pools_have_no_individual_commands(tmp_path):
    c = complete(tmp_path, empty_cohort=True)
    tab = c.species.path / "sample_qc.tsv"
    with tab.open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    with tab.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t")
        writer.writeheader()
        writer.writerows(dict(row, qc_reason="pool-seq", qc="fail") for row in rows)
    c = replace(c, package=replace(c.package, passing=()))
    text = render_body(c)
    assert "median pool depth" in text and "Pools by population" in text
    assert "mean mapped read depth across 21 pools" in text
    assert "quality of the pooled reads" in text and "wild animals" not in text
    assert "bcftools" not in text and "pass.txt" not in text and "awk -F" not in text


def test_mismatched_vcf_stops_before_writes(tmp_path):
    c = complete(tmp_path)
    c.dataset.vcf["samples"].pop()
    dest = c.species.path / "README.md"
    dest.write_text("keep me")
    with pytest.raises(PackageError, match="Inconsistent sample IDs"):
        write_document(c, dest)
    assert dest.read_text() == "keep me"


def test_provenance_is_never_geocoded_or_guessed():
    qc = {
        1: {"latitude": "20", "longitude": "4", "location": ""},
        2: {"latitude": "91", "longitude": "4", "location": "Region"},
        3: {"latitude": "", "longitude": "", "location": ""},
    }
    assert location_counts(qc, qc) == (1, 1, 1)
    assert reference_role({"notes": "10x; genome sample (trio parent)"}).startswith("Parent")
    assert reference_role({"notes": "[history; genome sample; old]"}) is None


def test_taxonomy_fetch_is_atomic_and_names_require_exact_match(tmp_path, monkeypatch):
    d = tmp_path / "species/fishes/genus-example"
    (d / "sample_qc").mkdir(parents=True)
    (d / "sample_qc/publication.json").write_text("{}")
    (tmp_path / "references").mkdir()
    assembly = {"tax_id": 7, "organism_name": "Genus example"}
    (d / "dataset.json").write_text(json.dumps({"assembly": assembly}))

    def request(url, timeout):
        assert url.endswith("id=7")
        return BytesIO(
            b"<TaxaSet><Taxon><TaxId>7</TaxId><ScientificName>Genus example</ScientificName><OtherNames><GenbankCommonName>sample fish</GenbankCommonName></OtherNames></Taxon></TaxaSet>"
        )

    monkeypatch.setattr(taxonomy, "urlopen", request)
    taxonomy.update(tmp_path)
    snapshot = taxonomy.load(tmp_path)
    assert taxonomy.common_name(assembly, "Genus example", snapshot) == "sample fish"
    assert taxonomy.common_name(assembly, "Genus other", snapshot) is None
    monkeypatch.setattr(taxonomy, "urlopen", lambda *a, **k: BytesIO(b"<TaxaSet/>"))
    taxonomy.update(tmp_path)
    with pytest.raises(ValueError, match="Incomplete"):
        taxonomy.update(tmp_path, fresh=True)
    assert taxonomy.load(tmp_path) == snapshot


def merged_package(tmp_path):
    c = complete(tmp_path, review=ACCEPTED, notes=True)
    d = c.species.path

    def old(name):
        with (d / name).open() as f:
            return list(csv.DictReader(f, delimiter="\t"))

    assignments = {
        k: r["population"] for r in old("populations.tsv") for k in r["samples"].split("; ")
    }
    cohort = {r["sample_id"]: r for r in old("unrelated.tsv")}
    rows = []
    for q in old("sample_qc.tsv"):
        k = q["sample_id"]
        rows.append(
            dict(
                sample_id=k,
                label=k,
                population=assignments[k],
                default_cohort=cohort[k]["in_set"],
                cohort_candidate=cohort[k]["candidate"],
                cohort_reason=cohort[k]["reason"],
            )
            | q
        )
    first = next(r for r in rows if r["default_cohort"] == "yes")
    first.update(
        label="Bird1", latitude="", longitude="", location_notes='Only "coastal" was recorded.'
    )
    with (d / "sample_metadata.tsv").open("w") as f:
        w = csv.DictWriter(f, delimiter="\t", fieldnames=list(first))
        w.writeheader()
        w.writerows(rows)
    old_names = {"unrelated.tsv", "sample_qc.tsv", "populations.tsv"}
    for name in old_names:
        (d / name).unlink()
    for file in ("publication.json", "provenance.json"):
        p = d / "sample_qc" / file
        doc = json.loads(p.read_text())
        doc["schema"] = 2
        if "files" in doc:
            doc["files"] = sorted((set(doc["files"]) - old_names) | {"sample_metadata.tsv"})
        p.write_text(json.dumps(doc))
    (d / "sample_qc/notes.md").write_text("# Finding about one bird\n\nDetail.\n")
    return replace(c, package=load_package(d))


def test_merged_report_and_downloads(tmp_path):
    c = merged_package(tmp_path)
    body = render_body(c)
    assert "[Sample metadata (TSV)](sample_metadata.tsv)" in body
    assert "[Finding about one bird](sample_qc/notes.md)" in body
    assert "## Species notes" not in body
    assert "[Bird1]" in body and 'Only "coastal" was recorded.' in body
    assert "sample_qc/README.md#populations" in body
    assert "default_cohort = yes" in body and '$4 == "yes"' in body
    assert body.index("Recalculate allele frequencies") < body.index("Extract the default cohort")
    assert "bcftools +fill-tags" in body and "AC,AN,AF,NS,F_MISSING" in body
    assert "Review history](sample_qc/README.md#evidence-and-history)" in body
    for old in ("unrelated.tsv", "sample_qc.tsv", "populations.tsv"):
        assert old not in body
    c.record.checks_available += 1
    fallback = render_body(c)
    assert "sample_metadata.tsv" in fallback and "unrelated.tsv" not in fallback


def test_merged_rejects_exchanged_members(tmp_path):
    c = merged_package(tmp_path)
    path = c.species.path / "sample_metadata.tsv"
    with path.open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    chosen = next(r for r in rows if r["default_cohort"] == "yes")
    excluded = next(r for r in rows if r["default_cohort"] == "no")
    chosen["default_cohort"] = "no"
    excluded["default_cohort"] = "yes"
    with path.open("w") as f:
        w = csv.DictWriter(f, delimiter="\t", fieldnames=list(chosen))
        w.writeheader()
        w.writerows(rows)
    with pytest.raises(PackageError, match="publication exclusions"):
        load_package(c.species.path)
