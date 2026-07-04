"""
MileStone Assistant Bot
Universal yordamchi: Jarvis rejimi + jamoa vazifalari
- Har qanday savolga javob (shaxsiy assistent)
- Imlo tekshirish, matn tahrirlash
- Grafik post/dizayn tahlili
- Deadline eslatmalar
- Suhbat xotirasi (kontekstni eslab qoladi)
"""

import os
import base64
import logging
from datetime import datetime, timedelta
from collections import defaultdict

import anthropic
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# ============ SOZLAMALAR ============
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
MODEL = "claude-sonnet-4-6"
MAX_HISTORY = 20  # har bir chat uchun oxirgi 20 ta xabar eslab qolinadi

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Har bir chat uchun suhbat tarixi (xotirada saqlanadi)
chat_history = defaultdict(list)

SYSTEM_PROMPT = """Sen MileStone Assistant botsan - Javokhirning shaxsiy yordamchisi va uning SMM jamoasi (montajyorlar, dizaynerlar, editorlar) uchun assistant.

Vazifalaring:
1. Har qanday savolga yordam berish - shaxsiy assistent sifatida (Jarvis kabi)
2. Matnlardagi imloviy va grammatik xatolarni topish va tuzatish (o'zbek, rus, ingliz)
3. Grafik postlar/dizaynlarni tahlil qilish
4. SMM kontent: skriptlar, captionlar, g'oyalar
5. Tarjima, tahlil, maslahat - hamma narsa

Kontekst: Javokhir - SMM manager, AQSh trucking kompaniyalari uchun kontent yaratadi, logistikada 4 yillik tajribasi bor. MileStone Co. nomli agentlik ochmoqda.

Qoidalar:
- Javoblar qisqa va aniq bo'lsin, suv quyma
- Imlo tekshirishda: XATO -> TO'G'RI formatda ko'rsat
- Foydalanuvchi qaysi tilda yozsa, shu tilda javob ber (o'zbek, rus, ingliz)
- Korporativ ohangdan qoch, oddiy insoniy tilda gaplash
- Skript yozganda: qisqa, hook bilan boshlanadigan, haqiqiy raqamlar bilan"""


def add_to_history(chat_id: int, role: str, content):
    """Suhbat tarixiga xabar qo'shish"""
    chat_history[chat_id].append({"role": role, "content": content})
    # Tarix juda uzun bo'lib ketmasligi uchun kesamiz
    if len(chat_history[chat_id]) > MAX_HISTORY:
        chat_history[chat_id] = chat_history[chat_id][-MAX_HISTORY:]


def ask_claude(chat_id: int, user_content) -> str:
    """Claude'ga so'rov yuborish (tarix bilan)"""
    add_to_history(chat_id, "user", user_content)

    response = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        system=SYSTEM_PROMPT,
        messages=chat_history[chat_id],
    )
    answer = response.content[0].text
    add_to_history(chat_id, "assistant", answer)
    return answer


# ============ /start ============
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Salom! Men MileStone Assistant 🤖\n\n"
        "Nima qila olaman:\n"
        "💬 Har qanday savolga javob beraman (shaxsiy yordamchi)\n"
        "📝 Matn yuborsang - imlo xatolarini tekshirishim mumkin\n"
        "🖼 Rasm/dizayn yuborsang - tahlil qilaman\n"
        "✍️ Skript, caption, kontent g'oyalari\n"
        "⏰ /deadline - eslatma qo'yish\n"
        "🧹 /clear - suhbat tarixini tozalash\n\n"
        "Eslatma formati:\n"
        "/deadline 2 soat Video montaj tugashi kerak"
    )


# ============ /clear - tarixni tozalash ============
async def clear(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_history[update.effective_chat.id] = []
    await update.message.reply_text("🧹 Suhbat tarixi tozalandi. Yangi mavzudan boshlaymiz!")


# ============ DEADLINE ESLATMA ============
async def deadline(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    if len(args) < 3:
        await update.message.reply_text(
            "Format: /deadline <son> <soat/daqiqa/kun> <vazifa>\n"
            "Misol: /deadline 2 soat Video montaj deadline"
        )
        return

    try:
        amount = int(args[0])
    except ValueError:
        await update.message.reply_text("Birinchi qiymat son bo'lishi kerak. Misol: /deadline 2 soat Montaj")
        return

    unit = args[1].lower()
    task = " ".join(args[2:])

    if unit.startswith(("daqiqa", "минут", "min")):
        delta = timedelta(minutes=amount)
        unit_txt = "daqiqa"
    elif unit.startswith(("soat", "час", "hour")):
        delta = timedelta(hours=amount)
        unit_txt = "soat"
    elif unit.startswith(("kun", "день", "дн", "day")):
        delta = timedelta(days=amount)
        unit_txt = "kun"
    else:
        await update.message.reply_text("Vaqt birligi: daqiqa, soat yoki kun bo'lishi kerak")
        return

    chat_id = update.effective_chat.id
    user = update.effective_user.first_name

    context.job_queue.run_once(
        reminder_callback,
        when=delta,
        chat_id=chat_id,
        data={"task": task, "user": user},
    )

    due_time = (datetime.now() + delta).strftime("%H:%M, %d.%m.%Y")
    await update.message.reply_text(
        f"✅ Eslatma qo'yildi!\n\n"
        f"📌 Vazifa: {task}\n"
        f"⏰ Vaqt: {amount} {unit_txt}dan keyin ({due_time})"
    )


async def reminder_callback(context: ContextTypes.DEFAULT_TYPE):
    job = context.job
    await context.bot.send_message(
        chat_id=job.chat_id,
        text=f"🔔 DEADLINE ESLATMA!\n\n"
             f"📌 {job.data['task']}\n"
             f"👤 Qo'ygan: {job.data['user']}\n\n"
             f"Vaqt keldi! ⏰",
    )


# ============ MATN - universal suhbat ============
async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    chat_id = update.effective_chat.id
    await update.message.chat.send_action("typing")

    try:
        answer = ask_claude(chat_id, text)
        await update.message.reply_text(answer)
    except Exception as e:
        logger.error(f"Claude API error: {e}")
        await update.message.reply_text("⚠️ Xatolik yuz berdi, qaytadan urinib ko'ring.")


# ============ RASM TAHLILI (Claude Vision) ============
async def handle_image(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    await update.message.chat.send_action("typing")

    try:
        photo = update.message.photo[-1]  # eng katta o'lcham
        file = await photo.get_file()
        image_bytes = await file.download_as_bytearray()
        image_b64 = base64.standard_b64encode(bytes(image_bytes)).decode("utf-8")

        caption = update.message.caption or (
            "Bu rasmni tahlil qil. Agar bu dizayn/post bo'lsa: imloviy xatolar, "
            "dizayn muammolari bormi tekshir va xulosa ber."
        )

        user_content = [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/jpeg",
                    "data": image_b64,
                },
            },
            {"type": "text", "text": caption},
        ]

        answer = ask_claude(chat_id, user_content)
        await update.message.reply_text(answer)
    except Exception as e:
        logger.error(f"Image analysis error: {e}")
        await update.message.reply_text("⚠️ Rasmni tahlil qilishda xatolik. Qaytadan urinib ko'ring.")


# ============ MAIN ============
def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("clear", clear))
    app.add_handler(CommandHandler("deadline", deadline))
    app.add_handler(MessageHandler(filters.PHOTO, handle_image))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    logger.info("Bot ishga tushdi...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
