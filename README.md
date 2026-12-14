# Shoira Flower House — filial hisobi (Telegram Mini App)

Kirim-chiqimni Telegram ichida yuritish: kunni ochish → yozuvlar → kunni yopish (kassa tekshiruvi).
Egasi Telegram'da yopilish hisobotini oladi va "Hisobot" bo'limida kunlik/haftalik/oylik natijani ko'radi.

## Railway'ga joylash (qadamma-qadam)

### 1. Bot yaratish
1. Telegram'da **@BotFather** → `/newbot` → nom va username bering.
2. U bergan **tokenni** nusxalab oling. **Tokenni hech kimga (menga ham) yubormang** — faqat Railway'ga qo'yasiz.

### 2. GitHub
1. GitHub'da yangi **private** repo oching (masalan `shoira-filial`).
2. Shu papkadagi hamma fayllarni (`.venv` va `test.db`siz) repoga yuklang.

### 3. Railway
1. railway.app → **New Project → Deploy from GitHub repo** → repongizni tanlang.
2. Loyihada **+ New → Database → PostgreSQL** qo'shing.
3. Ilova servisi → **Variables** bo'limiga:
   - `BOT_TOKEN` = BotFather tokeni
   - `DATABASE_URL` = `${{Postgres.DATABASE_URL}}` (Postgres servisidan reference)
   - `OWNER_IDS` = sizning Telegram ID'ingiz (bilmasangiz, botga `/id` yozing; bir nechta bo'lsa vergul bilan)
   - `BRANCH_NAME` = `Kattaqo'rg'on filiali`
4. Servis → **Settings → Networking → Generate Domain**. Hosil bo'lgan manzilni (https://....up.railway.app) nusxalang.
5. Variables'ga yana qo'shing: `WEBAPP_URL` = shu manzil. Servis qayta ishga tushadi.

### 4. Xodimlarni qo'shish
Xodim botga `/start` yozib, o'z ID'sini ko'radi (yoki `/id`). Siz (egasi) botga yozing:

```
/xodim_qosh 123456789 Malika
/xodimlar
/xodim_ochir 123456789
```

### 5. Foydalanish
Botga `/start` → **Ochish** (yoki chat pastidagi menyu tugmasi).
Har kuni: **Kunni ochish** → kirim/chiqim yozish → **Kunni yopish** (haqiqiy naqd pulni kiritish).

## Qoidalar
- Kutilgan naqd = naqd kirim − naqd chiqim (kun boshidagi kassa qoldig'i hisobga olinmaydi).
- Yopilgan kunni faqat egasi qayta ocha oladi; yozuvni faqat egasi bekor qiladi.
- Bot ilova ichida ishlaydi: Railway'da **faqat bitta nusxa** (replica) bo'lsin.

## Mahalliy sinov
```
pip install -r requirements.txt
python -m pytest tests
uvicorn app.main:app --reload
```

## Ish kuni
Kun faqat "Kunni yopish" bosilganda yopiladi. Soat 00:00 dan o'tsa ham ochiq kun davom etadi.
