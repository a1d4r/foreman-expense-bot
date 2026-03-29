"""Pydantic models for LLM agent structured output."""

from typing import Literal

import datetime

from pydantic import BaseModel, Field

type ExpenseCategory = Literal["Материалы", "Работа", "Доставка", "Прочее"]


class TextExpenseResult(BaseModel):
    """Result of parsing a text expense message."""

    description: str = Field(
        description="Краткое описание товара/услуги, магазин — только если указан в сообщении"
    )
    amount: float | None = Field(description="Сумма в рублях, None если не распознана")
    category: ExpenseCategory
    notes: str = Field(default="", description="Дополнительные детали")


class ReceiptItem(BaseModel):
    """Single line item from a receipt."""

    name: str
    quantity: float | None = None
    unit_price: float | None = None
    total_price: float | None = None


class ReceiptResult(BaseModel):
    """Result of receipt/PDF recognition via vision model."""

    store: str | None = Field(default=None, description="Название магазина/поставщика")
    description: str = Field(
        description="Краткое описание: магазин + тип товаров/услуг, напр. 'Леруа Мерлен - сантехника'"
    )
    date: datetime.date | None = Field(default=None, description="Дата из чека")
    total: float | None = Field(description="Общая сумма в рублях, None если нечитаемо")
    category: ExpenseCategory
    items: list[ReceiptItem] = Field(default_factory=list)
    confidence: int = Field(ge=0, le=100, description="Уверенность в распознавании 0-100")
