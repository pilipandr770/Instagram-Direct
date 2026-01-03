import os

from sqlalchemy import Boolean, DateTime, Integer, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _schema() -> str:
    url = os.getenv("DATABASE_URL", "").strip()
    if not url or url.startswith("sqlite:"):
        return ""
    return os.getenv("DB_SCHEMA", "ai_customer_assistant").strip() or "ai_customer_assistant"


class Base(DeclarativeBase):
    pass


class Setting(Base):
    __tablename__ = "settings"
    _s = _schema()
    __table_args__ = {"schema": _s} if _s else {}

    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class InstagramAuth(Base):
    __tablename__ = "instagram_auth"
    _s = _schema()
    __table_args__ = {"schema": _s} if _s else {}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    session_json: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class InstagramProcessedMessage(Base):
    __tablename__ = "instagram_processed_messages"
    _s = _schema()
    __table_args__ = {"schema": _s} if _s else {}

    message_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    thread_id: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    processed_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())
