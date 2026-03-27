from __future__ import annotations

from typing import TYPE_CHECKING

import uuid

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from foreman_expense_bot.db import Base

if TYPE_CHECKING:
    from foreman_expense_bot.models.foreman import Foreman


class Helper(Base):
    __tablename__ = "helpers"
    __table_args__ = (
        UniqueConstraint("foreman_id", "telegram_id", name="uq_helper_foreman_telegram"),
        Index("ix_helpers_telegram_id", "telegram_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    foreman_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("foremen.id"))
    telegram_id: Mapped[int] = mapped_column(BigInteger)
    username: Mapped[str | None] = mapped_column(String)
    display_name: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    foreman: Mapped[Foreman] = relationship(back_populates="helpers", lazy="raise")
