"""File import for the AI Consultant chat.

Customers can attach PDF or DOCX documents to a conversation. Text is
extracted in-memory and passed to the agent as context - files are never
written to disk and are never shared with consultants or companies through
this path (the existing consultant-sharing workflow is unchanged).
"""

import io
import re
import zipfile

MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_EXTRACTED_CHARS = 12000
ALLOWED_EXTENSIONS = {".pdf", ".docx"}
ALLOWED_TYPES = {"application/pdf",
                 "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


class ImportError_(Exception):
    """User-facing import failure (bad type, too large, unreadable)."""


def validate_upload(filename: str | None, size: int | None,
                    content_type: str | None = None) -> None:
    """Raise ImportError_ unless the upload is an allowed PDF/DOCX within limits."""
    if not filename:
        raise ImportError_("No file selected.")
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise ImportError_(
            f"Unsupported file type '{ext or 'unknown'}'. "
            "Please upload a PDF or DOCX file."
        )
    if content_type and content_type not in ALLOWED_TYPES:
        raise ImportError_(
            f"Unsupported file type '{content_type}'. Please upload a PDF or DOCX file."
        )
    if size is not None and size > MAX_FILE_BYTES:
        raise ImportError_(
            f"File is too large ({size / 1024 / 1024:.1f} MB). "
            f"Maximum size is {MAX_FILE_BYTES // 1024 // 1024} MB."
        )


def _extract_pdf(data: bytes) -> str:
    from pypdf import PdfReader  # lazy import - only needed for PDFs
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise ImportError_("This PDF is password-protected and cannot be read.")
    parts = []
    for page in reader.pages[:50]:  # cap pages to bound extraction time
        try:
            parts.append(page.extract_text() or "")
        except Exception:
            continue
    text = "\n".join(parts).strip()
    if not text:
        raise ImportError_(
            "No readable text found in this PDF (it may be scanned images)."
        )
    return text


def _extract_docx(data: bytes) -> str:
    """Extract paragraph text from a DOCX (zip of XML) using stdlib only."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            xml = zf.read("word/document.xml").decode("utf-8", errors="replace")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ImportError_("This file is not a valid DOCX document.") from exc
    # Pull text out of <w:t ...>...</w:t> runs, paragraph breaks at </w:p>
    xml = re.sub(r"</w:p>", "\n", xml)
    texts = re.findall(r"<w:t[^>]*>(.*?)</w:t>", xml, flags=re.DOTALL)
    text = "".join(texts)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise ImportError_("No readable text found in this DOCX file.")
    return text


def extract_text(filename: str, data: bytes) -> str:
    """Validate and extract plain text. Returns text capped at MAX_EXTRACTED_CHARS."""
    validate_upload(filename, len(data))
    ext = "." + filename.rsplit(".", 1)[-1].lower()
    try:
        if ext == ".pdf":
            text = _extract_pdf(data)
        elif ext == ".docx":
            text = _extract_docx(data)
        else:  # pragma: no cover - validate_upload already rejected this
            raise ImportError_("Unsupported file type.")
    except ImportError_:
        raise
    except Exception as exc:
        raise ImportError_(f"Could not read this file: {exc}") from exc
    if len(text) > MAX_EXTRACTED_CHARS:
        text = text[:MAX_EXTRACTED_CHARS] + "\n[... document truncated ...]"
    return text


def build_prompt_with_attachment(filename: str, text: str, prompt: str) -> str:
    """Compose the message sent to the agent: attachment content + user text."""
    attachment = (
        f'[Attached document: "{filename}"]\n'
        "The customer attached the following document. Treat its contents as "
        "reference material for this conversation - extract project details "
        "from it when relevant, and never invent facts that are not present.\n\n"
        f"{text}\n\n---\n\n"
    )
    return attachment + (prompt.strip() or "Please review the attached document.")
