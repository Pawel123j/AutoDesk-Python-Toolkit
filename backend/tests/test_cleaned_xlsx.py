"""„Pobierz oczyszczony XLSX”: arkusz ma być dokładnie tym, co pokazuje podgląd."""

from io import BytesIO

import pytest
from app import database, main
from fastapi.testclient import TestClient
from openpyxl import load_workbook


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "data/toolkit.db")
    monkeypatch.setattr(main, "GENERATED_DIR", tmp_path / "generated")
    with TestClient(main.app) as test_client:
        yield test_client


# Powtórzony i pusty nagłówek, pusty wiersz, duplikaty (także nie obok siebie),
# brakujące wartości i tekst wyglądający jak formuła.
SOURCE = (
    b"Name,Name,,Amount\n"
    b"Ada,Lovelace,x,10\n"
    b"Grace,Hopper,y,20\n"
    b"Ada,Lovelace,x,10\n"
    b",,,\n"
    b"=HYPERLINK(\"http://example.invalid\"),@cmd,-2+3,30\n"
    b"Grace,Hopper,y,20\n"
    b"Linus,,z,\n"
)


def sheet_rows(content: bytes) -> list[list]:
    sheet = load_workbook(BytesIO(content)).active
    return [[cell.value for cell in row] for row in sheet.iter_rows()]


def test_cleaned_xlsx_matches_preview_after_deduplication(client):
    preview = client.post("/api/csv/clean", files={"file": ("people.csv", SOURCE)}).json()
    response = client.post("/api/csv/clean/to-excel", files={"file": ("people.csv", SOURCE)})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "people-cleaned-" in response.headers["content-disposition"]

    rows = sheet_rows(response.content)
    header, body = rows[0], rows[1:]
    # Te same kolumny w tej samej kolejności (znormalizowane, nie surowe z pliku).
    assert header == preview["columns"] == ["name", "name_2", "column", "amount"]
    # Te same wiersze w tej samej kolejności: 7 danych → pusty i 2 duplikaty usunięte.
    assert preview["duplicate_rows_removed"] == 2
    assert preview["empty_rows_removed"] == 1
    assert len(body) == preview["cleaned_rows"] == 4

    expected = []
    for record in preview["preview"]:
        cells = []
        for column in preview["columns"]:
            value = record[column]
            # Ten sam tekst co w podglądzie, ale formuła zneutralizowana apostrofem (AD-02).
            if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
                value = "'" + value
            cells.append(value)
        expected.append(cells)
    assert body == expected
    assert body[2][:3] == ["'=HYPERLINK(\"http://example.invalid\")", "'@cmd", "'-2+3"]


def test_cleaned_xlsx_keeps_formula_like_text_as_text(client):
    response = client.post("/api/csv/clean/to-excel", files={"file": ("people.csv", SOURCE)})
    sheet = load_workbook(BytesIO(response.content)).active
    for row in sheet.iter_rows():
        for cell in row:
            if isinstance(cell.value, str):
                assert cell.data_type == "s"


def test_cleaned_xlsx_contains_rows_beyond_preview_limit(client):
    source = "id,value\n" + "".join(f"{i},v{i}\n{i},v{i}\n" for i in range(40))
    preview = client.post("/api/csv/clean", files={"file": ("long.csv", source.encode())}).json()
    rows = sheet_rows(client.post("/api/csv/clean/to-excel", files={"file": ("long.csv", source.encode())}).content)
    assert len(preview["preview"]) == 25
    assert preview["cleaned_rows"] == len(rows) - 1 == 40
    assert rows[1:26] == [[r["id"], r["value"]] for r in preview["preview"]]


def test_cleaned_xlsx_is_recorded_in_history(client):
    client.post("/api/csv/clean/to-excel", files={"file": ("people.csv", SOURCE)})
    items = client.get("/api/history").json()["items"]
    assert items[0]["action_type"] == "CSV Cleaner XLSX"
    assert items[0]["details"]["cleaned_rows"] == 4
