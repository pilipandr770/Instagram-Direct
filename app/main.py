import os
import logging

from flask import Flask, render_template

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover
    load_dotenv = None

from admin.routes import admin_bp
from channels.web_chat import web_chat_bp

from db.database import create_engine_and_init, make_session_factory
from channels.instagram_dm import start_instagram_worker

def create_app():
    if load_dotenv is not None:
        load_dotenv()

    logging.basicConfig(
        level=getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    app = Flask(__name__)
    app.secret_key = os.getenv("FLASK_SECRET_KEY", "change-me")

    engine = create_engine_and_init()
    app.session_factory = make_session_factory(engine)

    app.register_blueprint(admin_bp)
    app.register_blueprint(web_chat_bp)

    start_instagram_worker(app)

    @app.route("/")
    def index():
        return render_template(
            "index.html",
            instagram_profile_url=os.getenv("INSTAGRAM_PROFILE_URL", "https://www.instagram.com/"),
            email_contact=os.getenv("EMAIL_CONTACT", ""),
        )

    @app.route("/datenschutz")
    def datenschutz():
        return render_template("datenschutz.html")

    @app.route("/agb")
    def agb():
        return render_template("agb.html")

    @app.route("/impressum")
    def impressum():
        return render_template(
            "impressum.html",
            name=os.getenv("IMPRESSUM_NAME", ""),
            address=os.getenv("IMPRESSUM_ADDRESS", ""),
            email=os.getenv("IMPRESSUM_EMAIL", ""),
            phone=os.getenv("IMPRESSUM_PHONE", ""),
        )

    return app

if __name__ == '__main__':
    app = create_app()
    debug = os.getenv("FLASK_DEBUG", "1").strip() == "1"
    app.run(debug=debug)
