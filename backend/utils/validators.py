"""Reusable validation utilities.

Provides standalone validation functions for common input types
(emails, usernames, passwords, URLs, UUIDs, files, and MIME types)
along with basic input sanitization helpers. Each validator raises a
``ValidationError`` with a descriptive message on failure.
"""

import html
import re
from uuid import UUID

from utils.constants import (
    MAX_PASSWORD_LENGTH,
    MAX_UPLOAD_SIZE_MB,
    MAX_USERNAME_LENGTH,
    MIN_PASSWORD_LENGTH,
    MIN_USERNAME_LENGTH,
    SUPPORTED_FILE_EXTENSIONS,
    SupportedMimeType,
)


class ValidationError(Exception):
    """Raised when an input value fails validation.

    Attributes:
        field: The name of the field or value being validated.
        message: A human-readable description of the failure.
    """

    def __init__(self, field: str, message: str) -> None:
        """Initialize the exception.

        Args:
            field: The name of the field or value being validated.
            message: A human-readable description of the failure.
        """
        self.field = field
        self.message = message
        super().__init__(f"{field}: {message}")


# ----------------------------------------------------------------------
# Email validation
# ----------------------------------------------------------------------

_EMAIL_PATTERN = re.compile(
    r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+(\.[a-zA-Z0-9-]+)*\.[a-zA-Z]{2,}$"
)


def validate_email(email: str) -> str:
    """Validate an email address's format.

    Args:
        email: The email address to validate.

    Returns:
        str: The validated, lower-cased, and trimmed email address.

    Raises:
        ValidationError: If the email address is empty or malformed.
    """
    candidate = email.strip().lower()

    if not candidate:
        raise ValidationError("email", "Email address must not be empty")

    if len(candidate) > 254:
        raise ValidationError("email", "Email address is too long")

    if not _EMAIL_PATTERN.match(candidate):
        raise ValidationError("email", "Email address format is invalid")

    return candidate


# ----------------------------------------------------------------------
# Username validation
# ----------------------------------------------------------------------

_USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]+$")


def validate_username(username: str) -> str:
    """Validate a username's length and allowed characters.

    Args:
        username: The username to validate.

    Returns:
        str: The validated, trimmed username.

    Raises:
        ValidationError: If the username is too short, too long, or
            contains disallowed characters.
    """
    candidate = username.strip()

    if len(candidate) < MIN_USERNAME_LENGTH or len(candidate) > MAX_USERNAME_LENGTH:
        raise ValidationError(
            "username",
            f"Username must be between {MIN_USERNAME_LENGTH} and "
            f"{MAX_USERNAME_LENGTH} characters",
        )

    if not _USERNAME_PATTERN.match(candidate):
        raise ValidationError(
            "username",
            "Username may only contain letters, numbers, dots, underscores, "
            "or hyphens",
        )

    return candidate


# ----------------------------------------------------------------------
# Password strength validation
# ----------------------------------------------------------------------


def validate_password_strength(password: str) -> str:
    """Validate that a password meets minimum strength requirements.

    Requires a minimum length, plus at least one letter and one digit.

    Args:
        password: The plaintext password to validate.

    Returns:
        str: The validated password, unchanged.

    Raises:
        ValidationError: If the password is too short, too long, or does
            not contain at least one letter and one digit.
    """
    if len(password) < MIN_PASSWORD_LENGTH or len(password) > MAX_PASSWORD_LENGTH:
        raise ValidationError(
            "password",
            f"Password must be between {MIN_PASSWORD_LENGTH} and "
            f"{MAX_PASSWORD_LENGTH} characters",
        )

    if not re.search(r"[A-Za-z]", password):
        raise ValidationError("password", "Password must contain at least one letter")

    if not re.search(r"\d", password):
        raise ValidationError("password", "Password must contain at least one digit")

    return password


# ----------------------------------------------------------------------
# URL validation
# ----------------------------------------------------------------------

_URL_PATTERN = re.compile(
    r"^(https?://)"
    r"([a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}"
    r"(:\d{1,5})?"
    r"(/[^\s]*)?$"
)


def validate_url(url: str) -> str:
    """Validate that a string is a well-formed http(s) URL.

    Args:
        url: The URL to validate.

    Returns:
        str: The validated, trimmed URL.

    Raises:
        ValidationError: If the URL is empty, too long, or does not
            match the expected http(s) URL format.
    """
    candidate = url.strip()

    if not candidate:
        raise ValidationError("url", "URL must not be empty")

    if len(candidate) > 2048:
        raise ValidationError("url", "URL is too long")

    if not _URL_PATTERN.match(candidate):
        raise ValidationError("url", "URL must be a valid http:// or https:// address")

    return candidate


# ----------------------------------------------------------------------
# UUID validation
# ----------------------------------------------------------------------


def validate_uuid(value: str) -> UUID:
    """Validate and parse a string as a UUID.

    Args:
        value: The string representation of a UUID.

    Returns:
        UUID: The parsed UUID instance.

    Raises:
        ValidationError: If the value is not a valid UUID.
    """
    try:
        return UUID(str(value).strip())
    except (ValueError, AttributeError, TypeError) as exc:
        raise ValidationError("uuid", "Value is not a valid UUID") from exc


# ----------------------------------------------------------------------
# File extension validation
# ----------------------------------------------------------------------


def validate_file_extension(
    filename: str, allowed_extensions: tuple[str, ...] = SUPPORTED_FILE_EXTENSIONS
) -> str:
    """Validate that a filename has an allowed extension.

    Args:
        filename: The name of the uploaded file, including extension.
        allowed_extensions: Extensions permitted (each including the
            leading dot, e.g. ``".pdf"``). Defaults to
            ``SUPPORTED_FILE_EXTENSIONS``.

    Returns:
        str: The validated, lower-cased file extension.

    Raises:
        ValidationError: If the filename has no extension, or the
            extension is not in the allowed set.
    """
    candidate = filename.strip()

    if "." not in candidate:
        raise ValidationError("file", "File must have an extension")

    extension = "." + candidate.rsplit(".", 1)[-1].lower()

    if extension not in {ext.lower() for ext in allowed_extensions}:
        raise ValidationError(
            "file",
            f"File extension '{extension}' is not supported. "
            f"Allowed: {', '.join(allowed_extensions)}",
        )

    return extension


# ----------------------------------------------------------------------
# File size validation
# ----------------------------------------------------------------------


def validate_file_size(size_bytes: int, max_size_mb: int = MAX_UPLOAD_SIZE_MB) -> int:
    """Validate that a file's size does not exceed the allowed maximum.

    Args:
        size_bytes: The size of the file, in bytes.
        max_size_mb: Maximum allowed file size, in megabytes. Defaults
            to ``MAX_UPLOAD_SIZE_MB``.

    Returns:
        int: The validated file size, in bytes.

    Raises:
        ValidationError: If the size is not positive or exceeds the
            allowed maximum.
    """
    if size_bytes <= 0:
        raise ValidationError("file", "File size must be greater than zero")

    max_size_bytes = max_size_mb * 1024 * 1024

    if size_bytes > max_size_bytes:
        raise ValidationError(
            "file",
            f"File size exceeds the maximum allowed size of {max_size_mb}MB",
        )

    return size_bytes


# ----------------------------------------------------------------------
# MIME type validation
# ----------------------------------------------------------------------


def validate_mime_type(
    mime_type: str, allowed_types: set[str] | None = None
) -> str:
    """Validate that a MIME type is among the supported set.

    Args:
        mime_type: The MIME type to validate (e.g. ``"application/pdf"``).
        allowed_types: Optional custom set of allowed MIME types.
            Defaults to all values in ``SupportedMimeType``.

    Returns:
        str: The validated, lower-cased MIME type.

    Raises:
        ValidationError: If the MIME type is empty or not supported.
    """
    candidate = mime_type.strip().lower()

    if not candidate:
        raise ValidationError("mime_type", "MIME type must not be empty")

    allowed = allowed_types or {member.value for member in SupportedMimeType}

    if candidate not in allowed:
        raise ValidationError(
            "mime_type", f"MIME type '{candidate}' is not supported"
        )

    return candidate


# ----------------------------------------------------------------------
# Input sanitization helpers
# ----------------------------------------------------------------------


def sanitize_text(value: str, max_length: int | None = None) -> str:
    """Sanitize free-form text input for safe storage/display.

    Strips leading/trailing whitespace, collapses internal whitespace
    runs, and HTML-escapes special characters to reduce injection risk.

    Args:
        value: The raw text to sanitize.
        max_length: Optional maximum length to truncate the result to.

    Returns:
        str: The sanitized text.
    """
    collapsed = re.sub(r"\s+", " ", value.strip())
    escaped = html.escape(collapsed)

    if max_length is not None and len(escaped) > max_length:
        escaped = escaped[:max_length].rstrip()

    return escaped


def sanitize_filename(filename: str) -> str:
    """Sanitize a filename by removing path separators and unsafe
    characters.

    Args:
        filename: The raw filename to sanitize.

    Returns:
        str: A sanitized filename safe for filesystem storage.

    Raises:
        ValidationError: If sanitization results in an empty filename.
    """
    candidate = filename.strip().replace("\\", "/").split("/")[-1]
    candidate = re.sub(r"[^a-zA-Z0-9_.-]", "_", candidate)

    if not candidate or candidate in {".", ".."}:
        raise ValidationError("filename", "Filename is invalid after sanitization")

    return candidate