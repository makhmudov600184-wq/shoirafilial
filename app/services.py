from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import config
from .db import Branch, Day, Entry, User, utcnow

MAX_AMOUNT = 1_000_000_000


class BusinessError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def today_local() -> date:
    return datetime.now(config.TZ).date()


def to_local(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(config.TZ)


def totals(entries: list[Entry]) -> dict:
    kirim = chiqim = 0
    by_in = {m: 0 for m in config.METHODS}
    by_out = {m: 0 for m in config.METHODS}
    count = 0
    for e in entries:
        if e.voided:
            continue
        count += 1
        if e.kind == "kirim":
            kirim += e.amount
            by_in[e.method] += e.amount
        else:
            chiqim += e.amount
            by_out[e.method] += e.amount
    return {
        "kirim": kirim,
        "chiqim": chiqim,
        "net": kirim - chiqim,
        "by_method_in": by_in,
        "by_method_out": by_out,
        "expected_cash": by_in["Naqd"] - by_out["Naqd"],
        "count": count,
    }


async def entries_of_day(s: AsyncSession, day_id: int) -> list[Entry]:
    q = select(Entry).where(Entry.day_id == day_id).order_by(Entry.created_at.desc(), Entry.id.desc())
    return list((await s.execute(q)).scalars())


async def user_names(s: AsyncSession, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = (await s.execute(select(User).where(User.tg_id.in_(ids)))).scalars()
    return {u.tg_id: u.name for u in rows}


def day_dict(d: Day, t: dict | None = None) -> dict:
    out = {
        "id": d.id,
        "branch_id": d.branch_id,
        "date": d.date.isoformat(),
        "status": d.status,
        "opened_at": to_local(d.opened_at).strftime("%H:%M"),
        "closed_at": to_local(d.closed_at).strftime("%H:%M") if d.closed_at else None,
        "expected_cash": d.expected_cash,
        "actual_cash": d.actual_cash,
        "diff": d.diff,
        "diff_note": d.diff_note,
    }
    if t is not None:
        out["totals"] = t
    return out


def entry_dict(e: Entry, names: dict[int, str]) -> dict:
    return {
        "id": e.id,
        "kind": e.kind,
        "method": e.method,
        "amount": e.amount,
        "note": e.note,
        "time": to_local(e.created_at).strftime("%H:%M"),
        "by": names.get(e.created_by, ""),
        "voided": e.voided,
        "void_reason": e.void_reason,
    }


async def open_day_of(s: AsyncSession, branch_id: int) -> Day | None:
    q = select(Day).where(Day.branch_id == branch_id, Day.status == "open").order_by(Day.id.desc()).limit(1)
    return (await s.execute(q)).scalar_one_or_none()


async def open_day(s: AsyncSession, user: User, branch_id: int) -> Day:
    current = await open_day_of(s, branch_id)
    if current:
        if current.date == today_local():
            raise BusinessError("Bugungi kun allaqachon ochiq")
        raise BusinessError(
            f"Avval {current.date.strftime('%d.%m.%Y')} kunini yoping, so'ng yangi kun oching"
        )
    already = (
        await s.execute(select(Day).where(Day.branch_id == branch_id, Day.date == today_local()).limit(1))
    ).scalar_one_or_none()
    if already:
        raise BusinessError("Bugungi kun yopilgan. Qayta ochish uchun egaga murojaat qiling")
    day = Day(branch_id=branch_id, date=today_local(), opened_by=user.tg_id)
    s.add(day)
    await s.commit()
    return day


async def create_entry(
    s: AsyncSession, user: User, branch_id: int, kind: str, method: str, amount: int, note: str
) -> Entry:
    if kind not in config.KINDS:
        raise BusinessError("Turi noto'g'ri")
    if method not in config.METHODS:
        raise BusinessError("To'lov usuli noto'g'ri")
    if not isinstance(amount, int) or amount <= 0 or amount > MAX_AMOUNT:
        raise BusinessError("Summa noto'g'ri")
    day = await open_day_of(s, branch_id)
    if not day:
        raise BusinessError("Avval kunni oching")
    e = Entry(
        branch_id=branch_id,
        day_id=day.id,
        kind=kind,
        method=method,
        amount=amount,
        note=(note or "").strip()[:200],
        created_by=user.tg_id,
    )
    s.add(e)
    await s.commit()
    return e


async def void_entry(s: AsyncSession, user: User, entry_id: int, reason: str) -> Entry:
    e = await s.get(Entry, entry_id)
    if not e:
        raise BusinessError("Yozuv topilmadi", 404)
    if e.voided:
        raise BusinessError("Yozuv allaqachon bekor qilingan")
    day = await s.get(Day, e.day_id)
    if day.status != "open":
        raise BusinessError("Kun yopilgan. Avval kunni qayta oching")
    e.voided = True
    e.voided_by = user.tg_id
    e.void_reason = (reason or "").strip()[:200]
    await s.commit()
    return e


async def close_day(s: AsyncSession, user: User, branch_id: int, actual_cash: int, diff_note: str) -> Day:
    day = await open_day_of(s, branch_id)
    if not day:
        raise BusinessError("Ochiq kun yo'q")
    if not isinstance(actual_cash, int) or actual_cash < 0 or actual_cash > MAX_AMOUNT:
        raise BusinessError("Kassadagi summa noto'g'ri")
    t = totals(await entries_of_day(s, day.id))
    diff = actual_cash - t["expected_cash"]
    note = (diff_note or "").strip()[:300]
    if diff != 0 and not note:
        raise BusinessError("Farq bor. Sababini yozing")
    day.status = "closed"
    day.closed_at = utcnow()
    day.closed_by = user.tg_id
    day.expected_cash = t["expected_cash"]
    day.actual_cash = actual_cash
    day.diff = diff
    day.diff_note = note or None
    await s.commit()
    return day


async def reopen_day(s: AsyncSession, day_id: int) -> Day:
    day = await s.get(Day, day_id)
    if not day:
        raise BusinessError("Kun topilmadi", 404)
    if day.status != "closed":
        raise BusinessError("Kun ochiq")
    if await open_day_of(s, day.branch_id):
        raise BusinessError("Boshqa kun ochiq turibdi. Avval uni yoping")
    day.status = "open"
    day.closed_at = day.closed_by = None
    day.expected_cash = day.actual_cash = day.diff = None
    day.diff_note = None
    await s.commit()
    return day


async def report(s: AsyncSession, branch_id: int, start: date, end: date) -> dict:
    days = list(
        (
            await s.execute(
                select(Day)
                .where(Day.branch_id == branch_id, Day.date >= start, Day.date <= end)
                .order_by(Day.date.desc())
            )
        ).scalars()
    )
    by_day: dict[int, list[Entry]] = defaultdict(list)
    if days:
        rows = (await s.execute(select(Entry).where(Entry.day_id.in_([d.id for d in days])))).scalars()
        for e in rows:
            by_day[e.day_id].append(e)
    series_map: dict[date, dict] = {}
    for d in days:
        t = totals(by_day[d.id])
        series_map[d.date] = {"kirim": t["kirim"], "chiqim": t["chiqim"]}
    series = []
    cur = start
    while cur <= end:
        v = series_map.get(cur, {"kirim": 0, "chiqim": 0})
        series.append({"date": cur.isoformat(), **v})
        cur += timedelta(days=1)
    all_entries = [e for d in days for e in by_day[d.id]]
    t_all = totals(all_entries)
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "totals": t_all,
        "series": series,
        "days": [day_dict(d, totals(by_day[d.id])) for d in days],
    }


def money(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def day_summary_text(branch_name: str, day: Day, t: dict, closer: str) -> str:
    lines = [
        f"✅ {branch_name}: {day.date.strftime('%d.%m.%Y')} kuni yopildi",
        "",
        f"Kirim: {money(t['kirim'])}",
        f"Chiqim: {money(t['chiqim'])}",
        f"Sof natija: {money(t['net'])}",
        "",
    ]
    for m in config.METHODS:
        if t["by_method_in"][m]:
            lines.append(f"{m}: +{money(t['by_method_in'][m])}")
    lines += [
        "",
        f"Kassada bo'lishi kerak: {money(day.expected_cash)}",
        f"Haqiqiy naqd: {money(day.actual_cash)}",
    ]
    if day.diff == 0:
        lines.append("Farq yo'q ✔️")
    else:
        sign = "+" if day.diff > 0 else "−"
        lines.append(f"⚠️ Farq: {sign}{money(abs(day.diff))}")
        if day.diff_note:
            lines.append(f"Sabab: {day.diff_note}")
    lines.append(f"Yopdi: {closer}")
    return "\n".join(lines)


async def branches(s: AsyncSession) -> list[Branch]:
    return list((await s.execute(select(Branch).order_by(Branch.id))).scalars())
