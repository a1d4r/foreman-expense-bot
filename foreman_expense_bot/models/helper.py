import uuid

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from foreman_expense_bot.db import Base
from foreman_expense_bot.types import HelperId, TelegramId


class Helper(Base):
    __tablename__ = "helpers"

    id: Mapped[HelperId] = mapped_column(primary_key=True, default=uuid.uuid4)
    telegram_id: Mapped[TelegramId] = mapped_column(BigInteger, unique=True)
    username: Mapped[str | None] = mapped_column(String)
    display_name: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
