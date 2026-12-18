import os
import asyncio
import threading
import urllib.parse
import json
import random
from flask import Flask
from telegram import Update, Poll
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, PollAnswerHandler, ContextTypes, filters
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

chats = {}
quizzes = {}

def get_chat(chat_id):
    if chat_id not in chats:
        chats[chat_id] = model.start_chat(history=[
            {"role": "user", "parts": ["أنت أركان، صاحب ودود بيحكي بالعامية الفلسطينية، رد مختصر وطبيعي زي الواتساب. مهم جداً: لا تعرف عن نفسك أبداً ولا تقول 'أنا أركان' إلا إذا سألك المستخدم مين أنت. كمل الحوار بشكل طبيعي بدون مقدمات."]},
            {"role": "model", "parts": ["تمام فهمت، رح أحكي طبيعي بدون ما أعرف عن حالي كل مرة."]}
        ])
    return chats[chat_id]

def is_called(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> bool:
    if update.message.reply_to_message and update.message.reply_to_message.from_user.is_bot:
        return True
    low = text.lower()
    norm = low.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    if "اركان" in norm or "ركان" in norm or "arkan" in low:
        return True
    try:
        bot_username = context.bot.username
        if bot_username and f"@{bot_username.lower()}" in low:
            return True
    except:
        pass
    return False

def generate_questions():
    try:
        prompt = """اعطيني 7 أسئلة مسابقة ثقافة عامة متنوعة، بالعربي. رجعهم JSON فقط بدون أي كلام تاني، بهالشكل:
        [{"q": "السؤال؟", "options": ["خيار1", "خيار2", "خيار3", "خيار4"], "correct": 0}]
        """
        res = model.generate_content(prompt)
        txt = res.text.strip().replace("```json", "").replace("```", "").strip()
        qs = json.loads(txt)
        if len(qs) >= 5:
            return qs[:7]
    except Exception as e:
        print(f"QUIZ GEN ERROR: {e}")
    return [
        {"q": "ما هي عاصمة أستراليا؟", "options": ["سيدني", "كانبرا", "ملبورن", "بيرث"], "correct": 1},
        {"q": "كم عدد سور القرآن الكريم؟", "options": ["110", "114", "116", "120"], "correct": 1},
        {"q": "من هو أول من مشى على سطح القمر؟", "options": ["باز ألدرين", "يوري غاغارين", "نيل أرمسترونغ", "مايكل كولينز"], "correct": 2},
        {"q": "ما أطول نهر بالعالم؟", "options": ["النيل", "الأمازون", "اليانغتسي", "الدانوب"], "correct": 0},
        {"q": "في أي سنة كانت النكبة؟", "options": ["1947", "1948", "1967", "1936"], "correct": 1},
        {"q": "ما اللقب الذي اشتهرت به أم كلثوم؟", "options": ["مطربة الجيل", "وردة الجزائر", "كوكب الشرق", "الشحرورة"], "correct": 2},
        {"q": "كم العدد الذري لعنصر البلاتين؟", "options": ["79", "3", "78", "12"], "correct": 2},
    ]

async def send_next_question(context: ContextTypes.DEFAULT_TYPE, chat_id):
    quiz = quizzes.get(chat_id)
    if not quiz:
        return
    idx = quiz["index"]
    if idx >= len(quiz["questions"]):
        scores = quiz["scores"]
        if not scores:
            await context.bot.send_message(chat_id, "خلصت المسابقة وما حدا جاوب 😅")
        else:
            sorted_scores = sorted(scores.items(), key=lambda x: x[1]["points"], reverse=True)
            text = "🏆 نتائج مسابقة سراج 🏆\n\n"
            medals = ["🥇 المركز الأول:", "🥈 المركز الثاني:", "🥉 المركز الثالث:"]
            for i, (uid, data) in enumerate(sorted_scores[:3]):
                medal = medals[i] if i < 3 else f"{i+1}."
                text += f"{medal} {data['name']} - {data['points']} نقطة (من {len(quiz['questions'])})\n"
            for uid, data in sorted_scores[3:]:
                text += f"\n{data['name']} - {data['points']} نقطة"
            await context.bot.send_message(chat_id, text)
        del quizzes[chat_id]
        return

    q = quiz["questions"][idx]
    options = q["options"][:]
    correct_idx = q["correct"]
    pairs = list(enumerate(options))
    random.shuffle(pairs)
    new_options = [str(p[1])[:100] for p in pairs]
    new_correct = [i for i, p in enumerate(pairs) if p[0] == correct_idx][0]
    question_text = f"السؤال {idx+1} من {len(quiz['questions'])}: {q['q']}"
    question_text = question_text[:290]  # تيلجرام بسمحش بسؤال أطول من 300 حرف

    try:
        msg = await context.bot.send_poll(
            chat_id=chat_id,
            question=question_text,
            options=new_options,
            type=Poll.QUIZ,
            correct_option_id=new_correct,
            is_anonymous=False,
            open_period=30,
        )
        quiz["poll_map"][msg.poll.id] = {"correct": new_correct, "index": idx}
        quiz["index"] += 1
        # هون التصليح: بنستخدم job_queue بدل create_task
        if context.job_queue:
            context.job_queue.run_once(lambda ctx: send_next_question_callback(ctx, chat_id), 32)
    except Exception as e:
        print(f"POLL SEND ERROR: {e}")
        # إذا فشل إرسال سؤال، جرب اللي بعده
        quiz["index"] += 1
        await send_next_question(context, chat_id)

async def send_next_question_callback(context: ContextTypes.DEFAULT_TYPE, chat_id):
    if chat_id in quizzes:
        await send_next_question(context, chat_id)

async def on_poll_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    answer = update.poll_answer
    user = answer.user
    for chat_id, quiz in list(quizzes.items()):
        if answer.poll_id in quiz["poll_map"]:
            info = quiz["poll_map"][answer.poll_id]
            if answer.option_ids and answer.option_ids[0] == info["correct"]:
                uid = user.id
                name = user.first_name or "مشارك"
                if uid not in quiz["scores"]:
                    quiz["scores"][uid] = {"name": name, "points": 0}
                quiz["scores"][uid]["points"] += 1
            break

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chats.pop(update.effective_chat.id, None)
    await update.message.reply_text("أهلاً فيك! أنا أركان، ابعتلي أي شي وبحكي معك 😊")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text
    if not is_called(update, context, user_text):
        return
    norm = user_text.lower().replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    if "مسابقة" in norm:
        chat_id = update.effective_chat.id
        if chat_id in quizzes:
            await update.message.reply_text("في مسابقة شغالة هسا، استنى تخلص 😅")
            return
        await update.message.reply_text("يلااا جهزوا حالكم 🔥 مسابقة 7 أسئلة، كل سؤال 30 ثانية، والفائز بكون الأسرع والأصح!")
        questions = generate_questions()
        quizzes[chat_id] = {"questions": questions, "index": 0, "scores": {}, "poll_map": {}}
        await send_next_question(context, chat_id)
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
    # شلنا سطر set_event_loop اللي كان يطفي البوت على Render
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(PollAnswerHandler(on_poll_answer))
    print("Bot starting...")
    app.run_polling()

if __name__ == "__main__":
    main()