import os
import asyncio
import threading
import urllib.parse
import logging
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters
import google.generativeai as genai

# عشان نشوف بالـ Logs ليش فصل
logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)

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
    # threaded=True مهم عشان Render ما يفكر البوت نايم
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

def trim_history(chat_id):
    # أهم تصليح: بنخلي الذاكرة بس آخر 20 رسالة، عشان ما تنفجر
    try:
        chat = chats.get(chat_id)
        if chat and len(chat.history) > 22:
            # بنخلي أول رسالتين (التعليمات) + آخر 20 رسالة
            chat.history = chat.history[:2] + chat.history[-20:]
    except Exception as e:
        print(f"TRIM ERROR: {e}")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chats.pop(update.effective_chat.id, None)
    await update.message.reply_text("أهلاً فيك! أنا أركان، ابعتلي أي شي وبحكي معك 😊")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    user_text = update.message.text
    if user_text.strip().startswith("سمعني"):
        song = user_text.strip()[len("سمعني"):].strip()
        if not song:
            await update.message.reply_text("اكتب اسم الأغنية بعد كلمة سمعني، مثال: سمعني موطني")
            return
        await update.message.reply_text(make_links(song), disable_web_page_preview=True)
        return

    try:
        chat = get_chat(update.effective_chat.id)
        # هون التصليح الثاني: بنشغل Gemini بخيط منفصل عشان ما يوقف البوت
        response = await asyncio.to_thread(chat.send_message, user_text)
        trim_history(update.effective_chat.id)
        await update.message.reply_text(response.text)
    except Exception as e:
        print(f"GEMINI ERROR: {e}")
        # إذا خربت الذاكرة، بنصفرها وبنجرب مرة تانية
        if "history" in str(e).lower() or "400" in str(e) or "token" in str(e).lower():
            chats.pop(update.effective_chat.id, None)
            await update.message.reply_text("نسيت شو كنا نحكي، احكيلي من أول 😅")
        else:
            await update.message.reply_text("صار عندي مشكلة صغيرة، جرب كمان مرة.")

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    print(f"TELEGRAM ERROR: {context.error}")

def main():
    threading.Thread(target=run_flask, daemon=True).start()

    # التصليح الثالث: لو فصل، برجع بشغل حاله لحاله بعد 5 ثواني
    while True:
        try:
            print("Bot starting...")
            app = ApplicationBuilder().token(TOKEN).build()
            app.add_handler(CommandHandler("start", start))
            app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
            app.add_error_handler(error_handler)
            # drop_pending_updates=True عشان ما يعلق برسائل قديمة
            app.run_polling(drop_pending_updates=True, allowed_updates=Update.ALL_TYPES)
        except Exception as e:
            print(f"BOT CRASHED, RESTARTING IN 5s: {e}")
            asyncio.sleep(5)

if __name__ == "__main__":
    main()