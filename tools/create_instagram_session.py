import json
import getpass
from pathlib import Path


def main():
    try:
        from instagrapi import Client
    except Exception as e:
        raise SystemExit(f"instagrapi не установлен: {e}\nСначала: pip install -r requirements.txt")

    out_path = Path(__file__).resolve().parent.parent / "instagram_session.json"

    username = input("Instagram username: ").strip()
    password = getpass.getpass("Instagram password (не сохраняется): ").strip()

    if not username or not password:
        raise SystemExit("Нужны username и password")

    cl = Client()

    # These handlers allow instagrapi to ask for codes interactively.
    def challenge_code_handler(_username, _choice):
        return input("Challenge code (из SMS/Email/Instagram): ").strip()

    def change_password_handler(_username):
        raise SystemExit("Instagram запросил смену пароля. Сделай это в браузере и повтори.")

    # Not all instagrapi versions expose all handlers; set defensively.
    try:
        cl.challenge_code_handler = challenge_code_handler
    except Exception:
        pass
    try:
        cl.change_password_handler = change_password_handler
    except Exception:
        pass

    try:
        cl.login(username, password)
    except Exception as e:
        raise SystemExit(
            "Не удалось залогиниться через instagrapi.\n"
            "Частые причины: 2FA/Challenge, временная блокировка, требуется подтверждение входа.\n"
            f"Ошибка: {e}\n\n"
            "Попробуй: открыть Instagram → Settings → Security → Login Activity и подтвердить вход,\n"
            "или временно выключить 2FA/сменить метод, затем повторить."
        )

    settings = cl.get_settings()
    out_path.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"OK. Session saved to: {out_path}")
    print("Теперь открой /admin и загрузить этот JSON в блоке 'Session JSON hochladen'.")


if __name__ == "__main__":
    main()
