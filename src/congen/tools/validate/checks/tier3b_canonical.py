"""Tier 3b — reference canonicality.

Tier 3a (milestone 3) proves the published data is self-consistent with
whatever config.yaml declares. It cannot tell you the config declares the
wrong assembly. The VGP reference-genome list can: it is the authority on
which assembly a species should be called against.

An accession is right when it exactly matches one the merged VGP list
gives for the species: the ordinal list's main-haplotype or RefSeq
accession (clean), or the older congen list's (a note, `F025`). Anything
else is `F020`. `F021`, which policed GCA-versus-GCF form, is retired:
the ordinal list names both forms itself.
"""

from __future__ import annotations

from congen.core.findings import Finding, Location, Severity
from congen.core.metadata.vgp import ListSource, VgpEntry, slugify
from congen.tools.validate.context import CONFIG, NCBI, VGP, Context
from congen.tools.validate.registry import check


def _assembly_label(context: Context) -> str:
    """Describe the declared assembly, using NCBI when it is available."""
    info = context.ncbi_info
    if not info:
        return ""
    bits = [b for b in (info.assembly_name, info.assembly_level) if b]
    return f" ({', '.join(bits)})" if bits else ""


def _accepted(entry: VgpEntry) -> str:
    parts = []
    if entry.ordinal:
        parts.append(f"VGP ordinal list: {', '.join(sorted(entry.ordinal))}")
    if entry.legacy_accessions:
        parts.append(f"older congen list: {', '.join(sorted(entry.legacy_accessions))}")
    return "; ".join(parts)


@check(
    id="F020",
    tier="F",
    severity=Severity.ERROR,
    summary="reference.source is an accession a VGP list gives for the species",
    needs=(VGP, CONFIG),
)
def reference_is_a_vgp_accession(context: Context) -> list[Finding]:
    """The config names an accession neither VGP list accepts.

    Exact matches only: a different version of a listed accession, or the
    GCA/GCF counterpart of one the lists do not name, is still a mismatch.
    Accepting those would mean guessing which assembly the lists meant.
    """
    entry = context.vgp_entry
    declared = context.declared_accession
    if not entry or not declared or entry.source_of(declared):
        return []
    return [
        Finding(
            id="F020",
            severity=Severity.ERROR,
            subject=context.subject,
            message=(
                f"config declares {declared}{_assembly_label(context)}, which no VGP "
                f"list gives for {entry.scientific_name}"
            ),
            detail=f"accepted: {_accepted(entry)}",
            location=Location(context.config.path),
        )
    ]


@check(
    id="F025",
    tier="F",
    severity=Severity.INFO,
    summary="reference.source is on the VGP ordinal list, not only the older congen list",
    needs=(VGP, CONFIG),
)
def reference_is_on_the_ordinal_list(context: Context) -> list[Finding]:
    """Accepted, but only because the older congen list names it.

    Usually an assembly the ordinal list has since replaced with a newer
    one. The run is not wrong for having used it, so this is a note rather
    than a warning; it is recorded so the gap is visible.
    """
    entry = context.vgp_entry
    declared = context.declared_accession
    if not entry or entry.source_of(declared) is not ListSource.LEGACY:
        return []
    detail = (
        f"the ordinal list gives {', '.join(sorted(entry.ordinal))}"
        if entry.ordinal
        else f"{entry.scientific_name} is not on the ordinal list"
    )
    return [
        Finding(
            id="F025",
            severity=Severity.INFO,
            subject=context.subject,
            message=f"{declared} is on the older congen list but not the VGP ordinal list",
            detail=detail,
            location=Location(context.config.path),
        )
    ]


@check(
    id="F022",
    tier="F",
    severity=Severity.ERROR,
    summary="the species is in the VGP reference list",
    needs=(VGP,),
)
def species_is_in_the_vgp_list(context: Context) -> list[Finding]:
    """Every congen species is by definition a VGP species.

    An error rather than a warning, even though it fires on nothing
    today: all 79 species resolve. If it ever fires, either the list is
    stale or the species does not belong in the corpus, and both want
    attention rather than a line in the warnings.
    """
    if context.vgp_entry:
        return []
    assert context.vgp_list
    candidates = context.vgp_list.candidates_for_slug(context.species.slug)
    if candidates:
        names = ", ".join(f"{c.scientific_name} ({c.accession})" for c in candidates)
        return [
            Finding(
                id="F022",
                severity=Severity.ERROR,
                subject=context.subject,
                message=f"{context.species.slug} matches {len(candidates)} VGP entries",
                detail=names,
            )
        ]
    return [
        Finding(
            id="F022",
            severity=Severity.ERROR,
            subject=context.subject,
            message=f"{context.species.slug} has no entry in the VGP reference list",
        )
    ]


@check(
    id="F023",
    tier="F",
    severity=Severity.WARN,
    summary="the VGP species name agrees with the directory and reference.name",
    needs=(VGP, CONFIG),
)
def species_names_agree(context: Context) -> list[Finding]:
    entry = context.vgp_entry
    if not entry:
        return []

    out: list[Finding] = []
    # Any name either list uses: they disagree on a few (the ordinal list
    # has *Neogale vison* where the older one has *Neovison vison*).
    known = entry.slugs | entry.binomial_slugs
    actual = context.species.slug
    if actual not in known:
        out.append(
            Finding(
                id="F023",
                severity=Severity.WARN,
                subject=context.subject,
                message=(
                    f"directory {actual!r} does not match VGP name "
                    f"{entry.scientific_name!r}"
                ),
            )
        )

    name = context.species.reference.name
    if name:
        from congen.core.metadata.models import ACCESSION_RE

        if not ACCESSION_RE.match(name):  # R003 owns the accession case
            declared_slug = slugify(name.replace("_", " "))
            if declared_slug not in known:
                out.append(
                    Finding(
                        id="F023",
                        severity=Severity.WARN,
                        subject=context.subject,
                        message=(
                            f"reference.name {name!r} does not match VGP name "
                            f"{entry.scientific_name!r}"
                        ),
                        location=Location(context.config.path),
                    )
                )
    return out


@check(
    id="F024",
    tier="F",
    severity=Severity.WARN,
    summary="the assembly's NCBI taxid matches the VGP list",
    needs=(VGP, NCBI),
)
def taxid_matches_vgp(context: Context) -> list[Finding]:
    """The VGP list's `QID` column holds NCBI taxonomy IDs, not Wikidata QIDs."""
    entry = context.vgp_entry
    info = context.ncbi_info
    if not entry or not info or entry.ncbi_taxid is None or info.tax_id is None:
        return []
    if entry.ncbi_taxid == info.tax_id:
        return []
    return [
        Finding(
            id="F024",
            severity=Severity.WARN,
            subject=context.subject,
            message=(
                f"{info.accession} has NCBI taxid {info.tax_id} "
                f"({info.organism_name}), VGP list says {entry.ncbi_taxid}"
            ),
        )
    ]
