import os
import urllib.parse
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, MessageHandler, filters

TOKEN = os.environ.get("BOT_TOKEN", "").strip()


def make_links(song: str) -> str:
    q = urllib.parse.quote(song)
    yt = f"https://www.youtube.com/results?search_query={q}"
    anghami = f"https://play.anghami.com/search/{q}"
    sc = f"https://soundcloud.com/search?q={q}"
    return (
        f"نتائج البحث عن: {song}\n\n"
        f"يوتيوب:\n{yt}\n\n"
        f"أنغامي:\n{anghami}\n\n"
        f"ساوند كلاود:\n{sc}"
    )


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return

    msg = update.message.text.strip()
    if msg == "سمعني":
        await update.message.reply_text("اكتب اسم الأغنية بعد كلمة سمعني، مثال: سمعني موطني")
        return

    if msg.startswith("سمعني"):
