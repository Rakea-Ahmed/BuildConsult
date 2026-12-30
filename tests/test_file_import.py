"""Tests for file_import: validation, DOCX/PDF extraction, prompt building."""

import io
import unittest
import zipfile

import file_import


def _make_docx(text: str) -> bytes:
    "Build a minimal valid DOCX in memory."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "word/document.xml",
            '<?xml version="1.0"?><w:document xmlns:w="x">'
            "<w:body>"
            f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
            "</w:body></w:document>",
        )
    return buf.getvalue()


class TestValidation(unittest.TestCase):
    def test_rejects_unsupported_extension(self):
        with self.assertRaises(file_import.ImportError_):
            file_import.validate_upload("notes.txt", 100)

    def test_rejects_oversized_file(self):
        with self.assertRaises(file_import.ImportError_):
            file_import.validate_upload("big.pdf", file_import.MAX_FILE_BYTES + 1)

    def test_accepts_pdf_and_docx(self):
        file_import.validate_upload("a.pdf", 100, "application/pdf")
        file_import.validate_upload(
            "b.docx", 100,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )


class TestDocxExtraction(unittest.TestCase):
    def test_extracts_text(self):
        data = _make_docx("Build a 3 bedroom villa in Hargeisa")
        text = file_import.extract_text("brief.docx", data)
        self.assertIn("3 bedroom villa", text)

    def test_rejects_invalid_docx(self):
        with self.assertRaises(file_import.ImportError_):
            file_import.extract_text("fake.docx", b"not a zip")


class TestPdfExtraction(unittest.TestCase):
    def test_extracts_text_from_real_pdf(self):
        from pypdf import PdfWriter
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        buf = io.BytesIO()
        writer.write(buf)
        # Blank page yields no text -> readable error, not a crash
        with self.assertRaises(file_import.ImportError_):
            file_import.extract_text("blank.pdf", buf.getvalue())


class TestPromptBuilding(unittest.TestCase):
    def test_attachment_prepended(self):
        out = file_import.build_prompt_with_attachment("spec.pdf", "DOC TEXT", "What size?")
        self.assertIn("spec.pdf", out)
        self.assertIn("DOC TEXT", out)
        self.assertIn("What size?", out)

    def test_empty_prompt_gets_default(self):
        out = file_import.build_prompt_with_attachment("a.docx", "X", "")
        self.assertIn("review the attached document", out)


if __name__ == "__main__":
    unittest.main()
