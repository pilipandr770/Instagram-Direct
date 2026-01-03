from flask import Blueprint, current_app, request, jsonify
from core.assistant import get_response

from db.database import db_session
from db.models import Setting

web_chat_bp = Blueprint('web_chat', __name__)

@web_chat_bp.route('/chat', methods=['POST'])
def chat():
    data = request.json or {}
    message = (data.get('message') or '').strip()
    history = data.get('history') or []

    instruction = ""
    SessionLocal = getattr(current_app, "session_factory", None)
    if SessionLocal is not None:
        with db_session(SessionLocal) as session:
            row = session.get(Setting, "instruction")
            instruction = row.value if row else ""

    response = get_response(message, instruction, history)
    return jsonify({'response': response})
