import asyncio
import logging
import os
import base64
from datetime import date, datetime

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    Message,
    CallbackQuery,
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
    FSInputFile,
)
from aiogram.fsm.storage.memory import MemoryStorage

from openai import OpenAI

import config
import database as db

logging.basicConfig(level=logging.INFO)

# Dispatcher можно создать заранее — он не требует токен.
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# Глобальный бот будет создан только при запуске из __main__
bot = None  # type: ignore

# --- ТЕКСТ СОГЛАШЕНИЯ (дефолт, если policy.txt нет) ---
POLICY_TEXT_DEFAULT = """Пользовательское соглашение (кратко):

1) Используете бота на свой страх и риск.
2) Ответы формируются ИИ. Проверяйте важные факты самостоятельно.
3) Генерация изображений/видео может создавать материалы, защищённые авторским правом.
4) Администратор не несёт ответственность за действия пользователей.
5) Используя бота, вы подтверждаете согласие на обработку отправленного контента.

Нажимая «Принять», вы соглашаетесь. Если не согласны — «Отклонить»."""


def load_agreement_text(path: str = "policy.txt") -> str:
    """Возвращает текст соглашения из файла или дефолтный текст."""
    try:
        if os.path.exists(path) and os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
    except Exception as e:
        logging.warning(f"Не удалось прочитать {path}: {e}")
    return POLICY_TEXT_DEFAULT


AGREEMENT_TEXT = load_agreement_text()

# --- КЛАВИАТУРЫ ---

def main_kb() -> ReplyKeyboardMarkup:
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(KeyboardButton(text="🗨️ Текстовый чат"), KeyboardButton(text="🎨 Генерация картинки"))
    kb.row(KeyboardButton(text="📷 Загрузить фото"), KeyboardButton(text="🎬 Генерация видео (Premium)"))
    kb.row(KeyboardButton(text="🔑 Купить подписку"), KeyboardButton(text="ℹ️ Инфо"))
    return kb


def agreement_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Принять ✅", callback_data="agree_accept")],
        [InlineKeyboardButton(text="Отклонить ❌", callback_data="agree_decline")],
    ])

# --- ВСПОМОГАТЕЛЬНОЕ ---

async def ask_gpt(text: str) -> str:
    def _do():
        client = OpenAI(api_key=config.OPENAI_API_KEY)
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "system", "content": "Ты дружелюбный ассистент."}, {"role": "user", "content": text}],
            max_tokens=700,
            temperature=0.7,
        )
        return resp.choices[0].message.content

    return await asyncio.to_thread(_do)


async def gen_image(prompt: str, out_path: str) -> str:
    def _do():
        client = OpenAI(api_key=config.OPENAI_API_KEY)
        res = client.images.generate(
            model="gpt-image-1",
            prompt=prompt,
            size="1024x1024",
            n=1,
        )
        b64 = res.data[0].b64_json
        img = base64.b64decode(b64)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "wb") as f:
            f.write(img)
        return out_path

    return await asyncio.to_thread(_do)


# --- ХЕНДЛЕРЫ ---

@dp.message(Command("start"))
async def start_handler(message: Message):
    db.ensure_user(message.from_user)
    if not db.check_agreement(message.from_user.id):
        await message.answer(AGREEMENT_TEXT, reply_markup=agreement_kb())
        return
    await message.answer(
        "Привет! Я GPT-бот.\n\n"
        "Что умею:\n"
        "• 🗨️ Текстовый чат — бесплатно\n"
        "• 🎨 Картинки — 1 бесплатно в день, остальное по подписке\n"
        "• 📷 Обработка фото — 2 бесплатно в день\n"
        "• 🎬 Видео — только по подписке\n\n"
        "Жми кнопки ниже.",
        reply_markup=main_kb(),
    )


@dp.callback_query(F.data.startswith("agree_"))
async def process_agree(callback: CallbackQuery):
    user_id = callback.from_user.id
    action = callback.data.split("_", 1)[1]
    if action == "accept":
        db.set_agreement(user_id, 1)
        await callback.message.answer("Соглашение принято! Пользуйтесь ботом.", reply_markup=main_kb())
        await callback.answer()
    else:
        await callback.message.answer("Вы отклонили соглашение. Доступ закрыт.")
        await callback.answer()


@dp.message(Command("info"))
async def info_cmd(message: Message):
    import config as cfg
    await message.answer(
        "Инфо:\n"
        f"— Подписка: {cfg.SUBSCRIPTION_RUB}₽/мес (неограниченные картинки, видео, приоритет).\n"
        "— Без подписки: 1 картинка/день, 2 фото/день.\n"
        "— Напишите /status чтобы узнать свой лимит на сегодня."
    )


@dp.message(Command("subscribe"))
async def subscribe_cmd(message: Message):
    import config as cfg
    await message.answer(
        f"Подписка стоит {cfg.SUBSCRIPTION_RUB}₽.\n"
        "Пока автоплатежей нет — свяжитесь с админом. После оплаты он активирует подписку командой /activate."
    )


@dp.message(Command("activate"))
async def activate_cmd(message: Message):
    import config as cfg
    if message.from_user.id != cfg.ADMIN_ID:
        await message.answer("Команда доступна только админу.")
        return
    parts = (message.text or "").split()
    if len(parts) < 2:
        await message.answer("Использование: /activate <user_id>")
        return
    try:
        uid = int(parts[1])
        db.set_subscription(uid, 1)
        await message.answer(f"Подписка активирована для пользователя {uid}.")
    except Exception as e:
        await message.answer(f"Ошибка активации: {e}")


@dp.message(Command("status"))
async def status_cmd(message: Message):
    import config as cfg
    uid = message.from_user.id
    sub = db.check_subscription(uid)
    last_img = db.get_last_free_image_date(uid)
    last_photo_date, photo_cnt = db.get_photo_quota_state(uid)
    today = date.today().isoformat()
    imgs_left = "∞" if sub else (0 if last_img == today else 1)
    photos_used = photo_cnt if last_photo_date == today else 0
    photos_left = "∞" if sub else max(0, cfg.FREE_PHOTOS_PER_DAY - photos_used)
    await message.answer(
        "Ваш статус:\n"
        f"— Подписка: {'активна ✅' if sub else 'нет ❌'}\n"
        f"— Бесплатные картинки сегодня: {imgs_left}\n"
        f"— Загрузки фото сегодня: {photos_left} осталось (из {cfg.FREE_PHOTOS_PER_DAY})"
    )


@dp.message(F.photo)
async def photo_handler(message: Message):
    db.ensure_user(message.from_user)
    if not db.check_agreement(message.from_user.id):
        await message.answer("Сначала примите соглашение через /start.")
        return

    import config as cfg
    uid = message.from_user.id
    sub = db.check_subscription(uid)
    today = date.today().isoformat()

    last_date, cnt = db.get_photo_quota_state(uid)
    used_today = cnt if last_date == today else 0

    if not sub and used_today >= cfg.FREE_PHOTOS_PER_DAY:
        await message.answer("Лимит бесплатных загрузок фото на сегодня исчерпан. Подписка даст безлимит.")
        return

    # Сохраняем фото
    photo = message.photo[-1]
    assert bot is not None, "Bot is not initialized"
    file = await bot.get_file(photo.file_id)
    os.makedirs("uploads", exist_ok=True)
    dst = f"uploads/{uid}_{int(datetime.utcnow().timestamp())}.jpg"
    await bot.download_file(file.file_path, dst)

    if not sub:
        db.inc_photo_quota(uid, today)

    await message.answer("Фото получено и сохранено.")


@dp.message()
async def router(message: Message):
    db.ensure_user(message.from_user)
    if not db.check_agreement(message.from_user.id):
        await message.answer("Сначала примите соглашение через /start.")
        return

    import config as cfg
    text = (message.text or "").strip()
    uid = message.from_user.id
    pending = db.get_pending_action(uid)

    if text == "🗨️ Текстовый чат":
        db.set_pending_action(uid, "chat")
        await message.answer("Пишите ваш вопрос.")
        return

    if text == "🎨 Генерация картинки":
        last = db.get_last_free_image_date(uid)
        today = date.today().isoformat()
        if not db.check_subscription(uid) and last == today:
            await message.answer("Бесплатная картинка уже использована сегодня. Оформите подписку для безлимита.")
            return
        db.set_pending_action(uid, "await_image")
        await message.answer("Отправьте текстовый запрос для картинки.")
        return

    if text == "📷 Загрузить фото":
        db.set_pending_action(uid, "await_photo")
        await message.answer("Отправьте фото (не более 2 в день без подписки).")
        return

    if text == "🎬 Генерация видео (Premium)":
        if not db.check_subscription(uid):
            await message.answer("Генерация видео доступна только по подписке.")
            return
        db.set_pending_action(uid, "await_video")
        await message.answer("Опишите коротко, какое видео нужно (пока заглушка).")
        return

    if text == "🔑 Купить подписку":
        await subscribe_cmd(message)
        return

    # генерация картинки
    if pending == "await_image":
        prompt = text
        try:
            out_path = f"gen/{uid}_{int(datetime.utcnow().timestamp())}.png"
            saved = await gen_image(prompt, out_path)
            if not db.check_subscription(uid):
                db.set_last_free_image_date(uid, date.today().isoformat())
            await message.answer_photo(FSInputFile(saved), caption="Картинка готова!")
        except Exception as e:
            logging.exception("image generation error")
            await message.answer(f"Ошибка генерации картинки: {e}")
        db.set_pending_action(uid, None)
        return

    # видео (заглушка)
    if pending == "await_video":
        await message.answer("Генерация видео ещё в разработке, но подписка уже открывает доступ как только включим.")
        db.set_pending_action(uid, None)
        return

    # чат по умолчанию
    if pending == "chat" or pending is None:
        try:
            reply = await ask_gpt(text)
            await message.answer(reply)
        except Exception as e:
            logging.exception("chat error")
            await message.answer(f"Ошибка GPT: {e}")
        db.set_pending_action(uid, "chat")
        return

    await message.answer("Неизвестная команда. Используйте кнопки.", reply_markup=main_kb())


if __name__ == "__main__":
    db.init_db()
    # Инициализируем бота только при реальном запуске, а не во время import/тестов
    bot = Bot(token=config.BOT_TOKEN)
    print("Bot started…")
    asyncio.run(dp.start_polling(bot))
