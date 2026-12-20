import os
import time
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

@app_flask.route("/health")
def health():
    return "OK", 200

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app_flask.run(host="0.0.0.0", port=port, threaded=True, use_reloader=False)

def make_links(song: str) -> str:
    q = urllib.parse.quote(song)
    yt = f"https://www.youtube.com/results?search_query={q}"
    anghami = f"https://play.anghami.com/search/{q}"
    sc = f"https://soundcloud.com/search?q={q}"
    return f"لقيتلك: {song} 🎵\n\nيوتيوب:\n{yt}\n\nأنغامي:\n{anghami}\n\nساوند كلاود:\n{sc}"

chats = {}

SYSTEM_PROMPT = "أنت أركان، صاحب ودود بيحكي بالعامية الفلسطينية، رد مختصر وطبيعي زي الواتساب. مهم جداً: لا تعرف عن نفسك أبداً ولا تقول 'أنا أركان' إلا إذا سألك المستخدم مين أنت. كمل الحوار بشكل طبيعي بدون مقدمات."

def get_chat(chat_id):
    if chat_id not in chats:
        chats[chat_id] = model.start_chat(history=[
            {"role": "user", "parts": [SYSTEM_PROMPT]},
            {"role": "model", "parts": ["تمام فهمت، رح أحكي طبيعي بدون ما أعرف عن حالي كل مرة."]}
        ])
    return chats[chat_id]

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    print(f"START from {update.effective_chat.id}")
    chats.pop(update.effective_chat.id, None)
    await update.message.reply_text("أهلاً فيك! أنا أركان، ابعتلي أي شي وبحكي معك 😊")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    user_text = update.message.text
    print(f"MSG received: {user_text}")

    if user_text.strip().startswith("سمعني"):
        song = user_text.strip()[len("سمعني"):].strip()
        if not song:
            await update.message.reply_text("اكتب اسم الأغنية بعد كلمة سمعني، مثال: سمعني موطني")
            return
        await update.message.reply_text(make_links(song), disable_web_page_preview=True)
        return

    try:
        chat = get_chat(update.effective_chat.id)
        response = await asyncio.to_thread(chat.send_message, user_text)
        # قص الذاكرة عشان ما تنفجر
        if len(chat.history) > 22:
            chat.history = chat.history[:2] + chat.history[-20:]
        await update.message.reply_text(response.text)
    except Exception as e:
        print(f"GEMINI ERROR: {e}")
        await update.message.reply_text("صار عندي مشكلة صغيرة، جرب كمان مرة.")

def main():
    threading.Thread(target=run_flask, daemon=True).start()
    print(f"TOKEN exists: {bool(TOKEN)} - GEMINI exists: {bool(GEMINI_KEY)}")
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    print("Bot starting polling...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()