import os
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes
from deep_translator import GoogleTranslator
import yt_dlp
from flask import Flask
import threading

TOKEN = os.getenv("BOT_TOKEN")
app_flask = Flask(__name__)
@app_flask.route('/')
def home():
    return "Bot is running"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app_flask.run(host="0.0.0.0", port=port)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("أهلا فيك ببوت أركان السوبر\n/audio + اسم أغنية\n/tr ar + نص للترجمة\n/id لمعرفة ايديك")

async def tr(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if len(context.args) < 2:
        await update.message.reply_text("اكتب: /tr ar hello")
        return
    lang = context.args[0]
    text = " ".join(context.args[1:])
    try:
        res = GoogleTranslator(source='auto', target=lang).translate(text)
        await update.message.reply_text(res)
    except:
        await update.message.reply_text("ما قدرت أترجم، جرب تاني")

async def get_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"ايديك: {update.effective_user.id}\nاسمك: {update.effective_user.first_name}")

async def audio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("ابعت: /audio اسم الأغنية")
        return
    query = " ".join(context.args)
    await update.message.reply_text("بدور على الأغنية... استنى شوي")
    ydl_opts = {'format': 'bestaudio/best', 'outtmpl': 'song.%(ext)s', 'postprocessors': [{'key': 'FFmpegExtractAudio','preferredcodec': 'mp3'}], 'quiet': True}
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(f"ytsearch1:{query}", download=True)
            await update.message.reply_audio(audio=open("song.mp3","rb"), title=info['entries'][0]['title'])
    except:
        await update.message.reply_text("ما لقيتها، جرب اسم تاني")

async def welcome(update: Update, context: ContextTypes.DEFAULT_TYPE):
    for m in update.message.new_chat_members:
        await update.message.reply_text(f"أهلا {m.first_name} نورت القروب")

async def auto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t = update.message.text.lower()
    if "سلام" in t or "مرحبا" in t:
        await update.message.reply_text("أهلا فيك نورت")

if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("tr", tr))
    app.add_handler(CommandHandler("id", get_id))
    app.add_handler(CommandHandler("audio", audio))
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, welcome))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto))
       asyncio.set_event_loop(asyncio.new_event_loop())
    app.run_polling()
