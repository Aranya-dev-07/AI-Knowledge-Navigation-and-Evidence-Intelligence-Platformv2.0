"""Standardized citation generation for retrieved evidence.

Formats evidence items into APA, MLA, IEEE, and BibTeX citations, with
graceful handling of missing metadata (authors, publication dates,
DOIs), citation validation, and reference list assembly.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

from core.system import get_logger

logger = get_logger("trustlens.engine")


# ----------------------------------------------------------------------
# Citable item protocol
# ----------------------------------------------------------------------


@runtime_checkable
class CitableItem(Protocol):
    """Structural protocol describing the minimum fields required to
    generate a citation.

    Satisfied by both ``RawEvidenceItem`` and ``ProcessedEvidence``
    without requiring a direct import/dependency on either module.
    """

    title: str
    authors: list[str]
    url: str | None
    doi: str | None
    published_at: str | None


# ----------------------------------------------------------------------
# Structured citation objects
# ----------------------------------------------------------------------


class CitationStyle(StrEnum):
    """Supported citation formatting styles."""

    APA = "apa"
    MLA = "mla"
    IEEE = "ieee"
    BIBTEX = "bibtex"


@dataclass
class Citation:
    """A structured, formatted citation for an evidence item.

    Attributes:
        style: The citation style used to format this citation.
        formatted: The fully formatted citation string.
        title: The source title used in the citation.
        authors: The author names used in the citation.
        url: The source URL, if included.
        doi: The source DOI, if included.
        year: The extracted publication year, if known.
        is_complete: Whether the citation was generated from complete
            metadata (title, at least one author, and a year).
    """

    style: CitationStyle
    formatted: str
    title: str
    authors: list[str]
    url: str | None
    doi: str | None
    year: str | None
    is_complete: bool

    def to_dict(self) -> dict[str, Any]:
        """Convert this citation into a plain dictionary.

        Returns:
            dict[str, Any]: A JSON-serializable representation of the
                citation.
        """
        return {
            "style": self.style.value,
            "formatted": self.formatted,
            "title": self.title,
            "authors": self.authors,
            "url": self.url,
            "doi": self.doi,
            "year": self.year,
            "is_complete": self.is_complete,
        }


# ----------------------------------------------------------------------
# Shared helpers
# ----------------------------------------------------------------------

_YEAR_PATTERN = re.compile(r"\b(1[5-9]\d{2}|20\d{2})\b")


def _extract_year(published_at: str | None) -> str | None:
    """Extract a four-digit year from a publication date string.

    Args:
        published_at: A publication date string in an arbitrary format
            (e.g. ``"2023-05-01"``, ``"2023"``), or ``None``.

    Returns:
        str | None: The extracted year, or ``None`` if unavailable.
    """
    if not published_at:
        return None

    match = _YEAR_PATTERN.search(published_at)
    return match.group(0) if match else None


def _safe_title(title: str | None) -> str:
    """Provide a graceful fallback for a missing title.

    Args:
        title: The raw title, possibly empty or ``None``.

    Returns:
        str: The trimmed title, or ``"Untitled source"`` if missing.
    """
    cleaned = (title or "").strip()
    return cleaned if cleaned else "Untitled source"


def _safe_authors(authors: list[str] | None) -> list[str]:
    """Provide a graceful fallback for missing author information.

    Args:
        authors: The raw list of author names, possibly empty or
            ``None``.

    Returns:
        list[str]: The non-empty, trimmed author names.
    """
    return [a.strip() for a in (authors or []) if a and a.strip()]


def format_doi(doi: str | None) -> str | None:
    """Format a DOI as a canonical, resolvable URL.

    Args:
        doi: The raw DOI string (with or without a leading
            "https://doi.org/" or "doi:" prefix), or ``None``.

    Returns:
        str | None: The canonical ``https://doi.org/...`` URL, or
            ``None`` if no DOI was provided.
    """
    if not doi:
        return None

    cleaned = doi.strip()
    cleaned = re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^doi:\s*", "", cleaned, flags=re.IGNORECASE)

    return f"https://doi.org/{cleaned}" if cleaned else None


def _bibtex_key(authors: list[str], year: str | None, title: str) -> str:
    """Generate a BibTeX citation key from author, year, and title.

    Args:
        authors: The list of author names.
        year: The publication year, if known.
        title: The source title.

    Returns:
        str: A compact, alphanumeric BibTeX key (e.g.
            ``"smith2023climate"``).
    """
    surname = "unknown"
    if authors:
        surname = authors[0].split()[-1].lower()
        surname = re.sub(r"[^a-z]", "", surname) or "unknown"

    first_word = "source"
    title_words = re.findall(r"[A-Za-z]+", title.lower())
    if title_words:
        first_word = title_words[0]

    return f"{surname}{year or 'nd'}{first_word}"


# ----------------------------------------------------------------------
# APA citation
# ----------------------------------------------------------------------


def _format_apa_authors(authors: list[str]) -> str:
    """Format author names in APA style (Last, F. M.).

    Args:
        authors: The list of author names, in "First Last" format.

    Returns:
        str: The APA-formatted author list, or an empty string if no
            authors are available.
    """
    if not authors:
        return ""

    def _apa_single(name: str) -> str:
        """Format a single author name as 'Last, F. M.'."""
        parts = name.split()
        if len(parts) < 2:
            return name
        last = parts[-1]
        initials = " ".join(f"{p[0]}." for p in parts[:-1] if p)
        return f"{last}, {initials}"

    formatted = [_apa_single(name) for name in authors]

    if len(formatted) == 1:
        return formatted[0]
    if len(formatted) <= 20:
        return ", & ".join([", ".join(formatted[:-1]), formatted[-1]])
    return ", ".join(formatted[:19]) + ", ... " + formatted[-1]


def format_apa(item: CitableItem) -> Citation:
    """Format an evidence item as an APA-style citation.

    Args:
        item: The evidence item to cite.

    Returns:
        Citation: The formatted APA citation.
    """
    title = _safe_title(item.title)
    authors = _safe_authors(item.authors)
    year = _extract_year(item.published_at)
    link = format_doi(item.doi) or item.url

    author_part = _format_apa_authors(authors) or "Unknown Author"
    year_part = f"({year})" if year else "(n.d.)"

    formatted = f"{author_part} {year_part}. {title}."
    if link:
        formatted += f" {link}"

    return Citation(
        style=CitationStyle.APA,
        formatted=formatted.strip(),
        title=title,
        authors=authors,
        url=item.url,
        doi=item.doi,
        year=year,
        is_complete=bool(authors and year),
    )


# ----------------------------------------------------------------------
# MLA citation
# ----------------------------------------------------------------------


def _format_mla_authors(authors: list[str]) -> str:
    """Format author names in MLA style (Last, First, et al.).

    Args:
        authors: The list of author names, in "First Last" format.

    Returns:
        str: The MLA-formatted author list, or an empty string if no
            authors are available.
    """
    if not authors:
        return ""

    def _reverse_name(name: str) -> str:
        """Reverse a single 'First Last' name into 'Last, First'."""
        parts = name.split()
        if len(parts) < 2:
            return name
        return f"{parts[-1]}, {' '.join(parts[:-1])}"

    if len(authors) == 1:
        return _reverse_name(authors[0])
    if len(authors) == 2:
        return f"{_reverse_name(authors[0])}, and {authors[1]}"
    return f"{_reverse_name(authors[0])}, et al."


def format_mla(item: CitableItem) -> Citation:
    """Format an evidence item as an MLA-style citation.

    Args:
        item: The evidence item to cite.

    Returns:
        Citation: The formatted MLA citation.
    """
    title = _safe_title(item.title)
    authors = _safe_authors(item.authors)
    year = _extract_year(item.published_at)
    link = format_doi(item.doi) or item.url

    author_part = _format_mla_authors(authors)
    pieces = [p for p in [author_part, f'"{title}."'] if p]
    formatted = " ".join(pieces)

    if year:
        formatted += f" {year}."
    if link:
        formatted += f" {link}."

    return Citation(
        style=CitationStyle.MLA,
        formatted=formatted.strip(),
        title=title,
        authors=authors,
        url=item.url,
        doi=item.doi,
        year=year,
        is_complete=bool(authors and year),
    )


# ----------------------------------------------------------------------
# IEEE citation
# ----------------------------------------------------------------------


def _format_ieee_authors(authors: list[str]) -> str:
    """Format author names in IEEE style (F. Last).

    Args:
        authors: The list of author names, in "First Last" format.

    Returns:
        str: The IEEE-formatted author list, or an empty string if no
            authors are available.
    """
    if not authors:
        return ""

    def _ieee_single(name: str) -> str:
        """Format a single author name as 'F. Last'."""
        parts = name.split()
        if len(parts) < 2:
            return name
        initials = " ".join(f"{p[0]}." for p in parts[:-1] if p)
        return f"{initials} {parts[-1]}"

    formatted = [_ieee_single(name) for name in authors]

    if len(formatted) <= 6:
        return ", ".join(formatted)
    return ", ".join(formatted[:6]) + ", et al."


def format_ieee(item: CitableItem, reference_number: int = 1) -> Citation:
    """Format an evidence item as an IEEE-style citation.

    Args:
        item: The evidence item to cite.
        reference_number: The numeric reference marker to prefix the
            citation with (e.g. ``[1]``). Defaults to 1.

    Returns:
        Citation: The formatted IEEE citation.
    """
    title = _safe_title(item.title)
    authors = _safe_authors(item.authors)
    year = _extract_year(item.published_at)
    link = format_doi(item.doi) or item.url

    author_part = _format_ieee_authors(authors)
    pieces = [p for p in [author_part, f'"{title},"'] if p]
    formatted = f"[{reference_number}] " + " ".join(pieces)

    if year:
        formatted += f" {year}."
    if link:
        formatted += f" [Online]. Available: {link}"

    return Citation(
        style=CitationStyle.IEEE,
        formatted=formatted.strip(),
        title=title,
        authors=authors,
        url=item.url,
        doi=item.doi,
        year=year,
        is_complete=bool(authors and year),
    )


# ----------------------------------------------------------------------
# BibTeX generation
# ----------------------------------------------------------------------


def generate_bibtex(item: CitableItem, entry_type: str = "misc") -> Citation:
    """Generate a BibTeX entry for an evidence item.

    Args:
        item: The evidence item to cite.
        entry_type: The BibTeX entry type (e.g. ``"article"``,
            ``"misc"``). Defaults to ``"misc"``.

    Returns:
        Citation: The formatted BibTeX entry.
    """
    title = _safe_title(item.title)
    authors = _safe_authors(item.authors)
    year = _extract_year(item.published_at)
    link = format_doi(item.doi) or item.url

    key = _bibtex_key(authors, year, title)

    fields: list[str] = [f'  title = {{{title}}}']

    if authors:
        fields.append(f'  author = {{{" and ".join(authors)}}}')
    if year:
        fields.append(f'  year = {{{year}}}')
    if item.doi:
        fields.append(f'  doi = {{{item.doi}}}')
    if link:
        fields.append(f'  url = {{{link}}}')

    body = ",\n".join(fields)
    formatted = f"@{entry_type}{{{key},\n{body}\n}}"

    return Citation(
        style=CitationStyle.BIBTEX,
        formatted=formatted,
        title=title,
        authors=authors,
        url=item.url,
        doi=item.doi,
        year=year,
        is_complete=bool(authors and year),
    )


# ----------------------------------------------------------------------
# Citation validation
# ----------------------------------------------------------------------


def validate_citation(citation: Citation) -> dict[str, Any]:
    """Validate a generated citation for completeness and usability.

    Args:
        citation: The citation to validate.

    Returns:
        dict[str, Any]: A dictionary with ``"is_valid"`` (whether the
            citation has at minimum a real title and a resolvable
            link), and ``"warnings"`` (a list of human-readable
            completeness issues, if any).
    """
    warnings: list[str] = []

    if citation.title == "Untitled source":
        warnings.append("Missing source title")
    if not citation.authors:
        warnings.append("Missing author information")
    if not citation.year:
        warnings.append("Missing publication year")
    if not citation.url and not citation.doi:
        warnings.append("Missing both URL and DOI")

    is_valid = citation.title != "Untitled source" and bool(citation.url or citation.doi)

    return {"is_valid": is_valid, "warnings": warnings}


# ----------------------------------------------------------------------
# Reference list generation
# ----------------------------------------------------------------------

_FORMATTERS = {
    CitationStyle.APA: format_apa,
    CitationStyle.MLA: format_mla,
    CitationStyle.BIBTEX: generate_bibtex,
}


def format_citation(item: CitableItem, style: CitationStyle) -> Citation:
    """Format a single evidence item using the given citation style.

    Args:
        item: The evidence item to cite.
        style: The citation style to use.

    Returns:
        Citation: The formatted citation.
    """
    if style == CitationStyle.IEEE:
        return format_ieee(item)
    return _FORMATTERS[style](item)


def generate_reference_list(
    items: list[CitableItem], style: CitationStyle = CitationStyle.APA
) -> list[Citation]:
    """Generate a formatted reference list for a collection of
    evidence items.

    Args:
        items: The evidence items to cite.
        style: The citation style to use for all entries. Defaults to
            ``CitationStyle.APA``.

    Returns:
        list[Citation]: The formatted citations, sorted alphabetically
            by title (APA/MLA/BibTeX convention) or, for IEEE, in the
            given input order with sequential reference numbers.
    """
    if style == CitationStyle.IEEE:
        citations = [format_ieee(item, reference_number=i + 1) for i, item in enumerate(items)]
    else:
        citations = [format_citation(item, style) for item in items]
        citations.sort(key=lambda c: c.title.lower())

    incomplete_count = sum(1 for c in citations if not c.is_complete)
    if incomplete_count:
        logger.warning(
            "Generated reference list with incomplete metadata | style=%s | incomplete=%s/%s",
            style.value,
            incomplete_count,
            len(citations),
        )

    return citations