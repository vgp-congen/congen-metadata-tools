"""Pipeline and assembly citations: `references/tool_citations.yaml`.

Credit for the tools and the reference assembly is independent of any
species' sample review, so it lives in one hand-written file in the
metadata repository. Every entry ships `pending`; a human confirms it.

BioProject citations used to live beside this, in a review queue and a
settled record maintained by `congen citations`. That framework is gone:
which study generated a species' reads is now established in the species
review and published in its sample QC package (`sample_qc/publication.json`).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

TOOLS_FILE = Path("references") / "tool_citations.yaml"

TOOL_KEYS = ("snparcher", "gatk", "genomeark", "assembly")


@dataclass(frozen=True)
class ToolCitation:
    key: str
    name: str = ""
    status: str = "pending"
    doi: str = ""
    citation: str = ""
    url: str = ""

    @property
    def is_citable(self) -> bool:
        return self.status == "confirmed" and bool(self.citation or self.doi)


def parse_tool_citations(text: str, path: Path | None = None) -> dict[str, ToolCitation]:
    from congen.core.metadata.writers import load_yaml_roundtrip

    try:
        data = load_yaml_roundtrip(text) or {}
    except Exception:  # noqa: BLE001 - a broken file must not break rendering
        return {}
    out: dict[str, ToolCitation] = {}
    for key, value in (data.items() if hasattr(data, "items") else ()):
        if not hasattr(value, "get"):
            continue
        out[str(key)] = ToolCitation(
            key=str(key),
            name=str(value.get("name") or ""),
            status=str(value.get("status") or "pending"),
            doi=str(value.get("doi") or ""),
            citation=str(value.get("citation") or ""),
            url=str(value.get("url") or ""),
        )
    return out


def load_tool_citations(root: Path) -> dict[str, ToolCitation]:
    path = root / TOOLS_FILE
    try:
        return parse_tool_citations(path.read_text("utf-8"), path)
    except (FileNotFoundError, OSError):
        return {}
