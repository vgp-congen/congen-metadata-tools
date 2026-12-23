"""`references/tool_citations.yaml`: pipeline and assembly credit."""

from __future__ import annotations

from congen.core.metadata.tool_citations import load_tool_citations, parse_tool_citations


class TestToolCitations:
    def test_a_pending_entry_is_not_citable(self):
        tools = parse_tool_citations("snparcher:\n  name: snpArcher\n  status: pending\n")
        assert not tools["snparcher"].is_citable

    def test_a_confirmed_entry_with_a_doi_is_citable(self):
        tools = parse_tool_citations("gatk:\n  status: confirmed\n  doi: 10.1/gatk\n")
        assert tools["gatk"].is_citable

    def test_a_broken_file_reads_as_empty(self):
        assert parse_tool_citations("{{{not yaml") == {}

    def test_a_missing_file_reads_as_empty(self, tmp_path):
        assert load_tool_citations(tmp_path) == {}
