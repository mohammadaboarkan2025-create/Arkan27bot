import os
import uuid
import asyncio
import threading
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters
import google.generativeai as genai
import yt_dlp

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY")

if not TOKEN or not GEMINI_KEY:
    raise ValueError("تأكد من ضبط TELEGRAM_BOT_TOKEN و GEMINI_API_KEY في متغيرات البيئة.")

genai.configure(api_key=GEMINI_KEY)

SYSTEM_INSTRUCTION = (
    "أنت مساعد ذكي ترد بالعامية الفلسطينية وبشكل ودود ومختصر. "
    "اسمك أركان. لا تذكر اسمك أو ترحب كأنها أول مرة في ردودك العادية، "
    "واذكر اسمك فقط إذا سألك المستخدم مباشرة عن اسمك أو هويتك."
)

model = genai.GenerativeModel(
    "gemini-3.5-flash-lite",
    system_instruction=SYSTEM_INSTRUCTION,
)

chat_sessions = {}

app_flask = Flask(__name__)

@app_flask.route("/")
def home():
    return "Bot is running"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app_flask.run(host="0.0.0.0", port=port, use_reloader=False)

def get_chat_session(chat_id: int):
    if chat_id not in chat_sessions:
        chat_sessions[chat_id] = model.start_chat(history=[])
    return chat_sessions[chat_id]

def download_song_sync(query: str):
    file_id = str(uuid.uuid4())
    output_template = f"/tmp/{file_id}.%(ext)s"

    ydl_opts = {
        "format": "bestaudio[ext=m4a]/bestaudio",
        "outtmpl": output_template,
        "noplaylist": True,
        "quiet": True,
        "default_search": "ytsearch1",
        "max_filesize": 45 * 1024 * 1024,  # حد أقصى 45 ميجا لتناسب تيليجرام
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(query, download=True)
        if "entries" in info:
            if not info["entries"]:
                return None, None, None
            info = info["entries"][0]

        file_path = ydl.prepare_filename(info)
        title = info.get("title", query)
        performer = info.get("uploader", "Arkan Bot")
        return file_path, title, performer

async def handle_song_request(update: Update, song_query: str):
    cleaned_query = song_query.strip()
    if not cleaned_query:
        await update.message.reply_text("اكتب اسم الأغنية بعد كلمة (سمعني)، مثلاً: سمعني موطني")
        return

    status_msg = await update.message.reply_text(f"⏳ ثواني بجيبلك: {cleaned_query}...")

    file_path = None
    try:
        file_path, title, performer = await asyncio.to_thread(download_song_sync, cleaned_query)

        if not file_path or not os.path.exists(file_path):
            await status_msg.edit_text("ما قدرت ألاقي الملف الصوتي، جرب اسم أوضح للأغنية.")
            return

        with open(file_path, "rb") as audio_file:
            await update.message.reply_audio(
                audio=audio_file,
                title=title,
                performer=performer,
                caption=f"🎧 {title}"
            )
        await status_msg.delete()

    except Exception as e:
        print(f"SONG ERROR: {e}")
        await status_msg.edit_text("صار خطأ أو حظر أثناء سحب الأغنية، جرب اسم تاني.")
    finally:
        # حذف الملف المؤقت لتوفير مساحة السيرفر
        if file_path and os.path.exists(file_path):
            os.remove(file_path)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    chat_id = update.effective_chat.id
    chat_sessions[chat_id] = model.start_chat(history=[])
    await update.message.reply_text("أهلاً فيك! أنا أركان، ابعتلي أي شي أو اكتب (سمعني + اسم الأغنية) 😊")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    user_text = update.message.text.strip()

    if user_text.startswith("سمعني"):
        song_name = user_text[len("سمعني"):].strip()
        await handle_song_request(update, song_name)
        return

    chat_id = update.effective_chat.id

    try:
        chat = get_chat_session(chat_id)
        response = chat.send_message(user_text)
        reply_text = response.text or "ما قدرت أطلع رد هلق، جرب كمان مرة."
        await update.message.reply_text(reply_text)
    except Exception as e:
        print(f"GEMINI ERROR: {e}")
        await update.message.reply_text("صار عندي مشكلة صغيرة، جرب كمان مرة.")

def main():
    threading.Thread(target=run_flask, daemon=True).start()
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
