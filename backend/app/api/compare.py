from __future__ import annotations

import logging
import re
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.api.models import (
    ChangeOut,
    CompareResponseOut,
    CompareSummaryOut,
    ImageChangeResult,
    ImageSummaryOut,
    PageDiffOut,
    WordChangeOut,
)
from app.core.settings import RulesConfig
from app.services.diff_engine import DiffEngine, TextChange
from app.services.dynamic_filter import DynamicContentFilter
from app.services.image_comparator import compare_images, image_only_in_base, image_only_in_new
from app.services.image_extractor import ImageData, extract_images_with_fallback
from app.services.logo_detector import logo_metrics
from app.services.pdf_extractor import PdfExtractor, TextSpan
from app.services.word_level import word_change_pairs

logger = logging.getLogger(__name__)
router = APIRouter(tags=["compare"])

_DYNAMIC_LINE_RE = re.compile(r"^\s*(word|field|regex)\s*:\s*(.*?)\s*$", flags=re.IGNORECASE)


def _build_ignore_patterns(lines: list[str]) -> list[str]:
    ignore_patterns: list[str] = []
    invalid_regex: list[str] = []

    for raw in lines:
        m = _DYNAMIC_LINE_RE.match(raw)
        kind = (m.group(1).lower() if m else "auto").strip()
        value = (m.group(2) if m else raw).strip()
        if not value:
            continue

        if kind == "word":
            ignore_patterns.append(re.escape(value))
            continue

        if kind == "field":
            label = value.rstrip(":").strip()
            if not label:
                continue
            ignore_patterns.append(rf"(?m)^\s*{re.escape(label)}\s*:\s*.*$")
            continue

        if kind == "regex":
            # Validate user regex early so we can return a clear error instead of failing later.
            try:
                re.compile(value, flags=re.IGNORECASE | re.MULTILINE)
            except re.error:
                invalid_regex.append(value)
                continue
            ignore_patterns.append(value)
            continue

        # Backwards compatible "auto" behavior:
        # - ignore the literal value anywhere
        # - also ignore full "Label: value" lines where the value looks like a label.
        ignore_patterns.append(re.escape(value))
        label = value.rstrip(":").strip()
        if label:
            ignore_patterns.append(rf"(?m)^\s*{re.escape(label)}\s*:\s*.*$")

    if invalid_regex:
        preview = ", ".join(repr(p) for p in invalid_regex[:3])
        more = "" if len(invalid_regex) <= 3 else f" (+{len(invalid_regex) - 3} more)"
        raise HTTPException(status_code=400, detail=f"Invalid regex pattern(s): {preview}{more}")

    return ignore_patterns


def _build_ignore_patterns_v2(*, words: list[str], fields: list[str], regexes: list[str]) -> list[str]:
    ignore_patterns: list[str] = []
    invalid_regex: list[str] = []

    for w in words:
        w = w.strip()
        if w:
            ignore_patterns.append(re.escape(w))

    for f in fields:
        label = f.strip().rstrip(":").strip()
        if label:
            ignore_patterns.append(rf"(?m)^\s*{re.escape(label)}\s*:\s*.*$")

    for pat in regexes:
        pat = pat.strip()
        if not pat:
            continue
        try:
            re.compile(pat, flags=re.IGNORECASE | re.MULTILINE)
        except re.error:
            invalid_regex.append(pat)
            continue
        ignore_patterns.append(pat)

    if invalid_regex:
        preview = ", ".join(repr(p) for p in invalid_regex[:3])
        more = "" if len(invalid_regex) <= 3 else f" (+{len(invalid_regex) - 3} more)"
        raise HTTPException(status_code=400, detail=f"Invalid regex pattern(s): {preview}{more}")

    return ignore_patterns


def _parse_numeric_token(s: str) -> float | None:
    """Parse a single numeric token (currency, commas, spaces allowed). Returns None if not numeric."""
    t = (s or "").strip()
    if not t:
        return None
    t = re.sub(r"^[\$€£]\s*", "", t)
    t = re.sub(r"\s*[\$€£]$", "", t)
    t = t.replace(",", "").replace(" ", "")
    if not t or not re.fullmatch(r"[+-]?(\d+(\.\d*)?|\.\d+)", t):
        return None
    try:
        return float(t)
    except ValueError:
        return None


def _is_value_changed(old: str, new: str) -> bool:
    vo, vn = _parse_numeric_token(old), _parse_numeric_token(new)
    if vo is None or vn is None:
        return False
    return abs(vo - vn) > 1e-9


def _change_label(c: TextChange) -> str:
    if c.type == "style_changed":
        return "Style changed"
    if c.type == "added":
        return "Text added"
    if c.type == "removed":
        return "Text removed"
    if c.type == "modified":
        o, n = (c.old or "").strip(), (c.new or "").strip()
        if o.lower() == n.lower() and o != n:
            return "Style changed"
        if _is_value_changed(o, n):
            return "Value changed"
        return "Word changed"
    return c.type.replace("_", " ").title()


def _display_line(c: TextChange) -> int | None:
    if c.line_new is not None:
        return c.line_new
    return c.line_old


def _change_to_out(c: TextChange) -> ChangeOut:
    pairs = word_change_pairs(change_type=c.type, old=c.old, new=c.new)
    wc = [WordChangeOut(old=p.old, new=p.new) for p in pairs]
    return ChangeOut(
        type=c.type,
        old=c.old,
        new=c.new,
        old_font=c.old_font,
        new_font=c.new_font,
        old_size=c.old_size,
        new_size=c.new_size,
        old_flags=c.old_flags,
        new_flags=c.new_flags,
        old_color=c.old_color,
        new_color=c.new_color,
        change_label=_change_label(c),
        line=_display_line(c),
        word_changes=wc,
    )


def _clean_spans(spans: list[TextSpan], cleaner: DynamicContentFilter) -> list[TextSpan]:
    """Apply ignore rules per span; drop runs that become empty after cleaning."""
    out: list[TextSpan] = []
    for s in spans:
        t = cleaner.clean_text(s.text)
        if not t.strip():
            continue
        out.append(TextSpan(text=t, font=s.font, size=s.size, flags=s.flags, color=s.color, line=s.line))
    return out


def _ensure_pdf_upload(upload: UploadFile) -> None:
    if upload.content_type not in (None, "", "application/pdf"):
        raise HTTPException(status_code=400, detail=f"Invalid content type for {upload.filename}. Expected application/pdf.")
    if not upload.filename or not upload.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Both uploads must be .pdf files.")


def _count_by_source(by_page: dict[int, list[ImageData]]) -> tuple[int, int]:
    embedded = page_render = 0
    for imgs in by_page.values():
        for img in imgs:
            if img.source == "page_render":
                page_render += 1
            else:
                embedded += 1
    return embedded, page_render


def _align_and_compare_images(
    base_by_page: dict[int, list[ImageData]],
    new_by_page: dict[int, list[ImageData]],
    total_pages: int,
) -> tuple[list[ImageChangeResult], ImageSummaryOut]:
    results: list[ImageChangeResult] = []
    warnings: list[str] = []
    total_base = total_new = changed = logos = 0
    slot_errors = 0

    emb_b, pr_b = _count_by_source(base_by_page)
    emb_n, pr_n = _count_by_source(new_by_page)

    for page in range(1, total_pages + 1):
        base_list = base_by_page.get(page, [])
        new_list = new_by_page.get(page, [])
        total_base += len(base_list)
        total_new += len(new_list)
        max_len = max(len(base_list), len(new_list))

        for i in range(max_len):
            b = base_list[i] if i < len(base_list) else None
            n = new_list[i] if i < len(new_list) else None
            ref = b or n
            if ref is None:
                continue

            try:
                if b and n:
                    cmp = compare_images(b, n)
                elif b:
                    cmp = image_only_in_base(b)
                else:
                    cmp = image_only_in_new(n)  # type: ignore[arg-type]

                logo, confidence = logo_metrics(ref)
                if logo:
                    logos += 1
                if cmp.has_changes:
                    changed += 1

                source = (b or n).source  # type: ignore[union-attr]
                results.append(
                    ImageChangeResult(
                        page=page,
                        image_index=i,
                        source=source,
                        is_logo=logo,
                        logo_confidence=confidence,
                        has_changes=cmp.has_changes,
                        similarity_score=cmp.similarity_score,
                        analysis=cmp.analysis,
                        status=cmp.status,
                        change_categories=cmp.change_categories,
                        base_width=cmp.base_width,
                        base_height=cmp.base_height,
                        new_width=cmp.new_width,
                        new_height=cmp.new_height,
                    )
                )
            except Exception as e:
                slot_errors += 1
                logger.warning("Image slot failed page=%s index=%s: %s", page, i, e)
                warnings.append(f"Page {page} image {i}: comparison failed")
                results.append(
                    ImageChangeResult(
                        page=page,
                        image_index=i,
                        source=(ref.source if ref else "embedded"),
                        is_logo=False,
                        logo_confidence=0.0,
                        has_changes=True,
                        similarity_score=0.0,
                        analysis="Could not compare this image slot",
                        status="error",
                        change_categories=["analysis_failed"],
                    )
                )

    status = "ok"
    if slot_errors and results:
        status = "partial"
    elif slot_errors and not results:
        status = "failed"

    summary = ImageSummaryOut(
        status=status,
        total_images_base=total_base,
        total_images_new=total_new,
        images_changed=changed,
        logos_detected=logos,
        embedded_count_base=emb_b,
        embedded_count_new=emb_n,
        page_render_count_base=pr_b,
        page_render_count_new=pr_n,
        warnings=warnings,
    )
    return results, summary


@router.post("/compare", response_model=CompareResponseOut)
async def compare_pdfs(
    file1: UploadFile = File(..., description="Baseline PDF"),
    file2: UploadFile = File(..., description="New PDF"),
    ignore_words: str | None = Form(
        None,
        description="Optional: words/phrases to ignore anywhere (one per line).",
    ),
    ignore_fields: str | None = Form(
        None,
        description='Optional: field labels to ignore as full "Label: value" lines (one per line).',
    ),
    ignore_regex: str | None = Form(
        None,
        description="Optional: regex patterns to ignore (one per line).",
    ),
    dynamic_values: str | None = Form(
        None,
        description="(Legacy) Optional dynamic rules (one per line). If omitted/empty, no filtering is applied.",
    ),
) -> CompareResponseOut:
    _ensure_pdf_upload(file1)
    _ensure_pdf_upload(file2)

    extractor = PdfExtractor()
    words = [ln.strip() for ln in (ignore_words or "").splitlines() if ln.strip()]
    fields = [ln.strip() for ln in (ignore_fields or "").splitlines() if ln.strip()]
    regexes = [ln.strip() for ln in (ignore_regex or "").splitlines() if ln.strip()]

    # Preferred input (3 separate fields). If none are provided, fall back to legacy "dynamic_values".
    ignore_patterns: list[str] = []
    if words or fields or regexes:
        ignore_patterns = _build_ignore_patterns_v2(words=words, fields=fields, regexes=regexes)
    else:
        legacy_lines = [ln.strip() for ln in (dynamic_values or "").splitlines() if ln.strip()]
        ignore_patterns = _build_ignore_patterns(legacy_lines) if legacy_lines else []

    # If nothing provided in either mode: compare everything (no filtering).
    rules = RulesConfig(ignore_patterns=ignore_patterns) if ignore_patterns else RulesConfig(ignore_patterns=[])

    cleaner = DynamicContentFilter(rules)
    diff_engine = DiffEngine()
    images_out: list[ImageChangeResult] = []
    image_summary = ImageSummaryOut(status="failed", error="Image comparison did not run")

    with tempfile.TemporaryDirectory(prefix="pdfcmp_") as tmpdir:
        p1 = Path(tmpdir) / "baseline.pdf"
        p2 = Path(tmpdir) / "new.pdf"

        try:
            p1.write_bytes(await file1.read())
            p2.write_bytes(await file2.read())
        except Exception as e:
            raise HTTPException(status_code=500, detail="Failed to read uploaded files.") from e
        finally:
            await file1.close()
            await file2.close()

        try:
            pages1_sp = extractor.extract_page_spans(str(p1))
            pages2_sp = extractor.extract_page_spans(str(p2))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

        try:
            base_imgs = extract_images_with_fallback(str(p1))
            new_imgs = extract_images_with_fallback(str(p2))
            page_count = max(len(pages1_sp), len(pages2_sp))
            images_out, image_summary = _align_and_compare_images(base_imgs, new_imgs, page_count)
            if not images_out and page_count > 0:
                image_summary = ImageSummaryOut(
                    status="ok",
                    warnings=["No images found in either PDF (no embedded assets and page render failed)."],
                )
        except Exception as e:
            logger.exception("Image comparison failed; returning text diff only")
            image_summary = ImageSummaryOut(
                status="failed",
                error=str(e) or "Image comparison failed",
            )

    total_pages = max(len(pages1_sp), len(pages2_sp))
    by_spans1 = {p.page: _clean_spans(p.spans, cleaner) for p in pages1_sp}
    by_spans2 = {p.page: _clean_spans(p.spans, cleaner) for p in pages2_sp}

    diffs: list[PageDiffOut] = []
    for page in range(1, total_pages + 1):
        s1 = by_spans1.get(page, [])
        s2 = by_spans2.get(page, [])
        changes = diff_engine.diff_spans(old_spans=s1, new_spans=s2)
        if changes:
            diffs.append(PageDiffOut(page=page, changes=[_change_to_out(c) for c in changes]))

    summary = CompareSummaryOut(total_pages=total_pages, pages_with_changes=len(diffs))
    return CompareResponseOut(
        summary=summary,
        differences=diffs,
        images=images_out,
        image_summary=image_summary,
    )

