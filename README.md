# Office Access Control

System bezkontaktowej kontroli dostępu dla pracowników z przeglądarkowym terminalem wejściowym i panelem administracyjnym. Weryfikacja odbywa się przez skan twarzy z kontrolą mrugnięcia albo awaryjnie przez 3- lub 4-cyfrowy kod PIN.

Dokumentacja projektu: [Office.Access.Control.-.Dokumentacja.pdf](https://github.com/JakubLeonik83470/office-access-control/releases/download/v1.0/Office.Access.Control.-.Dokumentacja.pdf) (wersja z 13.12.2026).

## Najważniejsze funkcje

- **Terminal wejściowy:** skanowanie twarzy z kamery w przeglądarce, kontrola żywotności przez mrugnięcie w 30 s, alternatywny kod PIN (z obsługą zer wiodących i limitem 10 nieudanych prób na minutę) oraz podgląd dokumentów prawnych (np. RODO) w stopce.
- **Panel administracyjny:** logowanie loginem i hasłem, rejestracja pracowników ze zbieraniem zdjęć i wzorca twarzy, automatyczne nadawanie i resetowanie PIN-u, edycja danych oraz trwałe usuwanie profilu wraz z danymi biometrycznymi.
- **Bezpieczeństwo i prywatność:** zdjęcia podczas rejestracji służą wyłącznie do wyliczenia wektora cech (bez przechowywania galerii zdjęć), a system nie prowadzi trwałej historii wejść ani ewidencji czasu pracy.

## Architektura i stos technologiczny

Środowisko uruchamiane w kontenerach przez Docker Compose (pojedyncza instancja):

| Warstwa / Komponent | Technologia | Rola w systemie |
| :--- | :--- | :--- |
| Frontend | Node.js 22 Alpine, Next.js 16, React 19 (port 3000) | Interfejs terminala i panelu admina, obsługa kamery, proxy API i ciasteczek sesji |
| Backend | Python 3.11, FastAPI, Uvicorn (wewnętrzny port 9000) | Walidacja żądań, autoryzacja, orkiestracja zadań oraz obsługa baz danych |
| Wizja i AI | YuNet, Face Landmarker, SFace / ONNX, NumPy | Detekcja twarzy, kontrola mrugnięcia, wektory cech i dopasowanie w bazie `.npz` |
| Baza pracowników | SQLite (`employees.sqlite3`) | Przechowywanie rekordów pracowników, administratorów, ustawień i rezerwacji PIN |
| Pamięć ulotna / limitów | Redis 7 Alpine (port 6379, wolumen `redis_data`) | Sesje administratora (8 h) oraz licznik nieudanych prób wpisania PIN-u |

## Szybki start

**Wymagania:** Docker z wtyczką `docker compose`, dostęp do sieci oraz przeglądarka z obsługą kamery.

```bash
git clone https://github.com/JakubLeonik83470/office-access-control.git
cd office-access-control
cp .env.docker.example .env
```

Uzupełnij w pliku `.env` przynajmniej wymagane sekrety: `API_KEY` (minimum 32 znaki) oraz `DEFAULT_ADMIN_PASSWORD` (minimum 12 znaków). Następnie uruchom środowisko:

```bash
docker compose config --quiet
docker compose up -d --build
```

Aplikacja jest dostępna pod adresem `http://localhost:3000`. Szczegóły konfiguracji zmiennych, endpointów API oraz zalecenia przed wdrożeniem pilotażowym (m.in. konfiguracja HTTPS na reverse proxy i obsługa poufności PIN-u) znajdują się w pełnej dokumentacji.

## Autorzy

- Jakub Leonik (Nr. indeksu 83470)
- Paulina Manikowska (Nr. indeksu 83300)
- Ewa Michałowska (Nr. indeksu 86676)
- Paulina Nowacka (Nr. indeksu 43986)
