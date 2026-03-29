"""Pydantic-ai agents for expense parsing and receipt recognition."""

from pydantic_ai import Agent, ModelSettings

from foreman_expense_bot.services.llm.prompts import (
    RECEIPT_INSTRUCTIONS,
    TEXT_EXPENSE_INSTRUCTIONS,
)
from foreman_expense_bot.services.llm.schemas import ReceiptResult, TextExpenseResult

text_expense_agent: Agent[None, TextExpenseResult] = Agent(
    output_type=TextExpenseResult,
    instructions=TEXT_EXPENSE_INSTRUCTIONS,
    retries=2,
    model_settings=ModelSettings(temperature=0.0),
)

receipt_agent: Agent[None, ReceiptResult] = Agent(
    output_type=ReceiptResult,
    instructions=RECEIPT_INSTRUCTIONS,
    retries=2,
    model_settings=ModelSettings(temperature=0.0),
)
