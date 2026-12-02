"""Text extraction: PDF text layer first, OCR fallback per page, OCR for images.

Returns plain text plus provenance (method, page, confidence) so later stages
can tell a reviewer *how* a value was read.
"""
from __future__ import annotations

import io
import logging
import threading
from dataclasses import dataclass, field

from app.rules import policy

log = logging.getLogger("vendorgate.extraction")


class DocumentUnreadable(Exception):
    """Raised for corrupt / encrypted / empty files. Message is shown to users."""


@dataclass
class PageText:
    page: int                 # 1-based
    text: str
    method: str               # "text-layer" | "ocr"
    confidence: float         # 1.0 for text layer; mean OCR score for OCR


@dataclass
class ExtractedText:
    pages: list[PageText] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(p.text for p in self.pages)

    @property
    def method(self) -> str:
        methods = {p.method for p in self.pages}
        return methods.pop() if len(methods) == 1 else "mixed"

    @property
    def confidence(self) -> float:
        if not self.pages:
            return 0.0
        return round(sum(p.confidence for p in self.pages) / len(self.pages), 3)

    @property
    def char_count(self) -> int:
        return len(self.text.strip())


# ------------------------------------------------------------------ OCR engine
_ocr_engine = None
_ocr_lock = threading.Lock()


def _engine():
    """RapidOCR loads ONNX models (~1–2 s) — create once, share, serialise calls."""
    global _ocr_engine
    if _ocr_engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr_engine = RapidOCR()
    return _ocr_engine


def ocr_image(img) -> tuple[str, float]:
    """OCR a PIL image. Rebuilds reading-order lines from word boxes."""
    import numpy as np

    arr = np.array(img.convert("RGB"))
    with _ocr_lock:
        result, _ = _engine()(arr)
    if not result:
        return "", 0.0
    boxes = []
    for box, text, score in result:
        ys = [pt[1] for pt in box]
        xs = [pt[0] for pt in box]
        boxes.append({"y": sum(ys) / 4, "h": max(ys) - min(ys), "x": min(xs), "text": text, "score": float(score)})
    boxes.sort(key=lambda b: (b["y"], b["x"]))
    lines: list[list[dict]] = []
    for b in boxes:
        if lines and abs(lines[-1][0]["y"] - b["y"]) < max(8.0, 0.6 * b["h"]):
            lines[-1].append(b)
        else:
            lines.append([b])
    text = "\n".join(" ".join(x["text"] for x in sorted(line, key=lambda b: b["x"])) for line in lines)
    conf = sum(b["score"] for b in boxes) / len(boxes)
    return text, round(conf, 3)


def extract_text(data: bytes, mime: str) -> ExtractedText:
    from PIL import Image, UnidentifiedImageError

    if mime == "application/pdf":
        import pymupdf as fitz

        try:
            doc = fitz.open(stream=data, filetype="pdf")
        except Exception as exc:  # corrupt or not a PDF
            raise DocumentUnreadable(f"The PDF could not be opened ({type(exc).__name__}). It may be corrupt.") from exc
        if doc.needs_pass:
            raise DocumentUnreadable("The PDF is password-protected.")
        if doc.page_count == 0:
            raise DocumentUnreadable("The PDF has no pages.")
        out = ExtractedText()
        for i, page in enumerate(doc):
            if i >= policy.MAX_PAGES:
                break
            text = page.get_text("text") or ""
            if len(text.strip()) >= policy.MIN_TEXT_CHARS:
                out.pages.append(PageText(i + 1, text, "text-layer", 1.0))
                continue
            # No usable text layer -> scanned page -> OCR it.
            pix = page.get_pixmap(dpi=200)
            img = Image.open(io.BytesIO(pix.tobytes("png")))
            ocr_text, conf = ocr_image(img)
            out.pages.append(PageText(i + 1, ocr_text, "ocr", conf))
        return out

    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise DocumentUnreadable("The image file could not be decoded. It may be corrupt.") from exc
    text, conf = ocr_image(img)
    return ExtractedText([PageText(1, text, "ocr", conf)])
