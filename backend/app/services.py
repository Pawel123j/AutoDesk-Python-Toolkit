from __future__ import annotations

import html
import io
import math
import re
import uuid
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from fastapi import HTTPException, UploadFile

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
PREVIEW_LIMIT = 25

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".tiff"}
DOCUMENT_EXTENSIONS = {".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt"}
SPREADSHEET_EXTENSIONS = {".csv", ".xls", ".xlsx", ".ods", ".tsv"}
ARCHIVE_EXTENSIONS = {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2"}


def write_excel_values(dataframe: pd.DataFrame, output_path: Path) -> None:
    """Export CSV content as values, never as executable spreadsheet formulas.

    Every ``str`` cell (headers included) is written with type ``"s"`` (text),
    so an expression stays literal even without neutralization; this function
    does not add an apostrophe itself (see ``neutralize_formulas``). Numeric
    cells keep their numeric type (``"n"``).

    A carriage return inside text depends on openpyxl's XML writer: with lxml it
    is escaped and read back as ``\r``; without lxml it is written raw and XML
    readers normalize it to ``\n``. The cell type is ``"s"`` in both cases.

    The header row is the CSV header as written (``attrs["source_columns"]``,
    see ``read_source_header``), not pandas' placeholders: ``Name,Name`` stays
    ``Name, Name`` (not ``Name.1``) and an empty header stays an empty cell
    (not ``Unnamed: 1``). Only the written cells change; the DataFrame keeps
    unique labels.
    """
    # Own the file handle: pandas may fail while saving/closing the workbook,
    # but Windows must still release the export before request cleanup runs.
    with output_path.open("wb") as output, pd.ExcelWriter(output, engine="openpyxl") as writer:
        # Keep close() valid even if conversion fails before creating a sheet.
        writer.book.create_sheet("Sheet1")
        dataframe.to_excel(writer, index=False)
        sheet = writer.sheets["Sheet1"]
        source_columns = dataframe.attrs.get(SOURCE_COLUMNS_ATTR)
        if source_columns is not None and len(source_columns) == len(dataframe.columns):
            for cell, name in zip(sheet[1], source_columns, strict=True):
                cell.value = name or None
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = "s"


async def read_csv_upload(upload: UploadFile) -> tuple[pd.DataFrame, str]:
    file_name = sanitize_original_filename(upload.filename)
    if not file_name.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a CSV file.")

    data = await upload.read(MAX_UPLOAD_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="The uploaded CSV file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="CSV file is too large. The limit is 10 MB.")

    try:
        dataframe = pd.read_csv(io.BytesIO(data))
    except pd.errors.EmptyDataError as exc:
        raise HTTPException(status_code=400, detail="The CSV file has no readable columns.") from exc
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="The CSV encoding is not supported.") from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Could not parse CSV file. Check its format.") from exc

    source_columns = read_source_header(data, len(dataframe.columns))
    if source_columns is not None:
        dataframe.attrs[SOURCE_COLUMNS_ATTR] = source_columns
    return dataframe, file_name


# pandas przepisuje nagłówki przy wczytaniu: drugie "Name" staje się "Name.1",
# a pusty nagłówek "Unnamed: 1". Oryginał trzymamy obok ramki, żeby normalizacja
# nazw kolumn działała na tym, co jest w pliku, a nie na artefaktach pandas.
SOURCE_COLUMNS_ATTR = "source_columns"


def read_source_header(data: bytes, column_count: int) -> list[str] | None:
    """Zwraca pierwszy wiersz CSV dosłownie (pusta komórka → ``""``).

    ``None``, gdy nie da się go jednoznacznie przypisać do kolumn ramki, np. gdy
    pandas uznał pierwszą kolumnę za indeks (więcej pól w danych niż w nagłówku).
    """
    try:
        header = pd.read_csv(io.BytesIO(data), header=None, nrows=1, dtype=str, keep_default_na=False)
    except Exception:
        return None
    if header.empty or len(header.columns) != column_count:
        return None
    return [str(value) for value in header.iloc[0].tolist()]


# Znaki, od których arkusz kalkulacyjny zaczyna interpretować komórkę jako formułę
# (CSV/Formula Injection, OWASP). Dotyczy tekstu — liczby zostają liczbami.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _neutralize_cell(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def neutralize_formulas(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Zwraca kopię, w której tekst wyglądający jak formuła jest poprzedzony apostrofem.

    Bez tego plik CSV z komórką `=HYPERLINK(...)` albo `=cmd|...` po eksporcie do XLSX
    zostałby wykonany jako formuła u osoby, która otworzy wynik w Excelu (AD-02).
    Nagłówki kolumn są neutralizowane tak samo.
    """
    safe = dataframe.copy()
    safe.columns = [_neutralize_cell(str(column)) for column in safe.columns]
    source_columns = dataframe.attrs.get(SOURCE_COLUMNS_ATTR)
    if source_columns is not None:
        # Nowy słownik: oryginalna ramka zachowuje nienaruszony nagłówek.
        safe.attrs = {**dataframe.attrs, SOURCE_COLUMNS_ATTR: [_neutralize_cell(c) for c in source_columns]}
    for column in safe.columns:
        # `object` is what pandas 2 infers for CSV text; `StringDtype` is the
        # text dtype of pandas' future/3.x string inference. Skipping it would
        # silently drop the apostrophe for every formula-like cell.
        if safe[column].dtype == object or isinstance(safe[column].dtype, pd.StringDtype):
            safe[column] = safe[column].map(_neutralize_cell)
    return safe


def clean_csv(dataframe: pd.DataFrame) -> dict[str, Any]:
    original_rows = len(dataframe)
    without_empty_rows = dataframe.dropna(how="all")
    empty_rows_removed = original_rows - len(without_empty_rows)

    without_duplicates = without_empty_rows.drop_duplicates()
    duplicate_rows_removed = len(without_empty_rows) - len(without_duplicates)

    cleaned = without_duplicates.reset_index(drop=True).copy()
    source_columns = dataframe.attrs.get(SOURCE_COLUMNS_ATTR)
    if source_columns is None or len(source_columns) != len(cleaned.columns):
        source_columns = cleaned.columns
    cleaned.columns = normalize_column_names(pd.Index(source_columns))
    # pandas przenosi `attrs` przez dropna/copy. Oczyszczona ramka ma już własne,
    # znormalizowane nagłówki, więc surowy nagłówek z pliku nie może do niej trafić
    # — inaczej eksport XLSX nadpisałby kolumny podglądu oryginalnymi nazwami.
    cleaned.attrs.pop(SOURCE_COLUMNS_ATTR, None)

    return {
        "dataframe": cleaned,
        "original_rows": original_rows,
        "cleaned_rows": len(cleaned),
        "empty_rows_removed": empty_rows_removed,
        "duplicate_rows_removed": duplicate_rows_removed,
        "columns": list(cleaned.columns),
        "preview": dataframe_preview(cleaned),
    }


def normalize_column_names(columns: pd.Index) -> list[str]:
    """Sprowadza nazwy kolumn do postaci `snake_case` i gwarantuje ich unikalność.

    Unikalność jest tu wymogiem, a nie ozdobnikiem: dwie kolumny o tej samej
    nazwie sprawiają, że przy zamianie wiersza na słownik (podgląd, eksport)
    jedna po cichu przesłania drugą — dane znikają bez żadnego komunikatu.

    Sam licznik wystąpień nazwy bazowej nie wystarcza. Dla kolumn
    ``["Name", "name_2", "NAME"]`` daje on kolejno ``name``, ``name_2``
    (dosłownie z pliku) i znowu ``name_2`` (jako drugie wystąpienie ``name``)
    — czyli dokładnie tę kolizję, której miał zapobiegać. Dlatego kandydat
    jest dodatkowo sprawdzany względem nazw już przydzielonych.
    """
    normalized: list[str] = []
    used: set[str] = set()
    seen: dict[str, int] = {}

    for column in columns:
        base = str(column).strip().lower()
        base = re.sub(r"[^a-z0-9]+", "_", base)
        base = base.strip("_") or "column"

        seen[base] = seen.get(base, 0) + 1
        candidate = base if seen[base] == 1 else f"{base}_{seen[base]}"

        while candidate in used:
            seen[base] += 1
            candidate = f"{base}_{seen[base]}"

        used.add(candidate)
        normalized.append(candidate)

    return normalized


def dataframe_preview(dataframe: pd.DataFrame, limit: int = PREVIEW_LIMIT) -> list[dict[str, Any]]:
    rows = dataframe.head(limit).where(pd.notnull(dataframe.head(limit)), None)
    records = rows.to_dict(orient="records")
    return [{key: to_json_safe(value) for key, value in row.items()} for row in records]


def to_json_safe(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if hasattr(value, "item"):
        try:
            return value.item()
        except ValueError:
            pass
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value


def build_report(dataframe: pd.DataFrame, file_name: str, report_format: Literal["txt", "html"]) -> str:
    stats = calculate_report_stats(dataframe)
    if report_format == "html":
        return build_html_report(file_name, stats)
    return build_text_report(file_name, stats)


def calculate_report_stats(dataframe: pd.DataFrame) -> dict[str, Any]:
    numeric = dataframe.select_dtypes(include="number")
    averages = {
        column: None if pd.isna(value) else round(float(value), 4)
        for column, value in numeric.mean(numeric_only=True).items()
    }

    return {
        "row_count": len(dataframe),
        "column_count": len(dataframe.columns),
        "missing_values": {column: int(dataframe[column].isna().sum()) for column in dataframe.columns},
        "numeric_averages": averages,
    }


def build_text_report(file_name: str, stats: dict[str, Any]) -> str:
    lines = [
        "AutoDesk Python Toolkit Report",
        "=" * 34,
        f"Source file: {file_name}",
        "",
        f"Row count: {stats['row_count']}",
        f"Column count: {stats['column_count']}",
        "",
        "Missing values:",
    ]

    for column, count in stats["missing_values"].items():
        lines.append(f"- {column}: {count}")

    lines.extend(["", "Numeric column averages:"])
    if stats["numeric_averages"]:
        for column, average in stats["numeric_averages"].items():
            lines.append(f"- {column}: {average if average is not None else 'n/a'}")
    else:
        lines.append("- No numeric columns detected.")

    lines.append("")
    return "\n".join(lines)


def build_html_report(file_name: str, stats: dict[str, Any]) -> str:
    missing_rows = "\n".join(
        f"<tr><td>{html.escape(str(column))}</td><td>{count}</td></tr>"
        for column, count in stats["missing_values"].items()
    )
    average_rows = "\n".join(
        f"<tr><td>{html.escape(str(column))}</td><td>{average if average is not None else 'n/a'}</td></tr>"
        for column, average in stats["numeric_averages"].items()
    ) or "<tr><td colspan=\"2\">No numeric columns detected.</td></tr>"

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>AutoDesk Python Toolkit Report</title>
  <style>
    body {{ font-family: Inter, Arial, sans-serif; margin: 40px; color: #171717; background: #fafafa; }}
    main {{ max-width: 880px; margin: 0 auto; background: #fff; border: 1px solid #e5e5e5; padding: 32px; }}
    h1 {{ margin-top: 0; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 16px; }}
    th, td {{ border: 1px solid #e5e5e5; padding: 10px 12px; text-align: left; }}
    th {{ background: #f4f4f5; }}
    .stats {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin: 24px 0; }}
    .stat {{ border: 1px solid #e5e5e5; padding: 16px; background: #fafafa; }}
    .label {{ color: #525252; font-size: 13px; text-transform: uppercase; letter-spacing: .08em; }}
    .value {{ font-size: 28px; font-weight: 700; }}
  </style>
</head>
<body>
  <main>
    <h1>AutoDesk Python Toolkit Report</h1>
    <p><strong>Source file:</strong> {html.escape(file_name)}</p>
    <section class="stats">
      <div class="stat"><div class="label">Rows</div><div class="value">{stats['row_count']}</div></div>
      <div class="stat"><div class="label">Columns</div><div class="value">{stats['column_count']}</div></div>
    </section>
    <h2>Missing values</h2>
    <table><thead><tr><th>Column</th><th>Missing values</th></tr></thead><tbody>{missing_rows}</tbody></table>
    <h2>Numeric averages</h2>
    <table><thead><tr><th>Column</th><th>Average</th></tr></thead><tbody>{average_rows}</tbody></table>
  </main>
</body>
</html>
"""


def categorize_file_names(file_names: list[str]) -> dict[str, list[str]]:
    categories = {
        "Images": [],
        "Documents": [],
        "Spreadsheets": [],
        "Archives": [],
        "Other": [],
    }

    for raw_name in file_names:
        file_name = raw_name.strip()
        if not file_name:
            continue

        extension = Path(file_name).suffix.lower()
        if extension in IMAGE_EXTENSIONS:
            categories["Images"].append(file_name)
        elif extension in DOCUMENT_EXTENSIONS:
            categories["Documents"].append(file_name)
        elif extension in SPREADSHEET_EXTENSIONS:
            categories["Spreadsheets"].append(file_name)
        elif extension in ARCHIVE_EXTENSIONS:
            categories["Archives"].append(file_name)
        else:
            categories["Other"].append(file_name)

    return categories


def sanitize_original_filename(file_name: str | None) -> str:
    if not file_name:
        raise HTTPException(status_code=400, detail="Missing file name.")
    return Path(file_name).name


def make_generated_path(directory: Path, original_name: str, extension: str) -> tuple[Path, str]:
    directory.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^a-zA-Z0-9_-]+", "-", Path(original_name).stem).strip("-") or "processed"
    download_name = f"{stem}-{uuid.uuid4().hex[:8]}{extension}"
    return directory / download_name, download_name
