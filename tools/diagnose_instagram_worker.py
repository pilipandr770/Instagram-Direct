import json
import os
from pathlib import Path


def _load_dotenv():
    try:
        from dotenv import load_dotenv
    except Exception:
        return
    root = Path(__file__).resolve().parent.parent
    load_dotenv(root / ".env")


def _redact_url(url: str) -> str:
    if not url:
        return "(empty)"
    # Keep scheme/host/db, drop credentials
    try:
        if "@" in url and "://" in url:
            scheme, rest = url.split("://", 1)
            creds, hostpart = rest.split("@", 1)
            return f"{scheme}://***@{hostpart}"
    except Exception:
        pass
    return "(set)"


def main():
    _load_dotenv()

    root = Path(__file__).resolve().parent.parent
    app_dir = root / "app"
    import sys

    sys.path.insert(0, str(app_dir))

    from db.database import create_engine_and_init, make_session_factory
    from db.models import InstagramAuth, Setting

    print("ENV")
    print("  INSTAGRAM_WORKER_ENABLED=", os.getenv("INSTAGRAM_WORKER_ENABLED", ""))
    print("  INSTAGRAM_POLL_SECONDS=", os.getenv("INSTAGRAM_POLL_SECONDS", ""))
    print("  DB_SCHEMA=", os.getenv("DB_SCHEMA", ""))
    print("  DATABASE_URL=", _redact_url(os.getenv("DATABASE_URL", "")))

    engine = create_engine_and_init()
    SessionLocal = make_session_factory(engine)

    diag_keys = [
        "instagram_worker_status",
        "instagram_worker_last_tick",
        "instagram_worker_last_error",
        "instagram_worker_last_reply",
        "instagram_worker_last_thread",
        "instagram_worker_last_message",
    ]

    with SessionLocal() as s:
        print("\nDB diagnostics")
        for k in diag_keys:
            row = s.get(Setting, k)
            print(f"  {k}=", row.value if row else "")

        ig = s.query(InstagramAuth).order_by(InstagramAuth.id.asc()).first()
        if not ig:
            print("\nInstagramAuth: (none)")
            return

        print("\nInstagramAuth")
        print("  username=", ig.username)
        print("  is_active=", bool(ig.is_active))
        sj = ig.session_json or ""
        print("  session_json_bytes=", len(sj.encode("utf-8", errors="ignore")))

        has_sessionid = False
        try:
            payload = json.loads(sj)
            cookies = payload.get("cookies") or {}
            has_sessionid = bool(cookies.get("sessionid"))
        except Exception:
            pass
        print("  has_cookie_sessionid=", has_sessionid)


if __name__ == "__main__":
    main()
