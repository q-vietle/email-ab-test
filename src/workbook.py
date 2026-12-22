"""Decision workbook: change the margin, the cost or the value of a customer and the recommendation updates."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from experiment import ARMS, CFG, CONTROL, OUT

FILE = OUT / "email-decision.xlsx"


def build():
    funnel = pd.read_csv(OUT / "funnel.csv", index_col="arm").loc[ARMS]
    effects = pd.read_csv(OUT / "effects.csv").set_index("comparison")
    decision = json.loads((OUT / "decision.json").read_text())
    wb = Workbook()
    ws = wb.active
    ws.title = "Decision"
    bold, head, entry = Font(bold=True), PatternFill("solid", fgColor="DCE9E6"), PatternFill("solid", fgColor="FFF4CC")
    ws["A1"] = "Which email pays for itself?"
    ws["A1"].font = Font(bold=True, size=15)
    ws["A2"] = "Yellow cells are assumptions. Results come from 64,000 randomized customers (Hillstrom, 2008)."
    for row, label, value, style in [(3, "Gross margin rate", CFG["decision"]["gross_margin_rate"], "0%"),
                                     (4, "Cost per email (USD)", CFG["decision"]["cost_per_email_usd"], "$0.00"),
                                     (5, "Yearly spend of a customer who leaves (USD)", round(decision["past_year_spend_per_customer"], 2), "$0.00")]:
        ws[f"A{row}"], ws[f"B{row}"] = label, value
        ws[f"B{row}"].fill, ws[f"B{row}"].number_format = entry, style
    ws.append([])
    ws.append(["Email sent", "Customers", "Orders", "Revenue (USD)", "Order rate", "Revenue per customer", "Extra revenue vs none",
               "95% low", "95% high", "Net margin per email", "Net margin, low end", "Send?"])
    for arm in ARMS:
        r, f = ws.max_row + 1, funnel.loc[arm]
        ws.append([arm, int(f.customers), int(f.ordered), round(float(f.revenue), 2), f"=C{r}/B{r}", f"=D{r}/B{r}"])
        if arm != CONTROL:
            e = effects.loc[f"{arm} vs {CONTROL}"]
            ws[f"G{r}"] = f"=F{r}-$F$8"
            ws[f"H{r}"], ws[f"I{r}"] = float(e.spend_low), float(e.spend_high)
            ws[f"J{r}"], ws[f"K{r}"] = f"=G{r}*$B$3-$B$4", f"=H{r}*$B$3-$B$4"
            ws[f"L{r}"] = f'=IF(K{r}>0,"Yes",IF(J{r}>0,"Not certain","No"))'
        for c in "DFGHIJK":
            ws[f"{c}{r}"].number_format = "$#,##0.00" if c != "D" else "$#,##0"
        ws[f"E{r}"].number_format, ws[f"B{r}"].number_format = "0.00%", "#,##0"
    for cell in ws[7]:
        cell.font, cell.fill, cell.alignment = bold, head, Alignment(wrap_text=True, vertical="center")
    for row, label, formula, style in [
            (12, "Highest cost at which the men's email still pays", "=G9*B3", "$0.00"),
            (13, "Same, at the low end of the interval", "=H9*B3", "$0.00"),
            (14, "Men's emails per lost customer at break-even", '=IF(J9>0,B5*B3/J9,"never pays")', "#,##0"),
            (15, "Same, at the low end of the interval", '=IF(K9>0,B5*B3/K9,"never pays")', "#,##0")]:
        ws[f"A{row}"], ws[f"B{row}"] = label, formula
        ws[f"B{row}"].number_format = style
    ws.column_dimensions["A"].width = 48
    for c in "BCDEFGHIJKL":
        ws.column_dimensions[c].width = 14
    ws.freeze_panes = "A8"
    wb.save(FILE)


def store_results():
    """Let LibreOffice, if installed, calculate the formulas once so that previews show numbers."""
    office = shutil.which("soffice")
    if not office:
        print("LibreOffice not found: the formulas are calculated when the workbook is first opened")
        return
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([office, f"-env:UserInstallation={Path(tmp).as_uri()}/profile", "--headless", "--convert-to", "xlsx",
                        "--outdir", tmp, str(FILE)], check=True, capture_output=True, timeout=120)
        shutil.copyfile(Path(tmp) / FILE.name, FILE)


if __name__ == "__main__":
    build()
    store_results()
