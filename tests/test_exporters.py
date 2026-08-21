import pytest

from lib.exporters import write_xlsx, csv_to_xlsx

openpyxl = pytest.importorskip("openpyxl")


def test_write_xlsx_header_rows_and_hyperlink(tmp_path):
    rows = [{"company": "Acme", "title": "GTM Intern", "apply_url": "https://x.co/1"},
            {"company": "Beta", "title": "SWE Intern", "apply_url": "https://x.co/2"}]
    out = write_xlsx(rows, tmp_path / "r.xlsx", ["company", "title", "apply_url"])
    wb = openpyxl.load_workbook(out)
    ws = wb.active
    assert [c.value for c in ws[1]] == ["company", "title", "apply_url"]   # header
    assert ws["A2"].value == "Acme" and ws["B3"].value == "SWE Intern"     # data
    assert ws["C2"].hyperlink.target == "https://x.co/1"                   # apply_url is a link
    assert ws.freeze_panes == "A2"                                         # header frozen


def test_csv_to_xlsx_roundtrip(tmp_path):
    csv_path = tmp_path / "in.csv"
    csv_path.write_text("company,title\nAcme,GTM Intern\nBeta,SWE Intern\n")
    out = csv_to_xlsx(csv_path)
    assert out.suffix == ".xlsx" and out.exists()
    ws = openpyxl.load_workbook(out).active
    assert ws.max_row == 3 and ws["A2"].value == "Acme"
