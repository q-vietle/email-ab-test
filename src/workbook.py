"""Decision workbook: change margin or cost per e-mail and the recommendation updates."""
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from analyze import ARMS, CFG, OUT


def main():
    funnel = pd.read_csv(OUT / "funnel.csv", index_col="arm").loc[ARMS]
    effects = pd.read_csv(OUT / "effects.csv").set_index("comparison")
    wb = Workbook()
    ws = wb.active
    ws.title = "Decision"
    bold, head = Font(bold=True), PatternFill("solid", fgColor="DCE9E6")
    entry = PatternFill("solid", fgColor="FFF4CC")
    ws["A1"] = "Which e-mail pays for itself?"
    ws["A1"].font = Font(bold=True, size=15)
    ws["A2"] = "Yellow cells are assumptions. Results come from 64,000 randomized customers (Hillstrom, 2008)."
    ws["A4"], ws["B4"] = "Gross margin rate", CFG["decision"]["gross_margin_rate"]
    ws["A5"], ws["B5"] = "Cost per e-mail (USD)", CFG["decision"]["cost_per_email_usd"]
    ws["B4"].fill = ws["B5"].fill = entry
    ws["B4"].number_format, ws["B5"].number_format = "0%", "$0.00"
    ws.append([])
    ws.append(["E-mail sent", "Customers", "Orders", "Revenue (USD)", "Order rate", "Revenue per customer",
               "Extra revenue vs none", "95% low", "95% high", "Net margin per e-mail", "Net margin, low end", "Send?"])
    for arm in ARMS:
        r, f = ws.max_row + 1, funnel.loc[arm]
        ws.append([arm, int(f.customers), int(f.ordered), round(float(f.revenue), 2), f"=C{r}/B{r}", f"=D{r}/B{r}"])
        if arm != ARMS[0]:
            e = effects.loc[f"{arm} vs {ARMS[0]}"]
            ws[f"G{r}"] = f"=F{r}-$F$8"
            ws[f"H{r}"], ws[f"I{r}"] = float(e.spend_low), float(e.spend_high)
            ws[f"J{r}"], ws[f"K{r}"] = f"=G{r}*$B$4-$B$5", f"=H{r}*$B$4-$B$5"
            ws[f"L{r}"] = f'=IF(K{r}>0,"Yes",IF(J{r}>0,"Not certain","No"))'
        for c in "DFGHIJK":
            ws[f"{c}{r}"].number_format = "$#,##0.00" if c != "D" else "$#,##0"
        ws[f"E{r}"].number_format, ws[f"B{r}"].number_format = "0.00%", "#,##0"
    for cell in ws[7]:
        cell.font, cell.fill, cell.alignment = bold, head, Alignment(wrap_text=True, vertical="center")
    ws["A12"], ws["B12"] = "Highest cost at which the men's e-mail still pays", "=G9*B4"
    ws["A13"], ws["B13"] = "Same, at the low end of the interval", "=H9*B4"
    ws["B12"].number_format = ws["B13"].number_format = "$0.00"
    ws.column_dimensions["A"].width = 46
    for c in "BCDEFGHIJKL":
        ws.column_dimensions[c].width = 14
    ws.freeze_panes = "A8"
    wb.save(OUT / "email-decision.xlsx")


if __name__ == "__main__":
    main()
