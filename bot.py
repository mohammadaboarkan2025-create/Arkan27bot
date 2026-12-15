import os
import threading
import urllib.parse
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters
import google.generativeai as genai

# بنقبل الاسمين عشان ما نخرب اشي
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN") or os.environ.get("BOT_TOKEN")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY")

genai.configure(api_key=GEMINI_KEY)
model = genai.GenerativeModel("gemini-3.5-flash-lite")

app_flask = Flask(__name__)

@app_flask.route("/")
def home():
    return "Bot is running"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app_flask.run(host="0.0.0.0", port=port)

def make_links(song: str) -> str:
    q = urllib.parse.quote(song)
    yt = f"https://www.youtube.com/results?search_query={q}"
    anghami = f"https://play.anghami.com/search/{q}"
    sc = f"https://soundcloud.com/search?q={q}"
    return (
        f"لقيتلك أغنية: {song} 🎵\n\n"
        f"يوتيوب:\n{yt}\n\n"
        f"أنغامي:\n{anghami}\n\n"
        f"ساوند كلاود:\n{sc}"
    )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("أهلاً فيك! أنا أركان 😊\nاكتب أي اشي وبحكي معك، أو اكتب: سمعني + اسم الأغنية")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text.strip()

    # 1. اذا طلب أغنية
    if user_text == "سمعني":
        await update.message.reply_text("اكتب اسم الأغنية بعد كلمة سمعني، مثال: سمعني موطني")
        return

    if user_text.startswith("سمعني"):
        song = user_text[len("سمعني"):].strip()
        if not song:
            await update.message.reply_text("اكتب اسم الأغنية بعد كلمة سمعني.")
            return
        await update.message.reply_text(make_links(song), disable_web_page_preview=True)
        return

    # 2. اذا حكي عادي -> جيميناي
    try:
        response = model.generate_content(f"أنت مساعد ذكي اسمه أركان، رد بالعامية الفلسطينية وبشكل ودود ومختصر. رسالة المستخدم: {user_text}")
        await update.message.reply_text(response.text)
    except Exception as e:
        print(f"GEMINI ERROR: {e}")
        await update.message.reply_text("صار عندي مشكلة صغيرة، جرب كمان مرة.")

def main():
    threading.Thread(target=run_flask, daemon=True).start()
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.run_polling()

if __name__ == "__main__":
    main()