import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, notify
from .api import router
from .ombor import router as ombor_router
from .db import init_db
from .services import BusinessError

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("app")
STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    task = None
    bot = None
    if config.BOT_TOKEN and config.RUN_BOT:
        from aiogram import Bot

        from .bot import dp, setup_menu

        bot = Bot(config.BOT_TOKEN)
        notify.bot = bot
        try:
            await setup_menu(bot)
        except Exception:
            log.exception("Menyu tugmasini sozlab bo'lmadi")
        task = asyncio.create_task(dp.start_polling(bot, handle_signals=False))
        log.info("Bot ishga tushdi")
    elif config.RUN_BOT:
        log.warning("BOT_TOKEN yo'q: bot ishga tushmadi")
    yield
    if task:
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass
    if bot:
        await bot.session.close()


app = FastAPI(title="Shoira filial hisobi", lifespan=lifespan)
app.include_router(router)
app.include_router(ombor_router)


@app.exception_handler(BusinessError)
async def business_error(_: Request, exc: BusinessError):
    return JSONResponse({"detail": exc.message}, status_code=exc.status)


@app.get("/health")
async def health():
    return {"ok": True}


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})
