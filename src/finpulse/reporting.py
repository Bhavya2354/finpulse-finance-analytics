"""Export consistent CSV and workbook outputs."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


def export_report(output_dir: Path, tables: dict[str, pd.DataFrame], summary: dict) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        frame.to_csv(output_dir / f"{name}.csv", index=False)
    (output_dir / "run_summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    workbook = output_dir / "management_report.xlsx"
    with pd.ExcelWriter(workbook, engine="openpyxl", date_format="yyyy-mm-dd") as writer:
        export_summary = dict(summary)
        export_summary["forecast_metrics"] = json.dumps(summary.get("forecast_metrics", {}), sort_keys=True)
        export_summary["source_row_counts"] = json.dumps(summary.get("source_row_counts", {}), sort_keys=True)
        pd.DataFrame([export_summary]).to_excel(writer, sheet_name="Executive Summary", index=False)
        for name, frame in tables.items():
            sheet = name.replace("_", " ").title()[:31]
            frame.to_excel(writer, sheet_name=sheet, index=False)
        for sheet in writer.book.worksheets:
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            for cell in sheet[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="17365D")
            for column in sheet.columns:
                width = min(max(max(len(str(cell.value or "")) for cell in column) + 2, 12), 38)
                sheet.column_dimensions[get_column_letter(column[0].column)].width = width
