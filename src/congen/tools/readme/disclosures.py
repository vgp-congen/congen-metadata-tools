"""Shared QC disclosures for species reports."""

from .blocks import sample_qc, stats


def review(c):
    package = c.package
    credit = "AI review agents" + (f" ({package.model})" if package.model else "")
    status = sample_qc.review_phrase(c)
    note = package.review.note
    extra = f" {note}" if note and not package.review.accepted else ""
    return f"**Review status** · {credit} prepared sample selections and paper matches. {status}.{extra} [Review record](sample_qc/provenance.json)"


def caution():
    return "> [!CAUTION]\n> " + stats.DNA_QUALITY_CAUTION
