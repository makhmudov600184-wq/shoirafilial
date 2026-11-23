from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from . import config, services
from .auth import current_user, owner_only
from .db import Category, Entry, Product, Setting, StockMove, User, get_session
from .services import BusinessError, to_local

router = APIRouter(prefix="/api/ombor")
MAX_QTY = 1_000_000


# ---------- sozlama ----------
async def auto_kassa(s: AsyncSession) -> bool:
    row = await s.get(Setting, "auto_kassa")
    return bool(row and row.value == "1")


async def set_auto_kassa(s: AsyncSession, on: bool) -> None:
    row = await s.get(Setting, "auto_kassa")
    if row:
        row.value = "1" if on else "0"
    else:
        s.add(Setting(key="auto_kassa", value="1" if on else "0"))
    await s.commit()


# ---------- xizmatlar ----------
async def stock_map(s: AsyncSession, branch_id: int) -> dict[int, int]:
    q = (
        select(StockMove.product_id, func.sum(StockMove.qty))
        .where(StockMove.branch_id == branch_id, StockMove.voided.is_(False))
        .group_by(StockMove.product_id)
    )
    return {pid: int(total or 0) for pid, total in (await s.execute(q)).all()}


def move_dict(m: StockMove, products: dict[int, Product], names: dict[int, str]) -> dict:
    p = products.get(m.product_id)
    return {
        "id": m.id,
        "product_id": m.product_id,
        "product": p.name if p else "?",
        "unit": p.unit if p else "",
        "kind": m.kind,
        "reason": m.reason,
        "qty": m.qty,
        "cost": m.cost,
        "note": m.note,
        "time": to_local(m.created_at).strftime("%d.%m %H:%M"),
        "by": names.get(m.created_by, ""),
        "voided": m.voided,
        "linked": m.entry_id is not None,
    }


async def add_move(
    s: AsyncSession,
    user: User,
    branch_id: int,
    product_id: int,
    kind: str,
    reason: str,
    qty: int,
    cost: int | None,
    method: str | None,
    note: str,
) -> tuple[StockMove, bool]:
    p = await s.get(Product, product_id)
    if not p or not p.active:
        raise BusinessError("Tovar topilmadi", 404)
    if kind not in ("kirim", "chiqim"):
        raise BusinessError("Turi noto'g'ri")
    if reason not in (config.IN_REASONS if kind == "kirim" else config.OUT_REASONS):
        raise BusinessError("Sabab noto'g'ri")
    if not isinstance(qty, int) or qty <= 0 or qty > MAX_QTY:
        raise BusinessError("Soni noto'g'ri")
    if cost is not None and (not isinstance(cost, int) or cost < 0 or cost > services.MAX_AMOUNT):
        raise BusinessError("Narx noto'g'ri")
    have = (await stock_map(s, branch_id)).get(product_id, 0)
    if kind == "chiqim" and qty > have:
        raise BusinessError(f"Omborda yetarli emas. Qoldiq: {have} {p.unit}")

    entry = None
    linked = False
    if kind == "kirim" and reason == "Xarid" and cost and await auto_kassa(s):
        m = method or "Naqd"
        if m not in config.METHODS:
            raise BusinessError("To'lov usuli noto'g'ri")
        day = await services.open_day_of(s, branch_id)
        if not day:
            raise BusinessError("Narx kassaga yoziladi, avval kunni oching")
        entry = Entry(
            branch_id=branch_id,
            day_id=day.id,
            kind="chiqim",
            method=m,
            amount=cost,
            note=f"Xarid: {p.name} x{qty}"[:200],
            created_by=user.tg_id,
        )
        s.add(entry)
        await s.flush()
        linked = True

    move = StockMove(
        branch_id=branch_id,
        product_id=product_id,
        kind=kind,
        reason=reason,
        qty=qty if kind == "kirim" else -qty,
        cost=cost if kind == "kirim" else None,
        note=(note or "").strip()[:200],
        entry_id=entry.id if entry else None,
        created_by=user.tg_id,
    )
    s.add(move)
    await s.commit()
    return move, linked


async def count_stock(s: AsyncSession, user: User, branch_id: int, product_id: int, counted: int) -> StockMove | None:
    p = await s.get(Product, product_id)
    if not p or not p.active:
        raise BusinessError("Tovar topilmadi", 404)
    if not isinstance(counted, int) or counted < 0 or counted > MAX_QTY:
        raise BusinessError("Soni noto'g'ri")
    have = (await stock_map(s, branch_id)).get(product_id, 0)
    diff = counted - have
    if diff == 0:
        return None
    move = StockMove(
        branch_id=branch_id,
        product_id=product_id,
        kind="sanash",
        reason="Sanash",
        qty=diff,
        note=f"Tizimda {have}, sanaldi {counted}",
        created_by=user.tg_id,
    )
    s.add(move)
    await s.commit()
    return move


async def void_move(s: AsyncSession, move_id: int) -> StockMove:
    m = await s.get(StockMove, move_id)
    if not m:
        raise BusinessError("Yozuv topilmadi", 404)
    if m.voided:
        raise BusinessError("Yozuv allaqachon bekor qilingan")
    if m.qty > 0:
        have = (await stock_map(s, m.branch_id)).get(m.product_id, 0)
        if have - m.qty < 0:
            raise BusinessError("Bu kirimni bekor qilib bo'lmaydi: tovar allaqachon ishlatilgan")
    if m.entry_id:
        e = await s.get(Entry, m.entry_id)
        if e and not e.voided:
            from .db import Day

            day = await s.get(Day, e.day_id)
            if day.status != "open":
                raise BusinessError("Kassa kuni yopilgan. Avval kunni qayta oching")
            e.voided = True
            e.voided_by = m.created_by
            e.void_reason = "Ombor kirimi bekor qilindi"
    m.voided = True
    await s.commit()
    return m


# ---------- API ----------
class ProductIn(BaseModel):
    category_id: int
    name: str
    unit: str = "dona"
    min_stock: int = 0


class ProductPatch(BaseModel):
    min_stock: int | None = None
    active: bool | None = None


class CategoryIn(BaseModel):
    name: str


class MoveIn(BaseModel):
    product_id: int
    kind: str
    reason: str
    qty: int
    cost: int | None = None
    method: str | None = None
    note: str = ""


class CountIn(BaseModel):
    product_id: int
    counted: int


class SettingsIn(BaseModel):
    auto_kassa: bool


def _branch_id(user: User, branch_id: int | None) -> int:
    return branch_id if (user.role == "owner" and branch_id) else user.branch_id


@router.get("")
async def overview(branch_id: int | None = None, user: User = Depends(current_user), s: AsyncSession = Depends(get_session)):
    bid = _branch_id(user, branch_id)
    cats = list((await s.execute(select(Category).order_by(Category.sort, Category.id))).scalars())
    prods = list(
        (await s.execute(select(Product).where(Product.active.is_(True)).order_by(Product.name))).scalars()
    )
    stock = await stock_map(s, bid)
    by_cat: dict[int, list] = {c.id: [] for c in cats}
    low = []
    for p in prods:
        qty = stock.get(p.id, 0)
        item = {"id": p.id, "name": p.name, "unit": p.unit, "min_stock": p.min_stock, "stock": qty, "low": qty <= p.min_stock and p.min_stock > 0}
        by_cat.setdefault(p.category_id, []).append(item)
        if item["low"]:
            low.append({**item, "category_id": p.category_id})
    return {
        "categories": [{"id": c.id, "name": c.name, "products": by_cat.get(c.id, [])} for c in cats],
        "low": low,
        "auto_kassa": await auto_kassa(s),
        "units": config.UNITS,
        "in_reasons": config.IN_REASONS,
        "out_reasons": config.OUT_REASONS,
    }


@router.get("/moves")
async def moves(
    product_id: int | None = None,
    limit: int = 40,
    branch_id: int | None = None,
    user: User = Depends(current_user),
    s: AsyncSession = Depends(get_session),
):
    bid = _branch_id(user, branch_id)
    q = select(StockMove).where(StockMove.branch_id == bid)
    if product_id:
        q = q.where(StockMove.product_id == product_id)
    q = q.order_by(StockMove.id.desc()).limit(max(1, min(limit, 200)))
    rows = list((await s.execute(q)).scalars())
    products = {p.id: p for p in (await s.execute(select(Product))).scalars()}
    names = await services.user_names(s, {m.created_by for m in rows})
    return [move_dict(m, products, names) for m in rows]


@router.post("/products")
async def add_product(body: ProductIn, user: User = Depends(current_user), s: AsyncSession = Depends(get_session)):
    name = body.name.strip()[:100]
    if not name:
        raise BusinessError("Tovar nomini yozing")
    if body.unit not in config.UNITS:
        raise BusinessError("O'lchov birligi noto'g'ri")
    if body.min_stock < 0 or body.min_stock > MAX_QTY:
        raise BusinessError("Minimal qoldiq noto'g'ri")
    if not await s.get(Category, body.category_id):
        raise BusinessError("Tur topilmadi", 404)
    dup = (
        await s.execute(
            select(Product).where(
                Product.category_id == body.category_id, func.lower(Product.name) == name.lower(), Product.active.is_(True)
            )
        )
    ).scalar_one_or_none()
    if dup:
        raise BusinessError("Bu tovar allaqachon bor")
    p = Product(category_id=body.category_id, name=name, unit=body.unit, min_stock=body.min_stock)
    s.add(p)
    await s.commit()
    return {"id": p.id}


@router.post("/products/{pid}")
async def patch_product(pid: int, body: ProductPatch, user: User = Depends(owner_only), s: AsyncSession = Depends(get_session)):
    p = await s.get(Product, pid)
    if not p:
        raise BusinessError("Tovar topilmadi", 404)
    if body.min_stock is not None:
        if body.min_stock < 0 or body.min_stock > MAX_QTY:
            raise BusinessError("Minimal qoldiq noto'g'ri")
        p.min_stock = body.min_stock
    if body.active is not None:
        p.active = body.active
    await s.commit()
    return {"ok": True}


@router.post("/categories")
async def add_category(body: CategoryIn, user: User = Depends(owner_only), s: AsyncSession = Depends(get_session)):
    name = body.name.strip()[:60]
    if not name:
        raise BusinessError("Tur nomini yozing")
    last = (await s.execute(select(func.max(Category.sort)))).scalar() or 0
    c = Category(name=name, sort=last + 1)
    s.add(c)
    await s.commit()
    return {"id": c.id}


@router.post("/moves")
async def create_move(
    body: MoveIn, branch_id: int | None = None, user: User = Depends(current_user), s: AsyncSession = Depends(get_session)
):
    bid = _branch_id(user, branch_id)
    m, linked = await add_move(s, user, bid, body.product_id, body.kind, body.reason, body.qty, body.cost, body.method, body.note)
    stock = (await stock_map(s, bid)).get(m.product_id, 0)
    return {"id": m.id, "stock": stock, "linked": linked}


@router.post("/moves/{move_id}/void")
async def void(move_id: int, user: User = Depends(owner_only), s: AsyncSession = Depends(get_session)):
    m = await void_move(s, move_id)
    return {"id": m.id}


@router.post("/count")
async def count(
    body: CountIn, branch_id: int | None = None, user: User = Depends(current_user), s: AsyncSession = Depends(get_session)
):
    bid = _branch_id(user, branch_id)
    m = await count_stock(s, user, bid, body.product_id, body.counted)
    return {"changed": m is not None, "stock": (await stock_map(s, bid)).get(body.product_id, 0)}


@router.post("/settings")
async def settings(body: SettingsIn, user: User = Depends(owner_only), s: AsyncSession = Depends(get_session)):
    await set_auto_kassa(s, body.auto_kassa)
    return {"auto_kassa": body.auto_kassa}
