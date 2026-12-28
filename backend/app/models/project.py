from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy import ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UUIDTimestampMixin


class Project(UUIDTimestampMixin, Base):
    __tablename__ = "projects"

    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(180), index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True, nullable=False)
    tech_stack: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="natural_language", nullable=False)
    github_repo: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    default_branch: Mapped[str] = mapped_column(String(64), default="main", nullable=False)
    autonomy_mode: Mapped[str] = mapped_column(String(32), default="collaborative", nullable=False)
    workspace_path: Mapped[str] = mapped_column(String(512), default="", nullable=False)

    files = relationship("ProjectFile", back_populates="project", cascade="all, delete-orphan")
    members = relationship("ProjectMember", back_populates="project", cascade="all, delete-orphan")
    workflows = relationship("Workflow", back_populates="project", cascade="all, delete-orphan")


class ProjectMember(UUIDTimestampMixin, Base):
    __tablename__ = "project_members"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(32), default="owner", nullable=False)

    project = relationship("Project", back_populates="members")

    __table_args__ = (
        UniqueConstraint("project_id", "user_id", name="uq_project_member"),
        Index("ix_project_members_user_id", "user_id"),
    )


class ProjectFile(UUIDTimestampMixin, Base):
    __tablename__ = "project_files"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    path: Mapped[str] = mapped_column(String(512), nullable=False)
    language: Mapped[str] = mapped_column(String(64), default="plaintext", nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_binary: Mapped[bool] = mapped_column(default=False, nullable=False)

    project = relationship("Project", back_populates="files")
    versions = relationship("FileVersion", back_populates="file", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("project_id", "path", name="uq_project_file_path"),
        Index("ix_project_files_project_id", "project_id"),
    )


class FileVersion(UUIDTimestampMixin, Base):
    __tablename__ = "file_versions"

    file_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("project_files.id", ondelete="CASCADE"), index=True, nullable=False
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    author_type: Mapped[str] = mapped_column(String(32), default="user", nullable=False)
    author_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    commit_message: Mapped[str] = mapped_column(String(255), default="", nullable=False)

    file = relationship("ProjectFile", back_populates="versions")
