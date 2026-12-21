import os
import random
import sqlite3
from datetime import date
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException
from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import CommandStart
from aiogram.types import (
    Message, Update, ReplyKeyboardMarkup, KeyboardButton
)
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

TOKEN = os.getenv("BOT_TOKEN")
PUBLIC_URL = os.getenv("PUBLIC_URL", "").rstrip("/")
SECRET = os.getenv("WEBHOOK_SECRET", "my-secret")

if not TOKEN:
    raise RuntimeError("BOT_TOKEN is missing")

bot = Bot(
    TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)

dp = Dispatcher()

# База данных дневника питания
db = sqlite3.connect("calorie_diary.db", check_same_thread=False)

db.execute("""
CREATE TABLE IF NOT EXISTS food_diary (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    food TEXT,
    calories INTEGER,
    day TEXT
)
""")

db.commit()
router = Router()
dp.include_router(router)

menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🍳 Генератор еды")],
        [KeyboardButton(text="🔥 Калории")],
        [KeyboardButton(text="📅 Меню на день")],
        [KeyboardButton(text="📊 Мой дневник")]
    ],
    resize_keyboard=True
)

dishes = [
    ("Овсянка с бананом", "340", "12 / 7 / 59"),
    ("Омлет с овощами", "310", "19 / 15 / 25"),
    ("Курица с гречкой", "430", "42 / 7 / 48"),
    ("Творог с ягодами", "240", "26 / 8 / 18"),
    ("Лосось с картофелем", "470", "29 / 18 / 45")
]

@router.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "Привет! 🥗 Я <b>CalorieAIpro</b>!\n\n"
        "Я помогу тебе подбирать блюда и считать калории.\n\n"
        "Выбери функцию:",
        reply_markup=menu
    )

@router.message(F.text == "🍳 Генератор еды")
async def food(message: Message):
    name, kcal, bju = random.choice(dishes)
    await message.answer(
        f"🍽 <b>{name}</b>\n\n"
        f"🔥 Калории: {kcal} ккал\n"
        f"🥩 Б/Ж/У: {bju} г\n\n"
        "Пищевая ценность примерная."
    )

@router.message(F.text == "🔥 Калории")
async def calories(message: Message):
    await message.answer(
        "📊 Для расчёта нормы отправь данные в формате:\n\n"
        "<code>жен 25 165 60 средняя</code>\n\n"
        "Порядок: пол, возраст, рост в см, вес в кг, активность.\n"
        "Активность: низкая, лёгкая, средняя или высокая."
    )

@router.message(F.text.regexp(
    r"^(жен|муж)\s+\d{1,2}\s+\d{3}\s+\d{2,3}\s+(низкая|лёгкая|легкая|средняя|высокая)$"
))
async def calculate(message: Message):
    parts = message.text.lower().split()

    sex = parts[0]
    age = int(parts[1])
    height = int(parts[2])
    weight = float(parts[3])
    activity = parts[4]

    factors = {
        "низкая": 1.2,
        "лёгкая": 1.375,
        "легкая": 1.375,
        "средняя": 1.55,
        "высокая": 1.725
    }

    bmr = 10 * weight + 6.25 * height - 5 * age
    bmr += 5 if sex == "муж" else -161

    result = bmr * factors[activity]

    await message.answer(
        f"🔥 Основной обмен: {round(bmr)} ккал\n"
        f"⚖️ Примерная норма поддержания веса: "
        f"<b>{round(result)} ккал в день</b>\n\n"
        "Это ориентировочная оценка, а не медицинская рекомендация."
    )

@router.message(F.text == "📅 Меню на день")
async def day(message: Message):
    await message.answer(
        "🥗 <b>Пример меню на день</b>\n\n"
        "🌅 Завтрак: овсянка с бананом — 340 ккал\n"
        "☀️ Обед: курица с гречкой — 430 ккал\n"
        "🌙 Ужин: лосось с картофелем — 470 ккал\n"
        "🍓 Перекус: творог с ягодами — 240 ккал\n\n"
        "Итого: около 1480 ккал.\n"
        "Это демонстрационный пример."
    )

@router.message(F.text == "📊 Мой дневник")
async def diary(message: Message):
    await message.answer(
        "📊 <b>Твой дневник питания</b>\n\n"
        "Чтобы добавить еду, отправь сообщение в формате:\n\n"
        "<code>Банан 105</code>\n"
        "<code>Овсянка 340</code>\n\n"
        "Сначала название блюда, затем калории.\n\n"
        "Чтобы посмотреть итог за день, напиши:\n"
        "<code>итог</code>"
    )


@router.message(F.text.regexp(r"^итог$", flags=0))
async def diary_total(message: Message):
    today = date.today().isoformat()

    cursor = db.execute(
        "SELECT food, calories FROM food_diary WHERE user_id = ? AND day = ?",
        (message.from_user.id, today)
    )

    foods = cursor.fetchall()

    if not foods:
        await message.answer("Сегодня дневник пока пуст.")
        return

    total = sum(item[1] for item in foods)

    text = "📊 <b>Твой дневник за сегодня:</b>\n\n"

    for food_name, calories in foods:
        text += f"🍽 {food_name} — {calories} ккал\n"

    text += f"\n🔥 <b>Всего: {total} ккал</b>"

    await message.answer(text)


@router.message(F.text.regexp(r"^.+\s+\d{1,5}$"))
async def add_food(message: Message):
    parts = message.text.rsplit(maxsplit=1)

    food_name = parts[0]
    calories = int(parts[1])

    if calories <= 0 or calories > 10000:
        await message.answer("Укажи калории от 1 до 10000.")
        return

    db.execute(
        "INSERT INTO food_diary (user_id, food, calories, day) VALUES (?, ?, ?, ?)",
        (message.from_user.id, food_name, calories, date.today().isoformat())
    )

    db.commit()

    await message.answer(
        f"✅ Добавлено: <b>{food_name}</b>\n"
        f"🔥 Калории: {calories} ккал"
    )

@router.message()
async def other(message: Message):
    await message.answer(
        "Выбери функцию в меню или отправь /start.",
        reply_markup=menu
    )

@asynccontextmanager
async def lifespan(app: FastAPI):
    if not PUBLIC_URL.startswith("https://"):
        raise RuntimeError("PUBLIC_URL must be an HTTPS address")

    webhook_url = f"{PUBLIC_URL}/telegram/{SECRET}"

    print("Устанавливаю webhook:", PUBLIC_URL)

    await bot.set_webhook(webhook_url)

    info = await bot.get_webhook_info()
    print("Webhook Telegram:", info.url)

    yield
    await bot.delete_webhook()
    await bot.session.close()

app = FastAPI(lifespan=lifespan)

@app.get("/")
async def home():
    return {"status": "CalorieAIpro работает"}


@app.post("/telegram/{secret:path}")
async def webhook(secret: str, request: Request):
    if secret != SECRET:
        raise HTTPException(status_code=403)
    data = await request.json()
    update = Update.model_validate(data, context={"bot": bot})
    await dp.feed_update(bot, update)
    return {"ok": True}
