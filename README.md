# AI Customer Assistant

Run with `python app/main.py`

## Environment

Create a `.env` (see `.env.example`) and set at least:

- `FLASK_SECRET_KEY`
- `ADMIN_PASSWORD`
- `OPENAI_API_KEY`
- `DATABASE_URL` (Render Postgres)
- `DB_SCHEMA` (separate schema for this project)

## Routes

- `/` Landing page (German)
- `/chat` Chat widget API (POST)
- `/admin/login` Admin login
- `/admin` Admin panel (instruction + Instagram)

## Render notes (minimal)

- Use `gunicorn app.main:create_app` as start command.
- Provision a Postgres instance and set `DATABASE_URL`.
- For a dedicated schema, set `DB_SCHEMA`.
- To enable Instagram DM polling in the same service process, set `INSTAGRAM_WORKER_ENABLED=1`.

## Instagram: session erstellen (empfohlen)

Instagram-Login über Browser lässt sich nicht direkt für instagrapi verwenden.
Der einfachste Weg ist, lokal eine instagrapi-Session zu erzeugen und als JSON in der Admin-Seite hochzuladen.

1) `python tools/create_instagram_session.py`
2) Folge den Prompts (Benutzername/Passwort, ggf. 2FA/Challenge-Code)
3) Es wird `instagram_session.json` erzeugt
4) In `/admin` → "Session JSON hochladen" auswählen und hochladen
