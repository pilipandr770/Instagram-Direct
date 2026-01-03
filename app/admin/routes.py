import json
import os

from flask import Blueprint, current_app, redirect, render_template, request, session, url_for

from db.database import db_session
from db.models import InstagramAuth, Setting

admin_bp = Blueprint('admin', __name__, template_folder='templates')


def _is_admin_logged_in() -> bool:
    return bool(session.get("admin_logged_in"))


def _require_login():
    if not _is_admin_logged_in():
        return redirect(url_for("admin.admin_login"))
    return None


@admin_bp.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    error = ""
    if request.method == 'POST':
        password = (request.form.get('password') or '').strip()
        expected = (os.getenv("ADMIN_PASSWORD", "") or '').strip()
        if expected and password == expected:
            session["admin_logged_in"] = True
            return redirect(url_for('admin.admin'))
        error = "Falsches Passwort."
    return render_template('admin_login.html', error=error)


@admin_bp.route('/admin/logout', methods=['POST'])
def admin_logout():
    session.pop("admin_logged_in", None)
    return redirect(url_for('admin.admin_login'))

@admin_bp.route('/admin', methods=['GET', 'POST'])
def admin():
    r = _require_login()
    if r is not None:
        return r

    SessionLocal = getattr(current_app, "session_factory", None)
    if SessionLocal is None:
        return "DB ist nicht initialisiert.", 500

    message = ""
    error = ""

    with db_session(SessionLocal) as session_db:
        instruction_row = session_db.get(Setting, "instruction")
        instruction = instruction_row.value if instruction_row else ""

        diag_keys = [
            "instagram_worker_status",
            "instagram_worker_last_tick",
            "instagram_worker_last_error",
            "instagram_worker_last_reply",
            "instagram_worker_last_thread",
            "instagram_worker_last_message",
        ]
        diagnostics = {k: (session_db.get(Setting, k).value if session_db.get(Setting, k) else "") for k in diag_keys}

        auth_row = session_db.query(InstagramAuth).order_by(InstagramAuth.id.asc()).first()
        ig_username = auth_row.username if auth_row else ""
        ig_active = bool(auth_row.is_active) if auth_row else False

    if request.method == 'POST':
        action = (request.form.get("action") or "").strip()
        try:
            if action == "save_instruction":
                new_instruction = (request.form.get('instruction') or '').strip()
                with db_session(SessionLocal) as session_db:
                    row = session_db.get(Setting, "instruction")
                    if row is None:
                        row = Setting(key="instruction", value=new_instruction)
                        session_db.add(row)
                    else:
                        row.value = new_instruction
                message = "Instruction gespeichert."
                instruction = new_instruction

            elif action == "instagram_login":
                from instagrapi import Client

                username = (request.form.get("ig_username") or "").strip()
                password = (request.form.get("ig_password") or "").strip()
                if not username or not password:
                    raise ValueError("Bitte Instagram Benutzername und Passwort eingeben.")

                cl = Client()
                cl.login(username, password)
                settings_dict = cl.get_settings()

                with db_session(SessionLocal) as session_db:
                    row = session_db.query(InstagramAuth).order_by(InstagramAuth.id.asc()).first()
                    if row is None:
                        row = InstagramAuth(username=username, session_json=json.dumps(settings_dict), is_active=True)
                        session_db.add(row)
                    else:
                        row.username = username
                        row.session_json = json.dumps(settings_dict)
                        row.is_active = True

                message = "Instagram verbunden (Session gespeichert)."
                ig_username = username
                ig_active = True

            elif action == "instagram_upload_session":
                username = (request.form.get("ig_username") or "").strip()
                session_file = request.files.get('ig_session_json')
                if not session_file:
                    raise ValueError("Bitte eine Session-Datei hochladen.")
                payload = session_file.read().decode("utf-8", errors="replace")
                json.loads(payload)

                with db_session(SessionLocal) as session_db:
                    row = session_db.query(InstagramAuth).order_by(InstagramAuth.id.asc()).first()
                    if row is None:
                        row = InstagramAuth(username=username, session_json=payload, is_active=True)
                        session_db.add(row)
                    else:
                        row.username = username
                        row.session_json = payload
                        row.is_active = True

                message = "Instagram Session gespeichert."
                ig_username = username
                ig_active = True

            elif action == "instagram_disable":
                with db_session(SessionLocal) as session_db:
                    row = session_db.query(InstagramAuth).order_by(InstagramAuth.id.asc()).first()
                    if row is not None:
                        row.is_active = False
                message = "Instagram-Deaktivierung gespeichert."
                ig_active = False

        except Exception as e:
            error = str(e)

    return render_template(
        'admin.html',
        instruction=instruction,
        ig_username=ig_username,
        ig_active=ig_active,
        ig_worker_enabled=(os.getenv("INSTAGRAM_WORKER_ENABLED", "0").strip() == "1"),
        ig_poll_seconds=os.getenv("INSTAGRAM_POLL_SECONDS", "10"),
        ig_diag=diagnostics,
        message=message,
        error=error,
    )
