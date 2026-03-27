from __future__ import annotations

from typing import TYPE_CHECKING

import enum
import uuid

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from foreman_expense_bot.db import Base

if TYPE_CHECKING:
    from foreman_expense_bot.models.foreman import Foreman


class ProjectStatus(enum.StrEnum):
    active = enum.auto()
    archived = enum.auto()


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    foreman_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("foremen.id"))
    address: Mapped[str] = mapped_column(String)
    client_name: Mapped[str | None] = mapped_column(String)
    client_email: Mapped[str | None] = mapped_column(String)
    spreadsheet_id: Mapped[str | None] = mapped_column(String, unique=True)
    spreadsheet_url: Mapped[str | None] = mapped_column(String)
    drive_folder_id: Mapped[str | None] = mapped_column(String)
    status: Mapped[ProjectStatus] = mapped_column(
        default=ProjectStatus.active, server_default=ProjectStatus.active.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    foreman: Mapped[Foreman] = relationship(back_populates="projects", lazy="raise")
