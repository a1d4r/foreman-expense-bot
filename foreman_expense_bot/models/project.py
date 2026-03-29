import enum
import uuid

from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from foreman_expense_bot.db import Base
from foreman_expense_bot.types import ProjectId


class ProjectStatus(enum.StrEnum):
    active = enum.auto()
    archived = enum.auto()


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[ProjectId] = mapped_column(primary_key=True, default=uuid.uuid4)
    address: Mapped[str] = mapped_column(String)
    client_name: Mapped[str | None] = mapped_column(String)
    client_email: Mapped[str | None] = mapped_column(String)
    spreadsheet_id: Mapped[str | None] = mapped_column(String, unique=True)
    spreadsheet_url: Mapped[str | None] = mapped_column(String)
    drive_folder_id: Mapped[str | None] = mapped_column(String)
    receipts_folder_id: Mapped[str | None] = mapped_column(String)
    status: Mapped[ProjectStatus] = mapped_column(
        default=ProjectStatus.active, server_default=ProjectStatus.active.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
