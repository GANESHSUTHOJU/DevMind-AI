from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UUIDTimestampMixin


class User(UUIDTimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="developer", nullable=False)

    sessions = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")
    settings = relationship(
        "UserSettings", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class UserSession(UUIDTimestampMixin, Base):
    __tablename__ = "sessions"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    refresh_token_hash: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    user_agent: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    ip_address: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="sessions")


class PasswordResetToken(UUIDTimestampMixin, Base):
    __tablename__ = "password_reset_tokens"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class UserSettings(UUIDTimestampMixin, Base):
    __tablename__ = "user_settings"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    execution_mode: Mapped[str] = mapped_column(String(32), default="balanced", nullable=False)
    autonomy_mode: Mapped[str] = mapped_column(String(32), default="collaborative", nullable=False)
    preferred_provider: Mapped[str] = mapped_column(String(32), default="gemini", nullable=False)
    preferred_model: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    theme: Mapped[str] = mapped_column(String(16), default="dark", nullable=False)

    # Encrypted provider keys (never returned in plaintext)
    encrypted_gemini_key: Mapped[str] = mapped_column(Text, default="", nullable=False)
    encrypted_openai_key: Mapped[str] = mapped_column(Text, default="", nullable=False)
    encrypted_anthropic_key: Mapped[str] = mapped_column(Text, default="", nullable=False)
    ollama_base_url: Mapped[str] = mapped_column(String(255), default="http://localhost:11434", nullable=False)

    # Budgets & Limits
    max_tokens_per_workflow: Mapped[int] = mapped_column(Integer, default=250000, nullable=False)
    max_cost_usd_per_workflow: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    max_repair_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    max_execution_seconds: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    data_retention_days: Mapped[int] = mapped_column(Integer, default=90, nullable=False)

    notifications_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    layout_preferences_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    agent_permissions_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    user = relationship("User", back_populates="settings")

    __table_args__ = (Index("ix_user_settings_user_id", "user_id"),)
