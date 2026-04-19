import asyncio
import logging
import sqlite3
import os
from datetime import datetime
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import FSInputFile

# --- НАСТРОЙКИ ---
API_TOKEN = '8790919942:AAGUH26g-T5KUDKRyZu07QkywYp6x1UJvP8'
OWNER_ID = 8777986259 

logging.basicConfig(level=logging.INFO)
bot = Bot(token=API_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# --- СОСТОЯНИЯ ---
class AdminStates(StatesGroup):
    broadcast = State()
    add_admin = State()

class Form(StatesGroup):
    choosing_type = State()
    waiting_for_token = State()

# --- БАЗА ДАННЫХ (С АВТОМАТИЧЕСКИМ ИСПРАВЛЕНИЕМ) ---
def init_db():
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS admins (user_id INTEGER PRIMARY KEY)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value INTEGER)''')
    
    # Проверка и добавление колонок, если их нет
    cursor.execute("PRAGMA table_info(users)")
    existing_cols = [info[1] for info in cursor.fetchall()]
    if 'username' not in existing_cols: cursor.execute("ALTER TABLE users ADD COLUMN username TEXT")
    if 'count_tokens' not in existing_cols: cursor.execute("ALTER TABLE users ADD COLUMN count_tokens INTEGER DEFAULT 0")
    if 'debt' not in existing_cols: cursor.execute("ALTER TABLE users ADD COLUMN debt REAL DEFAULT 0")

    cursor.execute("INSERT OR IGNORE INTO admins (user_id) VALUES (?)", (OWNER_ID,))
    cursor.execute("INSERT OR IGNORE INTO settings (name, value) VALUES ('bot_active', 1)")
    conn.commit()
    conn.close()

def is_admin(user_id):
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM admins WHERE user_id = ?", (user_id,))
    res = cursor.fetchone()
    conn.close()
    return res is not None

def get_bot_status():
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM settings WHERE name = 'bot_active'")
    res = cursor.fetchone()
    conn.close()
    return res[0] == 1 if res else True

init_db()

# --- КЛАВИАТУРЫ ---
def main_menu(user_id):
    kb = [
        [types.KeyboardButton(text="🪙 Сдать токен"), types.KeyboardButton(text="👤 Профиль")],
        [types.KeyboardButton(text="👨‍💻 Поддержка"), types.KeyboardButton(text="🏠 Меню")]
    ]
    if is_admin(user_id):
        kb.append([types.KeyboardButton(text="⚙️ Админ-панель")])
    return types.ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def admin_kb():
    status = "🔴 Выключить бота" if get_bot_status() else "🟢 Включить бота"
    kb = [
        [types.KeyboardButton(text="📢 Рассылка всем"), types.KeyboardButton(text="➕ Добавить админа")],
        [types.KeyboardButton(text="📊 Выгрузить статистику (Файл)")],
        [types.KeyboardButton(text=status)],
        [types.KeyboardButton(text="🏠 Меню")]
    ]
    return types.ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

# --- ОБРАБОТЧИКИ ---

@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    if not get_bot_status() and not is_admin(message.from_user.id):
        return await message.answer("🛠 Бот временно выключен на технические работы.")
    
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)", (message.from_user.id, message.from_user.username))
    conn.commit()
    conn.close()

    welcome_text = (
        "💎 **SuperToken** — самый лучший скупщик на рынке!\n"
        "📊 **Наш прайс-лист:**\n"
        "└ 🎣 **Фишинг аккаунт:** `4.5$`\n"
        "└ ✨ **Новорег:** `5.0$`\n\n"
        "Выбирай нужный раздел в меню ниже! 👇"
    )
    await message.answer(welcome_text, reply_markup=main_menu(message.from_user.id), parse_mode="Markdown")

@dp.message(F.text == "⚙️ Админ-панель")
async def open_admin(message: types.Message):
    if is_admin(message.from_user.id):
        await message.answer("🔒 Добро пожаловать в панель управления:", reply_markup=admin_kb())

@dp.message(F.text == "📢 Рассылка всем")
async def start_broadcast(message: types.Message, state: FSMContext):
    if is_admin(message.from_user.id):
        await state.set_state(AdminStates.broadcast)
        await message.answer("Введите сообщение для рассылки:")

@dp.message(AdminStates.broadcast)
async def do_broadcast(message: types.Message, state: FSMContext):
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM users")
    users = cursor.fetchall()
    conn.close()
    count = 0
    for user in users:
        try:
            await bot.send_message(user[0], message.text)
            count += 1
            await asyncio.sleep(0.05)
        except: continue
    await state.clear()
    await message.answer(f"✅ Рассылка завершена! Получили: {count} чел.", reply_markup=admin_kb())

@dp.message(F.text == "➕ Добавить админа")
async def start_add_admin(message: types.Message, state: FSMContext):
    if is_admin(message.from_user.id):
        await state.set_state(AdminStates.add_admin)
        await message.answer("Введите Telegram ID нового администратора:")

@dp.message(AdminStates.add_admin)
async def do_add_admin(message: types.Message, state: FSMContext):
    try:
        new_id = int(message.text)
        conn = sqlite3.connect('users.db')
        cursor = conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO admins (user_id) VALUES (?)", (new_id,))
        conn.commit()
        conn.close()
        await message.answer(f"✅ Пользователь `{new_id}` теперь админ.", reply_markup=admin_kb())
    except: await message.answer("❌ Ошибка. Введите только цифры ID.")
    await state.clear()

@dp.message(F.text == "📊 Выгрузить статистику (Файл)")
async def export_stats(message: types.Message):
    if not is_admin(message.from_user.id): return
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, username, count_tokens, debt FROM users")
    rows = cursor.fetchall()
    conn.close()
    
    filename = "stats.txt"
    with open(filename, "w", encoding="utf-8") as f:
        f.write("ОТЧЕТ ПО ВОРКЕРАМ\n" + "-"*40 + "\n")
        for r in rows:
            f.write(f"ID: {r[0]} | Юзер: @{r[1]} | Сдано: {r[2]} | Долг: {r[3]}$\n")
    
    await message.answer_document(FSInputFile(filename), caption="Статистика по всем выплатам.")
    os.remove(filename)

@dp.message(F.text.in_(["🔴 Выключить бота", "🟢 Включить бота"]))
async def toggle_bot(message: types.Message):
    if is_admin(message.from_user.id):
        new_status = 1 if "Включить" in message.text else 0
        conn = sqlite3.connect('users.db')
        cursor = conn.cursor()
        cursor.execute("UPDATE settings SET value = ? WHERE name = 'bot_active'", (new_status,))
        conn.commit()
        conn.close()
        await message.answer("⚙️ Статус бота изменен!", reply_markup=admin_kb())

@dp.message(F.text == "👤 Профиль")
async def profile(message: types.Message):
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    cursor.execute("SELECT count_tokens, debt FROM users WHERE user_id = ?", (message.from_user.id,))
    res = cursor.fetchone()
    conn.close()
    
    cnt, dbt = (res[0], res[1]) if res else (0, 0.0)
    user = f"@{message.from_user.username}" if message.from_user.username else "не указан"
    text = (f"👤 **Ваш профиль:**\n\n🆔 **ID:** `{message.from_user.id}`\n👤 **Юзер:** {user}\n"
            f"📦 **Сдано:** `{cnt}` шт.\n💰 **К выплате:** `{dbt}$`\n\n⏳ Статус: Проверка логов")
    await message.answer(text, parse_mode="Markdown")

@dp.message(F.text == "👨‍💻 Поддержка")
async def support(message: types.Message):
    await message.answer("👨‍💻 **Поддержка:** @ibafwor")

@dp.message(F.text == "🪙 Сдать токен")
async def start_token(message: types.Message, state: FSMContext):
    if not get_bot_status() and not is_admin(message.from_user.id):
        return await message.answer("🛠 Бот временно выключен.")
    await state.set_state(Form.choosing_type)
    kb = [[types.KeyboardButton(text="Фишинг аккаунт"), types.KeyboardButton(text="Новорег")], [types.KeyboardButton(text="⬅️ Назад")]]
    await message.answer("Выберите тип аккаунта:", reply_markup=types.ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True))

@dp.message(Form.choosing_type)
async def set_type(message: types.Message, state: FSMContext):
    if message.text in ["Фишинг аккаунт", "Новорег"]:
        await state.update_data(acc_type=message.text)
        await state.set_state(Form.waiting_for_token)
        await message.answer(f"✅ Выбрано: {message.text}\nОтправьте токен (текст или файл):")
    else: await message.answer("Используйте кнопки.")

@dp.message(Form.waiting_for_token)
async def get_token(message: types.Message, state: FSMContext):
    data = await state.get_data()
    acc_type = data['acc_type']
    price = 4.5 if "Фишинг" in acc_type else 5.0
    
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET count_tokens = count_tokens + 1, debt = debt + ? WHERE user_id = ?", (price, message.from_user.id))
    conn.commit()
    conn.close()
    
    cap = f"📥 **НОВЫЙ ЛОГ**\nТип: {acc_type}\nОт: @{message.from_user.username} (ID: `{message.from_user.id}`)"
    try:
        if message.document: await bot.send_document(OWNER_ID, message.document.file_id, caption=cap, parse_mode="Markdown")
        elif message.text: await bot.send_message(OWNER_ID, cap + f"\n\nДанные:\n`{message.text}`", parse_mode="Markdown")
        await message.answer("🎉 Токен отправлен на проверку!", reply_markup=main_menu(message.from_user.id))
    except: await message.answer("❌ Ошибка отправки админу.")
    await state.clear()

@dp.message(F.text.in_(["🏠 Меню", "⬅️ Назад"]))
async def to_menu(message: types.Message, state: FSMContext):
    await cmd_start(message, state)

async def main():
    await dp.start_polling(bot)

if __name__ == '__main__':
    asyncio.run(main())
