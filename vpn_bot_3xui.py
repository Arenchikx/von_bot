import telebot
import os
import html
import json
import uuid
import base64
import urllib.parse
from datetime import datetime, timedelta, timezone
from threading import Thread
import time

from py3xui import Api, Client as XuiClient, Inbound as XuiInbound

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TOKEN = "8558754458:AAHjZs4nqTdBYdVLivU2jRGmh0iCE07wczE"
bot = telebot.TeleBot(TOKEN, parse_mode="HTML")

# ================= ФАЙЛЫ БД =================
DB_DIR = "/data"
USERS_DB = f"{DB_DIR}/users.json"
PROFILES_DB = f"{DB_DIR}/profiles.json"
SUBSCRIPTIONS_DB = f"{DB_DIR}/subscriptions.json"

# ================= 3X-UI =================
XUI_HOST = "https://asd.your-cloud.msk.ru:27182/McXezexTSyEp51kHDS/"
XUI_USERNAME = "aas"
XUI_PASSWORD = "Aren2003ASA2003"
XUI_USE_TLS_VERIFY = False
XUI_INBOUND_ID = 1
XUI_EXTERNAL_HOST = "asd.your-cloud.msk.ru"
XUI_SERVER_PORT = 4445
VLESS_REMARK_PREFIX = "vpn"

CONNECT_URL = "https://asd.your-cloud.msk.ru/vpn-app/c.html"

# ================= УТИЛИТЫ =================

def escape(t): return html.escape(str(t))

def ensure_file(path, default):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        with open(path, "w") as f: json.dump(default, f, indent=2, ensure_ascii=False)

def load_json(path, default=None):
    if default is None: default = {}
    ensure_file(path, default)
    with open(path) as f: return json.load(f)

def save_json(path, data):
    ensure_file(path, {})
    with open(path, "w") as f: json.dump(data, f, indent=2, ensure_ascii=False)

def datetime_to_ms(dt):
    """Конвертировать datetime в миллисекунды (формат 3x-ui)"""
    return int(dt.timestamp() * 1000)

def ms_to_datetime(ms):
    """Конвертировать миллисекунды в datetime"""
    if not ms or ms == 0:
        return None
    return datetime.fromtimestamp(ms / 1000)

# ================= ПОДПИСКИ =================

def get_subscription(tid):
    subs = load_json(SUBSCRIPTIONS_DB, {})
    return subs.get(str(tid))

def save_subscription(tid, data):
    subs = load_json(SUBSCRIPTIONS_DB, {})
    subs[str(tid)] = data
    save_json(SUBSCRIPTIONS_DB, subs)

def create_subscription(tid, username="", name=""):
    data = {
        "telegram_id": tid,
        "username": username,
        "name": name,
        "status": "expired",
        "expires_at": None,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "trial_used": False,
        "profiles": [],
        "notes": ""
    }
    save_subscription(tid, data)
    return data

def get_or_create_sub(msg):
    tid = msg.chat.id
    sub = get_subscription(tid)
    if not sub:
        username = msg.from_user.username or ""
        name = f"{msg.from_user.first_name or ''} {msg.from_user.last_name or ''}".strip()
        sub = create_subscription(tid, username, name)
    return sub

def is_subscription_active(sub):
    if not sub: return False
    if sub.get("status") == "disabled": return False
    if sub.get("status") == "expired": return False
    
    exp = sub.get("expires_at")
    if not exp: return False
    
    try:
        exp_dt = datetime.strptime(exp, "%Y-%m-%d %H:%M")
        return exp_dt > datetime.now()
    except:
        return False

def activate_subscription(tid, days):
    """Активировать подписку на N дней"""
    sub = get_subscription(tid)
    if not sub: return None
    
    # Если уже активна - продлеваем от текущей даты окончания
    if is_subscription_active(sub):
        try:
            current_exp = datetime.strptime(sub["expires_at"], "%Y-%m-%d %H:%M")
            new_exp = current_exp + timedelta(days=days)
        except:
            new_exp = datetime.now() + timedelta(days=days)
    else:
        new_exp = datetime.now() + timedelta(days=days)
    
    sub["status"] = "active"
    sub["expires_at"] = new_exp.strftime("%Y-%m-%d %H:%M")
    save_subscription(tid, sub)
    
    # Синхронизируем все профили в панели (enable + expiryTime)
    sync_user_profiles_to_panel(tid, enable=True, expiry_dt=new_exp)
    
    return sub

def disable_subscription(tid):
    """Отключить подписку (вручную админом)"""
    sub = get_subscription(tid)
    if not sub: return
    sub["status"] = "disabled"
    save_subscription(tid, sub)
    # Отключаем профили в панели
    sync_user_profiles_to_panel(tid, enable=False, expiry_dt=None)

def expire_subscription(tid):
    """Пометить подписку как истёкшую"""
    sub = get_subscription(tid)
    if not sub: return
    sub["status"] = "expired"
    save_subscription(tid, sub)
    # Отключаем профили в панели
    sync_user_profiles_to_panel(tid, enable=False, expiry_dt=None)

# ================= ПРОФИЛИ =================

def load_profiles():
    return load_json(PROFILES_DB, {})

def save_profiles(data):
    save_json(PROFILES_DB, data)

def get_user_profiles(tid):
    p = load_profiles()
    return p.get(str(tid), {})

def save_profile(tid, name, vless, client_uuid):
    p = load_profiles()
    tid = str(tid)
    if tid not in p: p[tid] = {}
    p[tid][name] = {"vless": vless, "uuid": client_uuid}
    save_profiles(p)
    
    sub = get_subscription(tid)
    if sub:
        if name not in sub.get("profiles", []):
            sub["profiles"] = sub.get("profiles", []) + [name]
            save_subscription(tid, sub)

def delete_profile(tid, name):
    p = load_profiles()
    tid = str(tid)
    if tid in p and name in p[tid]:
        del p[tid][name]
        save_profiles(p)
    
    sub = get_subscription(tid)
    if sub and name in sub.get("profiles", []):
        sub["profiles"].remove(name)
        save_subscription(tid, sub)

def get_profile_vless(tid, name):
    p = get_user_profiles(tid)
    d = p.get(name, {})
    return d.get("vless") if isinstance(d, dict) else None

def get_profile_uuid(tid, name):
    p = get_user_profiles(tid)
    d = p.get(name, {})
    return d.get("uuid") if isinstance(d, dict) else None

# ================= 3X-UI API =================

def get_xui_session():
    s = requests.Session()
    s.verify = XUI_USE_TLS_VERIFY
    s.post(XUI_HOST.rstrip('/') + "/login", data={"username": XUI_USERNAME, "password": XUI_PASSWORD})
    return s

def get_api():
    api = Api(XUI_HOST, XUI_USERNAME, XUI_PASSWORD, use_tls_verify=XUI_USE_TLS_VERIFY)
    api.login()
    return api

def build_vless_link(inbound, uuid_, email):
    rs = inbound.stream_settings.reality_settings
    pk = rs.get("settings").get("publicKey")
    sni = rs.get("serverNames")[0]
    sid = rs.get("shortIds")[0]
    return f"vless://{uuid_}@{XUI_EXTERNAL_HOST}:{XUI_SERVER_PORT}?type=tcp&security=reality&pbk={pk}&fp=chrome&sni={sni}&sid={sid}&spx=%2F#{VLESS_REMARK_PREFIX}-{email}"

def get_panel_clients(tid=None):
    """Получить клиентов из панели"""
    s = get_xui_session()
    r = s.get(XUI_HOST.rstrip('/') + "/panel/api/inbounds/list")
    clients = []
    for inb in r.json().get("obj", []):
        if inb.get("id") == XUI_INBOUND_ID:
            settings = json.loads(inb.get("settings", "{}"))
            for c in settings.get("clients", []):
                email = c.get("email", "")
                client_data = {
                    "email": email,
                    "uuid": c.get("id"),
                    "enable": c.get("enable", True),
                    "expiryTime": c.get("expiryTime", 0)
                }
                if tid:
                    if email.startswith(f"{tid}_"):
                        client_data["name"] = email.split("_", 1)[1] if "_" in email else email
                        clients.append(client_data)
                else:
                    clients.append(client_data)
    return clients

def xui_add_client(tid, name):
    """Добавить клиента в панель с датой истечения из подписки"""
    s = get_xui_session()
    email = f"{tid}_{name}"
    uid = str(uuid.uuid4())
    
    sub = get_subscription(tid)
    enable = is_subscription_active(sub)
    
    # Получаем дату окончания из подписки
    expiry_time = 0
    if sub and sub.get("expires_at"):
        try:
            exp_dt = datetime.strptime(sub["expires_at"], "%Y-%m-%d %H:%M")
            expiry_time = datetime_to_ms(exp_dt)
        except:
            pass
    
    # Создаём клиента через прямой API запрос чтобы установить expiryTime
    url = XUI_HOST.rstrip('/') + "/panel/api/inbounds/addClient"
    payload = {
        "id": XUI_INBOUND_ID,
        "settings": json.dumps({
            "clients": [{
                "id": uid,
                "email": email,
                "enable": enable,
                "expiryTime": expiry_time,
                "flow": "",
                "limitIp": 0,
                "totalGB": 0
            }]
        })
    }
    r = s.post(url, json=payload)
    
    api = get_api()
    inb = api.inbound.get_by_id(XUI_INBOUND_ID)
    vless = build_vless_link(inb, uid, email)
    return vless, uid

def xui_delete_client(client_uuid):
    """Удалить клиента из панели"""
    s = get_xui_session()
    r = s.post(XUI_HOST.rstrip('/') + f"/panel/api/inbounds/{XUI_INBOUND_ID}/delClient/{client_uuid}")
    try:
        return r.json().get("success", False)
    except:
        return r.status_code == 200

def xui_update_client(client_uuid, email, enable, expiry_time=0):
    """Обновить клиента в панели (enable + expiryTime)"""
    s = get_xui_session()
    
    url = XUI_HOST.rstrip('/') + f"/panel/api/inbounds/updateClient/{client_uuid}"
    payload = {
        "id": XUI_INBOUND_ID,
        "settings": json.dumps({
            "clients": [{
                "id": client_uuid,
                "email": email,
                "enable": enable,
                "expiryTime": expiry_time,
                "flow": "",
                "limitIp": 0,
                "totalGB": 0
            }]
        })
    }
    r = s.post(url, json=payload)
    return r.status_code == 200

def sync_user_profiles_to_panel(tid, enable, expiry_dt=None):
    """Синхронизировать все профили пользователя в панель"""
    profiles = get_user_profiles(tid)
    
    expiry_time = 0
    if expiry_dt:
        expiry_time = datetime_to_ms(expiry_dt)
    
    for name, data in profiles.items():
        if isinstance(data, dict) and data.get("uuid"):
            email = f"{tid}_{name}"
            xui_update_client(data["uuid"], email, enable, expiry_time)

def sync_profiles_from_panel(tid):
    """Синхронизировать профили из панели в локальную БД"""
    clients = get_panel_clients(tid)
    panel_names = {c["name"]: c for c in clients}
    
    profiles = load_profiles()
    tid_str = str(tid)
    if tid_str not in profiles:
        profiles[tid_str] = {}
    
    for name, c in panel_names.items():
        if name not in profiles[tid_str]:
            try:
                api = get_api()
                inb = api.inbound.get_by_id(XUI_INBOUND_ID)
                vless = build_vless_link(inb, c["uuid"], c["email"])
            except:
                vless = ""
            profiles[tid_str][name] = {"vless": vless, "uuid": c["uuid"]}
        else:
            profiles[tid_str][name]["uuid"] = c["uuid"]
    
    for name in list(profiles.get(tid_str, {}).keys()):
        if name not in panel_names:
            del profiles[tid_str][name]
    
    save_profiles(profiles)
    
    sub = get_subscription(tid)
    if sub:
        sub["profiles"] = list(panel_names.keys())
        save_subscription(tid, sub)
    
    return list(panel_names.keys())

# ================= СИНХРОНИЗАЦИЯ С ПАНЕЛЬЮ =================

def sync_subscription_from_panel(tid):
    """Синхронизировать подписку из панели (если изменили вручную)"""
    clients = get_panel_clients(tid)
    if not clients:
        return
    
    # Берём данные из первого клиента
    client = clients[0]
    sub = get_subscription(tid)
    if not sub:
        return
    
    # Обновляем enable статус
    if not client.get("enable"):
        if sub.get("status") == "active":
            sub["status"] = "disabled"
            save_subscription(tid, sub)
    
    # Обновляем дату окончания из панели
    exp_ms = client.get("expiryTime", 0)
    if exp_ms and exp_ms > 0:
        exp_dt = ms_to_datetime(exp_ms)
        if exp_dt:
            sub["expires_at"] = exp_dt.strftime("%Y-%m-%d %H:%M")
            if exp_dt > datetime.now() and sub.get("status") != "disabled":
                sub["status"] = "active"
            elif exp_dt <= datetime.now():
                sub["status"] = "expired"
            save_subscription(tid, sub)

# ================= ФОНОВАЯ ПРОВЕРКА =================

def check_expired_subscriptions():
    """Проверяем истёкшие подписки"""
    while True:
        try:
            subs = load_json(SUBSCRIPTIONS_DB, {})
            now = datetime.now()
            
            for tid, sub in subs.items():
                if sub.get("status") == "active":
                    exp = sub.get("expires_at")
                    if exp:
                        try:
                            exp_dt = datetime.strptime(exp, "%Y-%m-%d %H:%M")
                            if exp_dt <= now:
                                print(f"[SUB] Подписка {tid} истекла, отключаю...")
                                expire_subscription(tid)
                        except:
                            pass
        except Exception as e:
            print(f"[SUB] Ошибка: {e}")
        
        time.sleep(60)

# ================= МЕНЮ =================

def main_menu():
    kb = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row("📊 Моя подписка", "💳 Купить")
    kb.row("➕ Добавить профиль", "📄 Мои профили")
    kb.row("❌ Удалить профиль")
    return kb

def build_connect_url(vless):
    b64 = base64.b64encode(vless.encode()).decode()
    return f"{CONNECT_URL}?c={urllib.parse.quote(b64)}"

# ================= HANDLERS =================

@bot.message_handler(commands=['start'])
def cmd_start(msg):
    sub = get_or_create_sub(msg)
    try: 
        sync_profiles_from_panel(msg.chat.id)
        sync_subscription_from_panel(msg.chat.id)
        sub = get_subscription(msg.chat.id)  # перечитываем после синхронизации
    except: pass
    
    status = "✅ Активна" if is_subscription_active(sub) else "❌ Неактивна"
    exp = sub.get("expires_at") or "—"
    
    bot.send_message(msg.chat.id,
        f"👋 <b>VPN Бот</b>\n\n"
        f"📊 Подписка: {status}\n"
        f"📅 До: {exp}\n\n"
        f"Используйте меню ниже:",
        reply_markup=main_menu())

@bot.message_handler(func=lambda m: m.text == "📊 Моя подписка")
def cmd_status(msg):
    sub = get_or_create_sub(msg)
    
    # Синхронизируем из панели
    try:
        sync_subscription_from_panel(msg.chat.id)
        sub = get_subscription(msg.chat.id)
    except: pass
    
    status_emoji = {
        "active": "✅ Активна",
        "expired": "⏰ Истекла",
        "disabled": "🚫 Отключена"
    }
    
    status = status_emoji.get(sub.get("status"), "❓")
    exp = sub.get("expires_at") or "—"
    profiles = sub.get("profiles", [])
    trial = "Да" if sub.get("trial_used") else "Нет"
    
    text = (
        f"📊 <b>Ваша подписка</b>\n\n"
        f"👤 ID: <code>{msg.chat.id}</code>\n"
        f"📌 Статус: {status}\n"
        f"📅 Действует до: <b>{exp}</b>\n"
        f"🎟 Триал использован: {trial}\n"
        f"📱 Профилей: {len(profiles)}\n"
    )
    
    if profiles:
        text += f"\n🔐 Профили: {', '.join(profiles)}"
    
    bot.send_message(msg.chat.id, text, reply_markup=main_menu())

@bot.message_handler(func=lambda m: m.text == "💳 Купить")
def cmd_buy(msg):
    sub = get_or_create_sub(msg)
    
    kb = telebot.types.InlineKeyboardMarkup()
    
    if not sub.get("trial_used"):
        kb.add(telebot.types.InlineKeyboardButton("🎟 Триал (1 день)", callback_data="buy_trial"))
    
    kb.add(telebot.types.InlineKeyboardButton("📅 30 дней", callback_data="buy_30"))
    kb.add(telebot.types.InlineKeyboardButton("📅 90 дней", callback_data="buy_90"))
    
    bot.send_message(msg.chat.id, "💳 <b>Выберите тариф:</b>", reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data.startswith("buy_"))
def cb_buy(call):
    tid = call.message.chat.id
    sub = get_subscription(tid)
    if not sub:
        return bot.answer_callback_query(call.id, "Ошибка", show_alert=True)
    
    action = call.data[4:]
    
    if action == "trial":
        if sub.get("trial_used"):
            return bot.answer_callback_query(call.id, "Триал уже использован!", show_alert=True)
        sub["trial_used"] = True
        save_subscription(tid, sub)
        activate_subscription(tid, 1)
        bot.answer_callback_query(call.id, "🎉 Триал активирован на 1 день!", show_alert=True)
    
    elif action == "30":
        activate_subscription(tid, 30)
        bot.answer_callback_query(call.id, "✅ Подписка на 30 дней активирована!", show_alert=True)
    
    elif action == "90":
        activate_subscription(tid, 90)
        bot.answer_callback_query(call.id, "✅ Подписка на 90 дней активирована!", show_alert=True)
    
    sub = get_subscription(tid)
    bot.edit_message_text(
        f"✅ Подписка активна до: <b>{sub.get('expires_at')}</b>\n\n"
        f"📱 Профили в панели синхронизированы!",
        tid, call.message.message_id
    )

@bot.message_handler(func=lambda m: m.text == "➕ Добавить профиль")
def cmd_add(msg):
    sub = get_or_create_sub(msg)
    if not is_subscription_active(sub):
        return bot.send_message(msg.chat.id, "⛔ Нужна активная подписка!\n\nНажмите 💳 Купить", reply_markup=main_menu())
    
    bot.send_message(msg.chat.id, "Введите имя профиля:")
    bot.register_next_step_handler(msg, step_add_profile)

def step_add_profile(msg):
    tid, name = msg.chat.id, msg.text.strip()
    
    if get_profile_uuid(tid, name):
        return bot.send_message(tid, "❗ Такой профиль уже есть!", reply_markup=main_menu())
    
    bot.send_message(tid, f"⏳ Создаю <b>{escape(name)}</b>...")
    
    try:
        vless, client_uuid = xui_add_client(tid, name)
        save_profile(tid, name, vless, client_uuid)
    except Exception as e:
        return bot.send_message(tid, f"❌ Ошибка: {e}", reply_markup=main_menu())
    
    kb = telebot.types.InlineKeyboardMarkup()
    kb.add(telebot.types.InlineKeyboardButton("🚀 Подключиться", url=build_connect_url(vless)))
    kb.add(telebot.types.InlineKeyboardButton("📋 Копировать", callback_data=f"copy_{name}"))
    
    bot.send_message(tid, f"✅ Профиль <b>{escape(name)}</b> создан!", reply_markup=kb)
    bot.send_message(tid, "Меню:", reply_markup=main_menu())

@bot.callback_query_handler(func=lambda c: c.data.startswith("copy_"))
def cb_copy(call):
    name = call.data[5:]
    vless = get_profile_vless(call.message.chat.id, name)
    if vless:
        bot.send_message(call.message.chat.id, f"<code>{escape(vless)}</code>")
    bot.answer_callback_query(call.id)

@bot.message_handler(func=lambda m: m.text == "📄 Мои профили")
def cmd_profiles(msg):
    tid = msg.chat.id
    try:
        profiles = sync_profiles_from_panel(tid)
    except Exception as e:
        return bot.send_message(tid, f"❌ {e}", reply_markup=main_menu())
    
    if not profiles:
        return bot.send_message(tid, "📭 Нет профилей", reply_markup=main_menu())
    
    for name in profiles:
        vless = get_profile_vless(tid, name)
        kb = telebot.types.InlineKeyboardMarkup()
        if vless:
            kb.add(telebot.types.InlineKeyboardButton("🚀 Подключиться", url=build_connect_url(vless)))
        kb.add(telebot.types.InlineKeyboardButton("📋 Копировать", callback_data=f"copy_{name}"))
        kb.add(telebot.types.InlineKeyboardButton("🗑 Удалить", callback_data=f"del_{name}"))
        bot.send_message(tid, f"🔐 <b>{escape(name)}</b>", reply_markup=kb)
    
    bot.send_message(tid, "👆 Выберите действие", reply_markup=main_menu())

@bot.callback_query_handler(func=lambda c: c.data.startswith("del_"))
def cb_del(call):
    tid, name = call.message.chat.id, call.data[4:]
    client_uuid = get_profile_uuid(tid, name)
    
    if client_uuid and xui_delete_client(client_uuid):
        delete_profile(tid, name)
        bot.answer_callback_query(call.id, f"✅ {name} удалён!", show_alert=True)
        bot.delete_message(tid, call.message.message_id)
    else:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)

@bot.message_handler(func=lambda m: m.text == "❌ Удалить профиль")
def cmd_delete(msg):
    tid = msg.chat.id
    try:
        profiles = sync_profiles_from_panel(tid)
    except:
        profiles = list(get_user_profiles(tid).keys())
    
    if not profiles:
        return bot.send_message(tid, "❗ Нет профилей", reply_markup=main_menu())
    
    kb = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
    for p in profiles:
        kb.row(p)
    kb.row("🔙 Отмена")
    
    bot.send_message(tid, "Выберите профиль:", reply_markup=kb)
    bot.register_next_step_handler(msg, step_delete)

def step_delete(msg):
    tid, name = msg.chat.id, msg.text.strip()
    
    if name == "🔙 Отмена":
        return bot.send_message(tid, "Ок", reply_markup=main_menu())
    
    client_uuid = get_profile_uuid(tid, name)
    if not client_uuid:
        return bot.send_message(tid, "❗ Не найден", reply_markup=main_menu())
    
    if xui_delete_client(client_uuid):
        delete_profile(tid, name)
        bot.send_message(tid, f"✅ {escape(name)} удалён!", reply_markup=main_menu())
    else:
        bot.send_message(tid, "❌ Ошибка удаления", reply_markup=main_menu())

# ================= АДМИН КОМАНДЫ =================

ADMIN_IDS = [983836083]

@bot.message_handler(commands=['admin'])
def cmd_admin(msg):
    if msg.chat.id not in ADMIN_IDS:
        return
    
    bot.send_message(msg.chat.id,
        "👑 <b>Админ-панель</b>\n\n"
        "/users — список пользователей\n"
        "/sub USER_ID DAYS — выдать подписку\n"
        "/disable USER_ID — отключить\n"
        "/enable USER_ID — включить\n"
        "/info USER_ID — инфо о юзере\n"
        "/sync USER_ID — синхронизировать из панели"
    )

@bot.message_handler(commands=['users'])
def cmd_users(msg):
    if msg.chat.id not in ADMIN_IDS:
        return
    
    subs = load_json(SUBSCRIPTIONS_DB, {})
    if not subs:
        return bot.send_message(msg.chat.id, "Нет пользователей")
    
    text = "👥 <b>Пользователи:</b>\n\n"
    for tid, sub in subs.items():
        status = "✅" if sub.get("status") == "active" else "❌"
        name = sub.get("name") or sub.get("username") or tid
        exp = sub.get("expires_at") or "—"
        text += f"{status} <code>{tid}</code> — {name} (до {exp})\n"
    
    bot.send_message(msg.chat.id, text)

@bot.message_handler(commands=['sub'])
def cmd_sub_admin(msg):
    if msg.chat.id not in ADMIN_IDS:
        return
    
    parts = msg.text.split()
    if len(parts) < 3:
        return bot.send_message(msg.chat.id, "Использование: /sub USER_ID DAYS")
    
    try:
        tid = int(parts[1])
        days = int(parts[2])
    except:
        return bot.send_message(msg.chat.id, "Неверный формат")
    
    sub = get_subscription(tid)
    if not sub:
        sub = create_subscription(tid)
    
    activate_subscription(tid, days)
    bot.send_message(msg.chat.id, f"✅ Подписка для {tid} активирована на {days} дней")

@bot.message_handler(commands=['disable'])
def cmd_disable(msg):
    if msg.chat.id not in ADMIN_IDS:
        return
    
    parts = msg.text.split()
    if len(parts) < 2:
        return bot.send_message(msg.chat.id, "Использование: /disable USER_ID")
    
    try:
        tid = int(parts[1])
    except:
        return bot.send_message(msg.chat.id, "Неверный ID")
    
    disable_subscription(tid)
    bot.send_message(msg.chat.id, f"🚫 Подписка {tid} отключена (и в панели тоже)")

@bot.message_handler(commands=['enable'])
def cmd_enable(msg):
    if msg.chat.id not in ADMIN_IDS:
        return
    
    parts = msg.text.split()
    if len(parts) < 2:
        return bot.send_message(msg.chat.id, "Использование: /enable USER_ID")
    
    try:
        tid = int(parts[1])
    except:
        return bot.send_message(msg.chat.id, "Неверный ID")
    
    sub = get_subscription(tid)
    if sub and sub.get("expires_at"):
        try:
            exp_dt = datetime.strptime(sub["expires_at"], "%Y-%m-%d %H:%M")
        except:
            exp_dt = datetime.now() + timedelta(days=1)
        
        sub["status"] = "active"
        save_subscription(tid, sub)
        sync_user_profiles_to_panel(tid, enable=True, expiry_dt=exp_dt)
        bot.send_message(msg.chat.id, f"✅ Подписка {tid} включена")
    else:
        bot.send_message(msg.chat.id, "Нет подписки")

@bot.message_handler(commands=['info'])
def cmd_info(msg):
    if msg.chat.id not in ADMIN_IDS:
        return
    
    parts = msg.text.split()
    if len(parts) < 2:
        return bot.send_message(msg.chat.id, "Использование: /info USER_ID")
    
    try:
        tid = int(parts[1])
    except:
        return bot.send_message(msg.chat.id, "Неверный ID")
    
    sub = get_subscription(tid)
    if not sub:
        return bot.send_message(msg.chat.id, "Пользователь не найден")
    
    bot.send_message(msg.chat.id, f"<pre>{json.dumps(sub, indent=2, ensure_ascii=False)}</pre>")

@bot.message_handler(commands=['sync'])
def cmd_sync(msg):
    if msg.chat.id not in ADMIN_IDS:
        return
    
    parts = msg.text.split()
    if len(parts) < 2:
        return bot.send_message(msg.chat.id, "Использование: /sync USER_ID")
    
    try:
        tid = int(parts[1])
    except:
        return bot.send_message(msg.chat.id, "Неверный ID")
    
    try:
        sync_subscription_from_panel(tid)
        sync_profiles_from_panel(tid)
        sub = get_subscription(tid)
        bot.send_message(msg.chat.id, f"✅ Синхронизировано!\n\n<pre>{json.dumps(sub, indent=2, ensure_ascii=False)}</pre>")
    except Exception as e:
        bot.send_message(msg.chat.id, f"❌ Ошибка: {e}")

# ================= ЗАПУСК =================

if __name__ == "__main__":
    print("🤖 Бот запущен!")
    print(f"📁 Файл подписок: {SUBSCRIPTIONS_DB}")
    
    Thread(target=check_expired_subscriptions, daemon=True).start()
    
    bot.infinity_polling()
