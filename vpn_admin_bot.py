#!/usr/bin/env python3
import telebot
import json
import os
from datetime import datetime, timedelta, timezone

# ------------------- НАСТРОЙКИ -------------------
TOKEN = "8509070356:AAHtCh8Bp1QkqDIFYaKn2uQc4-cifpfsVXU"  # админ-бот
ADMIN_ID = 983836083

DB_FILE = "/data/subscriptions.json"
LOG_FILE = "/data/logs/openvpn_subscription.log"

bot = telebot.TeleBot(TOKEN, parse_mode="HTML")

# ------------------- УТИЛИТЫ -------------------
def load_db():
    os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
    if not os.path.exists(DB_FILE):
        with open(DB_FILE, "w") as f:
            json.dump({}, f)
    with open(DB_FILE) as f:
        return json.load(f)

def save_db(db):
    with open(DB_FILE, "w") as f:
        json.dump(db, f, indent=4)

def log_file_tail(lines=20):
    if not os.path.exists(LOG_FILE):
        return "Лог файл пустой"
    with open(LOG_FILE) as f:
        return "".join(f.readlines()[-lines:])

def main_menu():
    kb = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row("📄 Список пользователей", "➕ Продлить подписку")
    kb.row("❌ Отключить подписку", "✅ Включить подписку")
    kb.row("📝 Логи", "🚪 Выход")
    return kb

def check_admin(msg):
    return msg.chat.id == ADMIN_ID

# ------------------- КОМАНДЫ -------------------
@bot.message_handler(commands=['start'])
def start(msg):
    if not check_admin(msg):
        bot.send_message(msg.chat.id, "⛔ Доступ запрещён")
        return
    bot.send_message(msg.chat.id, "👋 Добро пожаловать в Админ-бот VPN!", reply_markup=main_menu())

# ------------------- Список пользователей -------------------
@bot.message_handler(func=lambda m: m.text == "📄 Список пользователей")
def list_users(msg):
    if not check_admin(msg):
        return
    db = load_db()
    if not db:
        return bot.send_message(msg.chat.id, "Пока нет пользователей.")
    text = "📄 Пользователи и подписки:\n\n"
    for uid, sub in db.items():
        expires = sub["expires"]
        active = sub["active"]
        text += f"• {uid} — {expires} — {'✅ Активна' if active else '❌ Неактивна'}\n"
    bot.send_message(msg.chat.id, text)

# ------------------- Продление подписки -------------------
@bot.message_handler(func=lambda m: m.text == "➕ Продлить подписку")
def extend_sub(msg):
    if not check_admin(msg):
        return
    bot.send_message(msg.chat.id, "Введите user_id для продления подписки:")
    bot.register_next_step_handler(msg, extend_sub_step)

def extend_sub_step(msg):
    uid = msg.text.strip()
    db = load_db()
    if uid not in db:
        bot.send_message(msg.chat.id, f"❌ Пользователь {uid} не найден.")
        return
    bot.send_message(msg.chat.id, "На сколько дней продлить подписку?")
    bot.register_next_step_handler(msg, lambda m: extend_sub_days(uid, m))

def extend_sub_days(uid, msg):
    try:
        days = int(msg.text.strip())
    except ValueError:
        return bot.send_message(msg.chat.id, "❌ Введите число дней корректно.")
    db = load_db()
    now = datetime.now(timezone.utc)
    old_exp = datetime.fromisoformat(db[uid]["expires"].replace("Z", "+00:00"))
    new_exp = max(old_exp, now) + timedelta(days=days)
    db[uid]["expires"] = new_exp.strftime("%Y-%m-%dT%H:%M:%SZ")
    db[uid]["active"] = True
    save_db(db)
    bot.send_message(msg.chat.id, f"✅ Подписка пользователя {uid} продлена до {db[uid]['expires']}.")

# ------------------- Отключить / включить -------------------
@bot.message_handler(func=lambda m: m.text == "❌ Отключить подписку")
def deactivate_sub(msg):
    if not check_admin(msg):
        return
    bot.send_message(msg.chat.id, "Введите user_id для отключения подписки:")
    bot.register_next_step_handler(msg, change_active, False)

@bot.message_handler(func=lambda m: m.text == "✅ Включить подписку")
def activate_sub(msg):
    if not check_admin(msg):
        return
    bot.send_message(msg.chat.id, "Введите user_id для включения подписки:")
    bot.register_next_step_handler(msg, change_active, True)

def change_active(msg, value):
    uid = msg.text.strip()
    db = load_db()
    if uid not in db:
        return bot.send_message(msg.chat.id, f"❌ Пользователь {uid} не найден.")
    db[uid]["active"] = value
    save_db(db)
    bot.send_message(msg.chat.id, f"✅ Подписка пользователя {uid} {'включена' if value else 'отключена'}.")

# ------------------- Логи -------------------
@bot.message_handler(func=lambda m: m.text == "📝 Логи")
def show_logs(msg):
    if not check_admin(msg):
        return
    tail = log_file_tail(50)
    bot.send_message(msg.chat.id, f"📝 Последние строки логов:\n<pre>{tail}</pre>")

# ------------------- Выход -------------------
@bot.message_handler(func=lambda m: m.text == "🚪 Выход")
def exit_bot(msg):
    if not check_admin(msg):
        return
    bot.send_message(msg.chat.id, "👋 До свидания!", reply_markup=telebot.types.ReplyKeyboardRemove())

# ------------------- Запуск -------------------
bot.infinity_polling()
