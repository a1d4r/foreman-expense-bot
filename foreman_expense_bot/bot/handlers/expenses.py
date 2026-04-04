"""Handlers for recording expenses: text message parsing, photo receipt, confirmation."""

from typing import Any

import io

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from dishka import FromDishka
from loguru import logger
from pydantic_ai import BinaryContent

from foreman_expense_bot.bot.handlers.utils import (
    clear_fsm_keep_project,
    format_amount,
    is_fsm_interrupt,
    parse_positive_amount,
    resolve_active_project,
)
from foreman_expense_bot.bot.keyboards.inline import ConfirmCallback, get_confirm_keyboard
from foreman_expense_bot.bot.keyboards.main_menu import BTN_EXPENSE, MENU_BUTTONS, get_main_menu
from foreman_expense_bot.bot.middlewares.auth import UserRole
from foreman_expense_bot.bot.states.expense import ExpenseStates
from foreman_expense_bot.models.project import Project
from foreman_expense_bot.repositories.project_repo import ProjectRepo
from foreman_expense_bot.services.expense_service import ExpenseService
from foreman_expense_bot.services.google_errors import GoogleAPIError
from foreman_expense_bot.services.llm.agents import receipt_agent, text_expense_agent
from foreman_expense_bot.services.llm.model_factory import LLMModels
from foreman_expense_bot.services.llm.pdf import pdf_to_images
from foreman_expense_bot.services.llm.schemas import ReceiptResult, TextExpenseResult

router = Router(name="expenses")


# ------------------------------------------------------------------
# Shared helpers
# ------------------------------------------------------------------


def _build_text_confirmation(result: TextExpenseResult, address: str) -> str:
    lines = [
        "Расход распознан:",
        "",
        f"<b>Описание:</b> {result.description}",
        f"<b>Сумма:</b> {format_amount(result.amount)}",
        f"<b>Категория:</b> {result.category}",
        f"<b>Объект:</b> {address}",
    ]
    if result.notes:
        lines.append(f"<b>Примечание:</b> {result.notes}")
    lines.extend(("", "Записать?"))
    return "\n".join(lines)


def _build_receipt_confirmation(result: ReceiptResult, address: str) -> str:
    lines = ["Чек распознан:", ""]
    if result.store:
        lines.append(f"<b>Магазин:</b> {result.store}")
    lines.append(f"<b>Описание:</b> {result.description}")
    if result.total is not None:
        lines.append(f"<b>Сумма:</b> {format_amount(result.total)}")
    lines.extend((f"<b>Категория:</b> {result.category}", f"<b>Объект:</b> {address}"))

    if result.items:
        lines.extend(("", "<b>Позиции:</b>"))
        for item in result.items:
            entry = f"  · {item.name}"
            if item.quantity is not None and item.quantity != 1:
                entry += f" x{item.quantity:g}"
            if item.total_price is not None:
                entry += f" — {format_amount(item.total_price)}"
            lines.append(entry)

    if result.confidence < 80:
        lines.extend(("", f"⚠️ Проверьте данные (уверенность: {result.confidence}%)"))

    lines.extend(("", "Записать?"))
    return "\n".join(lines)


async def _cancel_expense(callback: CallbackQuery, state: FSMContext, user_role: UserRole) -> None:
    """Shared cancel logic for both text and receipt expenses."""
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)  # type: ignore[union-attr]
    await clear_fsm_keep_project(state)
    await callback.message.answer(  # type: ignore[union-attr]
        "Расход отменён.", reply_markup=get_main_menu(user_role)
    )


async def _clear_stale_and_resolve(
    message: Message, state: FSMContext, project_repo: ProjectRepo, user_role: UserRole
) -> Project | None:
    """Clear stale FSM state from abandoned flows, then resolve active project."""
    if await state.get_state() is not None:
        await clear_fsm_keep_project(state)
    return await resolve_active_project(message, state, project_repo, user_role)


# ------------------------------------------------------------------
# "🧾 Расход" button — clear stale state + hint
# ------------------------------------------------------------------


@router.message(F.text == BTN_EXPENSE)
async def expense_button_handler(
    message: Message, state: FSMContext, project_repo: FromDishka[ProjectRepo], user_role: UserRole
) -> None:
    """Clear any stale FSM state, check active project, and show a hint."""
    await clear_fsm_keep_project(state)

    project = await resolve_active_project(message, state, project_repo, user_role)
    if project is None:
        return

    await message.answer("Опишите расход текстом, например:\n<i>ламинат 85000</i>")


# ------------------------------------------------------------------
# Amount clarification (waiting_amount state) — BEFORE catch-all
# ------------------------------------------------------------------


@router.message(ExpenseStates.waiting_amount, F.text)
async def handle_amount_input(message: Message, state: FSMContext, user_role: UserRole) -> None:
    """Receive the amount when LLM couldn't parse it from the original text."""
    if is_fsm_interrupt(message.text):
        await clear_fsm_keep_project(state)
        await message.answer("Ввод расхода отменён.", reply_markup=get_main_menu(user_role))
        return

    text = (message.text or "").strip()
    amount = parse_positive_amount(text)
    if amount is None:
        await message.answer("Введите корректную сумму (число больше 0):")
        return

    data = await state.get_data()
    result = TextExpenseResult(
        description=data["expense_description"],
        amount=amount,
        category=data["expense_category"],
        notes=data.get("expense_notes", ""),
    )

    await state.update_data(expense_amount=amount)
    await state.set_state(ExpenseStates.waiting_confirmation)

    await message.answer(
        _build_text_confirmation(result, data["expense_project_address"]),
        reply_markup=get_confirm_keyboard(),
    )


# ------------------------------------------------------------------
# Receipt amount clarification (waiting_receipt_amount)
# ------------------------------------------------------------------


@router.message(ExpenseStates.waiting_receipt_amount, F.text)
async def handle_receipt_amount_input(
    message: Message, state: FSMContext, user_role: UserRole
) -> None:
    """Receive the total when LLM couldn't parse it from the receipt."""
    if is_fsm_interrupt(message.text):
        await clear_fsm_keep_project(state)
        await message.answer("Ввод расхода отменён.", reply_markup=get_main_menu(user_role))
        return

    text = (message.text or "").strip()
    amount = parse_positive_amount(text)
    if amount is None:
        await message.answer("Введите корректную сумму (число больше 0):")
        return

    data = await state.get_data()
    receipt_data = _receipt_data_from_fsm(data)
    receipt_data["total"] = amount
    result = ReceiptResult(**receipt_data)

    await state.update_data(receipt_total=amount)
    await state.set_state(ExpenseStates.waiting_receipt_confirmation)

    await message.answer(
        _build_receipt_confirmation(result, data["expense_project_address"]),
        reply_markup=get_confirm_keyboard(),
    )


# ------------------------------------------------------------------
# Confirmation / cancellation — text expense
# ------------------------------------------------------------------


@router.callback_query(
    ExpenseStates.waiting_confirmation, ConfirmCallback.filter(F.action == "yes")
)
async def handle_expense_confirm(
    callback: CallbackQuery,
    state: FSMContext,
    expense_service: FromDishka[ExpenseService],
    user_role: UserRole,
) -> None:
    """Confirm and write the expense to Google Sheets."""
    await callback.answer()
    data = await state.get_data()

    parsed = TextExpenseResult(
        description=data["expense_description"],
        amount=data["expense_amount"],
        category=data["expense_category"],
        notes=data.get("expense_notes", ""),
    )
    recorder_name = callback.from_user.full_name

    await callback.message.edit_reply_markup(reply_markup=None)  # type: ignore[union-attr]

    try:
        await expense_service.record_text_expense(
            spreadsheet_id=data["expense_spreadsheet_id"],
            result=parsed,
            recorder_name=recorder_name,
        )
    except GoogleAPIError:
        logger.exception("Failed to write expense to Sheets")
        await clear_fsm_keep_project(state)
        await callback.message.answer(  # type: ignore[union-attr]
            "Не удалось записать расход в таблицу. Попробуйте ещё раз.",
            reply_markup=get_main_menu(user_role),
        )
        return

    await clear_fsm_keep_project(state)
    await callback.message.answer(  # type: ignore[union-attr]
        f"✅ Расход записан: {parsed.description} — {format_amount(parsed.amount)}",
        reply_markup=get_main_menu(user_role),
    )


@router.callback_query(
    ExpenseStates.waiting_confirmation, ConfirmCallback.filter(F.action == "no")
)
async def handle_expense_cancel(
    callback: CallbackQuery, state: FSMContext, user_role: UserRole
) -> None:
    """Cancel the text expense recording."""
    await _cancel_expense(callback, state, user_role)


# ------------------------------------------------------------------
# Confirmation / cancellation — receipt expense
# ------------------------------------------------------------------


@router.callback_query(
    ExpenseStates.waiting_receipt_confirmation, ConfirmCallback.filter(F.action == "yes")
)
async def handle_receipt_confirm(
    callback: CallbackQuery,
    state: FSMContext,
    expense_service: FromDishka[ExpenseService],
    user_role: UserRole,
) -> None:
    """Confirm receipt expense: re-download photo, upload to Drive, write to Sheets."""
    await callback.answer()
    data = await state.get_data()

    result = ReceiptResult(**_receipt_data_from_fsm(data))
    recorder_name = callback.from_user.full_name

    await callback.message.edit_reply_markup(reply_markup=None)  # type: ignore[union-attr]

    try:
        # Re-download photo from Telegram using stored file_id.
        # Telegram file_ids are long-lived, so this works even with delayed confirmation.
        bot = callback.bot
        bio = io.BytesIO()
        await bot.download(data["receipt_file_id"], destination=bio)  # type: ignore[union-attr]
        file_bytes = bio.getvalue()

        await expense_service.record_receipt_expense(
            spreadsheet_id=data["expense_spreadsheet_id"],
            result=result,
            file_bytes=file_bytes,
            mime_type=data.get("receipt_mime_type", "image/jpeg"),
            receipts_folder_id=data["expense_receipts_folder_id"],
            recorder_name=recorder_name,
        )
    except GoogleAPIError:
        logger.exception("Failed to record receipt expense")
        await clear_fsm_keep_project(state)
        await callback.message.answer(  # type: ignore[union-attr]
            "Не удалось записать расход в таблицу. Попробуйте ещё раз.",
            reply_markup=get_main_menu(user_role),
        )
        return

    await clear_fsm_keep_project(state)
    amount_str = format_amount(result.total) if result.total is not None else "—"
    await callback.message.answer(  # type: ignore[union-attr]
        f"✅ Расход записан: {result.description} — {amount_str}",
        reply_markup=get_main_menu(user_role),
    )


@router.callback_query(
    ExpenseStates.waiting_receipt_confirmation, ConfirmCallback.filter(F.action == "no")
)
async def handle_receipt_cancel(
    callback: CallbackQuery, state: FSMContext, user_role: UserRole
) -> None:
    """Cancel the receipt expense recording."""
    await _cancel_expense(callback, state, user_role)


# ------------------------------------------------------------------
# Photo / image-document → receipt expense
# ------------------------------------------------------------------

IMAGE_MIME_TYPES = frozenset({"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"})


async def _process_receipt(  # noqa: PLR0915
    message: Message,
    state: FSMContext,
    project: Project,
    file_id: str,
    mime_type: str,
    llm_models: LLMModels,
    user_role: UserRole,
) -> None:
    """Shared logic: download file → LLM vision → FSM confirmation flow."""
    try:
        bio = io.BytesIO()
        await message.bot.download(file_id, destination=bio)  # type: ignore[union-attr]
        file_bytes = bio.getvalue()
    except Exception:  # noqa: BLE001
        logger.exception("Failed to download file from Telegram")
        await message.answer(
            "Не удалось загрузить файл. Попробуйте ещё раз.", reply_markup=get_main_menu(user_role)
        )
        return

    await message.answer("Распознаю чек… ⏳")

    if mime_type == "application/pdf":
        try:
            page_images = await pdf_to_images(file_bytes)
        except Exception:  # noqa: BLE001
            logger.exception("Failed to convert PDF to images")
            await message.answer(
                "Не удалось обработать PDF. Попробуйте ещё раз или отправьте фото чека.",
                reply_markup=get_main_menu(user_role),
            )
            return
        if not page_images:
            await message.answer(
                "PDF не содержит страниц. Отправьте другой файл.",
                reply_markup=get_main_menu(user_role),
            )
            return
        llm_content = [BinaryContent(data=img, media_type=mt) for img, mt in page_images]
    else:
        llm_content = [BinaryContent(data=file_bytes, media_type=mime_type)]

    try:
        llm_result = await receipt_agent.run(llm_content, model=llm_models.vision)
    except Exception:  # noqa: BLE001
        logger.exception("LLM receipt recognition failed")
        await message.answer(
            "Не удалось распознать чек. Попробуйте ещё раз или введите расход текстом.",
            reply_markup=get_main_menu(user_role),
        )
        return

    parsed = llm_result.output
    receipt_fsm_data = _build_receipt_fsm_data(parsed, project, file_id, mime_type)

    if parsed.total is None:
        await state.set_state(ExpenseStates.waiting_receipt_amount)
        await state.update_data(**receipt_fsm_data)
        await message.answer(
            f"Чек распознан: <b>{parsed.description}</b> ({parsed.category})\n\n"
            "Не удалось определить сумму. Введите сумму в рублях:"
        )
        return

    await state.set_state(ExpenseStates.waiting_receipt_confirmation)
    await state.update_data(**receipt_fsm_data)
    await message.answer(
        _build_receipt_confirmation(parsed, project.address), reply_markup=get_confirm_keyboard()
    )


@router.message(F.photo)
async def handle_expense_photo(
    message: Message,
    state: FSMContext,
    project_repo: FromDishka[ProjectRepo],
    llm_models: FromDishka[LLMModels],
    user_role: UserRole,
) -> None:
    """Receive a compressed photo and parse it as a receipt."""
    project = await _clear_stale_and_resolve(message, state, project_repo, user_role)
    if project is None:
        return
    photo = message.photo[-1]  # type: ignore[index]
    await _process_receipt(
        message, state, project, photo.file_id, "image/jpeg", llm_models, user_role
    )


@router.message(F.document, F.document.mime_type.func(lambda m: m in IMAGE_MIME_TYPES))
async def handle_expense_image_document(
    message: Message,
    state: FSMContext,
    project_repo: FromDishka[ProjectRepo],
    llm_models: FromDishka[LLMModels],
    user_role: UserRole,
) -> None:
    """Receive an image sent as uncompressed file and parse it as a receipt."""
    project = await _clear_stale_and_resolve(message, state, project_repo, user_role)
    if project is None:
        return
    # F.document + mime_type filter guarantee both are present
    file_id: str = message.document.file_id  # type: ignore[union-attr]
    mime: str = message.document.mime_type  # type: ignore[union-attr,assignment]
    await _process_receipt(message, state, project, file_id, mime, llm_models, user_role)


@router.message(F.document, F.document.mime_type == "application/pdf")
async def handle_expense_pdf_document(
    message: Message,
    state: FSMContext,
    project_repo: FromDishka[ProjectRepo],
    llm_models: FromDishka[LLMModels],
    user_role: UserRole,
) -> None:
    """Receive a PDF document and parse it as a receipt."""
    project = await _clear_stale_and_resolve(message, state, project_repo, user_role)
    if project is None:
        return
    file_id: str = message.document.file_id  # type: ignore[union-attr]
    await _process_receipt(
        message, state, project, file_id, "application/pdf", llm_models, user_role
    )


# ------------------------------------------------------------------
# Text → expense (catch-all — LAST in router, no StateFilter)
# ------------------------------------------------------------------


@router.message(F.text, ~F.text.startswith("/"))
async def handle_expense_text(
    message: Message,
    state: FSMContext,
    project_repo: FromDishka[ProjectRepo],
    llm_models: FromDishka[LLMModels],
    user_role: UserRole,
) -> None:
    """Parse a free-text message as an expense via LLM.

    Registered last in the router so that state-specific handlers
    (waiting_amount, waiting_confirmation) take priority.
    Other routers (projects, objects) are included before this one
    in the dispatcher, so their handlers also take priority.
    """
    text = (message.text or "").strip()
    if not text or text in MENU_BUTTONS:
        return

    project = await _clear_stale_and_resolve(message, state, project_repo, user_role)
    if project is None:
        return

    await message.answer("Распознаю расход… ⏳")

    try:
        result = await text_expense_agent.run(text, model=llm_models.text)
    except Exception:  # noqa: BLE001
        logger.exception("LLM expense parsing failed", user_text=text)
        await message.answer(
            "Не удалось распознать расход. Попробуйте ещё раз или переформулируйте.",
            reply_markup=get_main_menu(user_role),
        )
        return

    parsed = result.output
    expense_data: dict[str, Any] = {
        "expense_description": parsed.description,
        "expense_category": parsed.category,
        "expense_notes": parsed.notes,
        "expense_project_address": project.address,
        "expense_spreadsheet_id": project.spreadsheet_id,
    }

    if parsed.amount is None:
        await state.set_state(ExpenseStates.waiting_amount)
        await state.update_data(**expense_data)
        await message.answer(
            f"Распознано: <b>{parsed.description}</b> ({parsed.category})\n\n"
            "Не удалось определить сумму. Введите сумму в рублях:"
        )
        return

    expense_data["expense_amount"] = parsed.amount
    await state.set_state(ExpenseStates.waiting_confirmation)
    await state.update_data(**expense_data)
    await message.answer(
        _build_text_confirmation(parsed, project.address), reply_markup=get_confirm_keyboard()
    )


# ------------------------------------------------------------------
# Helpers for receipt FSM data serialization
# ------------------------------------------------------------------


def _build_receipt_fsm_data(
    result: ReceiptResult, project: Project, file_id: str, mime_type: str = "image/jpeg"
) -> dict[str, Any]:
    """Serialize ReceiptResult + project info into FSM-storable dict.

    Items are stored as dicts via model_dump(); Pydantic coerces them
    back to ReceiptItem when constructing ReceiptResult from FSM data.
    """
    return {
        "receipt_file_id": file_id,
        "receipt_mime_type": mime_type,
        "receipt_store": result.store,
        "receipt_description": result.description,
        "receipt_total": result.total,
        "receipt_category": result.category,
        "receipt_items": [item.model_dump() for item in result.items],
        "receipt_confidence": result.confidence,
        "expense_project_address": project.address,
        "expense_spreadsheet_id": project.spreadsheet_id,
        "expense_receipts_folder_id": project.receipts_folder_id,
    }


def _receipt_data_from_fsm(data: dict[str, Any]) -> dict[str, Any]:
    """Deserialize FSM data back into kwargs for ReceiptResult()."""
    return {
        "store": data.get("receipt_store"),
        "description": data["receipt_description"],
        "total": data.get("receipt_total"),
        "category": data["receipt_category"],
        "items": data.get("receipt_items", []),
        "confidence": data["receipt_confidence"],
    }
