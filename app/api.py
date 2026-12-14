from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import config, notify, services
from .auth import current_user, owner_only
from .db import Branch, Day, User, get_session
from .exporter import build_xlsx

router = APIRouter(prefix="/api")


class EntryIn(BaseModel):
    kind: str
    method: str
    amount: int
    note: str = ""


class CloseIn(BaseModel):
    actual_cash: int
    diff_note: str = ""


class VoidIn(BaseModel):
    reason: str = ""


class ExportIn(BaseModel):
    start: date
    end: date
    branch_id: int | None = None


async def resolve_branch(s: AsyncSession, user: User, branch_id: int | None) -> Branch:
    bid = user.branch_id
    if user.role == "owner" and branch_id:
        bid = branch_id
    branch = await s.get(Branch, bid)
    if not branch:
        raise HTTPException(404, "Filial topilmadi")
    return branch


@router.get("/me")
async def me(user: User = Depends(current_user), s: AsyncSession = Depends(get_session)):
    branch = await s.get(Branch, user.branch_id)
    out = {
        "id": user.tg_id,
        "name": user.name,
        "role": user.role,
        "branch": {"id": branch.id, "name": branch.name},
        "methods": config.METHODS,
    }
    if user.role == "owner":
        out["branches"] = [{"id": b.id, "name": b.name} for b in await services.branches(s)]
    return out


@router.get("/today")
async def today(
    branch_id: int | None = None,
    user: User = Depends(current_user),
    s: AsyncSession = Depends(get_session),
):
    branch = await resolve_branch(s, user, branch_id)
    day = await services.open_day_of(s, branch.id)
    out = {
        "branch": {"id": branch.id, "name": branch.name},
        "today": services.today_local().isoformat(),
        "day": None,
        "entries": [],
        "closed_today": None,
        "stale": False,
    }
    if day:
        entries = await services.entries_of_day(s, day.id)
        names = await services.user_names(s, {e.created_by for e in entries})
        out["day"] = services.day_dict(day, services.totals(entries))
        out["entries"] = [services.entry_dict(e, names) for e in entries]
        # Ish kuni soatga bog'liq emas: yopilmaguncha ochiq turadi (00:00 dan o'tsa ham)
    else:
        q = select(Day).where(Day.branch_id == branch.id, Day.status == "closed").order_by(Day.id.desc()).limit(1)
        closed = (await s.execute(q)).scalar_one_or_none()
        if closed and not (
            closed.date == services.today_local()
            or (closed.closed_at and services.to_local(closed.closed_at).date() == services.today_local())
        ):
            closed = None
        if closed:
            entries = await services.entries_of_day(s, closed.id)
            out["closed_today"] = services.day_dict(closed, services.totals(entries))
    return out


@router.post("/day/open")
async def open_day(
    branch_id: int | None = None,
    user: User = Depends(current_user),
    s: AsyncSession = Depends(get_session),
):
    branch = await resolve_branch(s, user, branch_id)
    day = await services.open_day(s, user, branch.id)
    return services.day_dict(day)


@router.post("/entries")
async def add_entry(
    body: EntryIn,
    branch_id: int | None = None,
    user: User = Depends(current_user),
    s: AsyncSession = Depends(get_session),
):
    branch = await resolve_branch(s, user, branch_id)
    e = await services.create_entry(s, user, branch.id, body.kind, body.method, body.amount, body.note)
    return services.entry_dict(e, {user.tg_id: user.name})


@router.post("/entries/{entry_id}/void")
async def void_entry(
    entry_id: int,
    body: VoidIn,
    user: User = Depends(owner_only),
    s: AsyncSession = Depends(get_session),
):
    e = await services.void_entry(s, user, entry_id, body.reason)
    return services.entry_dict(e, {})


@router.post("/day/close")
async def close_day(
    body: CloseIn,
    branch_id: int | None = None,
    user: User = Depends(current_user),
    s: AsyncSession = Depends(get_session),
):
    branch = await resolve_branch(s, user, branch_id)
    day = await services.close_day(s, user, branch.id, body.actual_cash, body.diff_note)
    t = services.totals(await services.entries_of_day(s, day.id))
    await notify.to_owners(s, services.day_summary_text(branch.name, day, t, user.name))
    return services.day_dict(day, t)


@router.post("/day/{day_id}/reopen")
async def reopen(day_id: int, user: User = Depends(owner_only), s: AsyncSession = Depends(get_session)):
    day = await services.reopen_day(s, day_id)
    return services.day_dict(day)


@router.get("/days")
async def days(
    branch_id: int | None = None,
    limit: int = 30,
    user: User = Depends(current_user),
    s: AsyncSession = Depends(get_session),
):
    branch = await resolve_branch(s, user, branch_id)
    limit = max(1, min(limit, 90))
    q = select(Day).where(Day.branch_id == branch.id).order_by(Day.date.desc(), Day.id.desc()).limit(limit)
    out = []
    for d in (await s.execute(q)).scalars():
        out.append(services.day_dict(d, services.totals(await services.entries_of_day(s, d.id))))
    return out


@router.get("/days/{day_id}")
async def day_detail(day_id: int, user: User = Depends(current_user), s: AsyncSession = Depends(get_session)):
    d = await s.get(Day, day_id)
    if not d or (user.role != "owner" and d.branch_id != user.branch_id):
        raise HTTPException(404, "Kun topilmadi")
    entries = await services.entries_of_day(s, d.id)
    names = await services.user_names(s, {e.created_by for e in entries})
    out = services.day_dict(d, services.totals(entries))
    out["entries"] = [services.entry_dict(e, names) for e in entries]
    return out


def _range(period: str) -> tuple[date, date]:
    end = services.today_local()
    if period == "day":
        return end, end
    if period == "month":
        return end.replace(day=1), end
    return end - timedelta(days=6), end


@router.get("/report")
async def report(
    period: str = "7d",
    branch_id: int | None = None,
    user: User = Depends(owner_only),
    s: AsyncSession = Depends(get_session),
):
    branch = await resolve_branch(s, user, branch_id)
    start, end = _range(period)
    out = await services.report(s, branch.id, start, end)
    out["branch"] = {"id": branch.id, "name": branch.name}
    out["period"] = period
    return out


@router.post("/export")
async def export(body: ExportIn, user: User = Depends(owner_only), s: AsyncSession = Depends(get_session)):
    if body.end < body.start or (body.end - body.start).days > 366:
        raise HTTPException(400, "Sana oralig'i noto'g'ri")
    branch = await resolve_branch(s, user, body.branch_id)
    data = await build_xlsx(s, branch.id, body.start, body.end)
    name = f"hisobot_{body.start.isoformat()}_{body.end.isoformat()}.xlsx"
    sent = await notify.document(user.tg_id, name, data, f"{branch.name}: {body.start:%d.%m.%Y} – {body.end:%d.%m.%Y}")
    if not sent:
        raise HTTPException(502, "Faylni Telegram'ga yuborib bo'lmadi")
    return {"ok": True}
