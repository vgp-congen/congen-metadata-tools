"""``congen vgp-list`` — keep the committed VGP ordinal list extract current."""

from congen.core.tools import Tool
from congen.tools.vgp_list.cli import vgp_list

tool = Tool(
    name="vgp-list",
    summary="Refresh the committed extract of the VGP ordinal list",
    writes_metadata=True,
    needs_network=True,
    command=vgp_list,
)

__all__ = ["tool", "vgp_list"]
