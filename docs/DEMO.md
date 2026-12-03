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
