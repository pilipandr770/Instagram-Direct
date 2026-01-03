import os

from core.rules import LEGAL_RULES


def _normalize_history(history):
    items = []
    if not isinstance(history, list):
        return items
    for h in history:
        if not isinstance(h, dict):
            continue
        role = (h.get("role") or "").strip()
        content = (h.get("content") or "").strip()
        if role in {"user", "assistant"} and content:
            items.append({"role": role, "content": content})
    return items


def get_response(message, instruction, history):
    message = (message or "").strip()
    instruction = (instruction or "").strip()
    history_items = _normalize_history(history)

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"

    if not api_key:
        if not instruction:
            return "Der Assistent ist noch nicht konfiguriert (keine Instruction)."
        return "Der Assistent ist noch nicht mit OpenAI verbunden (OPENAI_API_KEY fehlt)."

    try:
        from openai import OpenAI
    except Exception:
        return "OpenAI-Bibliothek ist nicht installiert. Bitte prüfen Sie requirements.txt."

    system_parts = [
        "Du bist ein KI-Kundendienst-Assistent.",
        "Antworte kurz, professionell und in der Sprache der letzten Nutzer-Nachricht.",
        "Wenn etwas unklar ist, stelle 1-2 Rückfragen.",
    ]
    if instruction:
        system_parts.append("INSTRUCTION (vom Admin):\n" + instruction)
    if LEGAL_RULES.strip():
        system_parts.append("REGELN: \n" + LEGAL_RULES.strip())

    messages = [{"role": "system", "content": "\n\n".join(system_parts)}]
    messages.extend(history_items[-12:])
    if message:
        messages.append({"role": "user", "content": message})

    client = OpenAI(api_key=api_key)

    def _call(with_temperature: bool):
        kwargs = {"model": model, "messages": messages}
        if with_temperature:
            kwargs["temperature"] = float(os.getenv("OPENAI_TEMPERATURE", "0.4"))
        return client.chat.completions.create(**kwargs)

    try:
        resp = _call(with_temperature=True)
    except Exception as e:
        msg = str(e)
        # Some models only accept default temperature=1; retry without temperature.
        if "temperature" in msg and "Only the default (1) value is supported" in msg:
            try:
                resp = _call(with_temperature=False)
            except Exception as e2:
                return f"Fehler bei OpenAI: {e2}"
        else:
            return f"Fehler bei OpenAI: {e}"

    text = (resp.choices[0].message.content or "").strip()
    return text or "(Keine Antwort)"
