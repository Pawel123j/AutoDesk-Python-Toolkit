# Demo guide

Everything here runs locally on synthetic data. Nothing is deployed and no credentials are needed.

## Demo data and trust boundaries

### Sample

[`examples/demo_untrusted_cells.csv`](../examples/demo_untrusted_cells.csv) is fully fictional:
- Customers are named `Client A`–`Client D`.
- Links use the reserved `.invalid` domain.
- It contains formula-like text (`=HYPERLINK(...)`, `+1+1`, `@SUM(1)`, `-2`), one duplicate row and one empty row.

`examples/sample_sales.csv` pairs names of real historical people with invented orders. Prefer the demo sample for recordings and public screenshots.

### Where data goes

| Element | Source | Written to | Visible to |
| --- | --- | --- | --- |
| CSV upload | file chosen by the user | request memory only. It is capped at 10 MB, read as bytes, then parsed into a pandas DataFrame | the request |
| `/api/csv/clean` preview | first 25 cleaned rows, raw values (not neutralized) | JSON response → browser memory | the user's browser; React renders the values as text |
| XLSX export (`/api/csv/to-excel`) | all rows. Formula-like text gets a leading apostrophe (`neutralize_formulas`) and every text cell is typed `s` (`write_excel_values`) | a per-request temp dir under `AUTODESK_GENERATED_DIR`, deleted after the response is sent; then the user's downloads | the user |
| TXT/HTML report | file name, column names, missing-value counts, numeric averages. **No cell values** | per-request temp dir, deleted after the response is sent | the user; HTML output is escaped |
| History (`toolkit.db`) | action, **original file name**, row/column counts, download name. No cell values | `AUTODESK_DATA_DIR/toolkit.db`, **persistent** | any client of the local API (there is no authentication) and the OS user |
| uvicorn access log | method, path, status, client address. No file names or values | stdout | the operator |
| Error responses | a generic `detail` with no server paths | response | the user |

### Controls

- The API process binds `127.0.0.1`.
- The `Host` header must be in an allowlist (protection against DNS rebinding).
- Writes with a foreign `Origin` get `403`.
- CORS is limited to `CORS_ORIGINS`.
- Uploads over 10 MB get `413`.

### Minimal permissions for the demo

- An ordinary user account. No admin rights, Docker or browser are needed for the API part.
- Loopback network only, and no credentials or tokens.
- Point `AUTODESK_DATA_DIR` and `AUTODESK_GENERATED_DIR` at a fresh temporary directory and delete it afterwards. History keeps file names, so do not reuse a real data directory.
- Do not upload real files during a recorded demo. Their names end up in History and their contents in downloads.

## Three-minute demo

**Story:** a CSV exported from someone else's system contains `=HYPERLINK(...)`. Converted naively to Excel, it would become a live formula for whoever opens the workbook (CSV/formula injection).

**Prerequisites:** the backend dependencies are installed (`pip install -r requirements.txt`), and the commands run from the repository root in bash.

**Setup (before the clock starts, ~5 s):**

```bash
export DEMO="$(mktemp -d)"
AUTODESK_DATA_DIR="$DEMO/data" AUTODESK_GENERATED_DIR="$DEMO/gen" \
  uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 > "$DEMO/server.log" 2>&1 &
until curl -sf http://127.0.0.1:8000/api/health > /dev/null; do sleep 0.2; done
```

| Time | Step | What to show and say |
| --- | --- | --- |
| 0:00–0:30 | Problem and entry point | The upload goes `read_csv_upload` → pandas → `neutralize_formulas` → `write_excel_values` in `backend/app/services.py`; the caller is `csv_to_excel_endpoint` in `backend/app/main.py`. |
| 0:30–1:30 | Main result | Export the demo sample, then list the cells. |
| 1:30–2:15 | Boundary: sheet vs. error | Export a file that cannot become a sheet: the response is a JSON error, not a file. |
| 2:15–2:45 | Defend the decision | Explain why the export uses two layers. |
| 2:45–3:00 | Limitation question | Ask the audience the question below. |

**Step 1: entry points**

```bash
grep -n "def read_csv_upload\|def neutralize_formulas\|def write_excel_values" backend/app/services.py
```

**Step 2: main result**

```bash
curl -s -o "$DEMO/out.xlsx" -w "HTTP %{http_code} %{content_type}\n" \
  -F "file=@examples/demo_untrusted_cells.csv;type=text/csv" http://127.0.0.1:8000/api/csv/to-excel
python -c 'import sys; from openpyxl import load_workbook; ws = load_workbook(sys.argv[1]).active; [print(c.coordinate, repr(c.value), c.data_type) for c in ws["C"][1:] + ws["D"][1:] if c.value is not None]' "$DEMO/out.xlsx"
```

Expected output:
- `HTTP 200 application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`.
- `C` cells such as `'=HYPERLINK(...)`, `'+1+1`, `'@SUM(1)` and `'-2`, all with type `s` (text, never `f`).
- `D` cells `120.5 … -2` with type `n` (numbers stay numbers).

**Step 3: sheet vs. error**

```bash
printf 'customer,note\nClient E,A\001B\n' > "$DEMO/bad.csv"
curl -s -o "$DEMO/bad.out" -w "HTTP %{http_code} %{content_type}\n" \
  -F "file=@$DEMO/bad.csv;type=text/csv" http://127.0.0.1:8000/api/csv/to-excel
cat "$DEMO/bad.out"; echo
```

Expected output: `HTTP 500 application/json` and `{"detail":"Could not convert CSV to Excel. Please retry."}`. No server path appears, and no partial file is left behind.

In the UI, `uploadAndDownload` in `frontend/src/lib/api.ts` calls `ensureOk` before `response.blob()`. An error therefore becomes a message and never a downloaded "sheet".

**Step 4: the decision.** The export uses two layers:
1. Every text cell is typed `s`, so the workbook itself never contains a formula.
2. The leading apostrophe keeps the text inert after the sheet is re-saved as CSV or pasted elsewhere (OWASP CSV-injection guidance).

The trade-off is that the apostrophe becomes part of the value.

**Step 5: limitation question for the audience.** "What does this tool *not* protect you from?" Expected answers:
- The whole upload is held in memory (10 MB cap).
- It is a single-user local tool with no authentication.
- The JSON preview is not neutralized.
- A value that legitimately starts with `-` (for example `-2` in a text column) gains an apostrophe.

**Cleanup:**

```bash
kill %1; rm -rf "$DEMO"
```

**CV line:**

> Built a local FastAPI + React CSV toolkit whose CSV-to-Excel export neutralizes formula-like text and writes every text cell as a typed string, so untrusted uploads cannot turn into executable spreadsheet formulas — verified by API regression tests ([evidence](https://github.com/Pawel123j/AutoDesk-Python-Toolkit/blob/3558e59b6dc7d4de6cb5299afd6fef73cc66264c/backend/tests/test_security.py)).
