import asyncio
import logging
import threading
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import Flask
from google import genai
from google.genai import errors, types
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.ext import (
    ApplicationBuilder, CallbackQueryHandler, CommandHandler,
    ContextTypes, MessageHandler, filters,
)

# ========= الإعدادات =========
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY")
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
TIMEZONE = os.environ.get("BOT_TIMEZONE", "Asia/Hebron")
MAX_TURNS = 20                      # كم تبادل بنتذكر لكل شات
MAX_FILE_BYTES = 15 * 1024 * 1024   # أكبر ملف بنقبله

logging.basicConfig(format="%(asctime)s | %(levelname)s | %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)  # عشان التوكن ما يطلع باللوج
log = logging.getLogger("bot")

PERSONA = (
    "أنت أركان، صاحب ودود بيحكي بالعامية الفلسطينية، رد مختصر وطبيعي زي الواتساب. "
    "مهم جداً: لا تعرف عن نفسك أبداً ولا تقول 'أنا أركان' إلا إذا سألك المستخدم مين أنت. "
    "كمل الحوار بشكل طبيعي بدون مقدمات. "
    "نوّع بردودك وما تكرر نفس الجمل، واستخدم إيموجي بخفة."
)

MODES = {
    "normal": ("عادي 🙂", "خليك طبيعي ومتوازن."),
    "fun":    ("مزح 😂", "خليك خفيف دم، امزح ونكّت."),
    "serious": ("جد 🧠", "خليك جدي ومفيد، ولو السؤال بده شرح اشرح بوضوح."),
    "support": ("فضفضة 🤍", "اسمع منيح، كون حنون وداعم، وما تستعجل بالنصايح."),
}

client = None   # بنعمله بـ main بعد ما نتأكد من المفاتيح
histories = {}                              # ذاكرة كل شات لحاله
modes = {}
locks = defaultdict(asyncio.Lock)           # عشان رسائل نفس الشات ما تتلخبط

# ========= Flask =========
app_flask = Flask(__name__)


@app_flask.route("/")
def home():
    return "Bot is running"


def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app_flask.run(host="0.0.0.0", port=port)


# ========= Gemini =========
def system_prompt(chat_id, name):
    try:
        now = datetime.now(ZoneInfo(TIMEZONE)).strftime("%A %Y-%m-%d %H:%M")
    except Exception:
        now = datetime.now().strftime("%A %Y-%m-%d %H:%M")
    mood = MODES[modes.get(chat_id, "normal")][1]
    return (
        f"{PERSONA}\n{mood}\n"
        f"اسم اللي بتحكي معه: {name}. الوقت هلأ: {now}. "
        "استخدم هالمعلومات بس لما يكون إلها داعي."
    )


async def ask_gemini(chat_id, name, parts, memory_note):
    history = histories.get(chat_id, [])
    contents = history + [types.Content(role="user", parts=parts)]
    config = types.GenerateContentConfig(system_instruction=system_prompt(chat_id, name))

    for attempt in range(3):
        try:
            response = await client.aio.models.generate_content(
                model=MODEL, contents=contents, config=config
            )
            break
        except errors.APIError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
            await asyncio.sleep(2 ** (attempt + 1))

    reply = (response.text or "").strip()
    if not reply:
        return "ما عرفت شو أرد على هاي 😅 احكيها بطريقة تانية؟"

    # بنخزن نص بس (مش الصور والصوت) عشان الذاكرة ما تنتفخ
    history = history + [
        types.Content(role="user", parts=[types.Part.from_text(text=memory_note)]),
        types.Content(role="model", parts=[types.Part.from_text(text=reply)]),
    ]
    histories[chat_id] = history[-MAX_TURNS * 2:]
    return reply


# ========= أدوات =========
async def keep_typing(chat):
    while True:
        try:
            await chat.send_action(ChatAction.TYPING)
        except Exception:
            pass
        await asyncio.sleep(4)


async def read_media(msg):
[٢٩‏/١٢، ٨:٤١ ص] ليلى AI: """بترجع (أجزاء الرسالة لـ Gemini, ملاحظة للذاكرة) أو None لو الملف كبير."""
    caption = msg.caption or ""

    if msg.voice:
        media, mime, label = msg.voice, msg.voice.mime_type or "audio/ogg", "رسالة صوتية"
        hint = "هاي رسالة صوتية، رد على الحكي اللي فيها مباشرة."
    elif msg.audio:
        media, mime, label = msg.audio, msg.audio.mime_type or "audio/mpeg", "ملف صوتي"
        hint = "هاد ملف صوتي، علّق عليه."
    elif msg.video_note:
        media, mime, label = msg.video_note, "video/mp4", "فيديو دائري"
        hint = "هاد فيديو قصير مني، رد عليه."
    elif msg.photo:
        media, mime, label = msg.photo[-1], "image/jpeg", "صورة"
        hint = "هاي صورة بعتتها، علّق عليها."
    elif msg.sticker:
        s = msg.sticker
        if s.is_animated or s.is_video:
            note = f"[ستيكر {s.emoji or ''}]"
            return [types.Part.from_text(text=note)], note
        media, mime, label = s, "image/webp", "ستيكر"
        hint = "هاد ستيكر، رد على الإحساس اللي فيه."
    else:
        return None

    if media.file_size and media.file_size > MAX_FILE_BYTES:
        return None

    tg_file = await media.get_file()
    data = bytes(await tg_file.download_as_bytearray())
    text = f"{hint} {caption}".strip()
    parts = [types.Part.from_bytes(data=data, mime_type=mime), types.Part.from_text(text=text)]
    return parts, f"[{label}] {caption}".strip()


# ========= الأوامر =========
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # لما يعمل /start من أول وجديد، بنصفر ذاكرته عشان يبدأ صح
    chat_id = update.effective_chat.id
    async with locks[chat_id]:
        histories.pop(chat_id, None)
        modes.pop(chat_id, None)
    await update.message.reply_text("أهلاً فيك! أنا أركان، ابعتلي أي شي وبحكي معك 😊")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "ابعتلي نص، فويس، صورة أو ستيكر وبرد عليك 😄\n\n"
        "/mode غيّر المود\n"
        "/reset امسح الذاكرة\n"
        "/start من الأول"
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    async with locks[chat_id]:
        histories.pop(chat_id, None)
    await update.message.reply_text("مسحت كل اشي، صفحة جديدة ✨")


async def mode_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    buttons = [InlineKeyboardButton(label, callback_data=f"mode:{key}") for key, (label, _) in MODES.items()]
    keyboard = InlineKeyboardMarkup([buttons[:2], buttons[2:]])
    await update.message.reply_text("اختار المود:", reply_markup=keyboard)


async def mode_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    key = query.data.split(":", 1)[1]
    if key in MODES:
        modes[update.effective_chat.id] = key
        await query.edit_message_text(f"تمام، المود هلأ: {MODES[key][0]}")


# ========= الرسائل =========
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    chat_id = update.effective_chat.id
    name = update.effective_user.first_name if update.effective_user else "صاحبي"

    async with locks[chat_id]:
        typing = asyncio.create_task(keep_typing(update.effective_chat))
        try:
            if msg.text:
                parts, note = [types.Part.from_text(text=msg.text)], msg.text
            else:
                media = await read_media(msg)
                if media is None:
                    await msg.reply_text("هاد كبير كتير عليّ 😅 ابعت اشي أصغر")
                    return
                parts, note = media

            reply = await ask_gemini(chat_id, name, parts, note)
            for i in range(0, len(reply), 2000):     # تلغرام إله حد لطول الرسالة
                await msg.reply_text(reply[i:i + 2000])
        except errors.APIError as e:
[٢٩‏/١٢، ٨:٤١ ص] ليلى AI: log.error("GEMINI ERROR %s: %s", e.code, e.message)
            if e.code == 429:
                await msg.reply_text("في ضغط عليّ شوي 😮‍💨 جرب بعد دقيقة")
            else:
                await msg.reply_text("صار عندي مشكلة صغيرة، جرب كمان مرة.")
        except Exception:
            log.exception("BOT ERROR")
            await msg.reply_text("صار عندي مشكلة صغيرة، جرب كمان مرة.")
        finally:
            typing.cancel()


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE):
    log.error("TELEGRAM ERROR", exc_info=context.error)


async def post_init(app):
    try:
        await app.bot.set_my_commands([
            ("start", "ابدأ من جديد"),
            ("mode", "غيّر المود"),
            ("reset", "امسح الذاكرة"),
            ("help", "مساعدة"),
        ])
    except Exception as e:
        log.warning("set_my_commands failed: %s", e)


def main():
    global client
    if not TOKEN or not GEMINI_KEY:
        raise SystemExit("ناقص TELEGRAM_BOT_TOKEN أو GEMINI_API_KEY")
    client = genai.Client(api_key=GEMINI_KEY)

    threading.Thread(target=run_flask, daemon=True).start()
    asyncio.set_event_loop(asyncio.new_event_loop())

    app = ApplicationBuilder().token(TOKEN).concurrent_updates(True).post_init(post_init).build()
    new = filters.UpdateType.MESSAGE     # الرسائل المعدلة بنتجاهلها
    app.add_handler(CommandHandler("start", start, filters=new))
    app.add_handler(CommandHandler("help", help_command, filters=new))
    app.add_handler(CommandHandler("reset", reset, filters=new))
    app.add_handler(CommandHandler("mode", mode_command, filters=new))
    app.add_handler(CallbackQueryHandler(mode_button, pattern=r"^mode:"))
    media = filters.VOICE | filters.AUDIO | filters.VIDEO_NOTE | filters.PHOTO | filters.Sticker.ALL
    app.add_handler(MessageHandler(new & ((filters.TEXT & ~filters.COMMAND) | media), handle_message))
    app.add_error_handler(on_error)
    app.run_polling()


if __name__ == "__main__":
    main()