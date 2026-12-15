import html
import os
import urllib.parse
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, MessageHandler, filters

TOKEN = (os.getenv("BOT_TOKEN") or "").strip()


def build_search_links(query: str) -> str:
    encoded = urllib.parse.quote(query)
    safe_query = html.escape(query)
    yt_url = f"https://www.youtube.com/results?search_query={encoded}"
    anghami_url = f"https://play.anghami.com/search/{encoded}"
    sc_url = f"https://soundcloud.com/search?q={encoded}"

    return (
        f"نتائج البحث عن: <b>{safe_query}</b>\n\n"
        f"• <a href=\"{yt_url}\">بحث في يوتيوب</a>\n"
        f"• <a href=\"{anghami_url}\">بحث في أنغامي</a>\n"
        f"• <a href=\"{sc_url}\">بحث في ساوند كلاود</a>"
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
            await update.message.reply_text("اكتب اسم الأغنية بعد كلمة (سمعني).")
            return

        reply_text = build_search_links(song_name)
        await update.message.reply_text(reply_text, parse_mode="HTML", disable_web_page_preview=True)


def main() -> None:
    if not TOKEN:
        raise ValueError("متغير البيئة BOT_TOKEN غير مضبوط أو فارغ.")

    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND
