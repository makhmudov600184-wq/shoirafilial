import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import config
from .db import User

log = logging.getLogger("notify")

# main.py ishga tushganda aiogram Bot shu yerga qo'yiladi. Testlarda None.
bot = None


async def owner_ids(s: AsyncSession) -> set[int]:
    rows = (await s.execute(select(User.tg_id).where(User.role == "owner", User.active.is_(True)))).scalars()
    return set(rows) | set(config.OWNER_IDS)


async def to_owners(s: AsyncSession, text: str) -> None:
    if bot is None:
        return
    for tg_id in await owner_ids(s):
        try:
            await bot.send_message(tg_id, text)
        except Exception:  # egasi botni bloklagan bo'lishi mumkin
            log.exception("Xabar yuborilmadi: %s", tg_id)


async def document(tg_id: int, filename: str, data: bytes, caption: str = "") -> bool:
    if bot is None:
        return False
    from aiogram.types import BufferedInputFile

    try:
        await bot.send_document(tg_id, BufferedInputFile(data, filename=filename), caption=caption)
        return True
    except Exception:
        log.exception("Fayl yuborilmadi: %s", tg_id)
        return False
