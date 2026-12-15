import os
import urllib.parse
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, MessageHandler, filters

TOKEN = os.getenv("BOT_TOKEN") or "ضع_التوكن_هنا"


def build_search_links(query: str) -> str:
    encoded = urllib.parse.quote(query)
    yt_url = f"https://www.youtube.com/results?search_query={encoded}"
    anghami_url = f"https://play.anghami.com/search/{encoded}"
    sc_url = f"https://soundcloud.com/search?q={encoded}"

    return (
        f"نتائج البحث عن: *{query}*\n\n"
        f"• [بحث في يوتيوب]({yt_url})\n"
        f"• [بحث في أنغامي]({anghami_url})\n"
        f"• [بحث في ساوند كلاود]({sc_url})"
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return

    text = update.message.text.strip()
    prefix = "سمعني"

    if text == prefix:
        await update.message.reply_text("اكتب اسم الأغنية بعد كلمة (سمعني)، مثال: سمعني موطني")
        return

    if text.startswith(prefix):
        song_name = text[len(prefix):].strip()
        if not song_name:
            await update.message.reply_text("اكتب
