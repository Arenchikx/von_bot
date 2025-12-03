#!/usr/bin/env python3
import os
import json
import sys
from datetime import datetime, timezone

LOG_FILE = "/data/logs/openvpn_subscription.log"
DB_FILE = "/data/subscriptions.json"

def log(msg):
    ts = datetime.now(timezone.utc).isoformat()
    try:
        with open(LOG_FILE, "a") as f:
            f.write(f"{ts} {msg}\n")
    except Exception:
        pass

cn = os.getenv("common_name", "")
if not cn:
    log("NO CN")
    sys.exit(1)

log(f"CN={cn}")

if "_" not in cn:
    log("BAD CN FORMAT")
    sys.exit(1)

user_id = cn.split("_")[0]
log(f"user_id={user_id}")

if not os.path.exists(DB_FILE):
    log(f"DB FILE NOT FOUND: {DB_FILE}")
    sys.exit(1)

try:
    with open(DB_FILE) as f:
        db = json.load(f)
except Exception as e:
    log(f"DB LOAD ERROR: {e}")
    sys.exit(1)

if user_id not in db:
    log("USER NOT IN DB")
    sys.exit(1)

sub = db[user_id]
expires_str = sub.get("expires")
active = sub.get("active", False)

log(f"SUB raw: active={active} expires={expires_str}")

if not expires_str:
    log("NO EXPIRES")
    sys.exit(1)

try:
    expires = datetime.fromisoformat(expires_str.replace("Z", "+00:00"))
except Exception as e:
    log(f"PARSE ERROR: {e}")
    sys.exit(1)

now = datetime.now(timezone.utc)

if now > expires:
    log(f"EXPIRED now={now} > {expires} -> DENY")
    sys.exit(1)

if not active:
    log("INACTIVE -> DENY")
    sys.exit(1)

log("ACCESS GRANTED")
sys.exit(0)
