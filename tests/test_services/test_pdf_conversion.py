"""Tests for PDF-to-image conversion."""

import pymupdf
import pytest

from foreman_expense_bot.services.llm.pdf import (
    MAX_PDF_PAGES,
    _convert_pdf_to_images,
    pdf_to_images,
)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _make_pdf(num_pages: int = 1) -> bytes:
    """Create a minimal valid PDF with the given number of pages."""
    with pymupdf.open() as doc:
        for i in range(num_pages):
            page = doc.new_page()
            page.insert_text((72, 72), f"Page {i + 1}")
        pdf_bytes: bytes = doc.tobytes()
    return pdf_bytes


class TestConvertPdfToImages:
    def test_single_page(self) -> None:
        pdf_bytes = _make_pdf(1)
        result = _convert_pdf_to_images(pdf_bytes)

        assert len(result) == 1
        img_bytes, mime = result[0]
        assert mime == "image/png"
        assert img_bytes[:8] == PNG_SIGNATURE

    def test_multi_page(self) -> None:
        pdf_bytes = _make_pdf(3)
        result = _convert_pdf_to_images(pdf_bytes)

        assert len(result) == 3
        for img_bytes, mime in result:
            assert mime == "image/png"
            assert img_bytes[:8] == PNG_SIGNATURE

    def test_max_pages_capped(self) -> None:
        pdf_bytes = _make_pdf(MAX_PDF_PAGES + 5)
        result = _convert_pdf_to_images(pdf_bytes)

        assert len(result) == MAX_PDF_PAGES

    def test_empty_pdf(self) -> None:
        # Minimal valid PDF with 0 pages (pymupdf can't create one via API)
        empty_pdf = b"%PDF-1.0\n1 0 obj<</Pages 2 0 R>>endobj\n2 0 obj<</Kids[]>>endobj\ntrailer<</Root 1 0 R>>"
        result = _convert_pdf_to_images(empty_pdf)

        assert result == []

    def test_invalid_pdf_raises(self) -> None:
        with pytest.raises(pymupdf.FileDataError):
            _convert_pdf_to_images(b"not a pdf")


class TestPdfToImagesAsync:
    async def test_returns_images(self) -> None:
        pdf_bytes = _make_pdf(2)
        result = await pdf_to_images(pdf_bytes)

        assert len(result) == 2
        for img_bytes, mime in result:
            assert mime == "image/png"
            assert img_bytes[:8] == PNG_SIGNATURE
