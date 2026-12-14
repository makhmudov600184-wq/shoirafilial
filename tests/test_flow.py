import hashlib
import hmac
import json
import os
import time
from urllib.parse import urlencode

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test.db"
os.environ["BOT_TOKEN"] = "123456:TEST"
os.environ["RUN_BOT"] = "0"
os.environ["OWNER_IDS"] = "111"

import pytest
from fastapi.testclient import TestClient

from app import config, notify
from app.db import Base, SessionLocal, User, engine
from app.main import app

TOKEN = "123456:TEST"


def init_data(user_id: int, name: str = "Test", auth_date: int | None = None, token: str = TOKEN) -> str:
    fields = {
        "auth_date": str(auth_date or int(time.time())),
        "query_id": "AAA",
        "user": json.dumps({"id": user_id, "first_name": name}),
    }
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def H(uid: int, **kw):
    return {"X-Init-Data": init_data(uid, **kw)}


class FakeBot:
    def __init__(self):
        self.messages = []
        self.docs = []

    async def send_message(self, chat_id, text):
        self.messages.append((chat_id, text))

    async def send_document(self, chat_id, doc, caption=""):
        self.docs.append((chat_id, doc.filename, caption))


@pytest.fixture()
def client():
    import asyncio

    async def reset():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        from app.db import init_db

        await init_db()
        async with SessionLocal() as s:
            s.add(User(tg_id=222, name="Dilnoza", role="staff", branch_id=1))
            s.add(User(tg_id=333, name="Ketgan", role="staff", branch_id=1, active=False))
            await s.commit()

    asyncio.run(reset())
    notify.bot = FakeBot()
    with TestClient(app) as c:
        yield c


def test_auth_rules(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers=H(222, token="999:OTHER")).status_code == 401
    assert client.get("/api/me", headers=H(222, auth_date=int(time.time()) - 90000)).status_code == 401
    r = client.get("/api/me", headers=H(999))
    assert r.status_code == 403 and "999" in r.json()["detail"]
    assert client.get("/api/me", headers=H(333)).status_code == 403
    me = client.get("/api/me", headers=H(222)).json()
    assert me["role"] == "staff" and me["name"] == "Dilnoza"
    owner = client.get("/api/me", headers=H(111, name="Otabek")).json()
    assert owner["role"] == "owner" and owner["branches"]


def test_full_day_flow(client):
    h = H(222)
    t = client.get("/api/today", headers=h).json()
    assert t["day"] is None
    # kun ochilmasdan yozuv qo'shib bo'lmaydi
    r = client.post("/api/entries", headers=h, json={"kind": "kirim", "method": "Naqd", "amount": 1000})
    assert r.status_code == 400
    assert client.post("/api/day/open", headers=h).status_code == 200
    assert client.post("/api/day/open", headers=h).status_code == 400

    def add(kind, method, amount, note=""):
        r = client.post("/api/entries", headers=h, json={"kind": kind, "method": method, "amount": amount, "note": note})
        assert r.status_code == 200, r.text
        return r.json()

    add("kirim", "Naqd", 450000, "Buket")
    add("kirim", "Naqd", 710000)
    add("kirim", "Click", 380000)
    add("chiqim", "Naqd", 60000, "Yetkazish")
    bad = client.post("/api/entries", headers=h, json={"kind": "kirim", "method": "Bitcoin", "amount": 5})
    assert bad.status_code == 400
    assert client.post("/api/entries", headers=h, json={"kind": "kirim", "method": "Naqd", "amount": -5}).status_code == 400

    t = client.get("/api/today", headers=h).json()
    tt = t["day"]["totals"]
    assert tt["kirim"] == 1540000 and tt["chiqim"] == 60000
    assert tt["expected_cash"] == 1100000 and tt["by_method_in"]["Click"] == 380000
    assert len(t["entries"]) == 4 and t["entries"][0]["by"] == "Dilnoza"

    # xodim bekor qila olmaydi, ega mumkin
    eid = t["entries"][0]["id"]
    assert client.post(f"/api/entries/{eid}/void", headers=h, json={"reason": "x"}).status_code == 403
    assert client.post(f"/api/entries/{eid}/void", headers=H(111), json={"reason": "xato"}).status_code == 200
    tt = client.get("/api/today", headers=h).json()["day"]["totals"]
    assert tt["chiqim"] == 0 and tt["expected_cash"] == 1160000

    # farq bo'lsa sabab majburiy
    r = client.post("/api/day/close", headers=h, json={"actual_cash": 1140000})
    assert r.status_code == 400
    assert notify.bot.messages == []
    r = client.post("/api/day/close", headers=h, json={"actual_cash": 1140000, "diff_note": "Qaytim xato"})
    assert r.status_code == 200 and r.json()["diff"] == -20000
    assert len(notify.bot.messages) == 1
    chat_id, text = notify.bot.messages[0]
    assert chat_id == 111 and "Farq: −20 000" in text and "Qaytim xato" in text

    # yopilgan kun: yozuv qo'shib bo'lmaydi, qayta ochish faqat ega
    assert client.post("/api/entries", headers=h, json={"kind": "kirim", "method": "Naqd", "amount": 1}).status_code == 400
    t = client.get("/api/today", headers=h).json()
    assert t["day"] is None and t["closed_today"]["diff"] == -20000
    assert client.post("/api/day/open", headers=h).status_code == 400
    day_id = t["closed_today"]["id"]
    assert client.post(f"/api/day/{day_id}/reopen", headers=h).status_code == 403
    assert client.post(f"/api/day/{day_id}/reopen", headers=H(111)).status_code == 200
    assert client.get("/api/today", headers=h).json()["day"]["status"] == "open"

    # farqsiz yopish
    r = client.post("/api/day/close", headers=h, json={"actual_cash": 1160000})
    assert r.status_code == 200 and r.json()["diff"] == 0
    assert "Farq yo'q" in notify.bot.messages[-1][1]


def test_reports_days_export(client):
    h = H(222)
    client.post("/api/day/open", headers=h)
    client.post("/api/entries", headers=h, json={"kind": "kirim", "method": "Karta", "amount": 500000})
    client.post("/api/entries", headers=h, json={"kind": "chiqim", "method": "Naqd", "amount": 100000, "note": "Gul"})
    client.post("/api/day/close", headers=h, json={"actual_cash": 0, "diff_note": "Naqd yo'q"})
    assert client.get("/api/report", headers=h).status_code == 403
    for period, n in (("day", 1), ("7d", 7)):
        r = client.get(f"/api/report?period={period}", headers=H(111)).json()
        assert len(r["series"]) == n
        assert r["totals"]["kirim"] == 500000 and r["totals"]["net"] == 400000
        assert r["days"][0]["diff"] == 100000
    days = client.get("/api/days", headers=h).json()
    assert len(days) == 1 and days[0]["totals"]["kirim"] == 500000
    detail = client.get(f"/api/days/{days[0]['id']}", headers=h).json()
    assert len(detail["entries"]) == 2

    today = client.get("/api/today", headers=h).json()["today"]
    r = client.post("/api/export", headers=H(111), json={"start": today, "end": today})
    assert r.status_code == 200
    assert notify.bot.docs and notify.bot.docs[0][0] == 111 and notify.bot.docs[0][1].endswith(".xlsx")
    assert client.post("/api/export", headers=h, json={"start": today, "end": today}).status_code == 403
    assert client.post("/api/export", headers=H(111), json={"start": today, "end": "2020-01-01"}).status_code == 400


def test_day_survives_midnight(client):
    import asyncio
    from datetime import date, timedelta
    from sqlalchemy import update
    from app.db import Day, SessionLocal
    r = client.post("/api/day/open", headers=H(222))
    assert r.status_code == 200, r.text
    async def back():
        async with SessionLocal() as s:
            await s.execute(update(Day).values(date=date.today() - timedelta(days=2)))
            await s.commit()
    asyncio.run(back())
    t = client.get("/api/today", headers=H(222)).json()
    assert t["day"] and t["stale"] is False
    r = client.post("/api/entries", headers=H(222), json={"kind": "kirim", "method": "Naqd", "amount": 1000, "note": "yarim tundan keyin"})
    assert r.status_code == 200, r.text
    assert client.post("/api/day/open", headers=H(222)).status_code == 400
    r = client.post("/api/day/close", headers=H(222), json={"actual_cash": 1000, "diff_note": ""})
    assert r.status_code == 200, r.text
    t = client.get("/api/today", headers=H(222)).json()
    assert t["day"] is None and t["closed_today"] is not None
