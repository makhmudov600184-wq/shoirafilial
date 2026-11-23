from .test_flow import H, client  # noqa: F401


def setup_product(client, name="Qizil atirgul", unit="dona", min_stock=10):
    ov = client.get("/api/ombor", headers=H(222)).json()
    names = [c["name"] for c in ov["categories"]]
    assert names[0] == "Tabiiy gullar" and "Sharlar" in names
    cat = ov["categories"][0]["id"]
    r = client.post("/api/ombor/products", headers=H(222), json={"category_id": cat, "name": name, "unit": unit, "min_stock": min_stock})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def move(client, pid, kind, reason, qty, uid=222, **kw):
    return client.post("/api/ombor/moves", headers=H(uid), json={"product_id": pid, "kind": kind, "reason": reason, "qty": qty, **kw})


def stock_of(client, pid):
    ov = client.get("/api/ombor", headers=H(222)).json()
    for c in ov["categories"]:
        for p in c["products"]:
            if p["id"] == pid:
                return p
    raise AssertionError("tovar yo'q")


def test_stock_flow(client):
    pid = setup_product(client)
    # takror tovar
    cat = client.get("/api/ombor", headers=H(222)).json()["categories"][0]["id"]
    assert client.post("/api/ombor/products", headers=H(222), json={"category_id": cat, "name": "qizil ATIRGUL"}).status_code == 400

    assert move(client, pid, "kirim", "Xarid", 50).json()["stock"] == 50
    assert move(client, pid, "chiqim", "Sotuv", 20).status_code == 200
    r = move(client, pid, "chiqim", "Brak / sinish", 31)
    assert r.status_code == 400 and "Qoldiq: 30" in r.json()["detail"]
    assert move(client, pid, "chiqim", "Noma'lum", 1).status_code == 400
    assert move(client, pid, "kirim", "Xarid", 0).status_code == 400
    assert stock_of(client, pid)["stock"] == 30

    # past qoldiq
    move(client, pid, "chiqim", "Muddati o'tdi", 25)
    p = stock_of(client, pid)
    assert p["stock"] == 5 and p["low"] is True
    ov = client.get("/api/ombor", headers=H(222)).json()
    assert [x["id"] for x in ov["low"]] == [pid]

    # sanash
    r = client.post("/api/ombor/count", headers=H(222), json={"product_id": pid, "counted": 8})
    assert r.json() == {"changed": True, "stock": 8}
    r = client.post("/api/ombor/count", headers=H(222), json={"product_id": pid, "counted": 8})
    assert r.json()["changed"] is False

    # tarix
    hist = client.get("/api/ombor/moves", headers=H(222), params={"product_id": pid}).json()
    assert hist[0]["kind"] == "sanash" and hist[0]["by"] == "Dilnoza"


def test_void_and_permissions(client):
    pid = setup_product(client)
    mid = move(client, pid, "kirim", "Xarid", 10).json()["id"]
    use = move(client, pid, "chiqim", "Sotuv", 4).json()["id"]
    assert client.post(f"/api/ombor/moves/{mid}/void", headers=H(222)).status_code == 403
    # ishlatilgan kirimni bekor qilib bo'lmaydi
    assert client.post(f"/api/ombor/moves/{mid}/void", headers=H(111)).status_code == 400
    assert client.post(f"/api/ombor/moves/{use}/void", headers=H(111)).status_code == 200
    assert stock_of(client, pid)["stock"] == 10
    assert client.post(f"/api/ombor/moves/{mid}/void", headers=H(111)).status_code == 200
    assert stock_of(client, pid)["stock"] == 0
    # faqat ega sozlaydi
    assert client.post("/api/ombor/settings", headers=H(222), json={"auto_kassa": True}).status_code == 403
    assert client.post("/api/ombor/categories", headers=H(222), json={"name": "Yangi"}).status_code == 403
    assert client.post("/api/ombor/categories", headers=H(111), json={"name": "Yangi"}).status_code == 200
    assert client.post(f"/api/ombor/products/{pid}", headers=H(111), json={"active": False}).status_code == 200
    assert move(client, pid, "kirim", "Xarid", 1).status_code == 404


def test_auto_kassa_variants(client):
    pid = setup_product(client)
    h = H(222)
    # B varianti (o'chiq): narx kassaga tushmaydi
    client.post("/api/day/open", headers=h)
    r = move(client, pid, "kirim", "Xarid", 10, cost=200000, method="Naqd").json()
    assert r["linked"] is False
    assert client.get("/api/today", headers=h).json()["day"]["totals"]["chiqim"] == 0

    # A varianti (yoqiq): narx kassaga chiqim bo'lib tushadi
    assert client.post("/api/ombor/settings", headers=H(111), json={"auto_kassa": True}).status_code == 200
    r = move(client, pid, "kirim", "Xarid", 5, cost=90000, method="Naqd").json()
    assert r["linked"] is True
    t = client.get("/api/today", headers=h).json()
    assert t["day"]["totals"]["chiqim"] == 90000 and t["day"]["totals"]["expected_cash"] == -90000
    assert "Xarid: Qizil atirgul" in t["entries"][0]["note"]

    # narxsiz kirim kassaga tegmaydi
    assert move(client, pid, "kirim", "Xarid", 1).json()["linked"] is False

    # kirimni bekor qilsak kassa yozuvi ham bekor bo'ladi
    assert client.post(f"/api/ombor/moves/{r['id']}/void", headers=H(111)).status_code == 200
    assert client.get("/api/today", headers=h).json()["day"]["totals"]["chiqim"] == 0

    # kun ochiq bo'lmasa, narxli xarid yozilmaydi va ombor ham o'zgarmaydi
    client.post("/api/day/close", headers=h, json={"actual_cash": 0})
    before = stock_of(client, pid)["stock"]
    r = move(client, pid, "kirim", "Xarid", 3, cost=1000)
    assert r.status_code == 400
    assert stock_of(client, pid)["stock"] == before
