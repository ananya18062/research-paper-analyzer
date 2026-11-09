"""
file_validator.py
-----------------
All validation logic for uploaded files.
Kept separate from app.py to stay clean and easy to extend.
"""

import os

# Configure MAX_PDF_SIZE_MB in the backend environment. Keep the frontend
# fallback in sync with this default; /api/status publishes the active limit.
try:
    MAX_FILE_SIZE_MB = float(os.environ.get("MAX_PDF_SIZE_MB", "3"))
except ValueError as exc:
    raise ValueError("MAX_PDF_SIZE_MB must be a positive number.") from exc

if MAX_FILE_SIZE_MB <= 0:
    raise ValueError("MAX_PDF_SIZE_MB must be a positive number.")

MAX_FILE_SIZE_BYTES = int(MAX_FILE_SIZE_MB * 1024 * 1024)

# Only PDF files are accepted
ALLOWED_EXTENSION = "pdf"
ALLOWED_MIME_TYPE = "application/pdf"

# PDF files always start with this 4-byte magic number
PDF_MAGIC_BYTES = b"%PDF"


def allowed_extension(filename: str) -> bool:
    """Return True if the filename ends with .pdf (case-insensitive)."""
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() == ALLOWED_EXTENSION
    )


def allowed_mime(file_storage) -> bool:
    """
    Return True if the browser-reported MIME type is application/pdf.
    file_storage is a Werkzeug FileStorage object.
    """
    return file_storage.mimetype in ("", "application/octet-stream", ALLOWED_MIME_TYPE)


def check_magic_bytes(file_storage) -> bool:
    """
    Read the first 4 bytes of the file and confirm it starts with %PDF.
    This catches files that have been renamed to .pdf but are not real PDFs.
    Rewinds the file pointer afterwards so the file can still be saved.
    """
    header = file_storage.stream.read(4)
    file_storage.stream.seek(0)          # rewind so save works correctly
    return header == PDF_MAGIC_BYTES


def get_file_size(file_storage) -> int:
    """Return the file size in bytes without consuming the stream."""
    file_storage.stream.seek(0, os.SEEK_END)   # seek to end
    size = file_storage.stream.tell()
    file_storage.stream.seek(0)                # rewind
    return size


def validate_pdf(file_storage) -> dict:
    """
    Run all validation checks on a single FileStorage object.

    Returns a dict:
        { "valid": True/False, "error": "reason string or None" }
    """
    filename = file_storage.filename

    # 1. Empty filename — no file was actually selected
    if not filename or filename.strip() == "":
        return {"valid": False, "error": "No file selected."}

    # 2. Wrong extension
    if not allowed_extension(filename):
        ext = filename.rsplit(".", 1)[-1] if "." in filename else "unknown"
        return {
            "valid": False,
            "error": f"Invalid file type '.{ext}'. Only PDF files are accepted.",
        }

    # 3. Reject an explicit non-PDF MIME type. Browsers may report an empty
    # or generic type for a PDF; the signature check below remains mandatory.
    if not allowed_mime(file_storage):
        return {
            "valid": False,
            "error": f"Invalid MIME type '{file_storage.mimetype}'. Expected application/pdf.",
        }

    # 4. File size check
    size = get_file_size(file_storage)
    if size == 0:
        return {"valid": False, "error": "The file is empty (0 bytes)."}
    if size > MAX_FILE_SIZE_BYTES:
        mb = size / (1024 * 1024)
        return {
            "valid": False,
            "error": (
                f"File too large ({mb:.1f} MB). Maximum allowed size is "
                f"{MAX_FILE_SIZE_MB:g} MB."
            ),
        }

    # 5. Magic-bytes check — confirms it really is a PDF
    if not check_magic_bytes(file_storage):
        return {
            "valid": False,
            "error": "File does not appear to be a valid PDF (magic bytes mismatch).",
        }

    return {"valid": True, "error": None}
