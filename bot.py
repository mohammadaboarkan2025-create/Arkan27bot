import os
import asyncio
import threading
import urllib.parse
import tempfile
import shutil
import requests
import yt_dlp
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

def download_song_sync(song: str, temp_dir: str):
    """
    يبحث عن الأغنية ويحملها كملف صوتي داخل temp_dir.
    يرجع (مسار_الملف, عنوان_الأغنية, اسم_القناة_أو_الفنان) أو (None, None, None).
    """
    out_template = os.path.join(temp_dir, "%(title).80s.%(ext)s")
    has_ffmpeg = shutil.which("ffmpeg") is not None

    ydl_opts = {
        "format": "bestaudio/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "outtmpl": out_template,
        "socket_timeout": 20,
    }

    if has_ffmpeg:
        ydl_opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ]

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(f"ytsearch1:{song}", download=True)
            if not info:
                return None, None, None

            entry = info["entries"][0] if "entries" in info and info["entries"] else info
            title = entry.get("track") or entry.get("title") or song
            artist = entry.get("artist") or entry.get("uploader") or "غير معروف"

            # البحث عن الملف المحمّل داخل المجلد المؤقت
            files = [
                os.path.join(temp_dir, f)
                for f in os.listdir(temp_dir)
                if os.path.isfile(os.path.join(temp_dir, f))
            ]
            if not files:
                return None, None, None

            # تفضيل ملف mp3 إن وُجد
            mp3_files = [f for f in files if f.lower().endswith(".mp3")]
            file_path = mp3_files[0] if mp3_files else files[0]
            return file_path, title, artist

    except Exception as e:
        print(f"DOWNLOAD ERROR: {e}")
        return None, None, None

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("أهلاً فيك! أنا أركان 😊\nاكتب أي اشي وبحكي معك، أو اكتب: سمعني + اسم الأغنية")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text
    if not user_text:
        return

    if user_text.strip().startswith("سمعني"):
        song = user_text.strip()[len("سمعني"):].strip()
        if not song:
            await update.message.reply_text("اكتب اسم الأغنية بعد كلمة سمعني، مثال: سمعني موطني")
            return

        status_msg = await update.message.reply_text("عم بحمّلك الأغنية... ⏳🎵")
        temp_dir = tempfile.mkdtemp(prefix="song_")

        try:
            # تشغيل التحميل في Thread منفصل حتى لا يعلّق البوت
            file_path, title, artist = await asyncio.to_thread(download_song_sync, song, temp_dir)

            if file_path and os.path.exists(file_path):
                size_mb = os.path.getsize(file_path) / (1024 * 1024)
                if size_mb > 49:
                    await status_msg.edit_text("حجم الأغنية كبير شوي على تلغرام، هاي روابطها:\n\n" + make_links(song), disable_web_page_preview=True)
                    return

                with open(file_path, "rb") as audio_file:
                    await update.message.reply_audio(
                        audio=audio_file,
                        title=title,
                        performer=artist,
                        caption=f"🎵 {title} - {artist}"
                    )
                try:
                    await status_msg.delete()
                except Exception:
                    pass
            else:
                await status_msg.edit_text(make_links(song), disable_web_page_preview=True)

        except Exception as e:
            print(f"SEND AUDIO ERROR: {e}")
            await update.message.reply_text(make_links(song), disable_web_page_preview=True)
        finally:
            # تنظيف الملفات المؤقتة دائماً
            shutil.rmtree(temp_dir, ignore_errors=True)
        return

    try:
        response = model.generate_content(f"أنت مساعد ذكي اسمه أركان، رد بالعامية الفلسطينية وبشكل ودود ومختصر. رسالة المستخدم: {user_text}")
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
