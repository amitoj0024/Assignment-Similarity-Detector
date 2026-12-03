"""PDF report generator built on PyMuPDF (fitz) using actual analysis data.

Generates clean, paginated academic similarity reports with zero external
dependencies beyond PyMuPDF (already included in backend/requirements.txt).
"""

from __future__ import annotations

import textwrap
from datetime import datetime, timezone
from typing import Any

import pymupdf

_PAGE_WIDTH = 595.0  # A4 portrait width (pt)
_PAGE_HEIGHT = 842.0  # A4 portrait height (pt)
_MARGIN_X = 48.0
_MARGIN_TOP = 52.0
_MARGIN_BOTTOM = 52.0
_CONTENT_WIDTH = _PAGE_WIDTH - (2 * _MARGIN_X)

_COLOR_PRIMARY = (0.31, 0.27, 0.90)  # #4F46E5
_COLOR_DARK = (0.12, 0.16, 0.23)  # #1E293B
_COLOR_MUTED = (0.39, 0.45, 0.55)  # #64748B
_COLOR_BORDER = (0.89, 0.91, 0.94)  # #E2E8F0
_COLOR_BG_LIGHT = (0.97, 0.98, 0.99)  # #F8FAFC
_COLOR_HIGH = (0.86, 0.15, 0.15)  # #DC2626
_COLOR_MEDIUM = (0.96, 0.62, 0.04)  # #F59E0B
_COLOR_LOW = (0.09, 0.64, 0.29)  # #16A34A


def _category_color(category: str) -> tuple[float, float, float]:
    normalized = (category or "").strip().lower()
    if normalized == "high":
        return _COLOR_HIGH
    if normalized == "medium":
        return _COLOR_MEDIUM
    return _COLOR_LOW


def _format_timestamp(raw_ts: Any) -> str:
    """Format an ISO timestamp into a concise readable UTC string."""
    text = str(raw_ts or "").strip()
    if not text:
        return "N/A"
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return text[:32]


def _safe_text(value: Any) -> str:
    """Convert text to clean ASCII-safe printable text for standard PDF built-in fonts."""
    if value is None:
        return ""
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    return text.encode("latin-1", errors="replace").decode("latin-1")


class _PdfBuilder:
    """Small paginated layout helper around pymupdf.Document."""

    def __init__(self, title: str) -> None:
        self.doc = pymupdf.open()
        self.doc.set_metadata(
            {
                "title": title,
                "creator": "Assignment Similarity Detector",
                "producer": "PyMuPDF",
            }
        )
        self.page = self.doc.new_page(width=_PAGE_WIDTH, height=_PAGE_HEIGHT)
        self.y = _MARGIN_TOP

    def _ensure_space(self, needed_height: float) -> None:
        if self.y + needed_height > _PAGE_HEIGHT - _MARGIN_BOTTOM:
            self.page = self.doc.new_page(width=_PAGE_WIDTH, height=_PAGE_HEIGHT)
            self.y = _MARGIN_TOP

    def add_header(self, title: str, subtitle: str) -> None:
        bar_rect = pymupdf.Rect(0, 0, _PAGE_WIDTH, 8)
        self.page.draw_rect(bar_rect, color=_COLOR_PRIMARY, fill=_COLOR_PRIMARY)

        self.page.insert_text(
            (_MARGIN_X, self.y + 14),
            _safe_text(title),
            fontsize=18,
            fontname="helv",
            color=_COLOR_DARK,
        )
        self.y += 28
        self.page.insert_text(
            (_MARGIN_X, self.y + 8),
            _safe_text(subtitle),
            fontsize=9.5,
            fontname="helv",
            color=_COLOR_MUTED,
        )
        self.y += 20
        self.add_divider()

    def add_divider(self) -> None:
        self._ensure_space(12)
        self.page.draw_line(
            (_MARGIN_X, self.y),
            (_PAGE_WIDTH - _MARGIN_X, self.y),
            color=_COLOR_BORDER,
            width=0.8,
        )
        self.y += 14

    def add_section_heading(self, heading: str) -> None:
        self._ensure_space(28)
        self.page.insert_text(
            (_MARGIN_X, self.y + 12),
            _safe_text(heading),
            fontsize=12.5,
            fontname="helv",
            color=_COLOR_PRIMARY,
        )
        self.y += 22

    def add_paragraph(
        self,
        text: str,
        fontsize: float = 10.0,
        color: tuple[float, float, float] = _COLOR_DARK,
        wrap_chars: int = 86,
        indent: float = 0.0,
    ) -> None:
        clean = _safe_text(text)
        lines: list[str] = []
        for raw_line in clean.split("\n"):
            wrapped = textwrap.wrap(raw_line, width=wrap_chars) or [""]
            lines.extend(wrapped)

        line_height = fontsize * 1.42
        for line in lines:
            self._ensure_space(line_height + 2)
            self.page.insert_text(
                (_MARGIN_X + indent, self.y + fontsize),
                line,
                fontsize=fontsize,
                fontname="helv",
                color=color,
            )
            self.y += line_height
        self.y += 4

    def add_kv_row(
        self,
        label: str,
        value: str,
        value_color: tuple[float, float, float] = _COLOR_DARK,
    ) -> None:
        wrapped = textwrap.wrap(_safe_text(value), width=56) or [""]
        line_h = 15.0
        self._ensure_space(line_h * len(wrapped) + 4)
        self.page.insert_text(
            (_MARGIN_X, self.y + 10),
            _safe_text(label),
            fontsize=10,
            fontname="helv",
            color=_COLOR_MUTED,
        )
        for idx, line in enumerate(wrapped):
            self.page.insert_text(
                (_MARGIN_X + 165, self.y + 10 + idx * line_h),
                line,
                fontsize=10,
                fontname="helv",
                color=value_color,
            )
        self.y += line_h * len(wrapped) + 3

    def add_metric_cards(self, metrics: list[tuple[str, str, tuple[float, float, float]]]) -> None:
        if not metrics:
            return
        self._ensure_space(64)
        gap = 10.0
        card_w = (_CONTENT_WIDTH - gap * (len(metrics) - 1)) / len(metrics)
        card_h = 52.0

        for idx, (label, value, accent) in enumerate(metrics):
            x0 = _MARGIN_X + idx * (card_w + gap)
            rect = pymupdf.Rect(x0, self.y, x0 + card_w, self.y + card_h)
            self.page.draw_rect(rect, color=_COLOR_BORDER, fill=_COLOR_BG_LIGHT, width=0.8)
            self.page.insert_text(
                (x0 + 10, self.y + 17),
                _safe_text(label),
                fontsize=8.5,
                fontname="helv",
                color=_COLOR_MUTED,
            )
            self.page.insert_text(
                (x0 + 10, self.y + 39),
                _safe_text(value),
                fontsize=15,
                fontname="helv",
                color=accent,
            )

        self.y += card_h + 16

    def finalize(self) -> bytes:
        total_pages = len(self.doc)
        generated_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        for idx, page in enumerate(self.doc, start=1):
            footer_y = _PAGE_HEIGHT - 24
            page.insert_text(
                (_MARGIN_X, footer_y),
                f"Assignment Similarity Detector  |  Generated {generated_str}",
                fontsize=8,
                fontname="helv",
                color=_COLOR_MUTED,
            )
            page.insert_text(
                (_PAGE_WIDTH - _MARGIN_X - 52, footer_y),
                f"Page {idx} of {total_pages}",
                fontsize=8,
                fontname="helv",
                color=_COLOR_MUTED,
            )
        pdf_bytes = self.doc.tobytes()
        self.doc.close()
        return pdf_bytes


def build_comparison_report_pdf(report: dict[str, Any]) -> bytes:
    """Build a detailed PDF report for a single pairwise comparison."""
    assignment_a = str(report.get("assignment_a", "Assignment A"))
    assignment_b = str(report.get("assignment_b", "Assignment B"))
    similarity_pct = float(report.get("similarity_percentage", 0.0))
    tfidf_pct = float(report.get("tfidf_percentage", 0.0))
    ngram_pct = float(report.get("ngram_percentage", 0.0))
    category = str(report.get("similarity_category", "Low"))
    passages = report.get("matched_passages") or []
    created_at = _format_timestamp(report.get("created_at", ""))
    disclaimer = str(
        report.get(
            "disclaimer",
            "Similarity scores are review indicators for instructors and do not constitute standalone proof of plagiarism.",
        )
    )

    builder = _PdfBuilder(f"Similarity Report: {assignment_a} vs {assignment_b}")
    builder.add_header(
        "Assignment Similarity Comparison Report",
        f"Report #{report.get('id', '-')}  |  Analyzed: {created_at}",
    )

    builder.add_metric_cards(
        [
            ("Overall Similarity", f"{similarity_pct:.1f}%", _category_color(category)),
            ("Category", category, _category_color(category)),
            ("TF-IDF Score", f"{tfidf_pct:.1f}%", _COLOR_PRIMARY),
            ("N-gram Overlap", f"{ngram_pct:.1f}%", _COLOR_DARK),
        ]
    )

    builder.add_section_heading("Comparison Overview")
    builder.add_kv_row("Assignment A:", assignment_a)
    builder.add_kv_row("Assignment B:", assignment_b)
    builder.add_kv_row("Matched Passages:", str(len(passages)))
    builder.add_kv_row("Similarity Level:", category, value_color=_category_color(category))
    builder.y += 6

    builder.add_section_heading("Matched Passages")
    if not passages:
        builder.add_paragraph(
            "No matching passages exceeded the configured passage similarity threshold.",
            color=_COLOR_MUTED,
        )
    else:
        for idx, passage in enumerate(passages, start=1):
            p_pct = float(passage.get("similarity_percentage", 0.0))
            builder.add_paragraph(
                f"Match #{idx}  (Similarity: {p_pct:.1f}%)",
                fontsize=10.5,
                color=_COLOR_PRIMARY,
            )
            builder.add_paragraph(
                f"{assignment_a}: {passage.get('passage_a', '')}",
                fontsize=9.5,
                color=_COLOR_DARK,
                wrap_chars=82,
                indent=10,
            )
            builder.add_paragraph(
                f"{assignment_b}: {passage.get('passage_b', '')}",
                fontsize=9.5,
                color=_COLOR_MUTED,
                wrap_chars=82,
                indent=10,
            )
            builder.add_divider()

    builder.add_section_heading("Academic Review Notice")
    builder.add_paragraph(disclaimer, fontsize=9.0, color=_COLOR_MUTED, wrap_chars=92)

    return builder.finalize()


def build_summary_report_pdf(summary: dict[str, Any]) -> bytes:
    """Build an overall PDF summary report across all stored similarity analyses."""
    stats = summary.get("stats") or {}
    distribution = summary.get("distribution") or {}
    top_matches = summary.get("top_matches") or []
    disclaimer = str(
        summary.get(
            "disclaimer",
            "Similarity scores are review indicators for instructors and do not constitute standalone proof of plagiarism.",
        )
    )

    builder = _PdfBuilder("Assignment Similarity Summary Report")
    builder.add_header(
        "Assignment Similarity Summary Report",
        "Comprehensive overview of uploaded assignments and pairwise similarity results",
    )

    builder.add_metric_cards(
        [
            ("Total Assignments", str(stats.get("total_assignments", 0)), _COLOR_DARK),
            ("Total Analyses", str(stats.get("total_analyses", 0)), _COLOR_PRIMARY),
            ("High Similarity", str(stats.get("high_similarity_cases", 0)), _COLOR_HIGH),
            (
                "Avg Similarity",
                f"{float(stats.get('average_similarity', 0.0)):.1f}%",
                _COLOR_DARK,
            ),
        ]
    )

    builder.add_section_heading("Similarity Distribution")
    builder.add_kv_row("High Similarity:", str(distribution.get("high", 0)), _COLOR_HIGH)
    builder.add_kv_row("Medium Similarity:", str(distribution.get("medium", 0)), _COLOR_MEDIUM)
    builder.add_kv_row("Low Similarity:", str(distribution.get("low", 0)), _COLOR_LOW)
    builder.y += 6

    builder.add_section_heading("Most Similar Assignment Pairs")
    if not top_matches:
        builder.add_paragraph(
            "No similarity analyses have been recorded yet.",
            color=_COLOR_MUTED,
        )
    else:
        for idx, item in enumerate(top_matches, start=1):
            pair_label = f"{idx}. {item.get('assignment_a', '')}  vs  {item.get('assignment_b', '')}"
            score_label = (
                f"{float(item.get('similarity_percentage', 0.0)):.1f}% "
                f"({item.get('similarity_category', 'Low')})  |  "
                f"Matched passages: {item.get('matched_passage_count', 0)}"
            )
            builder.add_paragraph(pair_label, fontsize=10.0, color=_COLOR_DARK)
            builder.add_paragraph(
                score_label,
                fontsize=9.0,
                color=_category_color(str(item.get("similarity_category", "Low"))),
                indent=12,
            )

    builder.add_divider()
    builder.add_section_heading("Academic Review Notice")
    builder.add_paragraph(disclaimer, fontsize=9.0, color=_COLOR_MUTED, wrap_chars=92)

    return builder.finalize()
