import telebot
import subprocess
import os
import html
import json
from datetime import datetime, timedelta, timezone

# ----- Telegram токен (user-бот) -----
TOKEN = "8558754458:AAFd6uq-ip7TZc5pK0DtXh1sSJ2q3Ul6Xlk"
bot = telebot.TeleBot(TOKEN, parse_mode="HTML")

# ----- Пути -----
DB = "/data/users.json"
SUBS_FILE = "/data/subscriptions.json"
ADD_SCRIPT = "/root/add_client.sh"
DEL_SCRIPT = "/root/del_client.sh"

# ---------------- База данных -----------------
def load_db():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    if not os.path.exists(DB):
        with open(DB, "w") as f:
            json.dump({}, f)
    with open(DB) as f:
        return json.load(f)

def save_db(db):
    with open(DB, "w") as f:
        json.dump(db, f, indent=4)

def get_user(uid):
    uid_str = str(uid)

    # users.json
    db = load_db()
    if uid_str not in db:
        db[uid_str] = {
            "trial": False,
            "trial_until": None,
            "sub_until": None,
            "profiles": []
        }

    user = db[uid_str]

    # subscriptions.json
    os.makedirs(os.path.dirname(SUBS_FILE), exist_ok=True)
    if not os.path.exists(SUBS_FILE):
        with open(SUBS_FILE, "w") as f:
            json.dump({}, f)
    with open(SUBS_FILE) as f:
        subs = json.load(f)

    if uid_str not in subs:
        subs[uid_str] = {
            "expires": (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "active": False
        }

    # Автообновление подписки
    now = datetime.now(timezone.utc)
    active = False
    expires = subs[uid_str].get("expires", "")
    if user.get("trial_until"):
        trial_end = datetime.strptime(user["trial_until"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
        if trial_end > now:
            active = True
            expires = trial_end.strftime("%Y-%m-%dT%H:%M:%SZ")
    if user.get("sub_until"):
        sub_end = datetime.strptime(user["sub_until"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
        if sub_end > now:
            active = True
            expires = sub_end.strftime("%Y-%m-%dT%H:%M:%SZ")

    subs[uid_str]["active"] = active
    subs[uid_str]["expires"] = expires

    # Сохраняем
    save_db(db)
    with open(SUBS_FILE, "w") as f:
        json.dump(subs, f, indent=4)

    return user

def update_user(uid, data):
    db = load_db()
    db[str(uid)] = data
    save_db(db)
    # Обновляем подписку после изменения
    get_user(uid)

# ---------------- Утилиты -----------------
def run(cmd):
    r = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return r.stdout.decode() + r.stderr.decode()

def escape(t):
    return html.escape(t)

def ovpn_path(uid, name):
    return f"/data/clients/{uid}/{uid}_{name}.ovpn"

def main_menu():
    kb = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row("🎟 Пробная подписка", "💳 Купить подписку")
    kb.row("➕ Добавить профиль", "📄 Мои профили")
    kb.row("❌ Удалить профиль")
    return kb

# ---------------- Команды -----------------
@bot.message_handler(commands=['start'])
def start(msg):
    instruction = (
        "👋 Добро пожаловать в VPN Бот!\n\n"
        "📌 Полная инструкция по использованию и подключению VPN:\n\n"
        "1️⃣ 🎟 Пробная подписка\n"
        "   - Нажмите эту кнопку, если хотите попробовать VPN бесплатно на 1 день.\n"
        "   - После активации вы сможете создавать до 3 пробных профилей.\n\n"
        "2️⃣ 💳 Купить подписку\n"
        "   - Активирует платную подписку на 30 дней.\n"
        "   - Дает возможность создавать и использовать профили без ограничений по времени.\n\n"
        "3️⃣ ➕ Добавить профиль\n"
        "   - Создает VPN профиль для подключения.\n"
        "   - После нажатия введите имя профиля.\n"
        "   - Профиль будет сгенерирован и отправлен вам файлом .ovpn\n\n"
        "4️⃣ 📄 Мои профили\n"
        "   - Показывает список всех ваших созданных VPN профилей.\n"
        "   - Здесь вы видите имя каждого профиля и можете выбрать нужный для подключения.\n\n"
        "5️⃣ ❌ Удалить профиль\n"
        "   - Удаляет выбранный VPN профиль.\n"
        "   - После удаления профиль больше нельзя использовать для подключения.\n\n"
        "🔹 Как подключиться:\n"
        "   1. Активируйте подписку (пробную или платную).\n"
        "   2. Добавьте профиль через ➕ Добавить профиль.\n"
        "   3. Скачайте .ovpn файл из сообщения бота.\n"
        "   4. Используйте OpenVPN клиент на вашем устройстве, импортируйте .ovpn файл.\n"
        "   5. Подключитесь к VPN через клиент.\n"
        "   6. После истечения срока подписки или удаления профиля подключение станет недоступным.\n\n"
        "📌 Каждая кнопка выполняет строго определенную функцию, следуйте шагам по порядку."
    )
    bot.send_message(msg.chat.id, instruction, reply_markup=main_menu())

# ---------------- Пробная подписка -----------------
@bot.message_handler(func=lambda m: m.text == "🎟 Пробная подписка")
def trial(msg):
    user = get_user(msg.chat.id)
    if user["trial"]:
        return bot.send_message(msg.chat.id, "❗ Пробная подписка уже была активирована.")
    user["trial"] = True
    user["trial_until"] = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
    update_user(msg.chat.id, user)
    bot.send_message(msg.chat.id, "🎉 Пробная подписка активирована! Действует 1 день.", reply_markup=main_menu())

# ---------------- Подписка -----------------
@bot.message_handler(func=lambda m: m.text == "💳 Купить подписку")
def subscribe(msg):
    user = get_user(msg.chat.id)
    user["sub_until"] = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d %H:%M")
    update_user(msg.chat.id, user)
    bot.send_message(msg.chat.id, "💳 Подписка активирована на 30 дней!", reply_markup=main_menu())

# ---------------- Проверка доступа -----------------
def has_access(user):
    now = datetime.now()
    t = user["trial_until"]
    s = user["sub_until"]
    if t and datetime.strptime(t, "%Y-%m-%d %H:%M") > now:
        return True
    if s and datetime.strptime(s, "%Y-%m-%d %H:%M") > now:
        return True
    return False

# ---------------- Добавление профиля -----------------
@bot.message_handler(func=lambda m: m.text == "➕ Добавить профиль")
def add_profile(msg):
    uid = msg.chat.id
    user = get_user(uid)
    if not has_access(user):
        return bot.send_message(uid, "⛔ У вас нет активной подписки!")

    user_dir = f"/data/clients/{uid}"
    os.makedirs(user_dir, exist_ok=True)
    profiles = [f for f in os.listdir(user_dir) if f.endswith(".ovpn")]
    if len(profiles) >= 3:
        return bot.send_message(uid, "❗ Максимум 3 профиля уже создано.")

    bot.send_message(uid, "Введите имя нового профиля:")
    bot.register_next_step_handler(msg, add_profile_step)

def add_profile_step(msg):
    uid = msg.chat.id
    user = get_user(uid)
    name = msg.text.strip()
    user_dir = f"/data/clients/{uid}"
    os.makedirs(user_dir, exist_ok=True)
    profile_file = f"{uid}_{name}.ovpn"

    if profile_file in os.listdir(user_dir):
        return bot.send_message(uid, "❗ Такой профиль уже есть!")

    bot.send_message(uid, f"Создаю профиль <b>{name}</b>...")
    output = run(f"{ADD_SCRIPT} {uid}_{name}")
    bot.send_message(uid, f"<pre>{escape(output)}</pre>")

    path = ovpn_path(uid, name)
    if os.path.exists(path):
        bot.send_document(uid, open(path, "rb"))
        bot.send_message(uid, "✔ Профиль создан!", reply_markup=main_menu())
        user["profiles"].append(name)
        update_user(uid, user)
    else:
        bot.send_message(uid, "❌ Ошибка при создании профиля!", reply_markup=main_menu())

# ---------------- Просмотр профилей -----------------
@bot.message_handler(func=lambda m: m.text == "📄 Мои профили")
def my_profiles(msg):
    uid = msg.chat.id
    user_dir = f"/data/clients/{uid}"
    if not os.path.exists(user_dir):
        return bot.send_message(uid, "📭 У вас нет профилей.")

    profiles = [f.replace(f"{uid}_","").replace(".ovpn","") for f in os.listdir(user_dir) if f.endswith(".ovpn")]
    if not profiles:
        return bot.send_message(uid, "📭 У вас нет профилей.")

    text = "📄 Ваши профили:\n\n" + "\n".join(f"• {p}" for p in profiles)
    bot.send_message(uid, text)

# ---------------- Удаление профиля -----------------
@bot.message_handler(func=lambda m: m.text == "❌ Удалить профиль")
def del_profile(msg):
    uid = msg.chat.id
    user_dir = f"/data/clients/{uid}"
    if not os.path.exists(user_dir):
        return bot.send_message(uid, "❗ У вас нет профилей.")

    profiles = [f.replace(f"{uid}_","").replace(".ovpn","") for f in os.listdir(user_dir) if f.endswith(".ovpn")]
    if not profiles:
        return bot.send_message(uid, "❗ У вас нет профилей.")

    kb = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
    for p in profiles:
        kb.row(p)
    kb.row("Отмена")

    bot.send_message(uid, "Выберите профиль для удаления:", reply_markup=kb)
    bot.register_next_step_handler(msg, del_profile_step)

def del_profile_step(msg):
    uid = msg.chat.id
    name = msg.text.strip()
    user_dir = f"/data/clients/{uid}"

    if name == "Отмена":
        return bot.send_message(uid, "Отменено.", reply_markup=main_menu())

    path = f"{user_dir}/{uid}_{name}.ovpn"
    if not os.path.exists(path):
        return bot.send_message(uid, "❗ Такого профиля нет.", reply_markup=main_menu())

    run(f"{DEL_SCRIPT} {uid}_{name}")
    os.remove(path)
    bot.send_message(uid, "✔ Профиль удалён.", reply_markup=main_menu())

# -------------------
bot.infinity_polling()
