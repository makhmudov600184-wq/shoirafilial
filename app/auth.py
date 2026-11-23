import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import config
from .db import Branch, User, get_session


def validate_init_data(init_data: str, token: str, max_age: int | None = None) -> dict:
    """Telegram Mini App initData imzosini tekshiradi va foydalanuvchini qaytaradi."""
    if max_age is None:
        max_age = config.INIT_DATA_MAX_AGE
    if not init_data or not token:
        raise ValueError("initData bo'sh")
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received = pairs.pop("hash", None)
    if not received:
        raise ValueError("imzo yo'q")
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, received):
        raise ValueError("imzo noto'g'ri")
    if time.time() - int(pairs.get("auth_date", "0")) > max_age:
        raise ValueError("sessiya eskirgan")
    return json.loads(pairs["user"])


async def current_user(
    x_init_data: str = Header(default="", alias="X-Init-Data"),
    session: AsyncSession = Depends(get_session),
) -> User:
    try:
        tg = validate_init_data(x_init_data, config.BOT_TOKEN)
    except (ValueError, KeyError, json.JSONDecodeError):
        raise HTTPException(401, "Telegram orqali kiring")
    tg_id = int(tg["id"])
    user = await session.get(User, tg_id)
    if user is None and tg_id in config.OWNER_IDS:
        branch = (await session.execute(select(Branch).order_by(Branch.id).limit(1))).scalar_one()
        user = User(
            tg_id=tg_id,
            name=tg.get("first_name") or "Ega",
            role="owner",
            branch_id=branch.id,
        )
        session.add(user)
        await session.commit()
    if user is None or not user.active:
        raise HTTPException(403, f"Ruxsat yo'q. Sizning Telegram ID: {tg_id}")
    if user.role != "owner" and tg_id in config.OWNER_IDS:
        user.role = "owner"
        await session.commit()
    return user


async def owner_only(user: User = Depends(current_user)) -> User:
    if user.role != "owner":
        raise HTTPException(403, "Faqat ega uchun")
    return user
