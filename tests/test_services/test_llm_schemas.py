"""Tests for LLM agent Pydantic schemas."""

from typing import get_args

import datetime

import pytest

from pydantic import ValidationError

from foreman_expense_bot.services.llm.schemas import (
    ExpenseCategory,
    ReceiptItem,
    ReceiptResult,
    TextExpenseResult,
)


class TestTextExpenseResult:
    def test_happy_path(self) -> None:
        result = TextExpenseResult(
            description="Лемана ПРО - ламинат", amount=85000, category="Материалы"
        )
        assert result.description == "Лемана ПРО - ламинат"
        assert result.amount == 85000
        assert result.category == "Материалы"
        assert result.notes == ""

    def test_with_notes(self) -> None:
        result = TextExpenseResult(
            description="демонтаж стен", amount=45000, category="Работа", notes="бригада Ивана"
        )
        assert result.notes == "бригада Ивана"

    def test_amount_none(self) -> None:
        result = TextExpenseResult(description="что-то непонятное", amount=None, category="Прочее")
        assert result.amount is None

    @pytest.mark.parametrize("category", get_args(ExpenseCategory.__value__))
    def test_valid_category(self, category: str) -> None:
        result = TextExpenseResult(
            description="тест",
            amount=100,
            category=category,  # type: ignore[arg-type]
        )
        assert result.category == category

    def test_invalid_category(self) -> None:
        with pytest.raises(ValidationError, match="category"):
            TextExpenseResult(description="тест", amount=100, category="Еда")  # type: ignore[arg-type]

    def test_missing_required_fields(self) -> None:
        with pytest.raises(ValidationError):
            TextExpenseResult()  # type: ignore[call-arg]


class TestReceiptItem:
    def test_minimal(self) -> None:
        item = ReceiptItem(name="Ламинат 8мм")
        assert item.name == "Ламинат 8мм"
        assert item.quantity is None
        assert item.unit_price is None
        assert item.total_price is None

    def test_full(self) -> None:
        item = ReceiptItem(name="Плитка 30x30", quantity=12, unit_price=450.50, total_price=5406)
        assert item.quantity == 12
        assert item.unit_price == 450.50
        assert item.total_price == 5406


class TestReceiptResult:
    def test_happy_path(self) -> None:
        result = ReceiptResult(
            store="Леруа Мерлен",
            description="Леруа Мерлен - сантехника",
            date=datetime.date(2025, 10, 16),
            total=12500,
            category="Материалы",
            confidence=95,
        )
        assert result.store == "Леруа Мерлен"
        assert result.date == datetime.date(2025, 10, 16)
        assert result.total == 12500
        assert result.confidence == 95
        assert result.items == []

    def test_date_from_iso_string(self) -> None:
        result = ReceiptResult(
            description="тест",
            date="2025-10-16",  # type: ignore[arg-type]
            total=100,
            category="Прочее",
            confidence=80,
        )
        assert result.date == datetime.date(2025, 10, 16)

    def test_with_items(self) -> None:
        result = ReceiptResult(
            description="Касторама - краска",
            total=3200,
            category="Материалы",
            items=[
                ReceiptItem(name="Краска белая 10л", quantity=2, total_price=2400),
                ReceiptItem(name="Кисть 50мм", quantity=4, total_price=800),
            ],
            confidence=88,
        )
        assert len(result.items) == 2
        assert result.items[0].name == "Краска белая 10л"

    def test_nullable_fields(self) -> None:
        result = ReceiptResult(
            description="Неизвестный магазин", total=5000, category="Прочее", confidence=40
        )
        assert result.store is None
        assert result.date is None

    def test_total_none(self) -> None:
        result = ReceiptResult(
            description="Нечитаемый чек", total=None, category="Прочее", confidence=10
        )
        assert result.total is None

    def test_confidence_min(self) -> None:
        result = ReceiptResult(description="тест", total=100, category="Прочее", confidence=0)
        assert result.confidence == 0

    def test_confidence_max(self) -> None:
        result = ReceiptResult(description="тест", total=100, category="Прочее", confidence=100)
        assert result.confidence == 100

    def test_confidence_too_low(self) -> None:
        with pytest.raises(ValidationError, match="confidence"):
            ReceiptResult(description="тест", total=100, category="Прочее", confidence=-1)

    def test_confidence_too_high(self) -> None:
        with pytest.raises(ValidationError, match="confidence"):
            ReceiptResult(description="тест", total=100, category="Прочее", confidence=101)

    @pytest.mark.parametrize("category", get_args(ExpenseCategory.__value__))
    def test_valid_category(self, category: str) -> None:
        result = ReceiptResult(
            description="тест",
            total=100,
            category=category,  # type: ignore[arg-type]
            confidence=80,
        )
        assert result.category == category

    def test_invalid_category(self) -> None:
        with pytest.raises(ValidationError, match="category"):
            ReceiptResult(description="тест", total=100, category="Инструменты", confidence=80)  # type: ignore[arg-type]

    def test_json_schema_has_descriptions(self) -> None:
        schema = ReceiptResult.model_json_schema()
        props = schema["properties"]
        assert "description" in props["store"]
        assert "description" in props["total"]
        assert "description" in props["confidence"]
