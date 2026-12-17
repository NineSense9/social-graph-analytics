from __future__ import annotations

import io
import math
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from xml.sax.saxutils import escape as xml_escape

from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# ============================================================
# Palette & Design Tokens (Swiss-Editorial Print Theme)
# ============================================================
C_INK = colors.HexColor("#0F172A")
C_INK_2 = colors.HexColor("#334155")
C_MUTED = colors.HexColor("#64748B")
C_BORDER = colors.HexColor("#E2E8F0")
C_BORDER_STRONG = colors.HexColor("#CBD5E1")
C_BG_TINT = colors.HexColor("#F8FAFC")
C_BG_HEAD = colors.HexColor("#1E293B")
C_ACCENT = colors.HexColor("#2563EB")
C_ACCENT_SOFT = colors.HexColor("#EFF6FF")
C_ACCENT_BORDER = colors.HexColor("#BFDBFE")
C_DANGER = colors.HexColor("#DC2626")
C_DANGER_SOFT = colors.HexColor("#FEF2F2")
C_SUCCESS = colors.HexColor("#059669")
C_SUCCESS_SOFT = colors.HexColor("#ECFDF5")
C_WARN = colors.HexColor("#D97706")
C_WARN_SOFT = colors.HexColor("#FFFBEB")

DEPT_PALETTE = [
    "#2563EB",
    "#6366F1",
    "#8B5CF6",
    "#EC4899",
    "#F59E0B",
    "#14B8A6",
    "#0EA5E9",
    "#10B981",
]

METHOD_META: dict[str, dict[str, str]] = {
    "zscore": {"name": "多维 Z-Score", "short": "Z-Score", "category": "统计基线", "color": "#94A3B8"},
    "lof": {"name": "局部离群因子 LOF", "short": "LOF", "category": "密度模型", "color": "#0EA5E9"},
    "isolation_forest": {"name": "孤立森林", "short": "孤立森林", "category": "随机树集成", "color": "#8B5CF6"},
    "embedding_if": {"name": "谱图嵌入 + 孤立森林", "short": "谱图嵌入+IF", "category": "图谱融合", "color": "#2563EB"},
}

ANOMALY_TYPE_LABELS: dict[str, str] = {
    "normal": "正常账号",
    "spammer": "刷粉营销号",
    "clique": "水军互关团伙",
    "random_bot": "跨社群机器号",
}

FEATURE_LABELS: list[tuple[str, str, str]] = [
    ("degree", "总连接数", "d"),
    ("in_out_ratio", "出入度比", "f2"),
    ("clustering_coef", "聚类系数", "f3"),
    ("pagerank", "PageRank 影响力", "f4"),
    ("avg_neighbor_degree", "邻居平均度数", "f1"),
    ("reciprocity", "互关比例", "pct"),
]

PAGE_W, PAGE_H = A4
MARGIN_X = 36.0
MARGIN_TOP = 50.0
MARGIN_BOTTOM = 44.0
CONTENT_W = PAGE_W - MARGIN_X * 2

_FONTS_READY = False
FONT_REG = "CN"
FONT_BOLD = "CN-Bold"
FONT_MONO = "Courier"


def _ensure_fonts() -> None:
    """Register a crisp CJK sans-serif font family with cross-platform fallback."""
    global _FONTS_READY, FONT_REG, FONT_BOLD, FONT_MONO
    if _FONTS_READY:
        return

    tt_candidates = [
        (Path(r"C:\Windows\Fonts\msyh.ttc"), 0, Path(r"C:\Windows\Fonts\msyhbd.ttc"), 0),
        (Path(r"C:\Windows\Fonts\Deng.ttf"), None, Path(r"C:\Windows\Fonts\Dengb.ttf"), None),
        (Path(r"C:\Windows\Fonts\simhei.ttf"), None, Path(r"C:\Windows\Fonts\simhei.ttf"), None),
        (Path("/System/Library/Fonts/PingFang.ttc"), 0, Path("/System/Library/Fonts/PingFang.ttc"), 2),
        (
            Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
            0,
            Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
            0,
        ),
        (
            Path("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"),
            0,
            Path("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"),
            0,
        ),
    ]

    registered = False
    for reg_p, reg_idx, bold_p, bold_idx in tt_candidates:
        if not reg_p.is_file():
            continue
        try:
            if reg_idx is not None:
                pdfmetrics.registerFont(TTFont("CN", str(reg_p), subfontIndex=reg_idx))
            else:
                pdfmetrics.registerFont(TTFont("CN", str(reg_p)))

            if bold_p.is_file():
                try:
                    if bold_idx is not None:
                        pdfmetrics.registerFont(TTFont("CN-Bold", str(bold_p), subfontIndex=bold_idx))
                    else:
                        pdfmetrics.registerFont(TTFont("CN-Bold", str(bold_p)))
                except Exception:
                    if reg_idx is not None:
                        pdfmetrics.registerFont(TTFont("CN-Bold", str(reg_p), subfontIndex=reg_idx))
                    else:
                        pdfmetrics.registerFont(TTFont("CN-Bold", str(reg_p)))
            else:
                if reg_idx is not None:
                    pdfmetrics.registerFont(TTFont("CN-Bold", str(reg_p), subfontIndex=reg_idx))
                else:
                    pdfmetrics.registerFont(TTFont("CN-Bold", str(reg_p)))

            pdfmetrics.registerFontFamily(
                "CN", normal="CN", bold="CN-Bold", italic="CN", boldItalic="CN-Bold"
            )
            FONT_REG = "CN"
            FONT_BOLD = "CN-Bold"
            registered = True
            break
        except Exception:
            continue

    if not registered:
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        FONT_REG = "STSong-Light"
        FONT_BOLD = "STSong-Light"

    consola = Path(r"C:\Windows\Fonts\consola.ttf")
    if consola.is_file():
        try:
            pdfmetrics.registerFont(TTFont("MONO", str(consola)))
            FONT_MONO = "MONO"
        except Exception:
            FONT_MONO = "Courier"

    _FONTS_READY = True


def _esc(val: Any) -> str:
    return xml_escape("" if val is None else str(val))


def _fmt_feature(val: float, kind: str) -> str:
    if kind == "d":
        return f"{int(round(val))}"
    if kind == "f1":
        return f"{val:.1f}"
    if kind == "f2":
        return f"{val:.2f}"
    if kind == "f3":
        return f"{val:.3f}"
    if kind == "f4":
        return f"{val:.4f}"
    if kind == "pct":
        return f"{val * 100:.1f}%"
    return f"{val:.2f}"


def _dept_hex(dept: str, index_map: dict[str, int]) -> str:
    if dept not in index_map:
        index_map[dept] = len(index_map)
    return DEPT_PALETTE[index_map[dept] % len(DEPT_PALETTE)]


def _styles() -> dict[str, ParagraphStyle]:
    _ensure_fonts()
    return {
        "banner_title": ParagraphStyle(
            "banner_title",
            fontName=FONT_BOLD,
            fontSize=17.5,
            leading=23,
            textColor=C_INK,
            wordWrap="CJK",
        ),
        "banner_sub": ParagraphStyle(
            "banner_sub",
            fontName=FONT_REG,
            fontSize=9.2,
            leading=14,
            textColor=C_INK_2,
            wordWrap="CJK",
        ),
        "banner_meta": ParagraphStyle(
            "banner_meta",
            fontName=FONT_REG,
            fontSize=8.2,
            leading=12,
            textColor=C_MUTED,
            wordWrap="CJK",
        ),
        "h2": ParagraphStyle(
            "h2",
            fontName=FONT_BOLD,
            fontSize=11.5,
            leading=16,
            textColor=C_INK,
            wordWrap="CJK",
            keepWithNext=True,
        ),
        "h2_sub": ParagraphStyle(
            "h2_sub",
            fontName=FONT_REG,
            fontSize=8.4,
            leading=12.5,
            textColor=C_MUTED,
            wordWrap="CJK",
            keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "body",
            fontName=FONT_REG,
            fontSize=9.0,
            leading=14.2,
            textColor=C_INK_2,
            wordWrap="CJK",
        ),
        "note": ParagraphStyle(
            "note",
            fontName=FONT_REG,
            fontSize=8.2,
            leading=12.5,
            textColor=C_MUTED,
            wordWrap="CJK",
        ),
        "th": ParagraphStyle(
            "th",
            fontName=FONT_BOLD,
            fontSize=8.2,
            leading=11.5,
            textColor=colors.white,
            wordWrap="CJK",
        ),
        "th_r": ParagraphStyle(
            "th_r",
            fontName=FONT_BOLD,
            fontSize=8.2,
            leading=11.5,
            textColor=colors.white,
            alignment=TA_RIGHT,
            wordWrap="CJK",
        ),
        "th_c": ParagraphStyle(
            "th_c",
            fontName=FONT_BOLD,
            fontSize=8.2,
            leading=11.5,
            textColor=colors.white,
            alignment=TA_CENTER,
            wordWrap="CJK",
        ),
        "td": ParagraphStyle(
            "td",
            fontName=FONT_REG,
            fontSize=8.2,
            leading=11.8,
            textColor=C_INK,
            wordWrap="CJK",
        ),
        "td_b": ParagraphStyle(
            "td_b",
            fontName=FONT_BOLD,
            fontSize=8.2,
            leading=11.8,
            textColor=C_INK,
            wordWrap="CJK",
        ),
        "td_r": ParagraphStyle(
            "td_r",
            fontName=FONT_REG,
            fontSize=8.2,
            leading=11.8,
            textColor=C_INK,
            alignment=TA_RIGHT,
            wordWrap="CJK",
        ),
        "td_rb": ParagraphStyle(
            "td_rb",
            fontName=FONT_BOLD,
            fontSize=8.2,
            leading=11.8,
            textColor=C_ACCENT,
            alignment=TA_RIGHT,
            wordWrap="CJK",
        ),
        "td_c": ParagraphStyle(
            "td_c",
            fontName=FONT_REG,
            fontSize=8.2,
            leading=11.8,
            textColor=C_INK,
            alignment=TA_CENTER,
            wordWrap="CJK",
        ),
        "kpi_label": ParagraphStyle(
            "kpi_label",
            fontName=FONT_REG,
            fontSize=8.0,
            leading=11,
            textColor=C_MUTED,
            wordWrap="CJK",
        ),
        "kpi_val": ParagraphStyle(
            "kpi_val",
            fontName=FONT_BOLD,
            fontSize=15.0,
            leading=19,
            textColor=C_INK,
            wordWrap="CJK",
        ),
        "kpi_hint": ParagraphStyle(
            "kpi_hint",
            fontName=FONT_REG,
            fontSize=7.6,
            leading=10.5,
            textColor=C_MUTED,
            wordWrap="CJK",
        ),
        "code": ParagraphStyle(
            "code",
            fontName=FONT_MONO,
            fontSize=8.0,
            leading=12.0,
            textColor=C_INK_2,
            wordWrap="CJK",
        ),
    }


def _make_canvas_cls(report_tag: str, footer_left: str):
    """Create a NumberedCanvas subclass stamping running header & Page X / Y footer."""

    class _NumberedCanvas(pdf_canvas.Canvas):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self._saved_page_states: list[dict[str, Any]] = []

        def showPage(self) -> None:
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self) -> None:
            total_pages = len(self._saved_page_states)
            for state in self._saved_page_states:
                self.__dict__.update(state)
                self._draw_chrome(total_pages)
                super().showPage()
            super().save()

        def _draw_chrome(self, total_pages: int) -> None:
            page_num = self._pageNumber
            self.saveState()

            # Top accent bar on page 1; clean running header on pages 2+
            if page_num == 1:
                self.setFillColor(C_ACCENT)
                self.rect(0, PAGE_H - 4, PAGE_W, 4, stroke=0, fill=1)
            else:
                self.setFont(FONT_REG, 8.0)
                self.setFillColor(C_MUTED)
                self.drawString(MARGIN_X, PAGE_H - 30, "面向社交网络的图数据管理与分析系统")
                self.drawRightString(PAGE_W - MARGIN_X, PAGE_H - 30, report_tag)
                self.setStrokeColor(C_BORDER)
                self.setLineWidth(0.5)
                self.line(MARGIN_X, PAGE_H - 35, PAGE_W - MARGIN_X, PAGE_H - 35)

            # Footer on every page
            self.setStrokeColor(C_BORDER)
            self.setLineWidth(0.5)
            self.line(MARGIN_X, 32, PAGE_W - MARGIN_X, 32)
            self.setFont(FONT_REG, 7.8)
            self.setFillColor(C_MUTED)
            self.drawString(MARGIN_X, 20, footer_left)
            self.drawRightString(PAGE_W - MARGIN_X, 20, f"第 {page_num} / {total_pages} 页")
            self.restoreState()

    return _NumberedCanvas


def _render_pdf(
    story: list[Any],
    *,
    title: str,
    report_tag: str,
    footer_left: str,
) -> bytes:
    _ensure_fonts()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=MARGIN_X,
        rightMargin=MARGIN_X,
        topMargin=MARGIN_TOP,
        bottomMargin=MARGIN_BOTTOM,
        title=title,
        author="面向社交网络的图数据管理与分析系统",
    )
    doc.build(story, canvasmaker=_make_canvas_cls(report_tag, footer_left))
    return buf.getvalue()


# ============================================================
# Reusable Layout Components
# ============================================================
def _build_banner(
    st: dict[str, ParagraphStyle],
    title: str,
    subtitle: str,
    meta_parts: list[str],
    accent_color: colors.Color = C_ACCENT,
) -> Table:
    meta_text = "  ·  ".join(_esc(m) for m in meta_parts if m)
    content = [
        [Paragraph(_esc(title), st["banner_title"])],
        [Paragraph(_esc(subtitle), st["banner_sub"])],
        [Paragraph(meta_text, st["banner_meta"])],
    ]
    tbl = Table(content, colWidths=[CONTENT_W])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), C_BG_TINT),
                ("BOX", (0, 0), (-1, -1), 0.6, C_BORDER),
                ("LINEBEFORE", (0, 0), (0, -1), 3.6, accent_color),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
                ("TOPPADDING", (0, 0), (0, 0), 11),
                ("BOTTOMPADDING", (0, 0), (0, 0), 2),
                ("TOPPADDING", (0, 1), (0, 1), 1),
                ("BOTTOMPADDING", (0, 1), (0, 1), 5),
                ("TOPPADDING", (0, 2), (0, 2), 2),
                ("BOTTOMPADDING", (0, 2), (0, 2), 10),
            ]
        )
    )
    return tbl


def _build_kpi_row(
    st: dict[str, ParagraphStyle],
    cards: list[tuple[str, str, str, str]],
) -> Table:
    """Build 3-4 side-by-side KPI cards: (label, value, hint, tone)."""
    n = len(cards)
    gap = 8.0
    card_w = (CONTENT_W - gap * (n - 1)) / n

    tone_color = {
        "default": C_INK,
        "accent": C_ACCENT,
        "danger": C_DANGER,
        "success": C_SUCCESS,
        "warn": C_WARN,
    }
    tone_bg = {
        "default": colors.white,
        "accent": C_ACCENT_SOFT,
        "danger": C_DANGER_SOFT,
        "success": C_SUCCESS_SOFT,
        "warn": C_WARN_SOFT,
    }

    row_cells: list[Any] = []
    col_widths: list[float] = []
    for idx, (label, value, hint, tone) in enumerate(cards):
        val_style = ParagraphStyle(
            f"kv_{idx}_{tone}",
            parent=st["kpi_val"],
            textColor=tone_color.get(tone, C_INK),
        )
        inner = Table(
            [
                [Paragraph(_esc(label), st["kpi_label"])],
                [Paragraph(_esc(value), val_style)],
                [Paragraph(_esc(hint), st["kpi_hint"])],
            ],
            colWidths=[card_w],
        )
        inner.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), tone_bg.get(tone, colors.white)),
                    ("BOX", (0, 0), (-1, -1), 0.6, C_BORDER),
                    ("LINEABOVE", (0, 0), (-1, 0), 2.0, tone_color.get(tone, C_BORDER_STRONG)),
                    ("LEFTPADDING", (0, 0), (-1, -1), 9),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                    ("TOPPADDING", (0, 0), (0, 0), 7),
                    ("BOTTOMPADDING", (0, 0), (0, 0), 2),
                    ("TOPPADDING", (0, 1), (0, 1), 1),
                    ("BOTTOMPADDING", (0, 1), (0, 1), 2),
                    ("TOPPADDING", (0, 2), (0, 2), 0),
                    ("BOTTOMPADDING", (0, 2), (0, 2), 7),
                ]
            )
        )
        row_cells.append(inner)
        col_widths.append(card_w)
        if idx < n - 1:
            row_cells.append("")
            col_widths.append(gap)

    outer = Table([row_cells], colWidths=col_widths)
    outer.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return outer


def _section_head(
    st: dict[str, ParagraphStyle], title: str, subtitle: Optional[str] = None
) -> list[Any]:
    rows: list[list[Any]] = [[Paragraph(_esc(title), st["h2"])]]
    cmds: list[Any] = [
        ("LINEBEFORE", (0, 0), (0, 0), 3.0, C_ACCENT),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, C_BORDER),
        ("LEFTPADDING", (0, 0), (0, 0), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (0, 0), 1),
        ("BOTTOMPADDING", (0, 0), (0, 0), 4),
    ]
    if subtitle:
        rows.append([Paragraph(_esc(subtitle), st["h2_sub"])])
        cmds.extend(
            [
                ("LEFTPADDING", (0, 1), (0, 1), 0),
                ("TOPPADDING", (0, 1), (0, 1), 4),
                ("BOTTOMPADDING", (0, 1), (0, 1), 2),
            ]
        )
    head_tbl = Table(rows, colWidths=[CONTENT_W])
    head_tbl.setStyle(TableStyle(cmds))
    head_tbl.keepWithNext = True
    return [Spacer(1, 11), head_tbl, Spacer(1, 5)]


def _build_table(
    st: dict[str, ParagraphStyle],
    headers: list[str],
    rows: list[list[Any]],
    col_widths: list[float],
    aligns: Optional[list[str]] = None,
    highlight_rows: Optional[set[int]] = None,
    danger_rows: Optional[set[int]] = None,
) -> Table:
    aligns = aligns or ["L"] * len(headers)
    th_row = []
    for h, a in zip(headers, aligns):
        style = st["th_r"] if a == "R" else (st["th_c"] if a == "C" else st["th"])
        th_row.append(Paragraph(_esc(h), style))

    body_rows: list[list[Any]] = [th_row]
    for r_idx, row in enumerate(rows):
        is_hl = bool(highlight_rows and r_idx in highlight_rows)
        formatted = []
        for val, a in zip(row, aligns):
            if isinstance(val, Paragraph):
                formatted.append(val)
                continue
            if a == "R":
                style = st["td_rb"] if is_hl else st["td_r"]
            elif a == "C":
                style = st["td_c"]
            else:
                style = st["td_b"] if is_hl else st["td"]
            formatted.append(Paragraph(_esc(val), style))
        body_rows.append(formatted)

    tbl = Table(body_rows, colWidths=col_widths, repeatRows=1)
    cmds: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), C_BG_HEAD),
        ("BOX", (0, 0), (-1, -1), 0.5, C_BORDER),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, C_BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, 0), 6),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
        ("TOPPADDING", (0, 1), (-1, -1), 4.8),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 4.8),
    ]
    for r_idx in range(len(rows)):
        row_num = r_idx + 1
        if highlight_rows and r_idx in highlight_rows:
            cmds.append(("BACKGROUND", (0, row_num), (-1, row_num), C_ACCENT_SOFT))
        elif danger_rows and r_idx in danger_rows:
            cmds.append(("BACKGROUND", (0, row_num), (-1, row_num), C_DANGER_SOFT))
        elif r_idx % 2 == 1:
            cmds.append(("BACKGROUND", (0, row_num), (-1, row_num), C_BG_TINT))
    tbl.setStyle(TableStyle(cmds))
    return tbl


def _build_code_box(st: dict[str, ParagraphStyle], code: str, title: str = "Cypher 查询语句") -> Table:
    safe_lines = "<br/>".join(_esc(line).replace(" ", "&nbsp;") for line in code.strip().splitlines())
    tbl = Table(
        [
            [Paragraph(f"<b>{_esc(title)}</b>", st["kpi_label"])],
            [Paragraph(safe_lines or "—", st["code"])],
        ],
        colWidths=[CONTENT_W],
    )
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), C_BG_TINT),
                ("BOX", (0, 0), (-1, -1), 0.6, C_BORDER),
                ("LINEBEFORE", (0, 0), (0, -1), 2.5, C_INK_2),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (0, 0), 7),
                ("BOTTOMPADDING", (0, 0), (0, 0), 3),
                ("TOPPADDING", (0, 1), (0, 1), 2),
                ("BOTTOMPADDING", (0, 1), (0, 1), 8),
            ]
        )
    )
    return tbl


# ============================================================
# Vector Charts (ReportLab Drawing)
# ============================================================
def _draw_horizontal_bars(
    items: list[tuple[str, float, str, str]],
    width: float = CONTENT_W,
    max_val: Optional[float] = None,
    label_w: float = 112.0,
    right_w: float = 82.0,
) -> Drawing:
    """Clean horizontal bar chart with rounded bars and exact value readouts."""
    row_h = 20.0
    pad_y = 10.0
    height = max(36.0, len(items) * row_h + pad_y * 2)
    d = Drawing(width, height)

    # Outer card container
    d.add(Rect(0, 0, width, height, fillColor=colors.white, strokeColor=C_BORDER, strokeWidth=0.6, rx=4, ry=4))

    bar_x = label_w + 12
    bar_w = max(40.0, width - bar_x - right_w - 14)
    ceiling = max_val if max_val and max_val > 0 else max((v for _, v, _, _ in items), default=1.0)
    if ceiling <= 0:
        ceiling = 1.0

    for idx, (label, val, hex_col, right_txt) in enumerate(items):
        cy = height - pad_y - idx * row_h - row_h / 2
        short_lbl = label if len(label) <= 11 else label[:10] + "…"
        d.add(String(12, cy - 3.2, short_lbl, fontName=FONT_REG, fontSize=8.3, fillColor=C_INK_2))

        # Track
        track_h = 9.0
        d.add(
            Rect(
                bar_x,
                cy - track_h / 2,
                bar_w,
                track_h,
                fillColor=colors.HexColor("#F1F5F9"),
                strokeColor=None,
                strokeWidth=0,
                rx=3,
                ry=3,
            )
        )
        # Filled bar
        ratio = max(0.0, min(1.0, val / ceiling))
        fill_w = max(3.0, bar_w * ratio) if val > 0 else 0.0
        if fill_w > 0:
            d.add(
                Rect(
                    bar_x,
                    cy - track_h / 2,
                    fill_w,
                    track_h,
                    fillColor=colors.HexColor(hex_col),
                    strokeColor=None,
                    strokeWidth=0,
                    rx=3,
                    ry=3,
                )
            )
        d.add(
            String(
                width - 12,
                cy - 3.2,
                right_txt,
                fontName=FONT_BOLD,
                fontSize=8.2,
                fillColor=C_INK,
                textAnchor="end",
            )
        )
    return d


def _draw_grouped_metric_bars(method_results: list[dict[str, Any]], width: float = CONTENT_W) -> Drawing:
    """Grouped vertical bar chart comparing Precision / Recall / F1 / ROC-AUC across methods."""
    height = 176.0
    d = Drawing(width, height)
    d.add(Rect(0, 0, width, height, fillColor=colors.white, strokeColor=C_BORDER, strokeWidth=0.6, rx=4, ry=4))

    metrics = [
        ("precision", "精确率 Precision"),
        ("recall", "召回率 Recall"),
        ("f1", "综合 F1"),
        ("auc", "ROC-AUC"),
    ]
    n_m = max(1, len(method_results))

    # Top Legend
    lx = 16.0
    ly = height - 18.0
    for mr in method_results:
        mid = str(mr.get("method", ""))
        meta = METHOD_META.get(mid, {"short": mid, "color": "#2563EB"})
        d.add(
            Rect(
                lx,
                ly - 1,
                9,
                7,
                fillColor=colors.HexColor(meta["color"]),
                strokeColor=None,
                strokeWidth=0,
                rx=1.5,
                ry=1.5,
            )
        )
        d.add(String(lx + 13, ly - 0.5, meta["short"], fontName=FONT_REG, fontSize=8.0, fillColor=C_INK_2))
        lx += 24 + len(meta["short"]) * 7.2 + 12

    plot_l = 36.0
    plot_r = width - 16.0
    plot_b = 26.0
    plot_t = height - 34.0
    plot_w = plot_r - plot_l
    plot_h = plot_t - plot_b

    # Horizontal gridlines
    for tick in (0.0, 0.25, 0.5, 0.75, 1.0):
        y = plot_b + tick * plot_h
        d.add(
            Line(
                plot_l,
                y,
                plot_r,
                y,
                strokeColor=C_BORDER if tick > 0 else C_BORDER_STRONG,
                strokeWidth=0.5,
                strokeDashArray=[2, 2] if tick > 0 else None,
            )
        )
        d.add(
            String(
                plot_l - 5,
                y - 2.8,
                f"{tick:.2f}",
                fontName=FONT_REG,
                fontSize=7.2,
                fillColor=C_MUTED,
                textAnchor="end",
            )
        )

    group_w = plot_w / len(metrics)
    inner_w = group_w * 0.72
    gap = 4.0
    bar_w = max(8.0, (inner_w - gap * (n_m - 1)) / n_m)

    for g_idx, (m_key, m_label) in enumerate(metrics):
        gx_center = plot_l + (g_idx + 0.5) * group_w
        start_x = gx_center - (bar_w * n_m + gap * (n_m - 1)) / 2
        for m_idx, mr in enumerate(method_results):
            val = float(mr.get(m_key) or 0.0)
            val = max(0.0, min(1.0, val))
            mid = str(mr.get("method", ""))
            col = METHOD_META.get(mid, {"color": "#2563EB"})["color"]
            bx = start_x + m_idx * (bar_w + gap)
            bh = val * plot_h
            if bh > 0.5:
                d.add(
                    Rect(
                        bx,
                        plot_b,
                        bar_w,
                        bh,
                        fillColor=colors.HexColor(col),
                        strokeColor=None,
                        strokeWidth=0,
                        rx=2,
                        ry=2,
                    )
                )
            d.add(
                String(
                    bx + bar_w / 2,
                    plot_b + bh + 3.2,
                    f"{val:.2f}",
                    fontName=FONT_REG,
                    fontSize=6.7,
                    fillColor=C_INK_2,
                    textAnchor="middle",
                )
            )
        d.add(
            String(
                gx_center,
                10.5,
                m_label,
                fontName=FONT_BOLD,
                fontSize=8.0,
                fillColor=C_INK,
                textAnchor="middle",
            )
        )
    return d


def _lerp_blue(t: float) -> colors.Color:
    """Interpolate cleanly from #F1F5F9 (t=0) to #2563EB (t=1)."""
    t = max(0.0, min(1.0, t))
    r = (241 + (37 - 241) * t) / 255.0
    g = (245 + (99 - 245) * t) / 255.0
    b = (249 + (235 - 249) * t) / 255.0
    return colors.Color(r, g, b)


def _draw_jaccard_heatmap(
    overlap: dict[str, Any], method_results: list[dict[str, Any]], width: float = 252.0
) -> Drawing:
    """4x4 pairwise Jaccard consensus heatmap."""
    height = 178.0
    d = Drawing(width, height)
    d.add(Rect(0, 0, width, height, fillColor=colors.white, strokeColor=C_BORDER, strokeWidth=0.6, rx=4, ry=4))

    d.add(String(12, height - 16, "四算法预测 Jaccard 一致性矩阵", fontName=FONT_BOLD, fontSize=8.6, fillColor=C_INK))

    mids = [str(m.get("method", "")) for m in method_results]
    n = len(mids)
    if n == 0:
        return d

    pw = overlap.get("pairwise_jaccard") or {}
    left_m = 62.0
    top_y = height - 38.0
    grid_w = width - left_m - 14.0
    grid_h = top_y - 26.0
    cell_w = grid_w / n
    cell_h = grid_h / n

    for idx, mid in enumerate(mids):
        short = METHOD_META.get(mid, {"short": mid})["short"]
        cx = left_m + (idx + 0.5) * cell_w
        cy = top_y - (idx + 0.5) * cell_h
        d.add(String(cx, top_y + 5, short, fontName=FONT_REG, fontSize=7.0, fillColor=C_MUTED, textAnchor="middle"))
        d.add(String(left_m - 5, cy - 2.5, short, fontName=FONT_REG, fontSize=7.2, fillColor=C_INK_2, textAnchor="end"))

    for r_i, m1 in enumerate(mids):
        for c_i, m2 in enumerate(mids):
            if r_i == c_i:
                val = 1.0
            else:
                k1 = f"{m1}_vs_{m2}"
                k2 = f"{m2}_vs_{m1}"
                val = float(pw.get(k1, pw.get(k2, 0.0)))
            x = left_m + c_i * cell_w + 1.5
            y = top_y - (r_i + 1) * cell_h + 1.5
            d.add(
                Rect(
                    x,
                    y,
                    cell_w - 3.0,
                    cell_h - 3.0,
                    fillColor=_lerp_blue(val),
                    strokeColor=colors.white,
                    strokeWidth=0.5,
                    rx=2.5,
                    ry=2.5,
                )
            )
            txt_col = colors.white if val >= 0.58 else C_INK
            d.add(
                String(
                    x + (cell_w - 3.0) / 2,
                    y + (cell_h - 3.0) / 2 - 2.6,
                    f"{val:.2f}",
                    fontName=FONT_BOLD,
                    fontSize=7.8,
                    fillColor=txt_col,
                    textAnchor="middle",
                )
            )

    cc = int(overlap.get("consensus_count", 0))
    d.add(
        String(
            12,
            10,
            f"四算法共同锁定高置信度异常：{cc} 个节点",
            fontName=FONT_REG,
            fontSize=7.6,
            fillColor=C_MUTED,
        )
    )
    return d


def _draw_score_curve(rankings: list[dict[str, Any]], width: float = 255.0) -> Drawing:
    """Ranked anomaly score curve with ground-truth markers and cutoff line."""
    height = 178.0
    d = Drawing(width, height)
    d.add(Rect(0, 0, width, height, fillColor=colors.white, strokeColor=C_BORDER, strokeWidth=0.6, rx=4, ry=4))

    d.add(String(12, height - 16, "Top-N 异常得分排序与阈值断崖", fontName=FONT_BOLD, fontSize=8.6, fillColor=C_INK))

    pts_data = rankings[:40]
    if not pts_data:
        return d

    plot_l = 32.0
    plot_r = width - 14.0
    plot_b = 28.0
    plot_t = height - 34.0
    plot_w = plot_r - plot_l
    plot_h = plot_t - plot_b

    scores = [float(r.get("anomaly_score", 0.0)) for r in pts_data]
    s_max = max(scores) if scores else 1.0
    s_max = max(s_max, 0.01)

    for frac in (0.0, 0.5, 1.0):
        y = plot_b + frac * plot_h
        d.add(
            Line(
                plot_l,
                y,
                plot_r,
                y,
                strokeColor=C_BORDER if frac > 0 else C_BORDER_STRONG,
                strokeWidth=0.5,
                strokeDashArray=[2, 2] if frac > 0 else None,
            )
        )
        d.add(
            String(
                plot_l - 4,
                y - 2.6,
                f"{s_max * frac:.2f}",
                fontName=FONT_REG,
                fontSize=7.0,
                fillColor=C_MUTED,
                textAnchor="end",
            )
        )

    n = len(pts_data)
    coords: list[float] = []
    xy_list: list[tuple[float, float]] = []
    cutoff_score: Optional[float] = None
    for idx, item in enumerate(pts_data):
        x = plot_l + (idx / max(1, n - 1)) * plot_w
        y = plot_b + (float(item.get("anomaly_score", 0.0)) / s_max) * plot_h
        coords.extend([x, y])
        xy_list.append((x, y))
        if int(item.get("predicted_anomaly", 0)) == 1:
            cutoff_score = float(item.get("anomaly_score", 0.0))

    # Soft area under curve
    if len(xy_list) >= 2:
        poly_pts = [plot_l, plot_b] + coords + [xy_list[-1][0], plot_b]
        d.add(Polygon(poly_pts, fillColor=colors.HexColor("#EFF6FF"), strokeColor=None, strokeWidth=0))
        d.add(PolyLine(coords, strokeColor=C_ACCENT, strokeWidth=1.5))

    # Cutoff threshold line
    if cutoff_score is not None:
        cy = plot_b + (cutoff_score / s_max) * plot_h
        d.add(Line(plot_l, cy, plot_r, cy, strokeColor=C_DANGER, strokeWidth=0.9, strokeDashArray=[3, 2]))
        d.add(
            String(
                plot_r,
                min(plot_t - 4, cy + 4),
                f"判定阈值 {cutoff_score:.2f}",
                fontName=FONT_REG,
                fontSize=7.0,
                fillColor=C_DANGER,
                textAnchor="end",
            )
        )

    # Dots for anomalies
    for item, (x, y) in zip(pts_data, xy_list):
        if int(item.get("is_anomaly", 0)) == 1:
            d.add(Circle(x, y, 2.6, fillColor=C_DANGER, strokeColor=colors.white, strokeWidth=0.6))

    d.add(String(plot_l, 11, "排名 1", fontName=FONT_REG, fontSize=7.2, fillColor=C_MUTED))
    d.add(
        String(
            plot_r,
            11,
            f"排名 {n}  (红点为真实异常)",
            fontName=FONT_REG,
            fontSize=7.2,
            fillColor=C_MUTED,
            textAnchor="end",
        )
    )
    return d


def _draw_path_chain(nodes: list[dict[str, Any]], width: float = CONTENT_W) -> Drawing:
    """Visual path chain showing Start -> Intermediate -> End nodes."""
    per_row = 4
    rows = max(1, math.ceil(len(nodes) / per_row))
    row_h = 54.0
    height = rows * row_h + 18.0
    d = Drawing(width, height)
    d.add(Rect(0, 0, width, height, fillColor=C_BG_TINT, strokeColor=C_BORDER, strokeWidth=0.6, rx=4, ry=4))

    box_w = 112.0
    box_h = 38.0
    arrow_w = 18.0

    for idx, node in enumerate(nodes):
        r = idx // per_row
        c = idx % per_row
        row_count = min(per_row, len(nodes) - r * per_row)
        total_w = row_count * box_w + max(0, row_count - 1) * arrow_w
        start_x = (width - total_w) / 2
        x = start_x + c * (box_w + arrow_w)
        y = height - 10.0 - (r + 1) * row_h + (row_h - box_h) / 2

        is_end = idx == 0 or idx == len(nodes) - 1
        is_anom = int(node.get("is_anomaly", 0) or 0) == 1
        border = C_DANGER if is_anom else (C_ACCENT if is_end else C_BORDER_STRONG)
        fill = C_DANGER_SOFT if is_anom else (C_ACCENT_SOFT if is_end else colors.white)

        d.add(Rect(x, y, box_w, box_h, fillColor=fill, strokeColor=border, strokeWidth=1.0 if is_end else 0.7, rx=5, ry=5))

        role_tag = "起点" if idx == 0 else ("终点" if idx == len(nodes) - 1 else f"第 {idx} 跳")
        name = str(node.get("nickname") or node.get("id") or "")
        if len(name) > 8:
            name = name[:7] + "…"
        dept = str(node.get("department") or "未分组")
        if len(dept) > 8:
            dept = dept[:7] + "…"

        d.add(String(x + 8, y + box_h - 13, f"[{role_tag}] {name}", fontName=FONT_BOLD, fontSize=8.0, fillColor=C_INK))
        d.add(String(x + 8, y + 7, dept, fontName=FONT_REG, fontSize=7.2, fillColor=C_MUTED))

        if idx < len(nodes) - 1 and c < row_count - 1:
            ax1 = x + box_w + 3
            ax2 = x + box_w + arrow_w - 3
            ay = y + box_h / 2
            d.add(Line(ax1, ay, ax2, ay, strokeColor=C_ACCENT, strokeWidth=1.2))
            d.add(
                Polygon(
                    [ax2, ay, ax2 - 4.5, ay + 2.8, ax2 - 4.5, ay - 2.8],
                    fillColor=C_ACCENT,
                    strokeColor=None,
                    strokeWidth=0,
                )
            )

    return d


def _draw_checkup_bars(check_rows: list[dict[str, Any]], width: float = CONTENT_W) -> Drawing:
    """6D structural checkup strip: normal P10-P90 grey band + user dot marker."""
    row_h = 26.0
    pad_y = 10.0
    height = len(check_rows) * row_h + pad_y * 2
    d = Drawing(width, height)
    d.add(Rect(0, 0, width, height, fillColor=colors.white, strokeColor=C_BORDER, strokeWidth=0.6, rx=4, ry=4))

    label_x = 12.0
    bar_x = 122.0
    bar_w = 216.0
    val_x = bar_x + bar_w + 16.0

    for idx, item in enumerate(check_rows):
        cy = height - pad_y - idx * row_h - row_h / 2
        is_out = bool(item["dir"])
        d.add(String(label_x, cy - 3.2, item["label"], fontName=FONT_BOLD if is_out else FONT_REG, fontSize=8.4, fillColor=C_DANGER if is_out else C_INK))

        # Base track
        d.add(
            Rect(
                bar_x,
                cy - 3,
                bar_w,
                6,
                fillColor=colors.HexColor("#F1F5F9"),
                strokeColor=None,
                strokeWidth=0,
                rx=3,
                ry=3,
            )
        )
        # Normal P10-P90 band
        b_l = float(item["band_left"])
        b_r = float(item["band_right"])
        d.add(
            Rect(
                bar_x + bar_w * b_l,
                cy - 3,
                max(4.0, bar_w * (b_r - b_l)),
                6,
                fillColor=colors.HexColor("#CBD5E1"),
                strokeColor=None,
                strokeWidth=0,
                rx=3,
                ry=3,
            )
        )
        # User dot
        mx = bar_x + bar_w * float(item["marker"])
        dot_col = C_DANGER if is_out else C_ACCENT
        d.add(Circle(mx, cy, 4.5, fillColor=dot_col, strokeColor=colors.white, strokeWidth=1.0))

        # Value & normal range readout
        arrow = "↑ " if item["dir"] == "high" else ("↓ " if item["dir"] == "low" else "")
        d.add(String(val_x, cy - 3.2, f"{arrow}{item['text']}", fontName=FONT_BOLD, fontSize=8.6, fillColor=C_DANGER if is_out else C_INK))
        d.add(
            String(
                width - 12,
                cy - 3.2,
                f"常态 {item['range_text']}",
                fontName=FONT_REG,
                fontSize=7.6,
                fillColor=C_MUTED,
                textAnchor="end",
            )
        )
    return d


# ============================================================
# Report 1: Full Graph Overview PDF (/api/datasets/export?format=pdf)
# ============================================================
def build_graph_overview_pdf(
    users: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    storage_mode: str,
    dataset_name: str = "当前社交网络图谱",
) -> bytes:
    st = _styles()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    n_users = len(users)
    n_edges = len(edges)
    avg_deg = round((2.0 * n_edges / n_users), 2) if n_users else 0.0
    density = (n_edges / (n_users * (n_users - 1))) if n_users > 1 else 0.0
    anom_users = [u for u in users if int(u.get("is_anomaly", 0) or 0) == 1]
    n_anom = len(anom_users)
    anom_pct = (n_anom / n_users * 100.0) if n_users else 0.0
    pred_anom = sum(1 for u in users if int(u.get("predicted_anomaly", 0) or 0) == 1)

    dept_counter: Counter[str] = Counter()
    dept_deg_sum: Counter[str] = Counter()
    dept_anom: Counter[str] = Counter()
    type_counter: Counter[str] = Counter()

    for u in users:
        dept = str(u.get("department") or "未分组")
        dept_counter[dept] += 1
        dept_deg_sum[dept] += int(u.get("degree", 0) or 0)
        if int(u.get("is_anomaly", 0) or 0) == 1:
            dept_anom[dept] += 1
            atype = str(u.get("anomaly_type") or "normal")
            type_counter[atype] += 1

    storage_cn = "Neo4j 5 图数据库" if storage_mode == "neo4j" else "内存图引擎（降级）"
    story: list[Any] = []

    story.append(
        _build_banner(
            st,
            title=f"{dataset_name} · 图谱综合分析报告",
            subtitle="汇总社交网络节点规模、院系社群分布、异常账号结构特征及重点高风险节点明细，便于直接审阅与归档。",
            meta_parts=[
                f"数据源：{dataset_name}",
                f"存储后端：{storage_cn}",
                f"生成时间：{now_str}",
            ],
        )
    )
    story.append(Spacer(1, 10))
    story.append(
        _build_kpi_row(
            st,
            [
                ("用户节点总数", f"{n_users:,}", f"分布于 {len(dept_counter)} 个院系/社群", "accent"),
                ("关注关系总数", f"{n_edges:,}", f"平均连接度 {avg_deg:.2f}", "default"),
                ("网络拓扑密度", f"{density:.4f}", "有向图边密度 e / n(n-1)", "default"),
                (
                    "异常账号规模",
                    f"{n_anom:,}",
                    f"占比 {anom_pct:.1f}% · 模型检出 {pred_anom} 个",
                    "danger" if n_anom > 0 else "success",
                ),
            ],
        )
    )

    # Section 1: Department distribution
    story.extend(
        _section_head(
            st,
            "一、院系社群分布与活跃度统计",
            "统计各院系/社群的人数规模、全网占比、平均连接度及标注异常数。",
        )
    )
    dept_idx: dict[str, int] = {}
    sorted_depts = dept_counter.most_common(12)
    if sorted_depts:
        bar_items = [
            (
                d_name,
                float(cnt),
                _dept_hex(d_name, dept_idx),
                f"{cnt} 人 ({cnt / max(1, n_users) * 100:.1f}%)",
            )
            for d_name, cnt in sorted_depts
        ]
        story.append(_draw_horizontal_bars(bar_items, CONTENT_W))
        story.append(Spacer(1, 8))

        dept_rows = [
            [
                d_name,
                f"{cnt}",
                f"{cnt / max(1, n_users) * 100:.1f}%",
                f"{dept_deg_sum[d_name] / max(1, cnt):.2f}",
                f"{dept_anom[d_name]}",
            ]
            for d_name, cnt in sorted_depts
        ]
        story.append(
            _build_table(
                st,
                ["院系 / 社群", "人数", "全网占比", "平均连接数", "异常账号数"],
                dept_rows,
                [CONTENT_W * 0.36, CONTENT_W * 0.14, CONTENT_W * 0.16, CONTENT_W * 0.17, CONTENT_W * 0.17],
                ["L", "R", "R", "R", "R"],
            )
        )

    # Section 2: Anomaly breakdown & 6D feature averages
    story.extend(
        _section_head(
            st,
            "二、异常类型结构与 6 维拓扑特征均值对比",
            "对比正常账号与异常账号在连接规模、出入度比、局部聚类、PageRank 与互关比例上的结构差异。",
        )
    )
    if n_anom > 0:
        type_bars = [
            (
                ANOMALY_TYPE_LABELS.get(tk, tk),
                float(type_counter.get(tk, 0)),
                "#DC2626" if tk == "spammer" else ("#EA580C" if tk == "clique" else "#D97706"),
                f"{type_counter.get(tk, 0)} 个 ({type_counter.get(tk, 0) / max(1, n_anom) * 100:.0f}%)",
            )
            for tk in ("spammer", "clique", "random_bot")
            if type_counter.get(tk, 0) > 0
        ]
        if type_bars:
            story.append(_draw_horizontal_bars(type_bars, CONTENT_W, max_val=float(n_anom)))
            story.append(Spacer(1, 8))

    norm_users = [u for u in users if int(u.get("is_anomaly", 0) or 0) == 0]
    feat_rows = []
    for f_key, f_lbl, f_fmt in FEATURE_LABELS:
        n_avg = (
            sum(float(u.get(f_key, 0.0) or 0.0) for u in norm_users) / len(norm_users)
            if norm_users
            else 0.0
        )
        a_avg = (
            sum(float(u.get(f_key, 0.0) or 0.0) for u in anom_users) / len(anom_users)
            if anom_users
            else 0.0
        )
        ratio_txt = f"{a_avg / n_avg:.2f}x" if (anom_users and n_avg > 1e-9) else "—"
        feat_rows.append(
            [
                f_lbl,
                _fmt_feature(n_avg, f_fmt),
                _fmt_feature(a_avg, f_fmt) if anom_users else "无标注异常",
                ratio_txt,
            ]
        )
    story.append(
        _build_table(
            st,
            ["结构特征维度", "正常群体均值", "异常群体均值", "异常 / 正常倍率"],
            feat_rows,
            [CONTENT_W * 0.34, CONTENT_W * 0.22, CONTENT_W * 0.22, CONTENT_W * 0.22],
            ["L", "R", "R", "R"],
        )
    )

    # Section 3: Top-20 Priority Nodes (anomalies + high-degree hubs)
    story.extend(
        _section_head(
            st,
            "三、重点关注节点清单（Top-20）",
            "优先按异常标注、模型异常得分与节点影响力（PageRank / 连接数）降序排列。",
        )
    )
    ranked_nodes = sorted(
        users,
        key=lambda u: (
            int(u.get("is_anomaly", 0) or 0),
            float(u.get("anomaly_score", 0.0) or 0.0),
            float(u.get("pagerank", 0.0) or 0.0),
            int(u.get("degree", 0) or 0),
        ),
        reverse=True,
    )[:20]

    node_rows = []
    danger_idx: set[int] = set()
    for idx, u in enumerate(ranked_nodes):
        is_a = int(u.get("is_anomaly", 0) or 0) == 1
        if is_a:
            danger_idx.add(idx)
        atype = ANOMALY_TYPE_LABELS.get(str(u.get("anomaly_type") or "normal"), "正常账号")
        status = atype if is_a else ("疑似异常" if int(u.get("predicted_anomaly", 0) or 0) == 1 else "正常")
        node_rows.append(
            [
                str(idx + 1),
                str(u.get("id", "")),
                str(u.get("nickname") or u.get("username") or u.get("id", "")),
                str(u.get("department") or "未分组"),
                str(int(u.get("degree", 0) or 0)),
                f"{float(u.get('clustering_coef', 0.0) or 0.0):.3f}",
                f"{float(u.get('reciprocity', 0.0) or 0.0) * 100:.0f}%",
                f"{float(u.get('anomaly_score', 0.0) or 0.0):.3f}",
                status,
            ]
        )
    if node_rows:
        story.append(
            _build_table(
                st,
                ["#", "ID", "昵称", "院系", "连接数", "聚类系数", "互关率", "异常得分", "账号状态"],
                node_rows,
                [26, 62, 86, 80, 40, 46, 40, 46, CONTENT_W - 426],
                ["C", "L", "L", "L", "R", "R", "R", "R", "C"],
                danger_rows=danger_idx,
            )
        )
    else:
        story.append(Paragraph("当前图数据库暂无用户节点。", st["note"]))

    story.append(Spacer(1, 8))
    story.append(
        Paragraph(
            f"注：本报告基于当前全图 {n_users:,} 位用户与 {n_edges:,} 条关注关系实时生成；如需使用 Excel 处理全部原始记录，可在数据管理页同步导出 users.csv 与 edges.csv。",
            st["note"],
        )
    )

    return _render_pdf(
        story,
        title=f"{dataset_name} - 图谱分析报告",
        report_tag="图谱综合分析报告",
        footer_left=f"数据源：{dataset_name}  ·  导出时间：{now_str}",
    )


# ============================================================
# Report 2: Anomaly Detection Evaluation PDF (/api/reports/anomaly-pdf)
# ============================================================
def build_anomaly_report_pdf(payload: dict[str, Any], dataset_name: str = "当前数据集") -> bytes:
    st = _styles()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    total_nodes = int(payload.get("total_nodes", 0))
    has_gt = bool(payload.get("has_ground_truth", False))
    gt_anoms = int(payload.get("ground_truth_anomalies", 0))
    contam = float(payload.get("contamination", 0.06))
    primary_method = str(payload.get("primary_method", "embedding_if"))
    method_results: list[dict[str, Any]] = list(payload.get("method_results") or [])
    overlap: dict[str, Any] = dict(payload.get("overlap_summary") or {})
    feat_avgs: dict[str, dict[str, float]] = dict(payload.get("feature_averages") or {})
    rankings: list[dict[str, Any]] = list(payload.get("rankings") or [])

    best_idx = -1
    best_m: Optional[dict[str, Any]] = None
    if has_gt and method_results:
        best_score = -1.0
        for idx, mr in enumerate(method_results):
            f1 = float(mr.get("f1") or 0.0)
            if f1 >= best_score and f1 > 0:
                best_score = f1
                best_idx = idx
                best_m = mr

    best_name = METHOD_META.get(str(best_m.get("method", "")), {"short": "—"})["short"] if best_m else METHOD_META.get(primary_method, {"short": primary_method})["short"]
    best_f1_str = f"F1 {float(best_m.get('f1') or 0):.2f}" if best_m else f"主榜 {best_name}"
    best_sub = (
        f"AUC {float(best_m.get('auc') or 0):.2f} · 命中 {best_m.get('tp', 0)}/{gt_anoms}"
        if best_m
        else "无真实标注对比"
    )
    consensus_cnt = int(overlap.get("consensus_count", 0))

    story: list[Any] = []
    story.append(
        _build_banner(
            st,
            title=f"社交网络异常检测评估报告 · {dataset_name}",
            subtitle="基于 6 维图结构拓扑特征与拉普拉斯谱图嵌入，对四种异常检测模型进行同场定量评估、分类型检出诊断与高风险榜单核查。",
            meta_parts=[
                f"数据集：{dataset_name}",
                f"排序主算法：{METHOD_META.get(primary_method, {'name': primary_method})['name']}",
                f"设定异常占比：{contam * 100:.1f}%",
                f"生成时间：{now_str}",
            ],
        )
    )
    story.append(Spacer(1, 10))
    story.append(
        _build_kpi_row(
            st,
            [
                ("检测账号总数", f"{total_nodes:,}", f"预设异常比例 {contam * 100:.1f}%", "default"),
                ("综合最优表现", best_f1_str, f"{best_name} · {best_sub}", "accent"),
                (
                    "真实标注异常",
                    f"{gt_anoms:,}" if has_gt else "无标注",
                    f"全网占比 {gt_anoms / max(1, total_nodes) * 100:.1f}%" if has_gt else "无监督检出模式",
                    "danger" if has_gt and gt_anoms > 0 else "default",
                ),
                ("四算法共识锁定", f"{consensus_cnt:,}", "全部模型一致判定的高置信节点", "success"),
            ],
        )
    )

    # Section 1: 4-Algorithm Metrics Table + Grouped Bar Chart
    story.extend(
        _section_head(
            st,
            "一、四种检测算法综合评估对比",
            "提取完全相同的 6 维拓扑特征，对比统计基线（Z-Score）、密度模型（LOF）、孤立森林及谱图嵌入融合模型的精确率、召回率、F1 与运行耗时。",
        )
    )
    if method_results:
        m_rows = []
        for idx, mr in enumerate(method_results):
            mid = str(mr.get("method", ""))
            meta = METHOD_META.get(mid, {"name": mid, "category": str(mr.get("category", ""))})
            tag = f"{meta['name']} ★" if idx == best_idx else meta["name"]
            if has_gt:
                m_rows.append(
                    [
                        tag,
                        meta["category"],
                        f"{float(mr.get('precision') or 0):.3f}",
                        f"{float(mr.get('recall') or 0):.3f}",
                        f"{float(mr.get('f1') or 0):.3f}",
                        f"{float(mr.get('auc') or 0):.3f}",
                        f"{mr.get('tp', 0)} / {mr.get('fp', 0)} / {mr.get('fn', 0)}",
                        f"{float(mr.get('runtime_ms') or 0):.1f} ms",
                    ]
                )
            else:
                m_rows.append(
                    [
                        tag,
                        meta["category"],
                        str(mr.get("predicted_count", 0)),
                        f"{float(mr.get('runtime_ms') or 0):.1f} ms",
                    ]
                )
        if has_gt:
            story.append(
                _build_table(
                    st,
                    ["检测算法", "方法类别", "Precision", "Recall", "F1 得分", "ROC-AUC", "TP/FP/FN", "耗时"],
                    m_rows,
                    [116, 62, 50, 48, 50, 52, 74, CONTENT_W - 452],
                    ["L", "C", "R", "R", "R", "R", "C", "R"],
                    highlight_rows={best_idx} if best_idx >= 0 else None,
                )
            )
            story.append(Spacer(1, 8))
            story.append(_draw_grouped_metric_bars(method_results, CONTENT_W))
        else:
            story.append(
                _build_table(
                    st,
                    ["检测算法", "方法类别", "检出异常节点数", "运行耗时"],
                    m_rows,
                    [CONTENT_W * 0.42, CONTENT_W * 0.22, CONTENT_W * 0.18, CONTENT_W * 0.18],
                    ["L", "C", "R", "R"],
                )
            )

    # Section 2: Per-type recall (if ground truth exists)
    if has_gt and method_results:
        story.extend(
            _section_head(
                st,
                "二、三类异常分算法检出率（Per-Type Recall）",
                "检验不同模型对「刷粉营销号」、「水军互关团伙」与「跨社群机器号」三类伪装形态的识别盲区与补强效果。",
            )
        )
        pt_rows = []
        for idx, mr in enumerate(method_results):
            mid = str(mr.get("method", ""))
            meta = METHOD_META.get(mid, {"name": mid})
            ptr = mr.get("per_type_recall") or {}

            def _pct(k: str) -> str:
                v = ptr.get(k)
                return "—" if v is None else f"{round(float(v) * 100)}%"

            pt_rows.append(
                [
                    meta["name"],
                    _pct("spammer"),
                    _pct("clique"),
                    _pct("random_bot"),
                    f"{float(mr.get('recall') or 0) * 100:.1f}%",
                ]
            )
        story.append(
            _build_table(
                st,
                ["检测算法", "刷粉营销号", "水军互关团伙", "跨社群机器号", "总体召回率"],
                pt_rows,
                [CONTENT_W * 0.34, CONTENT_W * 0.165, CONTENT_W * 0.165, CONTENT_W * 0.165, CONTENT_W * 0.165],
                ["L", "R", "R", "R", "R"],
                highlight_rows={best_idx} if best_idx >= 0 else None,
            )
        )

    # Section 3: Side-by-side Jaccard Heatmap & Score Separation Curve (keep heading + charts together)
    sec3_head = _section_head(
        st,
        "三、算法预测一致性与异常得分分离曲线",
        "左侧展示四种算法检出集合的两两 Jaccard 相似度；右侧展示主算法得分降序断崖及判定阈值位置。",
    )
    half_w = (CONTENT_W - 10.0) / 2
    pair_tbl = Table(
        [[_draw_jaccard_heatmap(overlap, method_results, half_w), "", _draw_score_curve(rankings, half_w)]],
        colWidths=[half_w, 10.0, half_w],
    )
    pair_tbl.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(KeepTogether(sec3_head + [pair_tbl]))

    # Section 4: 6D Feature comparison
    if feat_avgs and "normal" in feat_avgs and "anomaly" in feat_avgs:
        story.extend(
            _section_head(
                st,
                "四、6 维图结构特征均值对比（正常群体 vs 异常群体）",
                "异常账号在度数膨胀、单向关注失衡、局部聚类偏离或互关率塌缩等维度呈现显著统计差异。",
            )
        )
        f_rows = []
        n_map = feat_avgs.get("normal") or {}
        a_map = feat_avgs.get("anomaly") or {}
        for f_key, f_lbl, f_fmt in FEATURE_LABELS:
            nv = float(n_map.get(f_key, 0.0) or 0.0)
            av = float(a_map.get(f_key, 0.0) or 0.0)
            ratio = f"{av / nv:.2f}x" if nv > 1e-9 else "—"
            diff = "显著偏高" if (nv > 1e-9 and av / nv >= 1.5) else ("显著偏低" if (nv > 1e-9 and av / nv <= 0.6) else "温和偏离")
            f_rows.append([f_lbl, _fmt_feature(nv, f_fmt), _fmt_feature(av, f_fmt), ratio, diff])
        story.append(
            _build_table(
                st,
                ["结构特征", "正常账号均值", "异常账号均值", "异常 / 正常比", "偏离形态"],
                f_rows,
                [CONTENT_W * 0.28, CONTENT_W * 0.18, CONTENT_W * 0.18, CONTENT_W * 0.18, CONTENT_W * 0.18],
                ["L", "R", "R", "R", "C"],
            )
        )

    # Section 5: Top-25 Ranking table
    story.extend(
        _section_head(
            st,
            "五、Top-25 高异常得分重点核查名单",
            f"依据主算法（{METHOD_META.get(primary_method, {'name': primary_method})['name']}）综合得分降序展示，红色底纹代表真实标注为异常账号。",
        )
    )
    top_rows = []
    danger_r: set[int] = set()
    for idx, r in enumerate(rankings[:25]):
        is_a = int(r.get("is_anomaly", 0) or 0) == 1
        if is_a:
            danger_r.add(idx)
        atype = ANOMALY_TYPE_LABELS.get(str(r.get("anomaly_type") or "normal"), "正常")
        tag = str(r.get("eval_tag") or ("检出" if int(r.get("predicted_anomaly", 0) or 0) == 1 else "正常"))
        top_rows.append(
            [
                str(r.get("rank", idx + 1)),
                str(r.get("id", "")),
                str(r.get("nickname") or r.get("username") or r.get("id", "")),
                str(r.get("department") or "未分组"),
                f"{float(r.get('anomaly_score', 0.0) or 0.0):.3f}",
                atype if is_a else "正常",
                tag,
                str(int(r.get("degree", 0) or 0)),
                f"{float(r.get('clustering_coef', 0.0) or 0.0):.2f}",
                f"{float(r.get('reciprocity', 0.0) or 0.0) * 100:.0f}%",
            ]
        )
    if top_rows:
        story.append(
            _build_table(
                st,
                ["#", "ID", "昵称", "院系", "得分", "真实类型", "判定", "连接", "聚类", "互关"],
                top_rows,
                [26, 62, 84, 78, 38, 64, 36, 36, 36, CONTENT_W - 460],
                ["C", "L", "L", "L", "R", "C", "C", "R", "R", "R"],
                danger_rows=danger_r,
            )
        )

    return _render_pdf(
        story,
        title=f"异常检测分析报告 - {dataset_name}",
        report_tag="异常检测评估报告",
        footer_left=f"数据集：{dataset_name}  ·  异常检测分析报告  ·  {now_str}",
    )


# ============================================================
# Report 3: Relationship Query PDF (/api/reports/query-pdf)
# ============================================================
def build_query_report_pdf(payload: dict[str, Any]) -> bytes:
    st = _styles()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    q_type = str(payload.get("query_type", "path"))
    title = str(payload.get("title") or "社交关系查询分析报告")
    subtitle = str(payload.get("subtitle") or "")
    dataset_name = str(payload.get("dataset_name") or "当前数据集")
    query_time_ms = float(payload.get("query_time_ms") or 0.0)
    cypher = str(payload.get("cypher") or "")
    data = dict(payload.get("data") or {})

    type_label = {"path": "最短路径检索", "friends": "直接好友查询", "nhop": "N 跳邻居扩散"}.get(q_type, "关系查询")
    story: list[Any] = []
    story.append(
        _build_banner(
            st,
            title=title,
            subtitle=subtitle or f"基于 Neo4j 图数据库实时执行的{type_label}结果摘要与明细。",
            meta_parts=[
                f"查询模块：{type_label}",
                f"数据集：{dataset_name}",
                f"数据库查询耗时：{query_time_ms:.1f} ms",
                f"导出时间：{now_str}",
            ],
        )
    )
    story.append(Spacer(1, 10))

    if q_type == "path":
        reachable = bool(data.get("reachable", False))
        hops = data.get("hop_length")
        directed = bool(data.get("directed", False))
        nodes: list[dict[str, Any]] = list(data.get("nodes") or [])

        story.append(
            _build_kpi_row(
                st,
                [
                    ("可达状态", "已连通" if reachable else "不可达", "按关注方向" if directed else "不区分关注方向", "success" if reachable else "danger"),
                    ("最短路径跳数", f"{hops} 跳" if reachable and hops is not None else "—", f"途经 {max(0, len(nodes) - 2)} 位中间人" if reachable else "6 跳内无路径", "accent"),
                    ("链路成员总数", f"{len(nodes)} 人", "包含起点、中间节点与终点", "default"),
                    ("图查询响应", f"{query_time_ms:.1f} ms", "Neo4j shortestPath 实时耗时", "default"),
                ],
            )
        )

        if reachable and nodes:
            story.extend(_section_head(st, "一、最短关系链路示意图", "从起点依次沿关注边抵达终点的最短跳步连接序列。"))
            story.append(_draw_path_chain(nodes, CONTENT_W))

            story.extend(_section_head(st, "二、链路途经成员明细", "列出路径上所有节点的身份、院系、连接规模与异常标记。"))
            rows = []
            danger_r: set[int] = set()
            for idx, n in enumerate(nodes):
                is_a = int(n.get("is_anomaly", 0) or 0) == 1
                if is_a:
                    danger_r.add(idx)
                role = "起点" if idx == 0 else ("终点" if idx == len(nodes) - 1 else f"中间节点 #{idx}")
                rows.append(
                    [
                        role,
                        str(n.get("id", "")),
                        str(n.get("nickname") or n.get("id", "")),
                        str(n.get("department") or "未分组"),
                        str(int(n.get("degree", 0) or 0)),
                        f"{float(n.get('clustering_coef', 0.0) or 0.0):.3f}",
                        "异常账号" if is_a else "正常",
                    ]
                )
            story.append(
                _build_table(
                    st,
                    ["链路角色", "用户 ID", "昵称", "院系", "连接数", "聚类系数", "状态"],
                    rows,
                    [72, 66, 98, 104, 52, 62, CONTENT_W - 454],
                    ["C", "L", "L", "L", "R", "R", "C"],
                    danger_rows=danger_r,
                )
            )
        else:
            story.append(Spacer(1, 10))
            story.append(Paragraph("两位用户在当前搜索方向与最大步数限制内不存在连通路径。", st["body"]))

    elif q_type == "friends":
        center = str(data.get("center_name") or "")
        direction = str(data.get("direction_label") or "全部")
        friends: list[dict[str, Any]] = list(data.get("friends") or [])
        mutual_cnt = sum(1 for f in friends if f.get("direction") == "mutual")
        dept_c: Counter[str] = Counter(str(f.get("department") or "未分组") for f in friends)

        story.append(
            _build_kpi_row(
                st,
                [
                    ("中心人物", center or "—", f"筛选条件：{direction}", "accent"),
                    ("命中好友总数", f"{len(friends)} 人", f"覆盖 {len(dept_c)} 个院系", "default"),
                    ("互相关注人数", f"{mutual_cnt} 人", f"互关占比 {mutual_cnt / max(1, len(friends)) * 100:.0f}%", "success"),
                    ("图查询响应", f"{query_time_ms:.1f} ms", "Neo4j 1-Hop 邻居检索", "default"),
                ],
            )
        )

        if dept_c:
            story.extend(_section_head(st, "一、好友院系分布", "按院系归类统计当前筛选条件下的好友构成。"))
            d_idx: dict[str, int] = {}
            bars = [
                (dn, float(cnt), _dept_hex(dn, d_idx), f"{cnt} 人 ({cnt / max(1, len(friends)) * 100:.0f}%)")
                for dn, cnt in dept_c.most_common(10)
            ]
            story.append(_draw_horizontal_bars(bars, CONTENT_W))

        story.extend(_section_head(st, "二、好友关系明细表", f"共 {len(friends)} 位好友（报告最多展示前 60 位）。"))
        dir_cn = {"mutual": "互相关注", "outgoing": "他关注的", "incoming": "关注他的"}
        f_rows = []
        danger_r = set()
        for idx, f in enumerate(friends[:60]):
            is_a = bool(f.get("is_anomaly"))
            if is_a:
                danger_r.add(idx)
            f_rows.append(
                [
                    str(idx + 1),
                    str(f.get("id", "")),
                    str(f.get("nickname") or f.get("id", "")),
                    str(f.get("department") or "未分组"),
                    dir_cn.get(str(f.get("direction", "")), "关联"),
                    str(int(f.get("degree", 0) or 0)),
                    "异常账号" if is_a else "正常",
                ]
            )
        if f_rows:
            story.append(
                _build_table(
                    st,
                    ["#", "用户 ID", "昵称", "院系", "关注方向", "连接数", "状态"],
                    f_rows,
                    [26, 66, 98, 116, 74, 56, CONTENT_W - 436],
                    ["C", "L", "L", "L", "C", "R", "C"],
                    danger_rows=danger_r,
                )
            )
        else:
            story.append(Paragraph("当前筛选条件下暂无符合的好友记录。", st["body"]))

    else:  # nhop
        center = str(data.get("center_name") or "")
        hops = int(data.get("hops", 2))
        reached = int(data.get("reached", 0))
        population = int(data.get("population", 0))
        reach_pct = (reached / population * 100.0) if population > 0 else 0.0
        dist: dict[str, int] = dict(data.get("hop_distribution") or {})
        outer_people: list[dict[str, Any]] = list(data.get("outer_people") or [])

        story.append(
            _build_kpi_row(
                st,
                [
                    ("出发人物", center or "—", f"最大扩散深度：{hops} 跳", "accent"),
                    ("累计触达人数", f"{reached:,} 人", f"全网除本人外共 {population:,} 人", "default"),
                    ("全网触达覆盖率", f"{reach_pct:.1f}%", "逐跳去重后的最短距离统计", "success"),
                    ("图查询响应", f"{query_time_ms:.1f} ms", "Neo4j 多跳广度扩散", "default"),
                ],
            )
        )

        story.extend(_section_head(st, "一、逐跳扩散触达瀑布", "每一跳仅统计首次触达的新增人数，不重复计数。"))
        hop_bars = []
        hop_rows = []
        cum = 0
        bar_cols = ["#2563EB", "#6366F1", "#8B5CF6", "#0EA5E9"]
        for h in range(1, hops + 1):
            cnt = int(dist.get(str(h), 0) or 0)
            cum += cnt
            hop_bars.append(
                (f"第 {h} 跳新增", float(cnt), bar_cols[(h - 1) % len(bar_cols)], f"+{cnt} 人 (累计 {cum / max(1, population) * 100:.1f}%)")
            )
            hop_rows.append([f"第 {h} 跳", f"{cnt}", f"{cum}", f"{cum / max(1, population) * 100:.1f}%"])
        if hop_bars:
            story.append(_draw_horizontal_bars(hop_bars, CONTENT_W, max_val=float(max(1, population))))
            story.append(Spacer(1, 8))
            story.append(
                _build_table(
                    st,
                    ["扩散层数", "本跳首次触达人数", "累计触达总人数", "累计全网覆盖率"],
                    hop_rows,
                    [CONTENT_W * 0.22, CONTENT_W * 0.26, CONTENT_W * 0.26, CONTENT_W * 0.26],
                    ["C", "R", "R", "R"],
                )
            )

        if outer_people:
            story.extend(_section_head(st, "二、最外层代表触达用户", "按节点度数排序展示最外层新触达的代表用户。"))
            o_rows = []
            danger_r = set()
            for idx, n in enumerate(outer_people[:24]):
                is_a = int(n.get("is_anomaly", 0) or 0) == 1
                if is_a:
                    danger_r.add(idx)
                o_rows.append(
                    [
                        str(idx + 1),
                        str(n.get("id", "")),
                        str(n.get("nickname") or n.get("id", "")),
                        str(n.get("department") or "未分组"),
                        str(int(n.get("degree", 0) or 0)),
                        "异常账号" if is_a else "正常",
                    ]
                )
            story.append(
                _build_table(
                    st,
                    ["#", "用户 ID", "昵称", "院系", "连接数", "状态"],
                    o_rows,
                    [28, 68, 122, 146, 72, CONTENT_W - 436],
                    ["C", "L", "L", "L", "R", "C"],
                    danger_rows=danger_r,
                )
            )

    if cypher.strip():
        story.append(Spacer(1, 12))
        story.append(KeepTogether([_build_code_box(st, cypher, "本次查询对应的 Neo4j Cypher 语句")]))

    return _render_pdf(
        story,
        title=title,
        report_tag=f"关系查询报告 · {type_label}",
        footer_left=f"数据集：{dataset_name}  ·  {type_label}  ·  {now_str}",
    )


# ============================================================
# Report 4: Personal Social Circle Dossier PDF (/api/reports/user-pdf)
# ============================================================
def _percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * p
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def build_user_dossier_pdf(
    detail: dict[str, Any],
    all_users: list[dict[str, Any]],
    dataset_name: str = "当前数据集",
) -> bytes:
    st = _styles()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    u: dict[str, Any] = dict(detail.get("user") or {})
    following: list[dict[str, Any]] = list(detail.get("following") or [])
    followers: list[dict[str, Any]] = list(detail.get("followers") or [])
    mutual_count = int(detail.get("mutual_count") or 0)

    uid = str(u.get("id", ""))
    nickname = str(u.get("nickname") or u.get("username") or uid)
    dept = str(u.get("department") or "未分组")
    bio = str(u.get("bio") or "")
    is_anom = int(u.get("is_anomaly", 0) or 0) == 1
    pred_anom = int(u.get("predicted_anomaly", 0) or 0) == 1
    flagged = is_anom or pred_anom
    atype = ANOMALY_TYPE_LABELS.get(str(u.get("anomaly_type") or "normal"), "疑似异常账号")
    score = float(u.get("anomaly_score", 0.0) or 0.0)

    status_title = f"{atype}（得分 {score:.2f}）" if flagged else "结构特征正常"
    story: list[Any] = []
    story.append(
        _build_banner(
            st,
            title=f"{nickname}（{uid}）· 社交圈结构体检档案",
            subtitle=bio or f"所属社群：{dept} · 个人一跳社交网络关系与 6 维拓扑特征健康度诊断。",
            meta_parts=[
                f"账号：@{u.get('username', uid)}",
                f"院系：{dept}",
                f"数据集：{dataset_name}",
                f"导出时间：{now_str}",
            ],
            accent_color=C_DANGER if flagged else C_ACCENT,
        )
    )
    story.append(Spacer(1, 10))
    story.append(
        _build_kpi_row(
            st,
            [
                ("注册天数 / 发帖", f"{int(u.get('account_age_days', 0) or 0)} 天", f"累计发帖 {int(u.get('post_count', 0) or 0)} 条", "default"),
                ("关注 / 粉丝", f"{len(following)} / {len(followers)}", f"总连接度 {int(u.get('degree', 0) or 0)}", "accent"),
                ("互相关注人数", f"{mutual_count} 人", f"互关比例 {float(u.get('reciprocity', 0.0) or 0.0) * 100:.1f}%", "default"),
                (
                    "异常诊断结论",
                    atype if flagged else "正常账号",
                    f"异常得分 {score:.3f}" if flagged else "6 维特征总体符合常态",
                    "danger" if flagged else "success",
                ),
            ],
        )
    )

    # 6D checkup vs P10-P90 of normal population
    normals = [x for x in all_users if int(x.get("is_anomaly", 0) or 0) == 0] or all_users
    check_rows: list[dict[str, Any]] = []
    out_notes: list[str] = []

    for f_key, f_lbl, f_fmt in FEATURE_LABELS:
        val = float(u.get(f_key, 0.0) or 0.0)
        pop_vals = sorted(float(x.get(f_key, 0.0) or 0.0) for x in normals)
        all_vals = sorted(float(x.get(f_key, 0.0) or 0.0) for x in all_users) if all_users else [val]
        p10 = _percentile(pop_vals, 0.10)
        p90 = _percentile(pop_vals, 0.90)
        vmin = min(all_vals[0], val)
        vmax = max(all_vals[-1], val, vmin + 1e-6)
        span = vmax - vmin

        def _pos(x: float) -> float:
            return max(0.02, min(0.98, (x - vmin) / span))

        direction: Optional[str] = "high" if val > p90 else ("low" if val < p10 else None)
        t_val = _fmt_feature(val, f_fmt)
        t_range = f"{_fmt_feature(p10, f_fmt)}–{_fmt_feature(p90, f_fmt)}"
        if direction:
            out_notes.append(f"{f_lbl}为 {t_val}（{'高于' if direction == 'high' else '低于'} 80% 正常群体区间 {t_range}）")

        check_rows.append(
            {
                "label": f_lbl,
                "text": t_val,
                "range_text": t_range,
                "dir": direction,
                "band_left": _pos(p10),
                "band_right": _pos(p90),
                "marker": _pos(val),
            }
        )

    story.extend(
        _section_head(
            st,
            "一、6 维图结构特征体检图",
            f"灰色区间表示全网 80% 正常用户（P10–P90）的分布范围；当前共 {len(out_notes)} 项超出常态范围。",
        )
    )
    story.append(_draw_checkup_bars(check_rows, CONTENT_W))
    if out_notes:
        story.append(Spacer(1, 6))
        story.append(Paragraph("<b>偏离常态诊断提示：</b>" + "；".join(_esc(n) for n in out_notes) + "。", st["body"]))

    # Direct relations summary table (merged following & followers)
    rel_map: dict[str, dict[str, Any]] = {}
    for item in following:
        rid = str(item.get("id", ""))
        rel_map[rid] = {
            "id": rid,
            "nickname": str(item.get("nickname") or rid),
            "department": str(item.get("department") or "未分组"),
            "rel": "互相关注" if item.get("is_mutual") else "他关注的",
        }
    for item in followers:
        rid = str(item.get("id", ""))
        if rid in rel_map:
            rel_map[rid]["rel"] = "互相关注"
        else:
            rel_map[rid] = {
                "id": rid,
                "nickname": str(item.get("nickname") or rid),
                "department": str(item.get("department") or "未分组"),
                "rel": "关注他的",
            }

    rel_list = sorted(
        rel_map.values(),
        key=lambda x: (0 if x["rel"] == "互相关注" else 1, x["department"], x["id"]),
    )

    story.extend(
        _section_head(
            st,
            "二、一跳直接社交关系清单",
            f"共关联 {len(rel_list)} 位直接好友（互关 {mutual_count} 人），优先列出互关及同院关系（最多展示 40 位）。",
        )
    )
    if rel_list:
        r_rows = [
            [str(i + 1), r["id"], r["nickname"], r["department"], r["rel"]]
            for i, r in enumerate(rel_list[:40])
        ]
        story.append(
            _build_table(
                st,
                ["#", "用户 ID", "昵称", "所属院系", "关系类型"],
                r_rows,
                [30, 74, 138, 172, CONTENT_W - 414],
                ["C", "L", "L", "L", "C"],
            )
        )
    else:
        story.append(Paragraph("该用户目前暂无任何关注或被关注记录。", st["body"]))

    return _render_pdf(
        story,
        title=f"{nickname} - 社交圈结构体检档案",
        report_tag=f"个人社交圈体检档案 · {status_title}",
        footer_left=f"用户：{nickname} ({uid})  ·  数据源：{dataset_name}  ·  {now_str}",
    )
