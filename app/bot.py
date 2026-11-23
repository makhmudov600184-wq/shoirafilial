import logging

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    MenuButtonWebApp,
    WebAppInfo,
)
from sqlalchemy import select

from . import config
from .db import Branch, SessionLocal, User

log = logging.getLogger("bot")
dp = Dispatcher()


async def _is_owner(tg_id: int) -> bool:
    if tg_id in config.OWNER_IDS:
        return True
    async with SessionLocal() as s:
        u = await s.get(User, tg_id)
        return bool(u and u.active and u.role == "owner")


async def _known(tg_id: int) -> bool:
    if tg_id in config.OWNER_IDS:
        return True
    async with SessionLocal() as s:
        u = await s.get(User, tg_id)
        return bool(u and u.active)


@dp.message(Command("start"))
async def start(m: Message):
    if not await _known(m.from_user.id):
        await m.answer(
            "Salom! Siz hali tizimga qo'shilmagansiz.\n"
            f"Telegram ID raqamingiz: {m.from_user.id}\n"
            "Shu raqamni egaga yuboring, u sizni qo'shadi."
        )
        return
    if not config.WEBAPP_URL:
        await m.answer("Dastur manzili (WEBAPP_URL) hali sozlanmagan.")
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Ochish", web_app=WebAppInfo(url=config.WEBAPP_URL))]]
    )
    await m.answer("Filial hisobi. Boshlash uchun tugmani bosing.", reply_markup=kb)


@dp.message(Command("id"))
async def my_id(m: Message):
    await m.answer(f"Telegram ID raqamingiz: {m.from_user.id}")


@dp.message(Command("xodim_qosh"))
async def add_staff(m: Message, command: CommandObject):
    if not await _is_owner(m.from_user.id):
        return
    parts = (command.args or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[0].isdigit():
        await m.answer("Format: /xodim_qosh 123456789 Ism\nXodim ID sini botga /id yozib bilib oladi.")
        return
    tg_id, name = int(parts[0]), parts[1].strip()[:100]
    async with SessionLocal() as s:
        branch = (await s.execute(select(Branch).order_by(Branch.id).limit(1))).scalar_one()
        u = await s.get(User, tg_id)
        if u:
            u.name, u.active = name, True
            if u.role != "owner":
                u.branch_id = branch.id
        else:
            s.add(User(tg_id=tg_id, name=name, role="staff", branch_id=branch.id))
        await s.commit()
    await m.answer(f"Qo'shildi: {name} ({tg_id}). Endi u botga /start yozsin.")


@dp.message(Command("xodim_ochir"))
async def remove_staff(m: Message, command: CommandObject):
    if not await _is_owner(m.from_user.id):
        return
    arg = (command.args or "").strip()
    if not arg.isdigit():
        await m.answer("Format: /xodim_ochir 123456789")
        return
    async with SessionLocal() as s:
        u = await s.get(User, int(arg))
        if not u or u.role == "owner":
            await m.answer("Bunday xodim topilmadi.")
            return
        u.active = False
        await s.commit()
    await m.answer("Xodim o'chirildi. U endi dasturga kira olmaydi.")


@dp.message(Command("xodimlar"))
async def list_staff(m: Message):
    if not await _is_owner(m.from_user.id):
        return
    async with SessionLocal() as s:
        users = (await s.execute(select(User).order_by(User.role, User.name))).scalars().all()
    if not users:
        await m.answer("Hozircha hech kim yo'q.")
        return
    lines = [
        f"{'👑' if u.role == 'owner' else '•'} {u.name} — {u.tg_id}{'' if u.active else ' (o‘chirilgan)'}"
        for u in users
    ]
    await m.answer("\n".join(lines))


@dp.message(F.text)
async def fallback(m: Message):
    await m.answer("Dasturni ochish uchun /start yozing.")


async def setup_menu(bot: Bot) -> None:
    if config.WEBAPP_URL:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="Ochish", web_app=WebAppInfo(url=config.WEBAPP_URL))
        )
