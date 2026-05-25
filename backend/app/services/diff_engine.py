from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from app.services.pdf_extractor import TextSpan


@dataclass(frozen=True)
class TextChange:
    type: str  # "added" | "removed" | "modified" | "style_changed"
    old: str | None = None
    new: str | None = None
    old_font: str | None = None
    new_font: str | None = None
    old_size: float | None = None
    new_size: float | None = None
    old_flags: int | None = None
    new_flags: int | None = None
    old_color: int | None = None
    new_color: int | None = None
    line_old: int | None = None
    line_new: int | None = None


# PDF get_text("text") often joins several "Label: value" segments on one line. Split only before
# known multi-word or ambiguous labels (longest prefixes first). Extend as needed for your docs.
# Longer labels first. Avoid bare "Name" / "Amount" — they match inside "Customer Name:" etc.
_INLINE_FIELD_START = re.compile(
    r"\s+(?=(?:"
    r"Total Amount|Tax Amount|Customer Name|Billing Address|Shipping Address|"
    r"Invoice Number|Invoice Date|Order Date|Due Date|Account Number|"
    r"Sub Total|Subtotal|Invoice|Address|Phone|Email|Total|Date"
    r")\s*:)",
    flags=re.IGNORECASE,
)


class DiffEngine:
    def diff_pages(self, old_text: str, new_text: str) -> list[TextChange]:
        old_lines = self._to_lines(old_text)
        new_lines = self._to_lines(new_text)

        sm = SequenceMatcher(a=old_lines, b=new_lines, autojunk=False)
        changes: list[TextChange] = []

        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue

            if tag == "replace":
                self._expand_replace(changes, old_lines[i1:i2], new_lines[j1:j2])
            elif tag == "delete":
                for ln in old_lines[i1:i2]:
                    if ln:
                        changes.append(TextChange(type="removed", old=ln))
            elif tag == "insert":
                for ln in new_lines[j1:j2]:
                    if ln:
                        changes.append(TextChange(type="added", new=ln))

        return self._refine_modified(changes)

    def diff_spans(self, old_spans: list[TextSpan], new_spans: list[TextSpan]) -> list[TextChange]:
        """Align runs by span text (reading order); report text edits and style-only changes."""
        if not old_spans and not new_spans:
            return []

        old_keys = [s.text for s in old_spans]
        new_keys = [s.text for s in new_spans]
        sm = SequenceMatcher(a=old_keys, b=new_keys, autojunk=False)
        changes: list[TextChange] = []

        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                for i, j in zip(range(i1, i2), range(j1, j2)):
                    o, n = old_spans[i], new_spans[j]
                    if self._span_style_equal(o, n):
                        continue
                    changes.append(self._style_change(o, n))
                continue

            if tag == "replace":
                self._expand_span_replace(changes, old_spans[i1:i2], new_spans[j1:j2])
            elif tag == "delete":
                for s in old_spans[i1:i2]:
                    changes.append(self._removed_span(s))
            elif tag == "insert":
                for s in new_spans[j1:j2]:
                    changes.append(self._added_span(s))

        return changes

    @staticmethod
    def _span_style_equal(a: TextSpan, b: TextSpan) -> bool:
        if a.font != b.font or a.flags != b.flags or a.color != b.color:
            return False
        return abs(a.size - b.size) < 0.01

    @staticmethod
    def _style_change(o: TextSpan, n: TextSpan) -> TextChange:
        return TextChange(
            type="style_changed",
            old=o.text,
            new=n.text,
            old_font=o.font,
            new_font=n.font,
            old_size=o.size,
            new_size=n.size,
            old_flags=o.flags,
            new_flags=n.flags,
            old_color=o.color,
            new_color=n.color,
            line_old=o.line,
            line_new=n.line,
        )

    @staticmethod
    def _removed_span(s: TextSpan) -> TextChange:
        return TextChange(
            type="removed",
            old=s.text,
            old_font=s.font,
            old_size=s.size,
            old_flags=s.flags,
            old_color=s.color,
            line_old=s.line,
        )

    @staticmethod
    def _added_span(s: TextSpan) -> TextChange:
        return TextChange(
            type="added",
            new=s.text,
            new_font=s.font,
            new_size=s.size,
            new_flags=s.flags,
            new_color=s.color,
            line_new=s.line,
        )

    def _expand_span_replace(self, changes: list[TextChange], old_seg: list[TextSpan], new_seg: list[TextSpan]) -> None:
        o = list(old_seg)
        n = list(new_seg)
        paired = min(len(o), len(n))
        for k in range(paired):
            if o[k].text == n[k].text:
                if not self._span_style_equal(o[k], n[k]):
                    changes.append(self._style_change(o[k], n[k]))
                continue
            changes.append(
                TextChange(
                    type="modified",
                    old=o[k].text,
                    new=n[k].text,
                    old_font=o[k].font,
                    new_font=n[k].font,
                    old_size=o[k].size,
                    new_size=n[k].size,
                    old_flags=o[k].flags,
                    new_flags=n[k].flags,
                    old_color=o[k].color,
                    new_color=n[k].color,
                    line_old=o[k].line,
                    line_new=n[k].line,
                )
            )
        for k in range(paired, len(o)):
            changes.append(self._removed_span(o[k]))
        for k in range(paired, len(n)):
            changes.append(self._added_span(n[k]))

    def _refine_modified(self, changes: list[TextChange]) -> list[TextChange]:
        """Split merged PDF lines (multi-field one line, or embedded newlines) into one row per field."""
        out: list[TextChange] = []
        for c in changes:
            if c.type != "modified":
                out.append(c)
                continue

            old_s = (c.old or "").strip()
            new_s = (c.new or "").strip()

            # Multiline inside one change (should be rare after line diff; keep safe)
            has_nl = "\n" in old_s or "\n" in new_s or "\r" in old_s or "\r" in new_s
            if has_nl:
                tmp: list[TextChange] = []
                self._expand_replace(tmp, self._to_lines(old_s), self._to_lines(new_s))
                out.extend(tmp)
                continue

            # Single logical line from PDF but several "Label: value" chunks (common with get_text("text"))
            old_parts = self._kv_segments(old_s)
            new_parts = self._kv_segments(new_s)
            if len(old_parts) <= 1 and len(new_parts) <= 1:
                out.append(c)
                continue

            paired = min(len(old_parts), len(new_parts))
            for k in range(paired):
                if old_parts[k] != new_parts[k]:
                    out.append(TextChange(type="modified", old=old_parts[k], new=new_parts[k]))
            for k in range(paired, len(old_parts)):
                out.append(TextChange(type="removed", old=old_parts[k]))
            for k in range(paired, len(new_parts)):
                out.append(TextChange(type="added", new=new_parts[k]))

        return out

    def _kv_segments(self, s: str) -> list[str]:
        s = (s or "").strip()
        if not s:
            return []
        parts = [p.strip() for p in _INLINE_FIELD_START.split(s) if p.strip()]
        return parts if len(parts) > 1 else [s]

    def _expand_replace(self, changes: list[TextChange], old_segment: list[str], new_segment: list[str]) -> None:
        """Emit one change per line pair so UI can show a simple Old | New table."""
        o = list(old_segment)
        n = list(new_segment)
        paired = min(len(o), len(n))
        for k in range(paired):
            old_ln, new_ln = o[k], n[k]
            if old_ln == new_ln:
                continue
            changes.append(TextChange(type="modified", old=old_ln or None, new=new_ln or None))
        for k in range(paired, len(o)):
            if o[k]:
                changes.append(TextChange(type="removed", old=o[k]))
        for k in range(paired, len(n)):
            if n[k]:
                changes.append(TextChange(type="added", new=n[k]))

    def _to_lines(self, text: str) -> list[str]:
        normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
        lines = [ln.strip() for ln in normalized.split("\n")]
        # Keep line boundaries (better diffs) but drop empty-only lines
        return [ln for ln in lines if ln]
