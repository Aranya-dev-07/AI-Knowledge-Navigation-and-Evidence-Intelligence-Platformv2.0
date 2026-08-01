"""Reusable, generic helper utilities.

Provides small, dependency-light helper functions shared across the
backend: UUID generation, timestamp/datetime formatting, filename and
file path helpers, hashing, JSON serialization, pagination, and
standardized response formatting. Contains no business logic.
"""

import hashlib
import json
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any, TypeVar

T = TypeVar("T")


# ----------------------------------------------------------------------
# UUID generation
# ----------------------------------------------------------------------


def generate_uuid() -> uuid.UUID:
    """Generate a new random UUID (version 4).

    Returns:
        uuid.UUID: A newly generated UUID.
    """
    return uuid.uuid4()


def generate_uuid_str() -> str:
    """Generate a new random UUID (version 4) as a string.

    Returns:
        str: The canonical string representation of a new UUID.
    """
    return str(uuid.uuid4())


def generate_short_id(length: int = 8) -> str:
    """Generate a short, URL-safe identifier derived from a UUID.

    Args:
        length: Desired length of the returned identifier. Defaults to
            8 characters.

    Returns:
        str: A short alphanumeric identifier.
    """
    return uuid.uuid4().hex[:length]


# ----------------------------------------------------------------------
# Timestamp helpers
# ----------------------------------------------------------------------


def utc_now() -> datetime:
    """Get the current UTC datetime.

    Returns:
        datetime: The current timezone-aware datetime in UTC.
    """
    return datetime.now(timezone.utc)


def utc_timestamp() -> float:
    """Get the current UTC time as a Unix timestamp.

    Returns:
        float: Seconds since the Unix epoch.
    """
    return utc_now().timestamp()


def utc_timestamp_ms() -> int:
    """Get the current UTC time as a Unix timestamp in milliseconds.

    Returns:
        int: Milliseconds since the Unix epoch.
    """
    return int(utc_timestamp() * 1000)


# ----------------------------------------------------------------------
# Datetime formatting
# ----------------------------------------------------------------------


def format_datetime(value: datetime, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """Format a datetime using a given strftime pattern.

    Args:
        value: The datetime to format.
        fmt: The strftime format string. Defaults to
            ``"%Y-%m-%d %H:%M:%S"``.

    Returns:
        str: The formatted datetime string.
    """
    return value.strftime(fmt)


def to_iso8601(value: datetime) -> str:
    """Convert a datetime to an ISO 8601 formatted string.

    Args:
        value: The datetime to convert. Naive datetimes are assumed to
            be UTC.

    Returns:
        str: The ISO 8601 representation of the datetime.
    """
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def from_iso8601(value: str) -> datetime:
    """Parse an ISO 8601 formatted string into a datetime.

    Args:
        value: The ISO 8601 string to parse.

    Returns:
        datetime: The parsed, timezone-aware datetime.

    Raises:
        ValueError: If the string is not a valid ISO 8601 datetime.
    """
    return datetime.fromisoformat(value)


# ----------------------------------------------------------------------
# Filename sanitization
# ----------------------------------------------------------------------


def sanitize_filename(filename: str, replacement: str = "_") -> str:
    """Sanitize a filename by stripping path components and unsafe
    characters.

    Args:
        filename: The raw filename to sanitize.
        replacement: Character used to replace disallowed characters.
            Defaults to ``"_"``.

    Returns:
        str: A filesystem-safe filename.
    """
    base = filename.strip().replace("\\", "/").split("/")[-1]
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]", replacement, base)
    return cleaned or "unnamed_file"


def unique_filename(original_filename: str) -> str:
    """Generate a unique filename that preserves the original extension.

    Args:
        original_filename: The original uploaded filename.

    Returns:
        str: A unique filename in the form
            ``"<uuid><original_extension>"``.
    """
    safe_name = sanitize_filename(original_filename)
    _, extension = os.path.splitext(safe_name)
    return f"{generate_uuid_str()}{extension.lower()}"


# ----------------------------------------------------------------------
# Safe file path generation
# ----------------------------------------------------------------------


def build_safe_path(base_dir: str, filename: str) -> str:
    """Build a filesystem path confined to a base directory.

    Prevents directory traversal by sanitizing the filename and
    resolving the final path relative to ``base_dir``.

    Args:
        base_dir: The trusted base directory the file must reside in.
        filename: The (possibly unsafe) filename to join with the base
            directory.

    Returns:
        str: An absolute, normalized path guaranteed to reside within
            ``base_dir``.

    Raises:
        ValueError: If the resolved path would escape ``base_dir``.
    """
    safe_name = sanitize_filename(filename)
    base_abs = os.path.abspath(base_dir)
    candidate_abs = os.path.abspath(os.path.join(base_abs, safe_name))

    if not candidate_abs.startswith(base_abs + os.sep) and candidate_abs != base_abs:
        raise ValueError("Resolved path escapes the base directory")

    return candidate_abs


def ensure_directory(path: str) -> str:
    """Ensure a directory exists, creating it (and parents) if needed.

    Args:
        path: The directory path to ensure exists.

    Returns:
        str: The same path, guaranteed to exist as a directory.
    """
    os.makedirs(path, exist_ok=True)
    return path


# ----------------------------------------------------------------------
# Hash generation
# ----------------------------------------------------------------------


def generate_sha256(value: str | bytes) -> str:
    """Generate a SHA-256 hex digest for a string or bytes value.

    Args:
        value: The input to hash, either a string (UTF-8 encoded) or
            raw bytes.

    Returns:
        str: The hexadecimal SHA-256 digest.
    """
    data = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.sha256(data).hexdigest()


def generate_md5(value: str | bytes) -> str:
    """Generate an MD5 hex digest for a string or bytes value.

    Intended for non-security purposes such as cache keys or basic
    content fingerprinting, not for cryptographic use.

    Args:
        value: The input to hash, either a string (UTF-8 encoded) or
            raw bytes.

    Returns:
        str: The hexadecimal MD5 digest.
    """
    data = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.md5(data).hexdigest()


def generate_file_hash(file_path: str, chunk_size: int = 8192) -> str:
    """Generate a SHA-256 hex digest for the contents of a file.

    Args:
        file_path: Path to the file to hash.
        chunk_size: Number of bytes to read per chunk. Defaults to 8192.

    Returns:
        str: The hexadecimal SHA-256 digest of the file's contents.

    Raises:
        OSError: If the file cannot be opened or read.
    """
    hasher = hashlib.sha256()
    with open(file_path, "rb") as file_obj:
        for chunk in iter(lambda: file_obj.read(chunk_size), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


# ----------------------------------------------------------------------
# JSON serialization helpers
# ----------------------------------------------------------------------


def _json_default(value: Any) -> Any:
    """Provide default JSON serialization for common non-native types.

    Args:
        value: The object being serialized.

    Returns:
        Any: A JSON-serializable representation of the value.

    Raises:
        TypeError: If the value type is not supported.
    """
    if isinstance(value, datetime):
        return to_iso8601(value)
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (set, frozenset)):
        return list(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def to_json(data: Any, indent: int | None = None) -> str:
    """Serialize a Python object to a JSON string.

    Supports common non-native types such as ``datetime`` and ``UUID``.

    Args:
        data: The object to serialize.
        indent: Optional indentation level for pretty-printing.

    Returns:
        str: The JSON-encoded string.
    """
    return json.dumps(data, default=_json_default, indent=indent, ensure_ascii=False)


def from_json(payload: str) -> Any:
    """Deserialize a JSON string into a Python object.

    Args:
        payload: The JSON-encoded string to parse.

    Returns:
        Any: The deserialized Python object.

    Raises:
        json.JSONDecodeError: If the payload is not valid JSON.
    """
    return json.loads(payload)


# ----------------------------------------------------------------------
# Pagination helper
# ----------------------------------------------------------------------


def paginate(items: list[T], limit: int, offset: int) -> dict[str, Any]:
    """Slice a list of items into a single page and build pagination
    metadata.

    Args:
        items: The full collection of items to paginate.
        limit: Maximum number of items to include in the page.
        offset: Number of items to skip before the page starts.

    Returns:
        dict[str, Any]: A dictionary with ``"items"`` (the current page)
            and ``"meta"`` (pagination metadata: ``limit``, ``offset``,
            ``total``, and ``has_more``).
    """
    total = len(items)
    page = items[offset : offset + limit]
    has_more = offset + limit < total

    return {
        "items": page,
        "meta": {
            "limit": limit,
            "offset": offset,
            "total": total,
            "has_more": has_more,
        },
    }


def compute_total_pages(total: int, limit: int) -> int:
    """Compute the total number of pages for a given item count and
    page size.

    Args:
        total: Total number of items.
        limit: Number of items per page.

    Returns:
        int: The total number of pages, at least 1 if ``total`` is 0.
    """
    if limit <= 0:
        return 0
    return max(1, -(-total // limit))  # ceiling division


# ----------------------------------------------------------------------
# Response formatting helper
# ----------------------------------------------------------------------


def format_response(
    data: Any = None,
    message: str = "Request completed successfully",
    success: bool = True,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a standardized response dictionary.

    Args:
        data: The primary response payload.
        message: A human-readable summary of the outcome.
        success: Whether the operation succeeded.
        meta: Optional metadata (e.g. pagination info).

    Returns:
        dict[str, Any]: A standardized response envelope.
    """
    return {
        "success": success,
        "message": message,
        "data": data,
        "meta": meta or {},
        "timestamp": to_iso8601(utc_now()),
    }


# ----------------------------------------------------------------------
# General utility functions
# ----------------------------------------------------------------------


def chunk_list(items: list[T], size: int) -> list[list[T]]:
    """Split a list into consecutive chunks of a given size.

    Args:
        items: The list to split into chunks.
        size: Maximum size of each chunk.

    Returns:
        list[list[T]]: A list of chunks, each with at most ``size``
            items.

    Raises:
        ValueError: If ``size`` is not a positive integer.
    """
    if size <= 0:
        raise ValueError("size must be a positive integer")
    return [items[i : i + size] for i in range(0, len(items), size)]


def truncate_text(text: str, max_length: int, suffix: str = "...") -> str:
    """Truncate text to a maximum length, appending a suffix if cut.

    Args:
        text: The text to truncate.
        max_length: Maximum allowed length of the result, including the
            suffix.
        suffix: String appended when truncation occurs. Defaults to
            ``"..."``.

    Returns:
        str: The original text if within ``max_length``, otherwise a
            truncated version ending in ``suffix``.
    """
    if len(text) <= max_length:
        return text
    cutoff = max(0, max_length - len(suffix))
    return text[:cutoff].rstrip() + suffix


def slugify(value: str) -> str:
    """Convert a string into a URL-friendly slug.

    Args:
        value: The input string to slugify.

    Returns:
        str: A lower-cased, hyphen-separated slug.
    """
    normalized = re.sub(r"[^a-zA-Z0-9\s-]", "", value).strip().lower()
    return re.sub(r"[\s_-]+", "-", normalized).strip("-")


def deep_merge_dicts(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge two dictionaries, with ``override`` taking
    precedence.

    Args:
        base: The base dictionary.
        override: The dictionary whose values take precedence on
            conflicts.

    Returns:
        dict[str, Any]: A new, merged dictionary. Neither input is
            mutated.
    """
    result = dict(base)
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge_dicts(result[key], value)
        else:
            result[key] = value
    return result