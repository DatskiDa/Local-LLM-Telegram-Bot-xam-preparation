import asyncio
import json
import logging
import os
from html import escape
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.storage.memory import SimpleEventIsolation
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dotenv import load_dotenv

from checker import VerificationUnavailable, check_answer
from progress import ExamSession, ProgressStore

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("exam_bot")

# Список разрешенных Telegram ID пользователей
ALLOWED_USERS = [
    123456789,  # Вашии ID
]

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("В файле .env отсутствует BOT_TOKEN")

BASE_DIR = Path(__file__).resolve().parent
QUESTIONS_FILE = BASE_DIR / "questions.json"

if not QUESTIONS_FILE.exists():
    raise FileNotFoundError(f"Файл вопросов не найден: {QUESTIONS_FILE}")

with QUESTIONS_FILE.open("r", encoding="utf-8") as file:
    QUESTIONS = json.load(file)

logger.info("Успешно загружено %d вопросов из %s", len(QUESTIONS), QUESTIONS_FILE.name)

# Сессия с таймаутом 120с
session = AiohttpSession(timeout=120.0)
bot = Bot(
    token=BOT_TOKEN,
    session=session,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)
dp = Dispatcher(events_isolation=SimpleEventIsolation())
QUESTION_BY_ID = {question['id']: question for question in QUESTIONS}
progress = ProgressStore(BASE_DIR / 'progress.sqlite3')
MISTAKES_BUTTON = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text='Повторить ошибки', callback_data='review_mistakes')],
])


@dp.update.outer_middleware()
async def access_middleware(handler, event, data):
    user = data.get("event_from_user")
    if not user:
        return await handler(event, data)

    logger.info("Запрос от Telegram ID: %s (@%s)", user.id, user.username)

    if user.id not in ALLOWED_USERS:
        logger.warning("Доступ запрещен для ID: %s", user.id)
        if event.message:
            await event.message.answer("⛔ Извините, у вас нет доступа к этому боту.")
        elif event.callback_query:
            await event.callback_query.answer("⛔ Доступ ограничен.", show_alert=True)
        return

    return await handler(event, data)


async def send_current_question(message: Message, user_id: int, session: ExamSession) -> None:
    if session.position >= len(session.question_ids):
        correct, total = progress.score(session.id)
        percent = round(correct / total * 100, 1) if total else 0
        has_mistakes = any(question_id in QUESTION_BY_ID for question_id in progress.mistakes(user_id))
        await message.answer(
            "🏁 <b>Тренировка завершена</b>\n\n"
            f"Верных ответов: <b>{correct} из {total}</b> ({percent}%).",
            reply_markup=MISTAKES_BUTTON if has_mistakes else None,
        )
        progress.cancel(message.chat.id, user_id)
        return

    question = QUESTION_BY_ID.get(session.question_ids[session.position])
    if question is None:
        progress.cancel(message.chat.id, user_id)
        await message.answer("Банк вопросов изменился. Начните новую тренировку через /exam.")
        return

    await message.answer(
        f"❓ <b>Вопрос {session.position + 1}/{len(session.question_ids)}</b>\n\n"
        f"{escape(question['question'])}\n\n"
        "<i>Введите ответ сообщением в чат.</i>"
    )


@dp.message(CommandStart())
async def start_command(message: Message) -> None:
    await message.answer(
        "👋 <b>Добро пожаловать в бот-экзаменатор!</b>\n\n"
        f"В базе <b>{len(QUESTIONS)}</b> вопросов.\n"
        "/exam — новая тренировка\n"
        "/resume — продолжить начатую тренировку\n"
        "/mistakes — повторить ошибки"
    )


@dp.message(Command("exam"))
async def exam_command(message: Message) -> None:
    user_id = message.from_user.id
    session = progress.start(message.chat.id, user_id, list(QUESTION_BY_ID))
    await send_current_question(message, user_id, session)


async def begin_mistakes(message: Message, user_id: int) -> None:
    if progress.active(message.chat.id, user_id) is not None:
        await message.answer("Сначала завершите текущую тренировку или отправьте /cancel.")
        return
    question_ids = [question_id for question_id in progress.mistakes(user_id)
                    if question_id in QUESTION_BY_ID]
    if not question_ids:
        await message.answer("Ошибок для повторения пока нет. Начните тренировку через /exam.")
        return
    session = progress.start(message.chat.id, user_id, question_ids)
    await send_current_question(message, user_id, session)


@dp.message(Command("mistakes"))
async def mistakes_command(message: Message) -> None:
    await begin_mistakes(message, message.from_user.id)


@dp.callback_query(F.data == "review_mistakes")
async def mistakes_callback(callback: CallbackQuery) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await begin_mistakes(callback.message, callback.from_user.id)


@dp.message(Command("cancel"))
async def cancel_command(message: Message) -> None:
    progress.cancel(message.chat.id, message.from_user.id)
    await message.answer("Тренировка отменена. Для нового запуска используйте /exam.")


@dp.message(Command("resume"))
async def resume_command(message: Message) -> None:
    user_id = message.from_user.id
    session = progress.active(message.chat.id, user_id)
    if session is None:
        await message.answer("Нет активной тренировки. Начните новую через /exam.")
    elif session.pending_answer is not None:
        await message.answer("Ответ сохранён. Отправьте /retry, чтобы снова его проверить.")
    else:
        await send_current_question(message, user_id, session)


@dp.message(Command("retry"))
async def retry_command(message: Message) -> None:
    user_id = message.from_user.id
    session = progress.active(message.chat.id, user_id)
    if session is None or session.pending_answer is None:
        await message.answer("Нет ответа, ожидающего проверки.")
        return
    await grade_pending(message, user_id, session)


@dp.message(F.text, ~F.text.startswith("/"))
async def process_answer(message: Message) -> None:
    user_id = message.from_user.id
    session = progress.active(message.chat.id, user_id)
    if session is None:
        return
    if session.position >= len(session.question_ids):
        await send_current_question(message, user_id, session)
        return
    if not progress.queue_answer(session, message.text):
        await message.answer("Предыдущий ответ уже сохранён. Отправьте /retry, чтобы его проверить.")
        return
    session.pending_answer = message.text
    await grade_pending(message, user_id, session)


async def grade_pending(message: Message, user_id: int, session: ExamSession) -> None:
    question_id = session.question_ids[session.position]
    question = QUESTION_BY_ID.get(question_id)
    if question is None:
        await send_current_question(message, user_id, session)
        return

    try:
        result = await asyncio.to_thread(
            check_answer,
            question=question["question"],
            correct_answer=question["correct_answer"],
            user_answer=session.pending_answer,
            question_type=question.get("type", "semantic"),
            required_elements=question.get("required_elements", {}),
        )
    except VerificationUnavailable:
        await message.answer(
            "Проверка сейчас недоступна. Ответ сохранён, балл не изменился. "
            "Когда Ollama снова будет доступна, отправьте /retry."
        )
        return

    correct = result["is_correct"]
    if not progress.grade(session, user_id, question_id, correct):
        return
    feedback = [
        "✅ <b>ВЕРНО!</b>" if correct else "❌ <b>НЕВЕРНО!</b>",
        f"<b>Эталонный ответ:</b> {escape(question['correct_answer'])}",
    ]
    explanation = question.get("explanation") or result.get("explanation")
    if explanation:
        feedback.append(f"💡 <b>Пояснение:</b> {escape(explanation)}")
    missing = result.get("missing_elements")
    if not correct and missing:
        skipped = escape(", ".join(map(str, missing)))
        feedback.append(f"⚠️ <b>Пропущено в ответе:</b> {skipped}")
    await message.answer("\n".join(feedback))
    await send_current_question(message, user_id, session)


async def main() -> None:
    try:
        await bot.delete_webhook(drop_pending_updates=True)
    except Exception as error:
        logger.warning("Не удалось удалить вебхук: %s", error)

    logger.info("Запуск polling Telegram...")
    await dp.start_polling(
        bot,
        polling_timeout=20,
        allowed_updates=dp.resolve_used_update_types(),
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Бот успешно остановлен.")
