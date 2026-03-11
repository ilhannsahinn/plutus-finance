# -*- coding: utf-8 -*-
"""
Analiz ve Raporlama: Excel, PDF dışa aktarma ve portföy grafikleri.
Analysis and Reporting: Excel, PDF export and portfolio charting.
"""
import os
import sys
import json
from datetime import datetime

if getattr(sys, 'frozen', False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
def export_to_excel(details, summary, filepath=None):
    """
    Portföy özetini ve detaylarını Excel dosyasına aktarır.
    Exports portfolio summary and details to an Excel file.
    """
    try:
        import openpyxl
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    except ImportError:
        return False, "openpyxl not installed. Run: pip install openpyxl"
        
    if not filepath:
        filepath = os.path.join(APP_DIR, "user_data", f"portfolio_report_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx")
        
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Portfolio Summary"
    
    header_fill = PatternFill(start_color="34495E", end_color="34495E", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    thin = Side(style="thin", color="CCCCCC")
    
    # Özet satırları / Summary rows
    ws.append(["Portfolio Report", ""])
    ws.append(["Created At", datetime.now().strftime("%d.%m.%Y %H:%M")])
    ws.append([])
    
    s = summary
    ws.append(["Total Portfolio (TRY)", s.get("total_value", 0)])
    ws.append(["Previous Close (TRY)", s.get("previous_total", 0)])
    ws.append(["Daily Change (TRY)", s.get("daily_change", 0)])
    ws.append(["Daily Change (%)", f"%{s.get('daily_change_pct', 0)}"])
    ws.append(["Annual Dividend (TRY)", s.get("annual_dividend", 0)])
    ws.append([])
    
    # Detay tablosu / Details table
    headers = ["Stock", "Price", "Lot", "Cost", "Total Value", "Yield %", "Annual Dividend", "P/L"]
    ws.append(headers)
    for c in range(1, len(headers) + 1):
        ws.cell(row=ws.max_row, column=c).fill = header_fill
        ws.cell(row=ws.max_row, column=c).font = header_font
        
    for item in details:
        row = [
            item.get("ticker", ""),
            item.get("price", 0),
            item.get("lot", 0),
            item.get("cost", 0),
            item.get("total_val", 0),
            item.get("yield", 0),
            item.get("annual_dividend", 0),
            item.get("profit_loss", 0),
        ]
        ws.append(row)
        
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row, min_col=1, max_col=ws.max_column):
        for cell in row:
            cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
            
    ws.column_dimensions["A"].width = 14
    try:
        wb.save(filepath)
        return True, filepath
    except Exception as e:
        return False, str(e)


def export_to_pdf(details, summary, filepath=None):
    """
    Portföy özetini ve detaylarını PDF dosyasına aktarır.
    Exports portfolio summary and details to a PDF file.
    """
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
    except ImportError:
        return False, "reportlab not installed. Run: pip install reportlab"
        
    if not filepath:
        filepath = os.path.join(APP_DIR, "user_data", f"portfolio_report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf")
        
    doc = SimpleDocTemplate(filepath, pagesize=A4, rightMargin=2*cm, leftMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(name="Title", parent=styles["Heading1"], fontSize=16)
    
    elements = []
    elements.append(Paragraph("Portfolio Report", title_style))
    elements.append(Paragraph(f"Created At: {datetime.now().strftime('%d.%m.%Y %H:%M')}", styles["Normal"]))
    elements.append(Spacer(1, 12))
    
    s = summary
    elements.append(Paragraph(f"<b>Total Portfolio:</b> {s.get('total_value', 0):,.2f} TRY", styles["Normal"]))
    elements.append(Paragraph(f"<b>Daily Change:</b> {s.get('daily_change', 0):+,.2f} TRY (%{s.get('daily_change_pct', 0):.2f})", styles["Normal"]))
    elements.append(Paragraph(f"<b>Annual Dividend:</b> {s.get('annual_dividend', 0):,.2f} TRY", styles["Normal"]))
    elements.append(Spacer(1, 16))
    
    # Tablo başlıkları / Table headers
    table_data = [["Ticker", "Price", "Lot", "Cost", "Total", "Yield%", "P/L"]]
    for item in details:
        table_data.append([
            item.get("ticker", ""),
            f"{item.get('price', 0):.2f}",
            str(item.get("lot", 0)),
            f"{item.get('cost', 0):.2f}",
            f"{item.get('total_val', 0):,.2f}",
            f"%{item.get('yield', 0):.2f}",
            f"{item.get('profit_loss', 0):+,.2f}",
        ])
        
    col_widths = [3*cm, 2.5*cm, 1.5*cm, 2.5*cm, 3*cm, 2*cm, 2.5*cm]
    t = Table(table_data, colWidths=col_widths)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#34495e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("ALIGN", (0, 0), (0, -1), "LEFT"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8f9fa")]),
    ]))
    elements.append(t)
    
    try:
        doc.build(elements)
        return True, filepath
    except Exception as e:
        return False, str(e)


def plot_portfolio_chart(history_list, filepath=None):
    """
    Portföy değer geçmişini çizer ve PNG görüntüsü olarak kaydeder.
    Plots portfolio value history and saves as a PNG image.
    """
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import matplotlib.dates as mdates
    except ImportError:
        return False, "matplotlib not installed. Run: pip install matplotlib"
        
    if not history_list:
        return False, "No historical data to display."
        
    if not filepath:
        filepath = os.path.join(APP_DIR, f"portfolio_chart_{datetime.now().strftime('%Y%m%d_%H%M')}.png")
        
    dates = [datetime.strptime(h["date"], "%Y-%m-%d") for h in history_list]
    values = [h["value"] for h in history_list]
    
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(dates, values, color="#3498db", linewidth=2, marker="o", markersize=4)
    ax.fill_between(dates, values, alpha=0.2)
    ax.set_ylabel("Portfolio Value (TRY)", fontsize=11)
    ax.set_title("Portfolio Value History", fontsize=13)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m.%Y"))
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(interval=1))
    
    plt.xticks(rotation=45)
    plt.tight_layout()
    try:
        plt.savefig(filepath, dpi=120)
        plt.close()
        return True, filepath
    except Exception as e:
        return False, str(e)


def load_portfolio_history_from_file(filepath=None):
    """
    Kaydedilmiş portföy geçmişini JSON dosyasından yükler.
    Loads saved portfolio history from JSON file.
    """
    if filepath is None:
        filepath = os.path.join(APP_DIR, "portfolio_history.json")
    if not os.path.isfile(filepath):
        return []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("history", [])
    except Exception:
        return []


def save_portfolio_snapshot(total_value, filepath=None):
    """
    Mevcut portföy değerini geçmiş dosyasına kaydeder (maks 90 kayıt).
    Saves current portfolio value to history file (max 90 entries).
    """
    if filepath is None:
        filepath = os.path.join(APP_DIR, "portfolio_history.json")
        
    now = datetime.now()
    entry = {"date": now.strftime("%Y-%m-%d"), "time": now.strftime("%H:%M"), "value": round(total_value, 2)}
    data = {"history": []}
    
    if os.path.isfile(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            pass
            
    history = data.get("history", [])
    # Aynı günse son değeri güncelle, yoksa yeni kayıt ekle
    # Update last value if same day, or append new entry
    today = entry["date"]
    history = [e for e in history if e.get("date") != today]
    history.append(entry)
    history.sort(key=lambda x: x["date"])
    data["history"] = history[-90:]  # Son 90 kaydı tut / Keep last 90 records
    
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
