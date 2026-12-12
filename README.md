# System kontroli dostępu

Aplikacja webowa do rejestracji pracowników i kontroli dostępu twarzą lub PIN-em.
Działa wyłącznie w Docker Compose.

## Uruchomienie

Skopiuj `.env.docker.example` do `.env`, ustaw `API_KEY` (minimum 32 znaki) i
`DEFAULT_ADMIN_PASSWORD` (minimum 12 znaków), następnie uruchom:

```sh
docker compose up --build
```

Aplikacja jest dostępna pod `http://localhost` na porcie 3000. Połączenie jest
nieszyfrowane; HTTPS i reverse proxy dla wdrożenia konfiguruje się poza tym
projektem. Zatrzymanie: `Ctrl+C` lub `docker compose down`.

## Jak działa

- Frontend Next.js jest wystawiony na porcie 3000 i komunikuje się z backendem
  FastAPI. Backend i Redis nie są bezpośrednio wystawione na hosta.
- Administrator może rejestrować pracowników. Przeglądarka zbiera zdjęcia po
  kontroli mrugnięcia, a worker AI tworzy z nich profil rozpoznawania twarzy.
- Przy wejściu system sprawdza twarz i mrugnięcie; dostęp można też zweryfikować
  PIN-em. Worker kamery i worker AI działają jako wewnętrzne procesy backendu,
  nie jako narzędzia CLI.
- SQLite przechowuje dane pracowników, a plik profili twarzy jest zapisywany
  w katalogu danych. Redis przechowuje sesje administratora i limity prób PIN.
- Oddzielne środowiska Pythona backendu/kamery i AI są instalowane w obrazie
  backendu. Na hoście nie trzeba instalować Pythona ani tworzyć `.venv`.

## Dane i ograniczenia

Dane SQLite i profile twarzy są przechowywane na hoście w `DATA_DIR`. Brak bazy
powoduje utworzenie nowej; istniejąca jest używana bez nadpisywania. Nie używaj
`docker compose down -v`, jeśli chcesz zachować dane.

Przed wdrożeniem dobierz `FACE_MATCH_THRESHOLD` i `FACE_MATCH_MARGIN` do warunków
pracy. Rozpoznawanie i kontrola mrugnięcia są prototypowe; liveness nie chroni
przed zaawansowanym spoofingiem i nie powinna być jedyną metodą kontroli.
