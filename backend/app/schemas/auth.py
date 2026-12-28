from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_\-]+$")
    full_name: str = Field(default="", max_length=128)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email_or_username: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16)
    new_password: str = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    id: str
    email: str
    username: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class AuthResponse(BaseModel):
    user: UserResponse
    access_token: str
    token_type: str = "bearer"
    expires_in_seconds: int


class UserSettingsUpdate(BaseModel):
    execution_mode: Optional[str] = Field(
        default=None, pattern=r"^(fast|balanced|deep|local|custom)$"
    )
    autonomy_mode: Optional[str] = Field(
        default=None, pattern=r"^(assist|collaborative|autonomous)$"
    )
    preferred_provider: Optional[str] = Field(
        default=None, pattern=r"^(gemini|openai|anthropic|groq|openrouter|ollama)$"
    )
    preferred_model: Optional[str] = Field(default=None, max_length=128)
    theme: Optional[str] = Field(default=None, pattern=r"^(dark|light)$")
    gemini_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    groq_api_key: Optional[str] = None
    openrouter_api_key: Optional[str] = None
    ollama_base_url: Optional[str] = Field(default=None, max_length=255)
    max_tokens_per_workflow: Optional[int] = Field(default=None, ge=1000, le=5000000)
    max_cost_usd_per_workflow: Optional[float] = Field(default=None, ge=0.0, le=500.0)
    max_repair_attempts: Optional[int] = Field(default=None, ge=0, le=10)
    max_execution_seconds: Optional[int] = Field(default=None, ge=5, le=600)
    data_retention_days: Optional[int] = Field(default=None, ge=1, le=3650)
    notifications_json: Optional[Dict[str, Any]] = None
    layout_preferences_json: Optional[Dict[str, Any]] = None
    agent_permissions_json: Optional[Dict[str, Any]] = None


class UserSettingsResponse(BaseModel):
    execution_mode: str
    autonomy_mode: str
    preferred_provider: str
    preferred_model: str
    theme: str
    has_gemini_key: bool
    has_openai_key: bool
    has_anthropic_key: bool
    has_groq_key: bool = False
    has_openrouter_key: bool = False
    ollama_base_url: str
    max_tokens_per_workflow: int
    max_cost_usd_per_workflow: float
    max_repair_attempts: int
    max_execution_seconds: int
    data_retention_days: int
    notifications_json: Dict[str, Any]
    layout_preferences_json: Dict[str, Any]
    agent_permissions_json: Dict[str, Any]
