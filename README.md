# Tabelion

Tabelion is a local full-stack automation dashboard for beginner and intermediate portfolio work. It combines a FastAPI backend with a React, TypeScript, Tailwind CSS frontend to clean CSV files, convert CSV to Excel, generate simple reports, simulate file sorting, and store action history in SQLite.

No paid APIs are required. Everything runs locally.

> **Former name:** „AutoDesk Python Toolkit” (never related to Autodesk, Inc.).
> The GitHub repository keeps its old address, so existing links still work.
> Why and what changed: [docs/NAZWA.md](docs/NAZWA.md).

## Features

- Homepage with a polished dashboard overview
- CSV cleaner with upload, empty row removal, duplicate removal, normalized column names, and preview table.
  Names are normalized from the header row as written in the file: a repeated header becomes `name`, `name_2`, …
  and an empty header becomes `column` (not pandas' `name_1` / `unnamed_1` placeholders).
- CSV Cleaner "Pobierz oczyszczony XLSX" button: downloads the full cleaned dataset with the same columns, column order and row order as the preview (formula-like text neutralized like in the converter).
- CSV to Excel converter with downloadable XLSX output; text cells (headers included) are written as text, never as formulas.
  Text starting with `=`, `+`, `-`, `@`, tab or CR gets a leading apostrophe (`=1+1` → `'=1+1`); numeric columns stay numbers,
  so `-2` is the number `-2` in a numeric column but the text `'-2` in a column that also holds text.
  The header row is written as in the CSV (a repeated header stays repeated, an empty header stays an empty cell —
  no pandas `Name.1` / `Unnamed: 1`). The workbook is saved under the server's name (`<csv-name>-<8 hex>.xlsx`,
  the same `download_name` as in History; the API exposes `Content-Disposition` to the frontend's origin).
  A failed export downloads nothing and shows the API's `detail` message.
- Report generator with downloadable TXT or HTML reports
- File sorter simulation for images, documents, spreadsheets, archives, and other files
- SQLite history page with date, action type, file name, and details
- FastAPI automatic documentation at `/docs`
- Loading states and friendly error messages in the frontend

## Tech Stack

Backend:

- Python
- FastAPI
- Pandas
- SQLite
- Uvicorn
- Pydantic

Frontend:

- React
- TypeScript
- Tailwind CSS
- Vite

## Project Structure

```text
./   (repository root)
  backend/
    app/
      main.py
      database.py
      schemas.py
      services.py
    data/
    generated/
  examples/
    sample_sales.csv
  frontend/
    src/
      components/
      lib/
      App.tsx
      main.tsx
    package.json
  requirements.txt
  README.md
  .gitignore
```

## Uruchomienie przez Dockera

Najszybsza droga — jedna komenda stawia backend i frontend:

```bash
docker compose up --build
```

- Frontend: http://localhost:5173
- API i dokumentacja: http://localhost:8000/docs

The frontend container listens on port 8080 as UID 101. Compose publishes it on loopback
port 5173, drops all Linux capabilities and mounts a temporary writable directory at
`/tmp`. Keep the root filesystem read-only when deploying the image separately.

Obraz backendu działa **bez roota** i ma healthcheck; frontend jest
budowany w osobnym etapie, więc do obrazu wynikowego nie trafia ani
`node_modules`, ani kod źródłowy — sam katalog `dist` serwowany przez nginx.

Adres backendu wchodzi do bundla frontendu **w czasie budowania** (Vite
podmienia `import.meta.env.*` na stałe), więc zmiana `VITE_API_BASE_URL`
wymaga przebudowania obrazu, nie tylko restartu.

## Testy, lint i CI

```bash
# backend
pip install -r requirements-dev.txt   # zawiera httpx dla TestClient i ruff 0.16.8 jak w CI
ruff check .
pytest

# frontend
cd frontend && npm ci
npm run lint              # ESLint
npm run typecheck         # tsc --noEmit
npm run build
```

CI uruchamia to wszystko na każdej gałęzi, plus buduje oba obrazy Dockera
**i sprawdza, że backend odpowiada** — obraz, którego nikt nie uruchomił,
nie jest dowodem na nic.

Wcześniej jedynym sprawdzeniem backendu było `python -m compileall`.
Sprawdzanie, czy kod daje się sparsować, nie mówi nic o tym, czy robi to,
co powinien — a to jest aplikacja do przetwarzania danych, w której błąd
niczego nie wywala, tylko zwraca złe liczby.

### Co pokrywają testy

Testy dotyczą warstwy przetwarzania danych, bo tam błąd jest najdroższy
i najtrudniejszy do zauważenia:

| Obszar | Przykład tego, co jest sprawdzane |
|---|---|
| Normalizacja nazw kolumn | wynik **zawsze unikalny** — dwie kolumny o tej samej nazwie sprawiają, że przy zamianie wiersza na słownik jedna po cichu przesłania drugą; liczona z nagłówka z pliku, więc `Name,Name` → `name`, `name_2`, a pusty nagłówek → `column` |
| Czyszczenie CSV | usuwany jest wiersz *całkowicie* pusty, nie taki z jedną brakującą wartością; liczby się bilansują; ramka wejściowa nie jest modyfikowana |
| Podgląd | `NaN` zamieniany na `null` (inaczej frontend nie sparsuje odpowiedzi), wartości jako typy Pythona a nie numpy |
| Raporty | nazwa pliku i nazwy kolumn **escapowane** w HTML — oba pochodzą od użytkownika |
| Nazwy plików | `../../etc/passwd` sprowadzane do `passwd`; losowy przyrostek, żeby drugi użytkownik nie nadpisał pliku pierwszego |

Podczas pisania tych testów wyszedł **realny błąd** w normalizacji nazw
kolumn: dla `["Name", "name_2", "NAME"]` powstawały dwie kolumny `name_2`.
Licznik wystąpień nazwy bazowej nie sprawdzał, czy wygenerowany przyrostek
nie koliduje z nazwą, która wystąpiła w pliku dosłownie. Naprawione.

## Verify From a Clean Checkout

Shortest path to a first result. It needs no network services, no browser, no Docker and no paid runner.

| Tool | Version used by the project |
| --- | --- |
| Python | 3.11 (CI backend job, `backend/Dockerfile`, ruff `target-version`); 3.12 in the browser job; 3.13 also works |
| Python packages | `requirements-dev.txt` = `requirements.txt` + pytest, httpx (needed by FastAPI's `TestClient`), ruff 0.16.8 |
| Node.js | `engines` and `frontend/Dockerfile`: 24. The CI frontend job uses 20 and the browser job 22, which work with an `npm warn EBADENGINE` |

```bash
python -m venv .venv && . .venv/bin/activate     # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
ruff check .                                     # expected: All checks passed!
pytest                                           # backend/tests; expected: all passed, exit 0
```

First manual check (formula-like text must stay text in the export):

```bash
uvicorn backend.app.main:app --port 8000
printf 'label,amount\n=1+1,-12.5\n' > first.csv
curl -F "file=@first.csv;type=text/csv" -o first.xlsx http://127.0.0.1:8000/api/csv/to-excel
```

Expected in `first.xlsx`: A2 is the text `'=1+1` (cell type `s`, not a formula) and B2 is the number `-12.5`.

These steps need more than the basic setup:
- `npm run security:check` runs `npm audit` and needs the npm registry.
- The browser tests (`e2e/`) need Chromium. On Linux that means `playwright install --with-deps` as admin, or `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH`.
- The CI Docker job needs a Docker daemon.

## Backend Setup

From the project root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn backend.app.main:app --reload
```

Backend URLs:

- API root: `http://localhost:8000`
- Interactive API docs: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/api/health`

Optional CORS configuration:

```powershell
$env:CORS_ORIGINS="http://localhost:5173,http://127.0.0.1:5173"
```

## Frontend Setup

Open a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Frontend URL:

```text
http://127.0.0.1:5173
```

If your backend runs on another host or port, create `frontend/.env`:

```text
VITE_API_BASE_URL=http://localhost:8000
```

## Try It Quickly

1. Start the backend.
2. Start the frontend.
3. Open `http://127.0.0.1:5173`.
4. Upload `examples/sample_sales.csv` in the CSV Cleaner, Converter, or Report Generator.
5. Visit the History page to see the saved SQLite log.

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Service health check |
| `POST` | `/api/csv/clean` | Clean CSV and return preview JSON |
| `POST` | `/api/csv/to-excel` | Convert CSV to downloadable XLSX |
| `POST` | `/api/csv/clean/to-excel` | Download the cleaned CSV (same transformation as the preview) as XLSX |
| `POST` | `/api/reports/generate?format=txt` | Generate downloadable text report |
| `POST` | `/api/reports/generate?format=html` | Generate downloadable HTML report |
| `POST` | `/api/file-sorter/simulate` | Categorize example file names |
| `GET` | `/api/history` | Read processing history (`503` with `detail` when the SQLite store cannot be read; an empty store is `200` with `items: []`) |
| `DELETE` | `/api/history` | Clear processing history |

## Development Notes

- Uploaded CSV files are processed in memory and capped at 10 MB.
- Generated downloads are written to `backend/generated/`, which is ignored by Git.
- SQLite history is stored in `backend/data/toolkit.db`, which is ignored by Git.
- Environment variables use the `TABELION_` prefix (`TABELION_DATA_DIR`, `TABELION_GENERATED_DIR`, `TABELION_ALLOWED_HOSTS`). The pre-rebrand legacy names with the old prefix are still read as a fallback, so existing setups keep working; the new name wins when both are set.
- To move history to a new `TABELION_DATA_DIR`, run `python -m app.migrate_history OLD/toolkit.db NEW/toolkit.db`
  from `backend/` before starting the app there. It copies a validated snapshot and prints the row count.
  A second run (or any existing destination, including an empty one created by starting the app first)
  is refused with exit code 1: nothing is copied, merged or duplicated, and both files stay unchanged.
- The backend is split into routes, services, schemas, and database helpers for readability.
- The frontend uses reusable upload, status, and preview components.

## Production Ideas

- Add authentication for multi-user use
- Add background cleanup for generated files
- Add unit tests for CSV processing and sorter categorization
- Add Docker Compose for one-command startup
- Add richer report templates and chart exports

## Licencja

Wszelkie prawa zastrzeżone. © 2026 Paweł Jankowicz. Bez pisemnej zgody autora nie wolno używać, kopiować, modyfikować ani rozpowszechniać kodu. Szczegóły: [LICENSE](LICENSE).

## Weryfikacja środowiska — 2026-10-17

Backend zalicza 50 testów; Ruff oraz lint, typy i build frontendu przechodzą. Naprawiono serializację `inf`/`-inf` w podglądzie CSV (JSON `null`), ograniczono odczyt uploadu i usunięto szczegóły wyjątków z odpowiedzi błędów konwersji/raportu.

`TABELION_DATA_DIR` wybiera katalog SQLite (`toolkit.db`), a `TABELION_GENERATED_DIR` katalog eksportów; domyślne ścieżki pozostają w `backend/`. Ustaw je przed startem procesu. E2E tworzy własne katalogi i sprawdza rzeczywisty upload, deduplikację oraz historię po reload. Zbuduj frontend z `VITE_API_BASE_URL=http://127.0.0.1:18320`; opcjonalnie ustaw `E2E_API_PYTHON` na interpreter backendu. CI: `.github/workflows/browser.yml`.

API nie ma kontroli dostępu: lokalne narzędzie jest gotowe do demonstracji, publiczny serwer wymaga uwierzytelnienia, limitu wielkości żądań na proxy i polityki usuwania eksportów. Audyt npm pozostawia zgłoszenia narzędziowe Tailwind. Przy aktualizacji zachowaj katalog danych i eksportów; rollback przywraca kod oraz backup SQLite z kompatybilnym schematem.


### Testy przeglądarkowe

Po zainstalowaniu zależności aplikacji i zbudowaniu frontendu zgodnie z README / workflow `browser.yml` (lub jobem browser w `ci.yml`):

```bash
python -m venv .venv-e2e
# Aktywuj ten venv przed dalszymi poleceniami.
python -m pip install -r e2e/requirements.txt
python -m playwright install chromium
python -m pytest -q e2e
```

Na Linux może być potrzebne `python -m playwright install --with-deps chromium` z uprawnieniami administratora. Alternatywnie `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` wskazuje istniejący Chromium. Testy uruchamiają i zatrzymują własny serwer, używają nowego kontekstu przeglądarki i zapisują logi w ignorowanym `e2e/artifacts/`. Pełny backend musi mieć zainstalowane swoje zależności; `E2E_API_PYTHON` jest opcjonalnym wyborem jego interpretera w Tabelion/BankGuard. Testy nie uruchamiają wdrożenia.

Backendowe testy HTTP wymagają `python -m pip install -r requirements-dev.txt` (zawiera httpx dla TestClient). Sam `requirements.txt` instaluje zależności uruchomieniowe.

## Walidacja etapu 2 — 2026-10-18

Nowe eksporty XLSX/TXT/HTML powstają we własnym katalogu tymczasowym żądania i są usuwane dopiero po wysłaniu odpowiedzi albo po błędzie generowania. Odpowiedź jest załącznikiem z `Cache-Control: private, no-store` i `nosniff`. Historia zachowuje metadane. Istniejące pliki w TABELION_GENERATED_DIR nie są przeszukiwane ani usuwane; po twardym zakończeniu procesu ewentualne pozostałości wymagają przeglądu operatora.

53 testy API/usług sprawdzają także kompletny XLSX, oba formaty raportów i zachowanie istniejącego pliku. Rozszerzone E2E testuje czyszczenie CSV, pobrania, sorter nazw, historię/reload/reset własnej bazy oraz axe. Kod nie oferuje generatora PDF. Lokalnie przechodzą lint/typy/build i bramka zależności; pip-audit środowiska backendu ma 0 zgłoszeń. Surowy npm audit uwzględnia poprawione lokalnie braces — [SECURITY_PATCH.md](SECURITY_PATCH.md).

Zakres dostępu: narzędzie jednego zaufanego użytkownika, backend uruchamiany przez `uvicorn app.main:app --host 127.0.0.1`. Brak uwierzytelniania; nie wystawiaj tego API publicznie ani przez udostępniony tunel. Publiczna usługa wymaga osobnego projektu uprawnień i limitów.

## Bezpieczeństwo uruchomienia lokalnego

Narzędzie nie ma kont użytkowników — jest przeznaczone do uruchamiania lokalnie.

- `docker compose` publikuje backend i frontend wyłącznie na `127.0.0.1`.
- API przyjmuje tylko nagłówek `Host` z listy `TABELION_ALLOWED_HOSTS` (domyślnie `localhost,127.0.0.1,[::1]`) — ochrona przed DNS rebinding.
- Żądania zmieniające stan (`POST`/`DELETE`) z nagłówkiem `Origin` spoza `CORS_ORIGINS` są odrzucane (403), więc obca strona otwarta w przeglądarce nie może wysłać plików ani wyczyścić historii.
- Eksport do Excela neutralizuje tekst zaczynający się od `=`, `+`, `-`, `@`, tabulatora lub CR (CSV/Formula Injection); komórki tekstowe mają typ tekstowy, kolumny liczbowe zostają liczbami.

Udostępnienie narzędzia w sieci wymaga reverse proxy z uwierzytelnianiem — API samo w sobie go nie zapewnia.
