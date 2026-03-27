from __future__ import annotations

from typing import TYPE_CHECKING

import uuid

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from foreman_expense_bot.db import Base

if TYPE_CHECKING:
    from foreman_expense_bot.models.helper import Helper
    from foreman_expense_bot.models.project import Project


class Foreman(Base):
    __tablename__ = "foremen"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    first_name: Mapped[str] = mapped_column(String)
    username: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    projects: Mapped[list[Project]] = relationship(back_populates="foreman", lazy="raise")
    helpers: Mapped[list[Helper]] = relationship(back_populates="foreman", lazy="raise")
