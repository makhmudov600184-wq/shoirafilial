import os
from zoneinfo import ZoneInfo

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
WEBAPP_URL = os.environ.get("WEBAPP_URL", "")
BRANCH_NAME = os.environ.get("BRANCH_NAME", "Kattaqo'rg'on filiali")
RUN_BOT = os.environ.get("RUN_BOT", "1") == "1"

# Egalarning Telegram ID raqamlari, vergul bilan: 123456,789012
OWNER_IDS = {
    int(x) for x in os.environ.get("OWNER_IDS", "").replace(" ", "").split(",") if x
}


def _db_url() -> str:
    url = os.environ.get("DATABASE_URL", "sqlite+aiosqlite:///./dev.db")
    # Railway "postgresql://..." beradi, SQLAlchemy asyncpg drayverini kutadi
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]
    return url


DATABASE_URL = _db_url()

TZ = ZoneInfo("Asia/Tashkent")
METHODS = ["Naqd", "Karta", "Click", "Payme"]
KINDS = ["kirim", "chiqim"]
INIT_DATA_MAX_AGE = 24 * 60 * 60

UNITS = ["dona", "bog'", "quti", "kg", "metr"]
OUT_REASONS = ["Sotuv", "Buketga ishlatildi", "Brak / sinish", "Muddati o'tdi", "Boshqa"]
IN_REASONS = ["Xarid", "Qaytarildi", "Boshqa"]
