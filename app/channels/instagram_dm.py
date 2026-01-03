import json
import logging
import os
import threading
import time
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy import text

from core.assistant import get_response
from db.database import db_session
from db.models import InstagramAuth, InstagramProcessedMessage, Setting

logger = logging.getLogger(__name__)

_WORKER_LOCK = threading.Lock()
_WORKER_STARTED = False


def _worker_enabled() -> bool:
    return (os.getenv("INSTAGRAM_WORKER_ENABLED", "0").strip() == "1")


def _poll_interval_seconds() -> int:
    try:
        return int(os.getenv("INSTAGRAM_POLL_SECONDS", "10"))
    except Exception:
        return 10


def _load_instruction(SessionLocal) -> str:
    with db_session(SessionLocal) as s:
        row = s.get(Setting, "instruction")
        return row.value if row else ""


def _load_instagram_auth(SessionLocal):
    with db_session(SessionLocal) as s:
        row = s.query(InstagramAuth).order_by(InstagramAuth.id.asc()).first()
        if not row or not row.is_active or not row.session_json:
            return None
        return {"username": row.username, "session_json": row.session_json}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _set_setting(SessionLocal, key: str, value: str):
    with db_session(SessionLocal) as s:
        row = s.get(Setting, key)
        if row is None:
            s.add(Setting(key=key, value=value))
        else:
            row.value = value


def _try_acquire_postgres_worker_lock(SessionLocal):
    """Ensure only one worker runs across multiple processes.

    Uses a Postgres advisory lock and keeps the connection open.
    Returns a connection object when lock is acquired, else None.
    """
    try:
        engine = SessionLocal.kw.get("bind")
    except Exception:
        engine = None
    if engine is None:
        return None

    try:
        if getattr(engine.dialect, "name", "") != "postgresql":
            return None
    except Exception:
        return None

    # Allow bypass (useful for local testing when prod worker uses same DB)
    if os.getenv("INSTAGRAM_WORKER_IGNORE_LOCK", "0").strip() == "1":
        return None

    # Derive a stable lock key from schema by default, but allow override.
    raw_key = os.getenv("INSTAGRAM_WORKER_LOCK_KEY", "").strip()
    if raw_key:
        try:
            lock_key = int(raw_key)
        except Exception:
            lock_key = 734917230001
    else:
        schema = os.getenv("DB_SCHEMA", "ai_customer_assistant").strip() or "ai_customer_assistant"
        lock_key = 734_000_000_000 + (abs(hash(schema)) % 900_000_000)

    try:
        conn = engine.connect()
        got = conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": lock_key}).scalar()
        if got:
            return conn
        conn.close()
        return None
    except Exception:
        logger.exception("Instagram worker: failed to acquire advisory lock")
        return None


def _is_processed(SessionLocal, message_id: str) -> bool:
    with db_session(SessionLocal) as s:
        return s.get(InstagramProcessedMessage, message_id) is not None


def _mark_processed(SessionLocal, message_id: str, thread_id: str):
    with db_session(SessionLocal) as s:
        if s.get(InstagramProcessedMessage, message_id) is None:
            s.add(InstagramProcessedMessage(message_id=message_id, thread_id=thread_id))


def _try_claim_message(SessionLocal, message_id: str, thread_id: str) -> bool:
    """Atomically claim a message ID.

    Returns True only for the first worker/process that claims it.
    """
    with db_session(SessionLocal) as s:
        try:
            s.add(InstagramProcessedMessage(message_id=message_id, thread_id=thread_id))
            s.flush()  # hit unique constraint early
            return True
        except IntegrityError:
            s.rollback()
            return False


def _fetch_pending_threads_raw(cl, amount: int = 10):
    """Fetch message requests (pending inbox) without instagrapi model parsing.

    instagrapi's `direct_pending_inbox()` can raise Pydantic validation errors
    when Instagram's response is missing newly-required fields.
    We only parse the minimal fields we need: thread_id + text items.
    """
    if not hasattr(cl, "private_request"):
        return []

    params = {
        "visual_message_return_type": "unseen",
        "persistentBadging": "true",
        "is_prefetching": "false",
    }

    data = cl.private_request("direct_v2/pending_inbox/", params=params)
    if not isinstance(data, dict):
        return []

    inbox = data.get("inbox") or data.get("pending_inbox") or data
    threads = inbox.get("threads") if isinstance(inbox, dict) else None
    if not isinstance(threads, list):
        return []

    result = []
    for th in threads[: max(0, amount)]:
        if not isinstance(th, dict):
            continue
        thread_id = th.get("thread_id") or th.get("thread_v2_id") or th.get("id")
        if not thread_id:
            continue

        items = th.get("items")
        if not isinstance(items, list):
            items = []

        messages = []
        for item in items[:50]:
            if not isinstance(item, dict):
                continue
            if item.get("item_type") not in (None, "text"):
                continue

            text_msg = (item.get("text") or "").strip()
            if not text_msg:
                continue

            messages.append(
                {
                    "id": str(item.get("item_id") or item.get("id") or item.get("client_context") or ""),
                    "text": text_msg,
                    "user_id": item.get("user_id") or (item.get("user") or {}).get("pk"),
                    "timestamp": item.get("timestamp") or item.get("time") or item.get("created_at") or 0,
                    "is_sent_by_viewer": item.get("is_sent_by_viewer"),
                }
            )

        result.append({"thread_id": str(thread_id), "messages": messages})

    return result


def start_instagram_worker(app):
    global _WORKER_STARTED

    if not _worker_enabled():
        logger.info("Instagram worker disabled (set INSTAGRAM_WORKER_ENABLED=1)")
        return

    SessionLocal = getattr(app, "session_factory", None)
    if SessionLocal is None:
        logger.warning("Instagram worker: DB session factory missing")
        return

    # Avoid double-start under Flask debug reloader.
    # Parent process has WERKZEUG_RUN_MAIN unset; child has it set to "true".
    if os.getenv("FLASK_DEBUG", "0").strip() == "1" and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        logger.info("Instagram worker: skipping start in debug reloader parent process")
        return

    with _WORKER_LOCK:
        if _WORKER_STARTED:
            logger.info("Instagram worker already started in this process")
            return
        _WORKER_STARTED = True

    t = threading.Thread(target=_run_loop, args=(app, SessionLocal), daemon=True)
    t.start()
    logger.info("Instagram worker started (poll=%ss)", _poll_interval_seconds())


def _run_loop(app, SessionLocal):
    try:
        from instagrapi import Client
    except Exception:
        logger.exception("instagrapi import failed")
        return

    cl = Client()
    last_login_attempt = 0.0
    last_pending_error_log = 0.0
    lock_conn = _try_acquire_postgres_worker_lock(SessionLocal)
    if os.getenv("INSTAGRAM_WORKER_IGNORE_LOCK", "0").strip() != "1":
        if lock_conn is None and os.getenv("DATABASE_URL", "").strip():
            _set_setting(SessionLocal, "instagram_worker_status", "lock_not_acquired")
            logger.warning("Instagram worker: lock not acquired; another worker is running")
            return
        if lock_conn is not None:
            _set_setting(SessionLocal, "instagram_worker_status", "lock_acquired")
    else:
        _set_setting(SessionLocal, "instagram_worker_status", "lock_ignored")

    while True:
        try:
            _set_setting(SessionLocal, "instagram_worker_last_tick", _now_iso())
            auth = _load_instagram_auth(SessionLocal)
            if not auth:
                _set_setting(SessionLocal, "instagram_worker_status", "no_auth_or_inactive")
                time.sleep(_poll_interval_seconds())
                continue

            # (Re)hydrate session settings
            try:
                settings_dict = json.loads(auth["session_json"])
                cl.set_settings(settings_dict)
            except Exception:
                logger.exception("Instagram worker: invalid session_json")
                _set_setting(SessionLocal, "instagram_worker_last_error", "invalid_session_json")
                time.sleep(_poll_interval_seconds())
                continue

            # If session contains sessionid cookie, prefer explicit login by sessionid.
            sessionid = None
            try:
                cookies = settings_dict.get("cookies") or {}
                sessionid = cookies.get("sessionid")
            except Exception:
                sessionid = None

            # Ensure authenticated
            if not getattr(cl, "user_id", None):
                now = time.time()
                if now - last_login_attempt > 60:
                    last_login_attempt = now
                    try:
                        if sessionid and hasattr(cl, "login_by_sessionid"):
                            cl.login_by_sessionid(sessionid)
                        else:
                            cl.get_timeline_feed()
                    except Exception:
                        logger.exception("Instagram worker: auth check failed (session may be invalid)")
                        _set_setting(SessionLocal, "instagram_worker_last_error", "auth_failed")

            my_user_id = getattr(cl, "user_id", None)
            if my_user_id is None:
                logger.warning("Instagram worker: still not authenticated; sleeping")
                _set_setting(SessionLocal, "instagram_worker_status", "not_authenticated")
                time.sleep(_poll_interval_seconds())
                continue

            my_user_id_str = str(my_user_id)
            _set_setting(SessionLocal, "instagram_worker_status", f"ok:user_id={my_user_id_str}")

            instruction = _load_instruction(SessionLocal)

            threads = []
            try:
                threads.extend(cl.direct_threads(amount=10))
            except Exception:
                logger.exception("Instagram worker: failed to fetch inbox threads")

            # Also check message requests / pending inbox
            try:
                threads.extend(_fetch_pending_threads_raw(cl, amount=10))
            except Exception:
                now = time.time()
                if now - last_pending_error_log > 300:
                    last_pending_error_log = now
                    logger.exception("Instagram worker: failed to fetch pending threads")
                else:
                    logger.warning("Instagram worker: failed to fetch pending threads (suppressed)")

            for thread in threads:
                if isinstance(thread, dict):
                    thread_id = str(thread.get("thread_id") or thread.get("id") or "")
                    messages = thread.get("messages") or thread.get("items") or []
                    send_thread_id = thread_id
                else:
                    thread_id = str(getattr(thread, "id", ""))
                    messages = getattr(thread, "messages", []) or []
                    send_thread_id = str(getattr(thread, "id", ""))

                # Pick the newest unclaimed incoming text message.
                candidates = []
                for m in messages[:50]:
                    if isinstance(m, dict):
                        text_msg = (m.get("text") or "").strip()
                        is_sent_by_viewer = bool(m.get("is_sent_by_viewer") or False)
                        uid = m.get("user_id")
                        ts = m.get("timestamp")
                    else:
                        text_msg = (getattr(m, "text", "") or "").strip()
                        is_sent_by_viewer = bool(getattr(m, "is_sent_by_viewer", False))
                        uid = getattr(m, "user_id", None)
                        ts = getattr(m, "timestamp", None)

                    if not text_msg:
                        continue
                    if is_sent_by_viewer:
                        continue
                    if uid is not None and str(uid) == my_user_id_str:
                        continue
                    try:
                        ts_val = int(ts) if ts is not None else 0
                    except Exception:
                        ts_val = 0
                    candidates.append((ts_val, m, text_msg))

                if not candidates:
                    logger.debug("Instagram worker: no incoming text candidates in thread %s", thread_id)
                    continue

                candidates.sort(key=lambda t: t[0], reverse=True)

                for ts_val, msg_obj, text_msg in candidates:
                    if isinstance(msg_obj, dict):
                        message_id = str(msg_obj.get("id") or msg_obj.get("item_id") or "")
                    else:
                        message_id = str(getattr(msg_obj, "id", ""))
                    if not message_id:
                        continue
                    if not _try_claim_message(SessionLocal, message_id, thread_id):
                        continue

                    reply = get_response(text_msg, instruction, history=[])
                    if reply:
                        try:
                            cl.direct_send(reply, thread_ids=[send_thread_id])
                            _set_setting(SessionLocal, "instagram_worker_last_reply", _now_iso())
                            _set_setting(SessionLocal, "instagram_worker_last_thread", thread_id)
                            _set_setting(SessionLocal, "instagram_worker_last_message", message_id)
                        except Exception:
                            logger.exception("Instagram worker: direct_send failed")
                            _set_setting(SessionLocal, "instagram_worker_last_error", "direct_send_failed")
                    break

            time.sleep(_poll_interval_seconds())

        except Exception:
            logger.exception("Instagram worker: loop error")
            _set_setting(SessionLocal, "instagram_worker_last_error", "loop_error")
            time.sleep(_poll_interval_seconds())
