"""Evidence retrieval from trusted knowledge sources.

Implements async search and lookup functions against Crossref,
Semantic Scholar, arXiv, and Wikipedia, normalizing their heterogeneous
responses into a single structured evidence representation, with
pagination, retries, timeout handling, aggregation, and duplicate
removal across sources.
"""

import asyncio
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from xml.etree import ElementTree

import httpx

from core.config import settings
from core.system import ExternalServiceError, get_logger

logger = get_logger("trustlens.engine")

_ARXIV_NAMESPACE = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
}


# ----------------------------------------------------------------------
# Structured evidence objects
# ----------------------------------------------------------------------


class EvidenceSourceType(StrEnum):
    """Repository or provider an evidence item was retrieved from."""

    CROSSREF = "crossref"
    SEMANTIC_SCHOLAR = "semantic_scholar"
    ARXIV = "arxiv"
    WIKIPEDIA = "wikipedia"


@dataclass
class RawEvidenceItem:
    """A normalized evidence item retrieved from an external source.

    Attributes:
        title: The title of the source document/article.
        authors: List of author names, if available.
        summary: An abstract, excerpt, or summary of the source.
        url: A canonical URL for the source, if available.
        doi: The source's DOI, if available.
        source_type: Which repository/provider this item came from.
        published_at: Publication date, if available.
        citation_count: Number of citations, if reported by the source.
        raw: The original, unnormalized response fragment for this
            item, for debugging/traceability.
    """

    title: str
    authors: list[str]
    summary: str
    url: str | None
    doi: str | None
    source_type: EvidenceSourceType
    published_at: str | None = None
    citation_count: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert this evidence item into a plain dictionary.

        Returns:
            dict[str, Any]: A JSON-serializable representation of the
                evidence item (excluding the raw source payload).
        """
        return {
            "title": self.title,
            "authors": self.authors,
            "summary": self.summary,
            "url": self.url,
            "doi": self.doi,
            "source_type": self.source_type.value,
            "published_at": self.published_at,
            "citation_count": self.citation_count,
        }


# ----------------------------------------------------------------------
# HTTP client with retries
# ----------------------------------------------------------------------


async def _request_with_retries(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    max_retries: int = settings.HTTP_MAX_RETRIES,
    backoff_seconds: float = settings.HTTP_RETRY_BACKOFF_SECONDS,
) -> httpx.Response:
    """Perform an HTTP request with retry and exponential backoff.

    Args:
        client: The active HTTPX async client.
        method: The HTTP method to use (e.g. ``"GET"``).
        url: The request URL.
        params: Optional query parameters.
        max_retries: Maximum number of retry attempts after the initial
            request. Defaults to ``settings.HTTP_MAX_RETRIES``.
        backoff_seconds: Base backoff duration between retries, in
            seconds. Defaults to ``settings.HTTP_RETRY_BACKOFF_SECONDS``.

    Returns:
        httpx.Response: The successful HTTP response.

    Raises:
        ExternalServiceError: If all retry attempts are exhausted
            without a successful response.
    """
    last_error: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            response = await client.request(method, url, params=params)
            response.raise_for_status()
            return response
        except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
            last_error = exc
            if attempt < max_retries:
                wait_time = backoff_seconds * (2**attempt)
                logger.warning(
                    "Request failed, retrying | url=%s | attempt=%s | wait=%ss | error=%s",
                    url,
                    attempt + 1,
                    wait_time,
                    exc,
                )
                await asyncio.sleep(wait_time)

    raise ExternalServiceError(
        f"Request to {url} failed after {max_retries + 1} attempts",
        details={"url": url, "error": str(last_error)},
    )


def _build_client() -> httpx.AsyncClient:
    """Build an HTTPX async client configured with standard timeout
    and headers.

    Returns:
        httpx.AsyncClient: A configured async HTTP client.
    """
    return httpx.AsyncClient(
        timeout=settings.HTTP_TIMEOUT_SECONDS,
        headers={"User-Agent": settings.HTTP_USER_AGENT},
    )


# ----------------------------------------------------------------------
# Crossref — academic paper search & DOI lookup
# ----------------------------------------------------------------------


async def search_crossref(
    query: str, limit: int = 10, offset: int = 0
) -> list[RawEvidenceItem]:
    """Search Crossref for academic works matching a query.

    Args:
        query: The search query text.
        limit: Maximum number of results to return per page. Defaults
            to 10.
        offset: Number of results to skip, for pagination. Defaults to
            0.

    Returns:
        list[RawEvidenceItem]: Normalized evidence items from Crossref.

    Raises:
        ExternalServiceError: If the request fails after retries.
    """
    params: dict[str, Any] = {"query": query, "rows": limit, "offset": offset}
    if settings.CROSSREF_MAILTO:
        params["mailto"] = settings.CROSSREF_MAILTO

    async with _build_client() as client:
        response = await _request_with_retries(
            client, "GET", f"{settings.CROSSREF_API_BASE_URL}/works", params=params
        )

    payload = response.json()
    items = payload.get("message", {}).get("items", [])

    return [_normalize_crossref_item(item) for item in items]


async def lookup_doi(doi: str) -> RawEvidenceItem | None:
    """Look up a single work on Crossref by its DOI.

    Args:
        doi: The DOI to look up (e.g. ``"10.1000/xyz123"``).

    Returns:
        RawEvidenceItem | None: The normalized evidence item, or
            ``None`` if the DOI could not be found.

    Raises:
        ExternalServiceError: If the request fails after retries for
            reasons other than a 404 (not found).
    """
    async with _build_client() as client:
        try:
            response = await _request_with_retries(
                client, "GET", f"{settings.CROSSREF_API_BASE_URL}/works/{doi}"
            )
        except ExternalServiceError as exc:
            if "404" in str(exc.details.get("error", "")):
                return None
            raise

    payload = response.json()
    item = payload.get("message")

    return _normalize_crossref_item(item) if item else None


def _normalize_crossref_item(item: dict[str, Any]) -> RawEvidenceItem:
    """Normalize a single Crossref work item into a ``RawEvidenceItem``.

    Args:
        item: A raw Crossref "work" object.

    Returns:
        RawEvidenceItem: The normalized evidence item.
    """
    title_list = item.get("title") or []
    title = title_list[0] if title_list else "Untitled"

    authors = [
        " ".join(filter(None, [author.get("given"), author.get("family")]))
        for author in item.get("author", [])
    ]

    doi = item.get("DOI")
    url = item.get("URL") or (f"https://doi.org/{doi}" if doi else None)

    published_parts = (
        item.get("published-print", item.get("published-online", {})).get("date-parts", [[]])
    )
    published_at = "-".join(str(part) for part in published_parts[0]) if published_parts and published_parts[0] else None

    return RawEvidenceItem(
        title=title,
        authors=[a for a in authors if a],
        summary=item.get("abstract", "") or "",
        url=url,
        doi=doi,
        source_type=EvidenceSourceType.CROSSREF,
        published_at=published_at,
        citation_count=item.get("is-referenced-by-count"),
        raw=item,
    )


# ----------------------------------------------------------------------
# Semantic Scholar — academic paper search
# ----------------------------------------------------------------------


async def search_semantic_scholar(
    query: str, limit: int = 10, offset: int = 0
) -> list[RawEvidenceItem]:
    """Search Semantic Scholar for academic papers matching a query.

    Args:
        query: The search query text.
        limit: Maximum number of results to return per page. Defaults
            to 10.
        offset: Number of results to skip, for pagination. Defaults to
            0.

    Returns:
        list[RawEvidenceItem]: Normalized evidence items from Semantic
            Scholar.

    Raises:
        ExternalServiceError: If the request fails after retries.
    """
    params: dict[str, Any] = {
        "query": query,
        "limit": limit,
        "offset": offset,
        "fields": "title,abstract,authors,url,externalIds,year,citationCount",
    }
    headers: dict[str, str] = {}
    if settings.SEMANTIC_SCHOLAR_API_KEY:
        headers["x-api-key"] = settings.SEMANTIC_SCHOLAR_API_KEY

    async with _build_client() as client:
        client.headers.update(headers)
        response = await _request_with_retries(
            client,
            "GET",
            f"{settings.SEMANTIC_SCHOLAR_API_BASE_URL}/paper/search",
            params=params,
        )

    payload = response.json()
    items = payload.get("data", [])

    return [_normalize_semantic_scholar_item(item) for item in items]


def _normalize_semantic_scholar_item(item: dict[str, Any]) -> RawEvidenceItem:
    """Normalize a single Semantic Scholar paper item into a
    ``RawEvidenceItem``.

    Args:
        item: A raw Semantic Scholar paper object.

    Returns:
        RawEvidenceItem: The normalized evidence item.
    """
    external_ids = item.get("externalIds") or {}
    doi = external_ids.get("DOI")

    return RawEvidenceItem(
        title=item.get("title") or "Untitled",
        authors=[author.get("name", "") for author in item.get("authors", [])],
        summary=item.get("abstract") or "",
        url=item.get("url"),
        doi=doi,
        source_type=EvidenceSourceType.SEMANTIC_SCHOLAR,
        published_at=str(item.get("year")) if item.get("year") else None,
        citation_count=item.get("citationCount"),
        raw=item,
    )


# ----------------------------------------------------------------------
# arXiv — preprint search
# ----------------------------------------------------------------------


async def search_arxiv(query: str, limit: int = 10, offset: int = 0) -> list[RawEvidenceItem]:
    """Search arXiv for preprints matching a query.

    Args:
        query: The search query text.
        limit: Maximum number of results to return per page. Defaults
            to 10.
        offset: Number of results to skip, for pagination. Defaults to
            0.

    Returns:
        list[RawEvidenceItem]: Normalized evidence items from arXiv.

    Raises:
        ExternalServiceError: If the request fails after retries.
    """
    params = {
        "search_query": f"all:{query}",
        "start": offset,
        "max_results": limit,
    }

    async with _build_client() as client:
        response = await _request_with_retries(
            client, "GET", settings.ARXIV_API_BASE_URL, params=params
        )

    return _parse_arxiv_feed(response.text)


def _parse_arxiv_feed(xml_text: str) -> list[RawEvidenceItem]:
    """Parse an arXiv Atom XML feed into normalized evidence items.

    Args:
        xml_text: The raw Atom XML response body from arXiv.

    Returns:
        list[RawEvidenceItem]: The normalized evidence items found in
            the feed.
    """
    root = ElementTree.fromstring(xml_text)
    entries = root.findall("atom:entry", _ARXIV_NAMESPACE)

    items: list[RawEvidenceItem] = []
    for entry in entries:
        title = _xml_text(entry, "atom:title")
        summary = _xml_text(entry, "atom:summary")
        published = _xml_text(entry, "atom:published")
        url = _xml_text(entry, "atom:id")
        doi = _xml_text(entry, "arxiv:doi")

        authors = [
            _xml_text(author, "atom:name")
            for author in entry.findall("atom:author", _ARXIV_NAMESPACE)
        ]

        items.append(
            RawEvidenceItem(
                title=(title or "Untitled").strip(),
                authors=[a.strip() for a in authors if a],
                summary=(summary or "").strip(),
                url=url,
                doi=doi,
                source_type=EvidenceSourceType.ARXIV,
                published_at=published.split("T")[0] if published else None,
                citation_count=None,
                raw={"title": title, "url": url},
            )
        )

    return items


def _xml_text(element: ElementTree.Element, path: str) -> str | None:
    """Safely extract the text content of a child XML element.

    Args:
        element: The parent XML element to search within.
        path: The namespaced element path to find.

    Returns:
        str | None: The text content of the found element, or ``None``
            if the element is absent.
    """
    found = element.find(path, _ARXIV_NAMESPACE)
    return found.text if found is not None else None


# ----------------------------------------------------------------------
# Wikipedia — encyclopedia search
# ----------------------------------------------------------------------


async def search_wikipedia(query: str, limit: int = 10, offset: int = 0) -> list[RawEvidenceItem]:
    """Search Wikipedia for articles matching a query.

    Args:
        query: The search query text.
        limit: Maximum number of results to return per page. Defaults
            to 10.
        offset: Number of results to skip, for pagination. Defaults to
            0.

    Returns:
        list[RawEvidenceItem]: Normalized evidence items from
            Wikipedia.

    Raises:
        ExternalServiceError: If the request fails after retries.
    """
    params = {
        "action": "query",
        "list": "search",
        "srsearch": query,
        "srlimit": limit,
        "sroffset": offset,
        "format": "json",
    }

    async with _build_client() as client:
        response = await _request_with_retries(
            client, "GET", settings.WIKIPEDIA_API_BASE_URL, params=params
        )

    payload = response.json()
    results = payload.get("query", {}).get("search", [])

    return [_normalize_wikipedia_item(item) for item in results]


def _normalize_wikipedia_item(item: dict[str, Any]) -> RawEvidenceItem:
    """Normalize a single Wikipedia search result into a
    ``RawEvidenceItem``.

    Args:
        item: A raw Wikipedia search result object.

    Returns:
        RawEvidenceItem: The normalized evidence item.
    """
    title = item.get("title", "Untitled")
    snippet = re.sub(r"<[^>]+>", "", item.get("snippet", ""))
    page_url = f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"

    timestamp = item.get("timestamp")
    published_at = timestamp.split("T")[0] if timestamp else None

    return RawEvidenceItem(
        title=title,
        authors=[],
        summary=snippet,
        url=page_url,
        doi=None,
        source_type=EvidenceSourceType.WIKIPEDIA,
        published_at=published_at,
        citation_count=None,
        raw=item,
    )


# ----------------------------------------------------------------------
# Evidence aggregation
# ----------------------------------------------------------------------


async def aggregate_evidence(
    query: str,
    limit_per_source: int = 5,
    sources: tuple[EvidenceSourceType, ...] = (
        EvidenceSourceType.CROSSREF,
        EvidenceSourceType.SEMANTIC_SCHOLAR,
        EvidenceSourceType.ARXIV,
        EvidenceSourceType.WIKIPEDIA,
    ),
) -> list[RawEvidenceItem]:
    """Search multiple evidence sources concurrently and aggregate the
    deduplicated results.

    Individual source failures are logged and excluded from the
    aggregate rather than aborting the entire search.

    Args:
        query: The search query text.
        limit_per_source: Maximum number of results to request from
            each source. Defaults to 5.
        sources: Which evidence sources to query. Defaults to all
            supported sources.

    Returns:
        list[RawEvidenceItem]: The combined, deduplicated evidence
            items from all successfully queried sources.
    """
    source_functions = {
        EvidenceSourceType.CROSSREF: search_crossref,
        EvidenceSourceType.SEMANTIC_SCHOLAR: search_semantic_scholar,
        EvidenceSourceType.ARXIV: search_arxiv,
        EvidenceSourceType.WIKIPEDIA: search_wikipedia,
    }

    async def _safe_search(source: EvidenceSourceType) -> list[RawEvidenceItem]:
        """Run a single source search, returning an empty list on
        failure.

        Args:
            source: The evidence source to query.

        Returns:
            list[RawEvidenceItem]: The results from the source, or an
                empty list if the search failed.
        """
        try:
            return await source_functions[source](query, limit=limit_per_source)
        except ExternalServiceError as exc:
            logger.error("Evidence source failed | source=%s | error=%s", source.value, exc.message)
            return []

    results_per_source = await asyncio.gather(*(_safe_search(source) for source in sources))

    combined = [item for source_results in results_per_source for item in source_results]

    return deduplicate_evidence(combined)


# ----------------------------------------------------------------------
# Source normalization & duplicate removal
# ----------------------------------------------------------------------


def _normalize_title(title: str) -> str:
    """Normalize a title for duplicate-detection comparisons.

    Args:
        title: The raw title text.

    Returns:
        str: A lower-cased title with punctuation and extra whitespace
            removed.
    """
    lowered = title.lower().strip()
    stripped = re.sub(r"[^\w\s]", "", lowered)
    return re.sub(r"\s+", " ", stripped)


def deduplicate_evidence(items: list[RawEvidenceItem]) -> list[RawEvidenceItem]:
    """Remove duplicate evidence items across sources.

    Deduplicates primarily by normalized DOI, falling back to
    normalized title when a DOI is unavailable. The first occurrence of
    each unique item is kept.

    Args:
        items: The combined list of evidence items to deduplicate.

    Returns:
        list[RawEvidenceItem]: The deduplicated list, preserving the
            original relative order of first occurrences.
    """
    seen_keys: set[str] = set()
    unique_items: list[RawEvidenceItem] = []

    for item in items:
        key = f"doi:{item.doi.lower()}" if item.doi else f"title:{_normalize_title(item.title)}"

        if key in seen_keys:
            continue

        seen_keys.add(key)
        unique_items.append(item)

    return unique_items


def sort_evidence_by_relevance(
    items: list[RawEvidenceItem], query: str
) -> list[RawEvidenceItem]:
    """Sort evidence items with a simple relevance heuristic.

    Prioritizes items whose title contains query terms, then falls back
    to citation count as a secondary signal.

    Args:
        items: The evidence items to sort.
        query: The original search query, used to score title matches.

    Returns:
        list[RawEvidenceItem]: The sorted evidence items, most relevant
            first.
    """
    query_terms = {term.lower() for term in query.split() if term}

    def _relevance_score(item: RawEvidenceItem) -> tuple[int, int]:
        """Compute a relevance sort key for a single evidence item.

        Args:
            item: The evidence item to score.

        Returns:
            tuple[int, int]: A tuple of (title term matches, citation
                count), used for descending sort.
        """
        title_terms = set(_normalize_title(item.title).split())
        term_matches = len(query_terms & title_terms)
        return term_matches, item.citation_count or 0

    return sorted(items, key=_relevance_score, reverse=True)