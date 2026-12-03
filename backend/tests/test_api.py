import csv
from io import BytesIO, StringIO

import openpyxl
import pandas as pd
import pytest
from app import database, main
from app.services import _neutralize_cell
from fastapi.testclient import TestClient
from openpyxl import load_workbook


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "data/toolkit.db")
    monkeypatch.setattr(main, "GENERATED_DIR", tmp_path / "generated")
    with TestClient(main.app) as test_client:
        yield test_client


def test_non_finite_csv_values_produce_valid_json(client):
    response = client.post("/api/csv/clean", files={"file": ("values.csv", b"amount\ninf\n-inf\n2\n")})
    assert response.status_code == 200
    assert response.json()["preview"] == [{"amount": None}, {"amount": None}, {"amount": 2.0}]


@pytest.mark.parametrize("csv_text,expected", [
    # Powtórzony nagłówek: drugie wystąpienie dostaje `_2`, nie pandasowe `.1` → `_1`.
    ("Name,Name,Age\nAla,Ola,3\n", ["name", "name_2", "age"]),
    # Pusty nagłówek: nazwa zastępcza `column`, nie pandasowe `Unnamed: 1`.
    ("Name,,Age\nAla,x,3\n", ["name", "column", "age"]),
    # Graniczny: same puste nagłówki.
    (",\n1,2\n", ["column", "column_2"]),
    # Dosłowne "Name.1" w pliku nie myli się z wygenerowaną nazwą.
    ("Name,Name.1,Name\nA,B,C\n", ["name", "name_1", "name_2"]),
    # Wcześniej obsługiwane: wielkość liter, nazwy unikalne.
    ("Name,name,NAME\nA,B,C\n", ["name", "name_2", "name_3"]),
    ("First Name,E-mail\na,b\n", ["first_name", "e_mail"]),
    # Więcej pól w danych niż w nagłówku: pandas tworzy indeks, zostaje stara ścieżka.
    ("a,b\n1,2,3\n", ["a", "b"]),
])
def test_clean_normalizes_headers_as_written_in_csv(client, csv_text, expected):
    response = client.post("/api/csv/clean", files={"file": ("headers.csv", csv_text.encode())})
    assert response.status_code == 200
    body = response.json()
    assert body["columns"] == expected
    assert list(body["preview"][0]) == expected


@pytest.mark.parametrize("csv_text,expected_header", [
    # Powtórzony nagłówek zostaje powtórzony, nie "Name.1".
    ("Name,Name,Age\nAla,Ola,3\n", ["Name", "Name", "Age"]),
    # Pusty nagłówek zostaje pustą komórką, nie "Unnamed: 1".
    ("Name,,Age\nAla,x,3\n", ["Name", None, "Age"]),
    # Nagłówek jak formuła nadal jest neutralizowany, także gdy się powtarza.
    ("=1+1,=1+1\na,b\n", ["'=1+1", "'=1+1"]),
    # Wcześniej obsługiwane: unikalne nagłówki bez zmian.
    ("First Name,E-mail\na,b\n", ["First Name", "E-mail"]),
    # Więcej pól w danych niż w nagłówku: pandas tworzy indeks, zostaje stara ścieżka.
    ("a,b\n1,2,3\n", ["a", "b"]),
])
def test_excel_keeps_csv_headers_as_written(client, csv_text, expected_header):
    response = client.post("/api/csv/to-excel", files={"file": ("headers.csv", csv_text.encode())})
    assert response.status_code == 200
    workbook = load_workbook(BytesIO(response.content))
    sheet = workbook.active
    assert [cell.value for cell in sheet[1]] == expected_header
    assert all(cell.data_type == "s" for cell in sheet[1] if cell.value is not None)
    assert sheet.max_row == 2
    workbook.close()


@pytest.mark.parametrize("text", [
    "=1+1", "+1+1", "-1+1", "@SUM(1)", " =1+1", "\t=1+1", "\r=1+1", "Zażółć gęślą",
])
def test_excel_preserves_untrusted_cells_and_headers_as_text(client, text):
    source = StringIO(newline="")
    writer = csv.writer(source)
    writer.writerow([text, "amount"])
    writer.writerow([text, -12.5])
    response = client.post("/api/csv/to-excel", files={"file": ("values.csv", source.getvalue().encode())})
    assert response.status_code == 200
    workbook = load_workbook(BytesIO(response.content), data_only=False)
    sheet = workbook.active
    expected = _neutralize_cell(text)  # AD-02: formula-like text gets a leading apostrophe
    if not openpyxl.LXML:
        # Without lxml openpyxl writes CR raw and XML readers normalize it to LF;
        # with lxml it is escaped as &#13; and survives the round trip.
        expected = expected.replace("\r", "\n")
    for address in ["A1", "A2"]:
        assert sheet[address].value == expected
        assert sheet[address].data_type == "s"
    assert sheet["B2"].value == -12.5
    assert sheet["B2"].data_type == "n"
    workbook.close()
    assert len(client.get("/api/history").json()["items"]) == 1
    assert list(main.GENERATED_DIR.iterdir()) == []


@pytest.mark.parametrize("endpoint,target", [
    ("/api/csv/to-excel", "excel"), ("/api/reports/generate", "report"),
])
def test_processing_failure_does_not_expose_server_details(client, monkeypatch, endpoint, target):
    def fail(*args, **kwargs):
        raise OSError("private-server-path-and-sensitive-value")

    if target == "excel":
        monkeypatch.setattr(pd.DataFrame, "to_excel", fail)
    else:
        monkeypatch.setattr(main, "build_report", fail)
    response = client.post(endpoint, files={"file": ("input.csv", b"amount\n1\n")})
    assert response.status_code == 500
    assert "private-server-path" not in response.text
    assert client.get("/api/history").json()["items"] == []
    assert list(main.GENERATED_DIR.iterdir()) == []


def test_excel_invalid_xml_text_cleans_partial_export_without_history(client):
    response = client.post(
        "/api/csv/to-excel", files={"file": ("invalid.csv", b"name\nprivate\x01value\n")}
    )
    assert response.status_code == 500
    assert "private" not in response.text
    assert client.get("/api/history").json()["items"] == []
    assert list(main.GENERATED_DIR.iterdir()) == []


@pytest.mark.parametrize("endpoint,prefix", [
    ("/api/csv/to-excel", b"PK"),
    ("/api/reports/generate?format=html", b"<!DOCTYPE"),
    ("/api/reports/generate?format=txt", b"Report"),
])
def test_download_is_complete_and_only_request_export_is_cleaned(client, endpoint, prefix):
    existing = main.GENERATED_DIR / "existing-user-file.txt"
    existing.write_text("keep this file")
    response = client.post(endpoint, files={"file": ("input.csv", b"amount\n1\n2\n")})
    assert response.status_code == 200
    assert len(response.content) > 20
    if prefix == b"PK":
        from io import BytesIO
        from zipfile import ZipFile
        with ZipFile(BytesIO(response.content)) as archive:
            assert "xl/workbook.xml" in archive.namelist()
    else:
        assert "amount" in response.text
    assert response.headers["Cache-Control"] == "private, no-store"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "attachment" in response.headers["Content-Disposition"]
    assert list(main.GENERATED_DIR.iterdir()) == [existing]
    assert existing.read_text() == "keep this file"
    assert len(client.get("/api/history").json()["items"]) == 1


@pytest.mark.parametrize("endpoint,extension", [
    ("/api/csv/to-excel", ".xlsx"), ("/api/reports/generate?format=txt", ".txt"),
])
def test_cross_origin_download_exposes_attachment_name(client, endpoint, extension):
    origin = "http://localhost:5173"
    response = client.post(
        endpoint, files={"file": ("orders.csv", b"Name,Amount\nA1,1\n")}, headers={"Origin": origin}
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    exposed = [h.strip().lower() for h in response.headers["access-control-expose-headers"].split(",")]
    assert "content-disposition" in exposed
    download_name = client.get("/api/history").json()["items"][0]["details"]["download_name"]
    assert download_name.startswith("orders-") and download_name.endswith(extension)
    assert f'filename="{download_name}"' in response.headers["content-disposition"]


def test_export_error_is_json_without_attachment(client):
    response = client.post(
        "/api/csv/to-excel",
        files={"file": ("orders.csv", b"Name,Amount\nA\x011,1\n")},
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 500
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"detail": "Could not convert CSV to Excel. Please retry."}
    assert "content-disposition" not in response.headers


def test_empty_history_and_unavailable_store_are_distinguishable(client):
    # Empty but available store: 200 with no items.
    assert client.get("/api/history").json() == {"items": []}
    client.post("/api/file-sorter/simulate", json={"file_names": ["a.png"]})
    assert len(client.get("/api/history").json()["items"]) == 1

    # Store becomes unreadable after startup: not an empty list, not a bare 500.
    database.DB_PATH.unlink()
    database.DB_PATH.write_bytes(b"not a database" * 100)
    origin = "http://localhost:5173"
    for method in ("GET", "DELETE"):
        response = client.request(method, "/api/history", headers={"Origin": origin})
        assert response.status_code == 503
        assert response.json() == {"detail": "History storage is unavailable."}
        # CORS headers present, so the browser can read the detail.
        assert response.headers["access-control-allow-origin"] == origin


def test_history_dir_that_is_a_file_reports_unavailable_store(client, tmp_path, monkeypatch):
    blocked = tmp_path / "blocked"
    blocked.write_text("a file where the data directory should be")
    monkeypatch.setattr(database, "DATA_DIR", blocked)
    monkeypatch.setattr(database, "DB_PATH", blocked / "toolkit.db")
    response = client.get("/api/history")
    assert response.status_code == 503
    assert response.json()["detail"] == "History storage is unavailable."
