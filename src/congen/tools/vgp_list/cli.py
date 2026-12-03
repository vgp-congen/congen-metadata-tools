"""``congen vgp-list``: summarize, or refresh, the VGP reference lists.

Without flags it is offline: it reports how the corpus matches the two
lists. ``--refresh`` downloads the official ordinal Google Sheet and
rewrites ``references/vgp_ordinal_list.csv`` from it. That is the only
network access, and the only write.

The extract is committed rather than fetched at validation time, so a
verdict changes only when the repo does, and an edit to the sheet shows up
as a reviewable diff.
"""

from __future__ import annotations

import sys
from pathlib import Path

import click

from congen.core import http
from congen.core.metadata.discovery import MetadataRootNotFound, SpeciesRepo
from congen.core.metadata.vgp import (
    ORDINAL_RELATIVE_PATH,
    ORDINAL_SHEET_URL,
    ListSource,
    extract_ordinal_sheet,
    load_vgp_lists,
)
from congen.core.metadata.writers import write_if_changed

EXIT_OK = 0
EXIT_PROBLEM = 1
EXIT_MISUSE = 2


@click.command("vgp-list")
@click.option(
    "--metadata-root",
    type=click.Path(path_type=Path, file_okay=False),
    help="congen-metadata checkout (default: discovered, or $CONGEN_METADATA_ROOT).",
)
@click.option(
    "--refresh",
    is_flag=True,
    help="Network: download the ordinal sheet and rewrite the committed extract.",
)
@click.option("--url", default=ORDINAL_SHEET_URL, show_default=False, help="Sheet CSV export URL.")
def vgp_list(metadata_root: Path | None, refresh: bool, url: str) -> None:
    """Summarize how species match the VGP lists, or refresh the ordinal extract."""
    try:
        repo = SpeciesRepo(metadata_root) if metadata_root else SpeciesRepo.discover()
    except (MetadataRootNotFound, FileNotFoundError, ValueError) as exc:
        click.echo(f"{exc}", err=True)
        sys.exit(EXIT_MISUSE)

    if refresh:
        try:
            sheet = http.get_text(url)
            extract = extract_ordinal_sheet(sheet)
        except Exception as exc:  # noqa: BLE001 - reported, then exit
            click.echo(f"could not refresh the ordinal list: {exc}", err=True)
            sys.exit(EXIT_PROBLEM)
        target = repo.root / ORDINAL_RELATIVE_PATH
        changed = write_if_changed(target, extract)
        rows = extract.count("\n") - 1
        click.echo(f"{'wrote' if changed else 'unchanged'}: {target} ({rows} species)")

    merged = load_vgp_lists(repo.root)
    for issue in merged.issues:
        click.echo(f"warning: {issue.message}", err=True)

    counts = {ListSource.ORDINAL: 0, ListSource.LEGACY: 0, None: 0}
    unmatched: list[str] = []
    legacy_only: list[str] = []
    for species in repo.iter_species():
        entry = merged.by_slug(species.slug)
        source = entry.source_of(species.reference.accession) if entry else None
        counts[source] += 1
        if source is ListSource.LEGACY:
            legacy_only.append(f"{species.key} ({species.reference.source})")
        elif source is None:
            unmatched.append(f"{species.key} ({species.reference.source})")

    click.echo(
        f"{len(merged)} VGP species; corpus accessions: "
        f"{counts[ListSource.ORDINAL]} on the ordinal list, "
        f"{counts[ListSource.LEGACY]} only on the older congen list, "
        f"{counts[None]} on neither"
    )
    for line in legacy_only:
        click.echo(f"  older list only: {line}")
    for line in unmatched:
        click.echo(f"  neither: {line}")
    sys.exit(EXIT_OK)
