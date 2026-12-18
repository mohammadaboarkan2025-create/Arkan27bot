import os
import asyncio
import threading
import urllib.parse
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters
import google.generativeai as genai

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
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
    return f"لقيتلك: {song} 🎵\n\nيوتيوب:\n{yt}\n\nأنغامي:\n{anghami}\n\nساوند كلاود:\n{sc}"

# ذاكرة المحادثات - لكل شات لحاله
chats = {}

def get_chat(chat_id):
    if chat_id not in chats:
        chats[chat_id] = model.start_chat(history=[
            {
                "role": "user",
                "parts": ["أنت أركان، صاحب ودود بيحكي بالعامية الفلسطينية، رد مختصر وطبيعي زي الواتساب. مهم جداً: لا تعرف عن نفسك أبداً ولا تقول 'أنا أركان' إلا إذا سألك المستخدم مين أنت. كمل الحوار بشكل طبيعي بدون مقدمات."]
            },
            {
                "role": "model",
                "parts": ["تمام فهمت، رح أحكي طبيعي بدون ما أعرف عن حالي كل مرة."]
            }
        ])
    return chats[chat_id]

# ===== التحديث الجديد بس هون =====
def is_called(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> bool:
    # 1. إذا حدا رد على رسالة البوت نفسها
    if update.message.reply_to_message and update.message.reply_to_message.from_user.is_bot:
        return True

    low = text.lower()
    # توحيد الهمزات عشان أركان = اركان
    norm = low.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")

    # 2. إذا انذكر اسمه بالعربي أو بالانجليزي
    if "اركان" in norm or "ركان" in norm or "arkan" in low:
        return True

    # 3. إذا انعملله منشن @
    try:
        bot_username = context.bot.username
        if bot_username and f"@{bot_username.lower()}" in low:
            return True
    except:
        pass

    return False
# ================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chats.pop(update.effective_chat.id, None)
    await update.message.reply_text("أهلاً فيك! أنا أركان، ابعتلي أي شي وبحكي معك 😊")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text

    # إذا ما نادوه باسمه، ما يرد أبداً
    if not is_called(update, context, user_text):
        return

    if user_text.strip().startswith("سمعني"):
        song = user_text.strip()[len("سمعني"):].strip()
        if not song:
            await update.message.reply_text("اكتب اسم الأغنية بعد كلمة سمعني، مثال: سمعني موطني")
            return
        await update.message.reply_text(make_links(song), disable_web_page_preview=True)
        return

    try:
        chat = get_chat(update.effective_chat.id)
        response = chat.send_message(user_text)
        await update.message.reply_text(response.text)
    except Exception as e:
        print(f"GEMINI ERROR: {e}")
        await update.message.reply_text("صار عندي مشكلة صغيرة، جرب كمان مرة.")

def main():
    threading.Thread(target=run_flask, daemon=True).start()
    asyncio.set_event_loop(asyncio.new_event_loop())
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.run_polling()

if __name__ == "__main__":
    main()