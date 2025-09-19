import sqlite3
from typing import Optional

DB_PATH = "bot.db"

def _conn():
    return sqlite3.connect(DB_PATH)

def init_db():
    with _conn() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                agreed INTEGER DEFAULT 0,
                subscription INTEGER DEFAULT 0,
                last_free_image_date TEXT,
                last_free_photo_date TEXT,
                free_photo_count INTEGER DEFAULT 0,
                pending_action TEXT
            )
            """
        )

def ensure_user(u):
    uid = u.id if hasattr(u, "id") else int(u)
    with _conn() as c:
        c.execute("INSERT OR IGNORE INTO users(user_id) VALUES (?)", (uid,))

def check_agreement(user_id: int) -> bool:
    with _conn() as c:
        row = c.execute("SELECT agreed FROM users WHERE user_id=?", (user_id,)).fetchone()
        return bool(row and row[0])

def set_agreement(user_id: int, val: int):
    with _conn() as c:
        c.execute("UPDATE users SET agreed=? WHERE user_id=?", (int(val), user_id))

def set_subscription(user_id: int, val: int):
    with _conn() as c:
        c.execute("UPDATE users SET subscription=? WHERE user_id=?", (int(val), user_id))

def check_subscription(user_id: int) -> bool:
    with _conn() as c:
        row = c.execute("SELECT subscription FROM users WHERE user_id=?", (user_id,)).fetchone()
        return bool(row and row[0])

def get_pending_action(user_id: int) -> Optional[str]:
    with _conn() as c:
        row = c.execute("SELECT pending_action FROM users WHERE user_id=?", (user_id,)).fetchone()
        return row[0] if row and row[0] else None

def set_pending_action(user_id: int, action: Optional[str]):
    with _conn() as c:
        c.execute("UPDATE users SET pending_action=? WHERE user_id=?", (action, user_id))

def get_last_free_image_date(user_id: int) -> Optional[str]:
    with _conn() as c:
        row = c.execute("SELECT last_free_image_date FROM users WHERE user_id=?", (user_id,)).fetchone()
        return row[0] if row and row[0] else None

def set_last_free_image_date(user_id: int, d: str):
    with _conn() as c:
        c.execute("UPDATE users SET last_free_image_date=? WHERE user_id=?", (d, user_id))

def get_photo_quota_state(user_id: int):
    with _conn() as c:
        row = c.execute(
            "SELECT last_free_photo_date, free_photo_count FROM users WHERE user_id=?",
            (user_id,),
        ).fetchone()
        return (row[0], row[1]) if row else (None, 0)

def inc_photo_quota(user_id: int, today: str):
    with _conn() as c:
        last, cnt = get_photo_quota_state(user_id)
        if last != today:
            c.execute(
                "UPDATE users SET last_free_photo_date=?, free_photo_count=? WHERE user_id=?",
                (today, 1, user_id),
            )
        else:
            c.execute(
                "UPDATE users SET free_photo_count=free_photo_count+1 WHERE user_id=?",
                (user_id,),
            )
