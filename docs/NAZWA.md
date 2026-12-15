# Nazwa projektu — decyzja

**Status: zmieniona.** Projekt nazywa się teraz **Tabelion**.

## Dlaczego zmiana

Poprzednia nazwa, „AutoDesk Python Toolkit”, kolidowała z nazwą firmy
Autodesk, Inc. (AutoCAD, Maya, Fusion 360) i jej znakiem towarowym, choć
projekt nie ma z nią żadnego związku. Osoba oglądająca portfolio mogła
spodziewać się integracji z produktami tej firmy, a dostawała narzędzie
do plików CSV i Excela.

Tymczasowa nazwa w interfejsie, „CSV Workbench”, była czytelna, ale
bardzo popularna — nie wyróżniała projektu.

## Dlaczego „Tabelion”

- Gra słów: *tabela* + *tabellion* (dawny urzędnik spisujący i
  uwierzytelniający dokumenty). Pasuje do narzędzia, które porządkuje
  tabele i bezpiecznie je eksportuje (neutralizacja formuł w XLSX).
- Krótka, łatwa do wymówienia po polsku i angielsku.
- W wyszukiwaniu (2026-12-15) nie znaleziono narzędzia do CSV/arkuszy
  o tej nazwie. To nie jest badanie znaków towarowych.

## Co zmieniono

| Gdzie | Zmiana |
|---|---|
| interfejs (`frontend/index.html`, `frontend/src/App.tsx`) | tytuł strony, nagłówek, pasek boczny |
| API (`backend/app/main.py`, `backend/app/config.py`) | tytuł w `/docs`, komunikat `/`, pole `service` w `/health` |
| raporty TXT/HTML (`backend/app/services.py`) | nagłówek „Tabelion Report” |
| metadane | `frontend/package.json` (`tabelion-frontend`), docstring pakietu |
| zmienne środowiskowe | prefiks `TABELION_`; stare nazwy działają nadal jako zapasowe (nowa wygrywa) |
| dokumentacja i testy | README, `docs/DEMO.md`, testy e2e, `docker-compose.yml` |

Test `backend/tests/test_branding.py` pilnuje, żeby stara nazwa nie
wróciła do plików widocznych dla użytkownika.

## Czego celowo nie zmieniono

- **Nazwa repozytorium na GitHubie** (`AutoDesk-Python-Toolkit`) i jego
  ustawienia — zmiana adresu to decyzja autora (linki w CV, LinkedIn).
  Jeśli autor zdecyduje się na nią, GitHub ustawi przekierowanie ze
  starego adresu.
- Nazwy wolumenów Dockera (`toolkit-data`, `toolkit-history`) i plik
  `toolkit.db` — są neutralne, a ich zmiana odcięłaby istniejące dane.
