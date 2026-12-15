import os
import threading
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

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["history"] = []
    context.user_data["history"].append("أركان: أهلاً فيك! أنا أركان، ابعتلي أي شي وبحكي معك 😊")
    await update.message.reply_text("أهلاً فيك! أنا أركان، ابعتلي أي شي وبحكي معك 😊")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text or ""
    if not user_text:
        return
    chat_type = update.effective_chat.type
    print(f"وصلت رسالة: {user_text} من {chat_type}")

    if chat_type in ["group", "supergroup"]:
        text_lower = user_text.lower()
        bot_username = (context.bot.username or "").lower()
        names = ["اركان", "أركان", "ركان", "arkan"]
        mentioned = False
        if bot_username and f"@{bot_username}" in text_lower:
            mentioned = True
        if any(name in text_lower for name in names):
            mentioned = True
        if update.message.reply_to_message and update.message.reply_to_message.from_user.id == context.bot.id:
            mentioned = True
        if not mentioned:
            print("تجاهل رسالة مجموعة بدون منشن")
            return

    try:
        if "history" not in context.user_data:
            context.user_data["history"] = []
        history = context.user_data["history"]
        history.append(f"المستخدم: {user_text}")
        if len(history) > 60:
            history = history[-60:]
            context.user_data["history"] = history

        conversation = "\n".join(history)

        prompt = f"""أنت أركان، بتحكي بالعامية الفلسطينية، ودود ومختصر.
ممنوع تبدأ ردك بـ "أهلا فيك" أو "أنا أركان" أو "أنا مساعدك الذكي" أو "كيف بقدر أساعدك".
انت عرفت عن حالك مرة وحدة بأول المحادثة، وخلص. كمل الحوار مباشرة بدون ترحيب أو تعريف.
ممنوع تعيد نفس الرد مرتين.

الحوار لحد هسا:
{conversation}

رد على آخر رسالة مباشرة، بدون ترحيب وبدون تعريف بنفسك:"""

        response = model.generate_content(prompt)
        reply = response.text
        history.append(f"أركان: {reply}")
        context.user_data["history"] = history
        await update.message.reply_text(reply)
    except Exception as e:
        print(f"GEMINI ERROR: {e}")
        # حتى لو Gemini خرب، لازم يرد اشي، ما يسكت
        await update.message.reply_text("تمام، سمعتك، كمل...")

def main():
    threading.Thread(target=run_flask, daemon=True).start()
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    print("أركان شغال...")
    # هاي أهم شغلة: بتمسح الرسائل القديمة المتكدسة اللي كانت مخنقته
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()