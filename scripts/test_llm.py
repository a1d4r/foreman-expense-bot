"""Quick smoke test: check LLM access via configured provider."""

import asyncio

from pathlib import Path

from pydantic_ai.messages import BinaryContent

from foreman_expense_bot.config import get_settings
from foreman_expense_bot.services.llm.agents import receipt_agent, text_expense_agent
from foreman_expense_bot.services.llm.model_factory import create_llm_models

MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".pdf": "application/pdf",
}

SAMPLES_DIR = Path(__file__).parent / "samples"


async def test_receipt(path: Path, model: object) -> None:
    media_type = MEDIA_TYPES[path.suffix.lower()]
    data = path.read_bytes()
    print(f"--- {path.name} ({len(data)} bytes, {media_type}) ---")
    try:
        result = await receipt_agent.run(
            [BinaryContent(data=data, media_type=media_type)], model=model
        )
        out = result.output
        print(f"  store:       {out.store}")
        print(f"  description: {out.description}")
        print(f"  date:        {out.date}")
        print(f"  total:       {out.total}")
        print(f"  category:    {out.category}")
        print(f"  items:       {len(out.items)} items")
        for item in out.items:
            print(f"    - {item.name}: {item.total_price}")
        print(f"  confidence:  {out.confidence}")
    except Exception as e:  # noqa: BLE001
        print(f"  ERROR: {e}")
    print()


async def main() -> None:
    settings = get_settings()
    models = create_llm_models(settings)

    print(f"Text model:  {models.text}")
    print(f"Vision model: {models.vision}")
    print()

    print("=== Text agent ===")
    print("Sending: 'ламинат 85т Леруа'...")
    result = await text_expense_agent.run("ламинат 85т Леруа", model=models.text)
    print(f"Result: {result.output}")
    print()

    print("=== Receipt agent ===")
    for path in sorted(SAMPLES_DIR.iterdir()):
        if path.suffix.lower() in MEDIA_TYPES:
            await test_receipt(path, models.vision)


asyncio.run(main())
