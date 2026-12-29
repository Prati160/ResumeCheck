"""Sign up, log in and the 5-day free trial. Data is kept in users.db."""
import hashlib
import hmac
import os
import re
import sqlite3
import time
from contextlib import closing

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "users.db")
TRIAL_SECONDS = 5 * 24 * 60 * 60


def _run(sql, args=()):
    with closing(sqlite3.connect(DB)) as con, con:
        con.execute(
            "CREATE TABLE IF NOT EXISTS users"
            "(email TEXT PRIMARY KEY, salt BLOB, password BLOB, joined REAL)"
        )
        return con.execute(sql, args).fetchone()


def _hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def sign_up(email, password):
    email = email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return "Enter a valid email."
    if len(password) < 8:
        return "Password needs at least 8 characters."
    salt = os.urandom(16)
    try:
        _run("INSERT INTO users VALUES (?,?,?,?)", (email, salt, _hash(password, salt), time.time()))
    except sqlite3.IntegrityError:
        return "This email is already registered. Please log in."
    return None


def log_in(email, password):
    row = _run("SELECT salt, password FROM users WHERE email=?", (email.strip().lower(),))
    return bool(row) and hmac.compare_digest(_hash(password, row[0]), row[1])


def days_left(email):
    row = _run("SELECT joined FROM users WHERE email=?", (email.strip().lower(),))
    if not row:
        return 0
    remaining = row[0] + TRIAL_SECONDS - time.time()
    return max(0, int(-(-remaining // 86400)))
