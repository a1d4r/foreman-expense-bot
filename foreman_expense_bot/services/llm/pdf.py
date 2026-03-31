"""PDF-to-image conversion for LLM vision input."""

import asyncio

from concurrent.futures import ProcessPoolExecutor
from functools import partial

import pymupdf

MAX_PDF_PAGES = 10
_PDF_DPI = 200

_executor = ProcessPoolExecutor(max_workers=2)


def _convert_pdf_to_images(pdf_bytes: bytes) -> list[tuple[bytes, str]]:
    """Convert PDF pages to PNG images (synchronous, runs in executor).

    Returns a list of ``(png_bytes, "image/png")`` tuples, one per page,
    up to *MAX_PDF_PAGES*.
    """
    results: list[tuple[bytes, str]] = []
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:  # type: ignore[no-untyped-call]
        for page_num in range(min(len(doc), MAX_PDF_PAGES)):
            page = doc[page_num]
            pix = page.get_pixmap(dpi=_PDF_DPI)
            results.append((pix.tobytes("png"), "image/png"))
            del pix
    return results


async def pdf_to_images(pdf_bytes: bytes) -> list[tuple[bytes, str]]:
    """Convert PDF pages to PNG images without blocking the event loop."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, partial(_convert_pdf_to_images, pdf_bytes))
