"""
Excel export. Every pipeline output that writes a `.csv` also writes a matching `.xlsx` so you
can open results directly in Excel — frozen bold header, sensibly-sized columns, and clickable
`apply_url` / `signal_url` links. Degrades gracefully: if `openpyxl` isn't installed, the `.csv`
is still written and `write_xlsx` is a no-op.

Convert any existing CSV yourself:
    python3 -m lib.exporters outputs/jobspy/candidates.csv
"""
import csv
from pathlib import Path

try:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    _HAVE_OPENPYXL = True
except ImportError:                                    # keep the pipeline working without Excel deps
    _HAVE_OPENPYXL = False

csv.field_size_limit(10 ** 9)

LINK_COLUMNS = {"apply_url", "signal_url", "url"}
_MAX_WIDTH = 60
_XLSX_CELL_MAX = 32767                                  # Excel's hard per-cell character limit


def _clean(value):
    """Make any value safe for an Excel cell: drop control chars openpyxl rejects, cap length."""
    s = "" if value is None else str(value)
    s = ILLEGAL_CHARACTERS_RE.sub("", s)
    return s[:_XLSX_CELL_MAX]


def write_xlsx(rows, path, columns=None, sheet="roles"):
    """Write dict `rows` to an .xlsx at `path`. Returns the path, or None if openpyxl is absent."""
    if not _HAVE_OPENPYXL:
        return None
    rows = list(rows)
    columns = columns or (list(rows[0].keys()) if rows else [])
    wb = Workbook()
    ws = wb.active
    ws.title = sheet[:31] or "roles"
    ws.append(columns)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    ws.freeze_panes = "A2"
    for r in rows:
        ws.append([_clean(r.get(c, "")) for c in columns])
    for j, col in enumerate(columns, 1):
        letter = get_column_letter(j)
        sample = [len(str(r.get(col, ""))) for r in rows[:200]]
        ws.column_dimensions[letter].width = min(max([len(col)] + sample) + 2, _MAX_WIDTH)
        if col in LINK_COLUMNS:
            for i in range(2, len(rows) + 2):
                cell = ws.cell(row=i, column=j)
                if cell.value:
                    cell.hyperlink = str(cell.value)
                    cell.font = Font(color="0563C1", underline="single")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return Path(path)


def csv_to_xlsx(csv_path, xlsx_path=None):
    """Convert an existing CSV to XLSX (same basename by default)."""
    csv_path = Path(csv_path)
    with open(csv_path, newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        columns = reader.fieldnames or (list(rows[0].keys()) if rows else [])
    return write_xlsx(rows, xlsx_path or csv_path.with_suffix(".xlsx"), columns)


def read_rows(path):
    """Read dict rows from a `.xlsx` (first sheet) or `.csv` file, chosen by extension."""
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        if not _HAVE_OPENPYXL:
            raise RuntimeError("openpyxl required to read .xlsx; pip install openpyxl")
        from openpyxl import load_workbook
        ws = load_workbook(path, read_only=True, data_only=True).active
        it = ws.iter_rows(values_only=True)
        header = [str(h) if h is not None else "" for h in next(it)]
        return [dict(zip(header, ["" if v is None else v for v in row])) for row in it]
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        raise SystemExit("usage: python3 -m lib.exporters <input.csv> [output.xlsx]")
    out = csv_to_xlsx(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print(f"[exporters] wrote {out}" if out else "[exporters] openpyxl not installed; nothing written")
