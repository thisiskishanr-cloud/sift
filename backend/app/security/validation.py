"""Input validation, safe file handling, and path traversal protection."""

from pathlib import Path

from fastapi import HTTPException, UploadFile, status

ALLOWED_EXTENSIONS: set[str] = {".csv", ".json", ".txt", ".pdf", ".md"}
ALLOWED_MIME_TYPES: set[str] = {
    "text/csv",
    "application/csv",
    "application/vnd.ms-excel",
    "application/json",
    "text/plain",
    "text/markdown",
    "application/pdf",
    "application/octet-stream",  # Some clients send generic octet-stream for .csv/.json
}


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from an uploaded filename."""
    if not filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Filename is required.")
    base = Path(filename).name
    safe = "".join(c for c in base if c.isalnum() or c in ("-", "_", "."))
    if not safe or safe.startswith("."):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename.")
    return safe


def validate_upload_file(file: UploadFile, content_bytes: bytes, max_mb: int) -> str:
    """Validate file extension, MIME type, and size."""
    safe_name = sanitize_filename(file.filename or "")
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    content_type = (file.content_type or "application/octet-stream").split(";")[0].strip().lower()
    if content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported MIME type '{content_type}'.",
        )

    max_bytes = max_mb * 1024 * 1024
    if len(content_bytes) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(content_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {max_mb} MB.",
        )
    return safe_name


def safe_resolve_within(base_dir: Path, target_name: str) -> Path:
    """Resolve a path strictly inside base_dir to prevent path traversal."""
    base_resolved = base_dir.resolve()
    candidate = (base_resolved / target_name).resolve()
    if not str(candidate).startswith(str(base_resolved)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid file path.")
    return candidate
