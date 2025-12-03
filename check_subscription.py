#!/usr/bin/env python3
import os
import json
from datetime import datetime, timezone
import sys

BASE_DIR = os.getenv("VPN_DATA_DIR", "/data")

log_file = os.path.join(BASE_DIR, "logs", "openvpn_subscription.log")
db_file = os.path.join(BASE_DIR, "subscriptions.json")


def log(msg):
    os.makedirs(os.path.dirname(log_file), exist_ok=True)
    with open(log_file, "a") as f:
        f.write(f"{datetime.now(timezone.utc)} {msg}\n")


# CN из OpenVPN
client_cn = os.getenv("common_name")

if not client_cn:
    log("NO CN PASSED")
    sys.exit(1)

log(f"CN={client_cn}")

# user_id — всё ДО первого "_"
if "_" not in client_cn:
    log("BAD CN FORMAT")
    sys.exit(1)

user_id = client_cn.split("_")[0]

log(f"user_id={user_id}")

# Загружаем базу
if not os.path.exists(db_file):
    log("DB FILE NOT FOUND")
    sys.exit(1)

with open(db_file) as f:
    db = json.load(f)

# Если user_id нет в базе — доступ запрещён
if user_id not in db:
    log("USER NOT FOUND IN DB")
    sys.exit(1)

sub = db[user_id]

# Читаем данные подписки
expires = datetime.fromisoformat(sub["expires"].replace("Z", "+00:00"))
now = datetime.now(timezone.utc)

log(f"active={sub['active']} expires={expires}")

# Если истекло — делаем active=false
if now > expires:
    sub["active"] = False
    with open(db_file, "w") as f:
        json.dump(db, f, indent=4)
    log("SUB EXPIRED — ACCESS DENIED")
    sys.exit(1)

# Если отключено вручную
if not sub["active"]:
    log("SUB INACTIVE — ACCESS DENIED")
    sys.exit(1)

# Иначе всё ок
log("ACCESS GRANTED")
sys.exit(0)
