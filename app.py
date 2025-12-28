import os
import asyncio
from datetime import datetime, date, timedelta

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram import executor

import gspread
from oauth2client.service_account import ServiceAccountCredentials
from dotenv import load_dotenv

# ====== Load env ======
load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN не задан в .env")

# ====== Bot / Dispatcher ======
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# ====== Google Sheets ======
scope = [
    "https://spreadsheets.google.com/feeds",
    "https://www.googleapis.com/auth/drive"
]

creds_path = os.path.join(os.path.dirname(__file__), "credentials.json")
if not os.path.exists(creds_path):
    raise FileNotFoundError(f"Файл credentials.json не найден по пути {creds_path}")

creds = ServiceAccountCredentials.from_json_keyfile_name(creds_path, scope)
client = gspread.authorize(creds)
sheet = client.open("FamilyBudget").worksheet("Operations")

# ====== Categories ======
CATEGORIES = [
    "🍎 еда", "🧸 дети", "🏠 жильё", "🚗 транспорт",
    "💊 здоровье", "👗 одежда", "🎉 развлечения", "📦 прочее"
]

# ====== FSM ======
class AddOperation(StatesGroup):
    type = State()
    category = State()
    date = State()
    amount = State()

# ====== Keyboards ======
def main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Расход"), KeyboardButton(text="Доход")],
            [KeyboardButton(text="📅 Сегодня"), KeyboardButton(text="📆 Месяц")]
        ],
        resize_keyboard=True
    )

def categories_keyboard():
    kb = [[KeyboardButton(text=cat)] for cat in CATEGORIES]
    kb.append([KeyboardButton(text="❌ Отмена")])
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def date_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📅 Сегодня"), KeyboardButton(text="📆 Вчера")],
            [KeyboardButton(text="✏️ Ввести дату")],
            [KeyboardButton(text="❌ Отмена")]
        ],
        resize_keyboard=True
    )

# ====== Handlers ======
@dp.message(CommandStart())
async def start(message: Message):
    await message.answer("Привет! Выбери действие:", reply_markup=main_keyboard())

@dp.message(F.text.in_(["Расход", "Доход"]))
async def choose_type(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(AddOperation.type)
    await state.update_data(type=message.text.lower())
    await message.answer("Выбери категорию:", reply_markup=categories_keyboard())

@dp.message(AddOperation.type, F.text.in_(CATEGORIES))
async def choose_category(message: Message, state: FSMContext):
    await state.update_data(category=message.text)
    await state.set_state(AddOperation.date)
    await message.answer("Выбери дату:", reply_markup=date_keyboard())

@dp.message(F.text == "❌ Отмена")
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Отменено ✅", reply_markup=main_keyboard())

# ====== Дата ======
@dp.message(AddOperation.date, F.text == "📅 Сегодня")
async def today_date(message: Message, state: FSMContext):
    await state.update_data(date=date.today().strftime("%Y-%m-%d"))
    await state.set_state(AddOperation.amount)
    await message.answer("Введи сумму и комментарий")

@dp.message(AddOperation.date, F.text == "📆 Вчера")
async def yesterday_date(message: Message, state: FSMContext):
    d = date.today() - timedelta(days=1)
    await state.update_data(date=d.strftime("%Y-%m-%d"))
    await state.set_state(AddOperation.amount)
    await message.answer("Введи сумму и комментарий")

@dp.message(AddOperation.date)
async def manual_date(message: Message, state: FSMContext):
    try:
        d = datetime.strptime(message.text, "%Y-%m-%d").date()
    except ValueError:
        await message.answer("❌ Формат даты: YYYY-MM-DD")
        return
    await state.update_data(date=d.strftime("%Y-%m-%d"))
    await state.set_state(AddOperation.amount)
    await message.answer("Введи сумму и комментарий")

# ====== Ввод суммы ======
@dp.message(AddOperation.amount)
async def enter_amount(message: Message, state: FSMContext):
    parts = message.text.split(maxsplit=1)
    try:
        amount = float(parts[0])
        if amount <= 0:
            raise ValueError
    except:
        await message.answer("❌ Неверная сумма")
        return

    comment = parts[1] if len(parts) > 1 else ""
    data = await state.get_data()

    sheet.append_row([
        data["date"],
        message.from_user.first_name,
        data["type"],
        amount,
        data["category"],
        comment
    ])

    await state.clear()
    await message.answer("✅ Записано", reply_markup=main_keyboard())

# ====== Запуск ======
if __name__ == "__main__":
    executor.start_polling(dp, skip_updates=True)
