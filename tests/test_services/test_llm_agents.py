"""Tests for pydantic-ai LLM agents."""

import datetime

import pytest

from pydantic_ai import Agent, BinaryContent
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import ModelRequest, ModelResponse, ToolCallPart, UserPromptPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from foreman_expense_bot.services.llm.agents import receipt_agent, text_expense_agent
from foreman_expense_bot.services.llm.prompts import (
    RECEIPT_INSTRUCTIONS,
    TEXT_EXPENSE_INSTRUCTIONS,
)
from foreman_expense_bot.services.llm.schemas import ReceiptResult, TextExpenseResult


def _text_expense_args(**overrides: object) -> dict[str, object]:
    """Base args for TextExpenseResult, with optional overrides."""
    return {
        "description": "тест - товар",
        "amount": 1000,
        "category": "Прочее",
        "notes": "",
        **overrides,
    }


def _receipt_args(**overrides: object) -> dict[str, object]:
    """Base args for ReceiptResult, with optional overrides."""
    return {
        "store": "Магазин",
        "description": "Магазин - товары",
        "date": None,
        "total": 5000,
        "category": "Материалы",
        "items": [],
        "confidence": 85,
        **overrides,
    }


class TestTextExpenseAgent:
    """Tests for the text expense parsing agent."""

    async def test_returns_text_expense_result(self) -> None:
        with text_expense_agent.override(
            model=TestModel(
                custom_output_args=_text_expense_args(
                    description="Лемана ПРО - ламинат", amount=85000, category="Материалы"
                )
            )
        ):
            result = await text_expense_agent.run("ламинат 85т", model="test")
            assert isinstance(result.output, TextExpenseResult)
            assert result.output.description == "Лемана ПРО - ламинат"
            assert result.output.amount == 85000
            assert result.output.category == "Материалы"

    async def test_amount_none_when_not_recognized(self) -> None:
        with text_expense_agent.override(
            model=TestModel(custom_output_args=_text_expense_args(amount=None))
        ):
            result = await text_expense_agent.run("купил что-то", model="test")
            assert result.output.amount is None

    async def test_work_category(self) -> None:
        with text_expense_agent.override(
            model=TestModel(
                custom_output_args=_text_expense_args(
                    description="демонтаж стен", amount=45000, category="Работа"
                )
            )
        ):
            result = await text_expense_agent.run("демонтаж стен 45т", model="test")
            assert result.output.category == "Работа"
            assert result.output.amount == 45000

    async def test_invalid_category_rejected(self) -> None:
        """Structured output validation rejects categories outside the Literal."""
        with (
            text_expense_agent.override(
                model=TestModel(custom_output_args=_text_expense_args(category="Еда"))
            ),
            pytest.raises(UnexpectedModelBehavior, match="output validation"),
        ):
            await text_expense_agent.run("обед 500р", model="test")

    async def test_instructions_are_set(self) -> None:
        # _instructions is a private list of str/callable; no public accessor in pydantic-ai
        assert TEXT_EXPENSE_INSTRUCTIONS in text_expense_agent._instructions

    async def test_function_model_receives_user_prompt(self) -> None:
        received_messages: list[list[ModelRequest | ModelResponse]] = []

        def capture_model(
            messages: list[ModelRequest | ModelResponse], _info: AgentInfo
        ) -> ModelResponse:
            received_messages.append(list(messages))
            return ModelResponse(
                parts=[ToolCallPart(tool_name="final_result", args=_text_expense_args())]
            )

        with text_expense_agent.override(model=FunctionModel(capture_model)):
            await text_expense_agent.run("краска 5т", model="test")

        assert len(received_messages) == 1
        user_parts = [
            part
            for msg in received_messages[0]
            if isinstance(msg, ModelRequest)
            for part in msg.parts
            if isinstance(part, UserPromptPart) and part.content == "краска 5т"
        ]
        assert len(user_parts) == 1


class TestReceiptAgent:
    """Tests for the receipt/image recognition agent."""

    async def test_returns_receipt_result(self) -> None:
        with receipt_agent.override(
            model=TestModel(
                custom_output_args=_receipt_args(
                    store="Леруа Мерлен",
                    description="Леруа Мерлен - сантехника",
                    date="2026-03-15",
                    total=12500.50,
                    confidence=95,
                )
            )
        ):
            result = await receipt_agent.run("Распознай чек", model="test")
            assert isinstance(result.output, ReceiptResult)
            assert result.output.store == "Леруа Мерлен"
            assert result.output.total == 12500.50
            assert result.output.confidence == 95
            assert result.output.date == datetime.date(2026, 3, 15)

    async def test_total_none(self) -> None:
        with receipt_agent.override(model=TestModel(custom_output_args=_receipt_args(total=None))):
            result = await receipt_agent.run("Распознай чек", model="test")
            assert result.output.total is None

    @pytest.mark.parametrize(
        ("media_type", "data_prefix"),
        [("image/png", b"\x89PNG\r\n\x1a\n"), ("application/pdf", b"%PDF-1.4")],
        ids=["image", "pdf"],
    )
    async def test_with_binary_content(self, media_type: str, data_prefix: bytes) -> None:
        fake_data = data_prefix + b"\x00" * 100
        with receipt_agent.override(
            model=TestModel(custom_output_args=_receipt_args(store="ОБИ", total=3200))
        ):
            result = await receipt_agent.run(
                ["Распознай", BinaryContent(data=fake_data, media_type=media_type)], model="test"
            )
            assert isinstance(result.output, ReceiptResult)
            assert result.output.store == "ОБИ"
            assert result.output.total == 3200

    async def test_with_items(self) -> None:
        items = [
            {"name": "Саморезы 4x50", "quantity": 2, "unit_price": 350, "total_price": 700},
            {"name": "Дюбели 6x40", "quantity": 1, "unit_price": 800, "total_price": 800},
        ]
        with receipt_agent.override(
            model=TestModel(
                custom_output_args=_receipt_args(
                    store="Максидом", description="Максидом - крепёж", total=1500, items=items
                )
            )
        ):
            result = await receipt_agent.run("Распознай чек", model="test")
            assert len(result.output.items) == 2
            assert result.output.items[0].name == "Саморезы 4x50"
            assert result.output.items[1].total_price == 800

    async def test_instructions_are_set(self) -> None:
        # _instructions is a private list of str/callable; no public accessor in pydantic-ai
        assert RECEIPT_INSTRUCTIONS in receipt_agent._instructions

    async def test_function_model_receives_binary_content(self) -> None:
        """Verify that BinaryContent is passed through to the model."""
        received_messages: list[list[ModelRequest | ModelResponse]] = []
        fake_image = b"\x89PNG\r\n\x1a\n" + b"\x00" * 50

        def capture_model(
            messages: list[ModelRequest | ModelResponse], _info: AgentInfo
        ) -> ModelResponse:
            received_messages.append(list(messages))
            return ModelResponse(
                parts=[ToolCallPart(tool_name="final_result", args=_receipt_args())]
            )

        with receipt_agent.override(model=FunctionModel(capture_model)):
            await receipt_agent.run(
                ["Распознай", BinaryContent(data=fake_image, media_type="image/png")], model="test"
            )

        assert len(received_messages) == 1
        user_prompt_parts = [
            part
            for msg in received_messages[0]
            if isinstance(msg, ModelRequest)
            for part in msg.parts
            if isinstance(part, UserPromptPart) and not isinstance(part.content, str)
        ]
        assert len(user_prompt_parts) == 1
        content_items = list(user_prompt_parts[0].content)
        binary_items = [item for item in content_items if isinstance(item, BinaryContent)]
        assert len(binary_items) == 1
        assert binary_items[0].media_type == "image/png"


class TestAgentConfiguration:
    """Tests for agent configuration correctness."""

    @pytest.mark.parametrize(
        "agent", [text_expense_agent, receipt_agent], ids=["text_expense", "receipt"]
    )
    def test_agent_has_temperature_zero(self, agent: Agent[None, object]) -> None:
        settings = agent.model_settings
        assert isinstance(settings, dict)
        assert settings.get("temperature") == 0.0

    def test_agents_have_no_default_model(self) -> None:
        """Agents are model-agnostic; model is passed at runtime."""
        assert text_expense_agent.model is None
        assert receipt_agent.model is None
