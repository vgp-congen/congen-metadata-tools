"""The validate tool's check registry."""

from __future__ import annotations

from congen.core.findings import CheckRegistry, Finding, Location, Severity

registry = CheckRegistry()

#: Withdrawn IDs, never to be reused. All five described a *state* rather
#: than a defect and now live in the report's status block instead:
#:
#: * ``G002`` data found under the GCA/GCF counterpart -> status.accession
#: * ``G003`` nothing published yet                    -> state: absent
#: * ``G015`` missing subdirectories                   -> status.missing
#: * ``G016`` filtered.vcf.gz present                  -> optional artifact
#: * ``R021`` no README.txt                            -> optional artifact
#:
#: ``P004`` and ``P005`` were the postprocess drift checks, dropped once
#: it was clear ``filtered.vcf.gz`` says nothing about the config.
#:
#: ``F007``, ``F010`` and ``P010`` were withdrawn for a different reason:
#: **a validation finding must name something that can be fixed.**
#: ``P010`` stamped the pipeline versions, which is inventory with no
#: remedy; ``F010`` said a check could not run, which is what SKIPPED
#: already expresses; ``F007`` became reachable only alongside an ``F022``
#: error. Inventory belongs to the readme generator, not here.
#:
#: ``G017`` and ``G018`` compared the repo ``README.txt`` with GenomeArk's
#: copy. Only the repo copy matters — it is the bioproject list — so they
#: were replaced by ``R022`` (the repo copy exists) and by ``E002``/``E003``
#: becoming errors (it is correct).
#:
#: ``F021`` (GCF declared where the list has GCA) stopped meaning anything
#: once the VGP ordinal list was adopted: both of its accession columns are
#: accepted outright. ``F020`` now owns every accession mismatch and
#: ``F025`` the legacy-list case.
registry.retire(
    "G002", "G003", "G015", "G016", "R021", "P004", "P005", "F007", "F010", "P010",
    "G017", "G018", "F021",
)

check = registry.register

__all__ = ["Finding", "Location", "Severity", "check", "registry"]
