# -*- coding: utf-8 -*-
"""
Portfolio reporting module: Turkish UTF-8 PDF (ReportLab + TrueType fonts) and styled Excel (openpyxl).
Thread-safe (designed to run on QThread workers) with zero global matplotlib backend mutation.
Strict compliance with AGENTS.md Rules 2, 4, 8, 10, and 12.
"""
from datetime import datetime
from decimal import Decimal
import os
from xml.sax.saxutils import escape as xml_escape

from core.paths import get_logger, get_resource_path, get_user_data_dir
from core.portfolio_math import to_decimal

_LOGGER = get_logger("plutus.reporting")


def _safe_num(val) -> float:
    return float(to_decimal(val, "0"))


def _resolve_turkish_ttf_fonts() -> tuple:
    """
    Locates a UTF-8 Turkish-capable TrueType regular/bold font pair via sys._MEIPASS or Windows Fonts.
    Returns (regular_path, bold_path) or (None, None).
    """
    win_fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    candidates = [
        (get_resource_path("fonts", "DejaVuSans.ttf"), get_resource_path("fonts", "DejaVuSans-Bold.ttf")),
        (get_resource_path("DejaVuSans.ttf"), get_resource_path("DejaVuSans-Bold.ttf")),
        (os.path.join(win_fonts, "segoeui.ttf"), os.path.join(win_fonts, "segoeuib.ttf")),
        (os.path.join(win_fonts, "arial.ttf"), os.path.join(win_fonts, "arialbd.ttf")),
        (os.path.join(win_fonts, "calibri.ttf"), os.path.join(win_fonts, "calibrib.ttf")),
    ]
    for reg, bold in candidates:
        if os.path.isfile(reg):
            return reg, (bold if os.path.isfile(bold) else reg)
    return None, None


def export_to_excel(details: list, summary: dict, filepath: str = None, custom_title: str = None) -> tuple:
    """Exports portfolio summary and stock holdings into a formatted Turkish Excel workbook."""
    try:
        import openpyxl
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        return False, "openpyxl kütüphanesi yüklü değil. Kurulum: pip install openpyxl"

    try:
        if not filepath:
            filepath = os.path.join(
                get_user_data_dir(),
                f"plutus_portfoy_raporu_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
            )
        parent = os.path.dirname(os.path.abspath(filepath))
        if parent:
            os.makedirs(parent, exist_ok=True)

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Portföy Özeti"

        header_fill = PatternFill(start_color="0B0E14", end_color="0B0E14", fill_type="solid")
        sub_fill = PatternFill(start_color="121721", end_color="121721", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF", size=11)
        title_font = Font(bold=True, color="0EA5E9", size=14)
        bold_font = Font(bold=True)
        thin = Side(style="thin", color="CBD5E1")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        clean_title = (custom_title or "").strip() or "PLUTUS PORTFÖY RAPORU"
        ws.append([clean_title, ""])
        ws.cell(row=1, column=1).font = title_font
        ws.append(["Oluşturulma Tarihi", datetime.now().strftime("%d.%m.%Y %H:%M")])
        ws.append([])

        s = summary or {}
        daily_chg = _safe_num(s.get("daily_change", s.get("daily_pl", 0)))
        daily_pct = _safe_num(s.get("daily_change_pct", 0)) / 100.0
        total_pl = _safe_num(s.get("total_pl", 0))
        total_pl_pct = _safe_num(s.get("total_pl_pct", 0)) / 100.0

        summary_rows = [
            ("Toplam Portföy Değeri (TL)", _safe_num(s.get("total_value", 0)), "#,##0.00"),
            ("Önceki Kapanış Değeri (TL)", _safe_num(s.get("previous_total", 0)), "#,##0.00"),
            ("Günlük Değişim (TL)", daily_chg, "+#,##0.00;-#,##0.00;0.00"),
            ("Günlük Değişim (%)", daily_pct, "+0.00%;-0.00%;0.00%"),
            ("Toplam Kâr / Zarar (TL)", total_pl, "+#,##0.00;-#,##0.00;0.00"),
            ("Toplam Kâr / Zarar (%)", total_pl_pct, "+0.00%;-0.00%;0.00%"),
            ("Yıllık Tahmini Temettü (TL)", _safe_num(s.get("annual_dividend", 0)), "#,##0.00"),
        ]
        for label, value, num_fmt in summary_rows:
            ws.append([label, value])
            r_idx = ws.max_row
            ws.cell(row=r_idx, column=1).font = bold_font
            val_cell = ws.cell(row=r_idx, column=2)
            val_cell.number_format = num_fmt
            val_cell.alignment = Alignment(horizontal="right")

        ws.append([])

        headers = [
            "Hisse",
            "Güncel Fiyat (TL)",
            "Lot",
            "Ort. Maliyet (TL)",
            "Toplam Değer (TL)",
            "Temettü Verimi (%)",
            "Yıllık Temettü (TL)",
            "Kâr / Zarar (TL)",
        ]
        ws.append(headers)
        hdr_row = ws.max_row
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=hdr_row, column=c)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")

        for item in details or []:
            ticker = str(item.get("ticker", "") or "").replace(".IS", "")
            row = [
                ticker,
                _safe_num(item.get("price", 0)),
                int(to_decimal(item.get("lot", 0), "0")),
                _safe_num(item.get("cost", 0)),
                _safe_num(item.get("total_val", 0)),
                _safe_num(item.get("yield", 0)) / 100.0,
                _safe_num(item.get("annual_dividend", 0)),
                _safe_num(item.get("profit_loss", 0)),
            ]
            ws.append(row)
            r_idx = ws.max_row
            ws.cell(row=r_idx, column=1).font = bold_font
            ws.cell(row=r_idx, column=2).number_format = "#,##0.00"
            ws.cell(row=r_idx, column=3).number_format = "#,##0"
            ws.cell(row=r_idx, column=4).number_format = "#,##0.00"
            ws.cell(row=r_idx, column=5).number_format = "#,##0.00"
            ws.cell(row=r_idx, column=6).number_format = "0.00%"
            ws.cell(row=r_idx, column=7).number_format = "#,##0.00"
            ws.cell(row=r_idx, column=8).number_format = "+#,##0.00;-#,##0.00;0.00"
            for c in range(2, len(headers) + 1):
                ws.cell(row=r_idx, column=c).alignment = Alignment(horizontal="right")

        for row in ws.iter_rows(min_row=1, max_row=ws.max_row, min_col=1, max_col=ws.max_column):
            for cell in row:
                if cell.value is not None:
                    cell.border = border

        # Auto-fit column widths to eliminate ### truncation
        col_widths = [28, 18, 12, 18, 20, 18, 20, 18]
        for idx, width in enumerate(col_widths, start=1):
            ws.column_dimensions[get_column_letter(idx)].width = width

        wb.save(filepath)
        return True, filepath
    except Exception as e:
        _LOGGER.error(f"Excel export error: {e}")
        return False, f"Excel raporu oluşturulamadı: {e}"


def export_to_pdf(details: list, summary: dict, filepath: str = None, custom_title: str = None) -> tuple:
    """Exports portfolio summary and stock holdings to a UTF-8 Turkish PDF using TrueType fonts."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import cm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.pdfmetrics import registerFontFamily
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError:
        return False, "reportlab kütüphanesi yüklü değil. Kurulum: pip install reportlab"

    try:
        if not filepath:
            filepath = os.path.join(
                get_user_data_dir(),
                f"plutus_portfoy_raporu_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf",
            )
        parent = os.path.dirname(os.path.abspath(filepath))
        if parent:
            os.makedirs(parent, exist_ok=True)

        reg_font_name = "Helvetica"
        bold_font_name = "Helvetica-Bold"
        reg_path, bold_path = _resolve_turkish_ttf_fonts()
        if reg_path:
            try:
                if "PlutusSans" not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont("PlutusSans", reg_path))
                    pdfmetrics.registerFont(TTFont("PlutusSans-Bold", bold_path))
                    registerFontFamily(
                        "PlutusSans",
                        normal="PlutusSans",
                        bold="PlutusSans-Bold",
                        italic="PlutusSans",
                        boldItalic="PlutusSans-Bold",
                    )
                reg_font_name = "PlutusSans"
                bold_font_name = "PlutusSans-Bold"
            except Exception as fe:
                _LOGGER.error(f"PDF font registration error: {fe}")

        doc = SimpleDocTemplate(
            filepath,
            pagesize=A4,
            rightMargin=1.5 * cm,
            leftMargin=1.5 * cm,
            topMargin=1.8 * cm,
            bottomMargin=1.8 * cm,
        )
        base_styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            name="PlutusTitle",
            parent=base_styles["Heading1"],
            fontName=bold_font_name,
            fontSize=16,
            textColor=colors.HexColor("#0B0E14"),
            spaceAfter=6,
        )
        normal_style = ParagraphStyle(
            name="PlutusNormal",
            parent=base_styles["Normal"],
            fontName=reg_font_name,
            fontSize=10,
            leading=14,
            textColor=colors.HexColor("#1E293B"),
        )
        cell_style = ParagraphStyle(
            name="PlutusCell",
            parent=normal_style,
            fontName=reg_font_name,
            fontSize=8.5,
            leading=11,
        )

        elements = []
        pdf_title = xml_escape((custom_title or "").strip() or "Plutus Portföy Raporu")
        elements.append(Paragraph(pdf_title, title_style))
        elements.append(
            Paragraph(f"Oluşturulma Tarihi: {datetime.now().strftime('%d.%m.%Y %H:%M')}", normal_style)
        )
        elements.append(Spacer(1, 10))

        s = summary or {}
        total_val = _safe_num(s.get("total_value", 0))
        prev_total = _safe_num(s.get("previous_total", 0))
        daily_chg = _safe_num(s.get("daily_change", s.get("daily_pl", 0)))
        daily_pct = _safe_num(s.get("daily_change_pct", 0))
        total_pl = _safe_num(s.get("total_pl", 0))
        total_pl_pct = _safe_num(s.get("total_pl_pct", 0))
        ann_div = _safe_num(s.get("annual_dividend", 0))

        elements.append(Paragraph(f"<b>Toplam Portföy Değeri:</b> {total_val:,.2f} TL", normal_style))
        elements.append(Paragraph(f"<b>Önceki Kapanış:</b> {prev_total:,.2f} TL", normal_style))
        elements.append(
            Paragraph(f"<b>Günlük Değişim:</b> {daily_chg:+,.2f} TL ({daily_pct:+.2f}%)", normal_style)
        )
        elements.append(
            Paragraph(f"<b>Toplam Kâr / Zarar:</b> {total_pl:+,.2f} TL ({total_pl_pct:+.2f}%)", normal_style)
        )
        elements.append(Paragraph(f"<b>Yıllık Tahmini Temettü:</b> {ann_div:,.2f} TL", normal_style))
        elements.append(Spacer(1, 14))

        table_data = [["Hisse", "Fiyat (TL)", "Lot", "Maliyet", "Toplam (TL)", "Verim", "Kâr/Zarar (TL)"]]
        for item in details or []:
            ticker = xml_escape(str(item.get("ticker", "") or "").replace(".IS", ""))
            table_data.append(
                [
                    Paragraph(f"<b>{ticker}</b>", cell_style),
                    f"{_safe_num(item.get('price', 0)):,.2f}",
                    f"{int(to_decimal(item.get('lot', 0), '0')):,}",
                    f"{_safe_num(item.get('cost', 0)):,.2f}",
                    f"{_safe_num(item.get('total_val', 0)):,.2f}",
                    f"%{_safe_num(item.get('yield', 0)):.2f}",
                    f"{_safe_num(item.get('profit_loss', 0)):+,.2f}",
                ]
            )

        col_widths = [2.4 * cm, 2.3 * cm, 1.8 * cm, 2.3 * cm, 3.2 * cm, 2.0 * cm, 3.8 * cm]
        t = Table(table_data, colWidths=col_widths, repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#121721")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), bold_font_name),
                    ("FONTNAME", (0, 1), (-1, -1), reg_font_name),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                    ("ALIGN", (0, 0), (0, -1), "LEFT"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ]
            )
        )
        elements.append(t)

        doc.build(elements)
        return True, filepath
    except Exception as e:
        _LOGGER.error(f"PDF export error: {e}")
        return False, f"PDF raporu oluşturulamadı: {e}"


def plot_portfolio_chart(history_list: list, filepath: str = None) -> tuple:
    """
    Thread-safe static portfolio history PNG export using Figure + FigureCanvasAgg
    (never mutates global matplotlib backend).
    """
    try:
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        import matplotlib.dates as mdates
        from matplotlib.figure import Figure
    except ImportError:
        return False, "matplotlib kütüphanesi yüklü değil."

    if not history_list:
        return False, "Gösterilecek geçmiş veri bulunamadı."

    try:
        if not filepath:
            filepath = os.path.join(
                get_user_data_dir(),
                f"portfoy_grafigi_{datetime.now().strftime('%Y%m%d_%H%M')}.png",
            )
        parent = os.path.dirname(os.path.abspath(filepath))
        if parent:
            os.makedirs(parent, exist_ok=True)

        dates = []
        values = []
        for h in history_list:
            d_str = h.get("date")
            v_raw = h.get("total_value", h.get("value"))
            if not d_str or v_raw is None:
                continue
            dates.append(datetime.strptime(str(d_str)[:10], "%Y-%m-%d"))
            values.append(_safe_num(v_raw))

        if not dates:
            return False, "Geçerli tarihli portföy verisi bulunamadı."

        fig = Figure(figsize=(10, 5), facecolor="#0B0E14")
        FigureCanvasAgg(fig)
        ax = fig.add_subplot(111, facecolor="#121721")
        ax.plot(dates, values, color="#0EA5E9", linewidth=2.2, marker="o", markersize=4)
        ax.fill_between(dates, values, alpha=0.16, color="#0EA5E9")
        ax.set_ylabel("Portföy Değeri (TL)", fontsize=10, color="#94A3B8")
        ax.set_title("Plutus Portföy Değer Geçmişi", fontsize=12, color="#F8FAFC")
        ax.tick_params(colors="#94A3B8", labelsize=9)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m.%Y"))
        fig.autofmt_xdate(rotation=30)
        fig.tight_layout()
        fig.savefig(filepath, dpi=120, facecolor=fig.get_facecolor())
        return True, filepath
    except Exception as e:
        _LOGGER.error(f"Static chart export error: {e}")
        return False, f"Grafik kaydedilemedi: {e}"
