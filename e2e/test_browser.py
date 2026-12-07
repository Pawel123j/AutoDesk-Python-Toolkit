import os
import re
import sys
from pathlib import Path

from accessibility import assert_accessible
from browser_support import application, browser, static_site
from playwright.sync_api import expect

REPO = Path(__file__).resolve().parents[1]


def test_autodesk_csv_history(tmp_path):
    with static_site(REPO / "frontend/dist") as url:
        env = {
            "AUTODESK_DATA_DIR": str(tmp_path / "data"),
            "AUTODESK_GENERATED_DIR": str(tmp_path / "generated"),
            "CORS_ORIGINS": url,
        }
        with (
            application(
                "autodesk",
                [
                    os.environ.get("E2E_API_PYTHON", sys.executable),
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "18320",
                ],
                REPO / "backend",
                "http://127.0.0.1:18320/api/health",
                env,
            ),
            browser() as b,
        ):
            page = b.new_page(viewport={"width": 390, "height": 844})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(url)
            assert_accessible(page, REPO, "home")
            page.get_by_role("button", name="CSV Cleaner", exact=True).click()
            page.get_by_role("button", name="Load sample CSV", exact=True).click()
            page.get_by_role("button", name="Clean CSV", exact=True).click()
            expect(page.get_by_text("Duplicates removed", exact=True).locator("..")).to_contain_text("1")
            expect(page.get_by_text("Cleaned rows", exact=True).locator("..")).to_contain_text("2")
            page.screenshot(
                path=str(REPO / "docs" / "screenshots" / "csv-cleaner-mobile.png"),
                full_page=True,
            )
            page.set_viewport_size({"width": 1280, "height": 900})
            page.screenshot(
                path=str(REPO / "docs" / "screenshots" / "csv-cleaner-desktop.png"),
                full_page=True,
            )
            assert_accessible(page, REPO, "current-tool")
            page.get_by_role("button", name="History", exact=True).click()
            expect(page.get_by_role("cell", name="sample-sales.csv")).to_be_visible()
            page.reload()
            assert_accessible(page, REPO, "current-tool")
            page.get_by_role("button", name="History", exact=True).click()
            expect(page.get_by_role("cell", name="sample-sales.csv")).to_be_visible()
            assert (tmp_path / "data/toolkit.db").exists()

            fixture = {
                "name": "exports.csv",
                "mimeType": "text/csv",
                "buffer": b"Name,Amount\nAlice,10\nBob,20\n",
            }
            page.get_by_role("button", name="CSV to Excel", exact=True).click()
            page.locator("#converter-file").set_input_files(fixture)
            with page.expect_download() as download:
                page.get_by_role("button", name="Convert and Download", exact=True).click()
            workbook = Path(download.value.path())
            from zipfile import ZipFile
            with ZipFile(workbook) as archive:
                assert "xl/workbook.xml" in archive.namelist()
            page.get_by_role("button", name="Reports", exact=True).click()
            page.locator("#report-file").set_input_files(fixture)
            for report_format in ["txt", "html"]:
                page.get_by_role("button", name=report_format.upper(), exact=True).click()
                with page.expect_download() as download:
                    page.get_by_role("button", name="Generate Report", exact=True).click()
                assert "Amount" in Path(download.value.path()).read_text()
            assert list((tmp_path / "generated").iterdir()) == []
            page.get_by_role("button", name="File Sorter", exact=True).click()
            page.locator("textarea").fill("photo.png, budget.xlsx, archive.zip")
            page.get_by_role("button", name="Sort File Names", exact=True).click()
            expect(page.get_by_text("photo.png", exact=True)).to_be_visible()
            assert_accessible(page, REPO, "current-tool")
            page.get_by_role("button", name="History", exact=True).click()
            expect(page.get_by_role("row")).to_have_count(6)
            page.get_by_role("button", name="Clear", exact=True).click()
            expect(page.get_by_text("No processing history yet.", exact=True)).to_be_visible()
            assert_accessible(page, REPO, "empty-history")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors


def test_downloaded_sheet_and_export_error_are_distinguishable(tmp_path):
    with static_site(REPO / "frontend/dist") as url:
        env = {
            "AUTODESK_DATA_DIR": str(tmp_path / "data"),
            "AUTODESK_GENERATED_DIR": str(tmp_path / "generated"),
            "CORS_ORIGINS": url,
        }
        with (
            application(
                "autodesk-download",
                [
                    os.environ.get("E2E_API_PYTHON", sys.executable),
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "18320",
                ],
                REPO / "backend",
                "http://127.0.0.1:18320/api/health",
                env,
            ),
            browser() as b,
        ):
            page = b.new_page(viewport={"width": 390, "height": 844})
            page.goto(url)
            page.get_by_role("button", name="CSV to Excel", exact=True).click()
            field = page.locator("#converter-file")

            # Success: the sheet is saved under the server's attachment name.
            valid = b"Name,Amount\nA1,1\n"
            field.set_input_files({"name": "orders.csv", "mimeType": "text/csv", "buffer": valid})
            with page.expect_download() as download:
                page.get_by_role("button", name="Convert and Download", exact=True).click()
            name = download.value.suggested_filename
            assert re.fullmatch(r"orders-[0-9a-f]{8}\.xlsx", name), name
            assert Path(download.value.path()).read_bytes()[:2] == b"PK"
            expect(page.get_by_text(f"Downloaded {name}", exact=True)).to_be_visible()
            page.get_by_role("button", name="History", exact=True).click()
            expect(page.get_by_text(f"download_name: {name}", exact=False)).to_be_visible()

            # Export error: message from the API, no file saved.
            page.get_by_role("button", name="CSV to Excel", exact=True).click()
            downloads = []
            page.on("download", lambda d: downloads.append(d))
            field = page.locator("#converter-file")
            invalid = b"Name,Amount\nA\x011,1\n"  # control character: XLSX cannot store it
            field.set_input_files({"name": "orders.csv", "mimeType": "text/csv", "buffer": invalid})
            page.get_by_role("button", name="Convert and Download", exact=True).click()
            api_error = "Could not convert CSV to Excel. Please retry."
            expect(page.get_by_text(api_error, exact=True)).to_be_visible()
            expect(page.get_by_text("Downloaded", exact=False)).to_have_count(0)
            assert downloads == []


def test_import_error_and_success_are_announced(tmp_path):
    with static_site(REPO / "frontend/dist") as url:
        env = {
            "AUTODESK_DATA_DIR": str(tmp_path / "data"),
            "AUTODESK_GENERATED_DIR": str(tmp_path / "generated"),
            "CORS_ORIGINS": url,
        }
        with (
            application(
                "autodesk-status-role",
                [
                    os.environ.get("E2E_API_PYTHON", sys.executable),
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "18320",
                ],
                REPO / "backend",
                "http://127.0.0.1:18320/api/health",
                env,
            ),
            browser() as b,
        ):
            page = b.new_page(viewport={"width": 390, "height": 844})
            page.goto(url)
            page.get_by_role("button", name="CSV Cleaner", exact=True).click()
            expect(page.get_by_role("alert")).to_have_count(0)
            page.locator("#cleaner-file").set_input_files(
                {"name": "empty.csv", "mimeType": "text/csv", "buffer": b""}
            )
            page.get_by_role("button", name="Clean CSV", exact=True).click()
            # Import error: exposed as an assertive live region, not just red text.
            expect(page.get_by_role("alert")).to_have_text("The uploaded CSV file is empty.")
            expect(page.get_by_role("status")).to_have_count(0)

            page.get_by_role("button", name="CSV to Excel", exact=True).click()
            page.locator("#converter-file").set_input_files(
                {"name": "orders.csv", "mimeType": "text/csv", "buffer": b"Name,Amount\nA1,1\n"}
            )
            with page.expect_download():
                page.get_by_role("button", name="Convert and Download", exact=True).click()
            # Success: polite status, never an alert.
            expect(page.get_by_role("status")).to_contain_text("Downloaded ")
            expect(page.get_by_role("alert")).to_have_count(0)


def test_cancelled_file_dialog_keeps_the_chosen_file(tmp_path):
    first = {"name": "orders-a.csv", "mimeType": "text/csv", "buffer": b"Name,Amount\nA1,1\n"}
    second = {"name": "orders-b.csv", "mimeType": "text/csv", "buffer": b"Name,Amount\nB1,1\nB2,2\n"}
    with static_site(REPO / "frontend/dist") as url:
        env = {
            "AUTODESK_DATA_DIR": str(tmp_path / "data"),
            "AUTODESK_GENERATED_DIR": str(tmp_path / "generated"),
            "CORS_ORIGINS": url,
        }
        with (
            application(
                "autodesk-file-cancel",
                [
                    os.environ.get("E2E_API_PYTHON", sys.executable),
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "18320",
                ],
                REPO / "backend",
                "http://127.0.0.1:18320/api/health",
                env,
            ),
            browser() as b,
        ):
            page = b.new_page(viewport={"width": 390, "height": 844})
            page.goto(url)
            page.get_by_role("button", name="CSV Cleaner", exact=True).click()
            field = page.locator("#cleaner-file")
            label = page.locator("label[for=cleaner-file]")

            # A cancelled dialog arrives as a change with no files: keep the choice.
            field.set_input_files(first)
            field.set_input_files([])
            expect(label).to_contain_text("orders-a.csv")
            page.get_by_role("button", name="Clean CSV", exact=True).click()
            expect(page.get_by_text("Cleaned rows", exact=True).locator("..")).to_contain_text("1")

            # Same for the built-in sample.
            page.get_by_role("button", name="Load sample CSV", exact=True).click()
            field.set_input_files([])
            expect(label).to_contain_text("sample-sales.csv")

            # A real new choice still replaces the old one.
            field.set_input_files(second)
            expect(label).to_contain_text("orders-b.csv")
            page.get_by_role("button", name="Clean CSV", exact=True).click()
            expect(page.get_by_text("Cleaned rows", exact=True).locator("..")).to_contain_text("2")


def test_last_preview_column_is_readable_on_phone(tmp_path):
    long_note = "Deliver after the end of the quarter to the loading dock"
    with static_site(REPO / "frontend/dist") as url:
        env = {
            "AUTODESK_DATA_DIR": str(tmp_path / "data"),
            "AUTODESK_GENERATED_DIR": str(tmp_path / "generated"),
            "CORS_ORIGINS": url,
        }
        with (
            application(
                "autodesk-preview",
                [
                    os.environ.get("E2E_API_PYTHON", sys.executable),
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "18320",
                ],
                REPO / "backend",
                "http://127.0.0.1:18320/api/health",
                env,
            ),
            browser() as b,
        ):
            page = b.new_page(viewport={"width": 390, "height": 844})
            page.goto(url)
            page.get_by_role("button", name="CSV Cleaner", exact=True).click()
            page.locator("#cleaner-file").set_input_files({
                "name": "wide.csv",
                "mimeType": "text/csv",
                "buffer": (
                    "Order ID,Customer,Region,Product category,Unit price,Quantity,Note\n"
                    f"1,Client A,North,Office supplies,12.5,3,{long_note}\n"
                    "2,Client B,South,Furniture,99.0,1,OK\n"
                ).encode(),
            })
            page.get_by_role("button", name="Clean CSV", exact=True).click()
            last = page.get_by_role("cell", name=long_note, exact=True)
            expect(last).to_be_visible()
            last.scroll_into_view_if_needed()
            state = last.evaluate(
                """td => {
                  const box = td.closest('.overflow-auto').getBoundingClientRect();
                  const cell = td.getBoundingClientRect();
                  return {
                    clipped: td.scrollWidth > td.clientWidth || td.scrollHeight > td.clientHeight,
                    inView: cell.left >= box.left - 1 && cell.right <= box.right + 1,
                    pageOverflow: document.documentElement.scrollWidth > innerWidth,
                  };
                }"""
            )
            # Full text readable (wrapped, not cut with an ellipsis), reachable inside
            # the preview's own scroll area, without widening the page.
            assert state == {"clipped": False, "inView": True, "pageOverflow": False}
            expect(page.get_by_role("cell", name="OK", exact=True)).to_be_visible()


def test_unavailable_history_store_is_not_shown_as_empty(tmp_path):
    with static_site(REPO / "frontend/dist") as url:
        env = {
            "AUTODESK_DATA_DIR": str(tmp_path / "data"),
            "AUTODESK_GENERATED_DIR": str(tmp_path / "generated"),
            "CORS_ORIGINS": url,
        }
        with (
            application(
                "autodesk-history",
                [
                    os.environ.get("E2E_API_PYTHON", sys.executable),
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "18320",
                ],
                REPO / "backend",
                "http://127.0.0.1:18320/api/health",
                env,
            ),
            browser() as b,
        ):
            page = b.new_page(viewport={"width": 390, "height": 844})
            page.goto(url)
            page.get_by_role("button", name="History", exact=True).click()
            expect(page.get_by_text("No processing history yet.", exact=True)).to_be_visible()

            database = tmp_path / "data/toolkit.db"
            database.unlink()
            database.write_bytes(b"not a database" * 100)
            page.get_by_role("button", name="Refresh", exact=True).click()
            expect(page.get_by_text("History storage is unavailable.", exact=True)).to_be_visible()
            expect(page.get_by_text("History could not be loaded.", exact=True)).to_be_visible()
            expect(page.get_by_text("No processing history yet.", exact=True)).to_have_count(0)


def test_cleaned_xlsx_download_matches_preview(tmp_path):
    from io import BytesIO

    from openpyxl import load_workbook

    with static_site(REPO / "frontend/dist") as url:
        env = {
            "AUTODESK_DATA_DIR": str(tmp_path / "data"),
            "AUTODESK_GENERATED_DIR": str(tmp_path / "generated"),
            "CORS_ORIGINS": url,
        }
        with (
            application(
                "autodesk-cleaned-xlsx",
                [
                    os.environ.get("E2E_API_PYTHON", sys.executable),
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "18320",
                ],
                REPO / "backend",
                "http://127.0.0.1:18320/api/health",
                env,
            ),
            browser() as b,
        ):
            page = b.new_page(viewport={"width": 1280, "height": 900})
            page.goto(url)
            page.get_by_role("button", name="CSV Cleaner", exact=True).click()
            source = (
                b"Name,Name,Amount\n"
                b"Ada,Lovelace,10\n"
                b"=SUM(1;2),@cmd,5\n"
                b"Ada,Lovelace,10\n"
                b",,\n"
                b"Grace,Hopper,20\n"
            )
            page.locator("#cleaner-file").set_input_files(
                {"name": "people.csv", "mimeType": "text/csv", "buffer": source}
            )
            page.get_by_role("button", name="Clean CSV", exact=True).click()
            expect(page.get_by_text("Duplicates removed", exact=True).locator("..")).to_contain_text("1")

            table = page.locator("table").first
            preview_header = [t.strip() for t in table.locator("thead th").all_inner_texts()]
            preview_rows = [
                [t.strip() for t in row.locator("td").all_inner_texts()]
                for row in table.locator("tbody tr").all()
            ]
            assert preview_header == ["name", "name_2", "amount"]
            assert len(preview_rows) == 3

            with page.expect_download() as download:
                page.get_by_role("button", name="Pobierz oczyszczony XLSX", exact=True).click()
            name = download.value.suggested_filename
            assert re.fullmatch(r"people-cleaned-[0-9a-f]{8}\.xlsx", name), name
            expect(page.get_by_text(f"Downloaded {name}", exact=True)).to_be_visible()

            sheet = load_workbook(BytesIO(Path(download.value.path()).read_bytes())).active
            rows = [[cell.value for cell in row] for row in sheet.iter_rows()]
            assert rows[0] == preview_header

            def as_preview(value):
                # DataPreview renders missing values as "null" and everything else via String().
                return "null" if value is None else str(value)

            body = [[as_preview(v) for v in row] for row in rows[1:]]
            # The workbook keeps formula-like text as neutralized text; otherwise identical.
            expected = [
                ["'" + v if v.startswith(("=", "+", "-", "@")) else v for v in row] for row in preview_rows
            ]
            assert body == expected, (body, preview_rows)
            assert rows[2][:2] == ["'=SUM(1;2)", "'@cmd"]
