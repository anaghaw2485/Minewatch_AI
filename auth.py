"""Accounts, passwords and login sessions.

There is no public sign-up. Create accounts with manage_users.py, or set
MINEWATCH_ADMIN_USERNAME and MINEWATCH_ADMIN_PASSWORD to create the first one.
"""
import hashlib
import hmac
import os
import secrets
import threading
import time

from database import get_connection

ADMIN = "admin"    # may change data
VIEWER = "viewer"  # may only look

SESSION_SECONDS = 7 * 24 * 3600
MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 200

# After this many failed logins for one name from one address, wait.
MAX_FAILURES = 10
FAILURE_WINDOW_SECONDS = 15 * 60

_failures = {}
_failures_lock = threading.Lock()


class TooManyAttempts(Exception):
    pass


def initialize_auth():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Only a hash of each token is stored, so a leaked database does not
        # hand out working logins.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                expires_at REAL NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (time.time(),))


def create_first_admin():
    """Create the admin from the environment, only when there are no accounts."""
    if list_users():
        return
    username = os.getenv("MINEWATCH_ADMIN_USERNAME", "")
    password = os.getenv("MINEWATCH_ADMIN_PASSWORD", "")
    if username and password:
        add_user(username, password, ADMIN)
        print(f"Created admin account '{username}'.")
    else:
        print("WARNING: no accounts exist, so nobody can log in. "
              "Run: python manage_users.py add YOUR_NAME")


# ---------------- Passwords ----------------

def _scrypt(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5)


def hash_password(password):
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must have {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters."
        )
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{_scrypt(password, salt).hex()}"


def _password_matches(password, stored):
    salt, expected = (bytes.fromhex(part) for part in stored.split(":"))
    return hmac.compare_digest(_scrypt(password, salt), expected)


# Checked when the username is unknown, so both cases take equally long.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


# ---------------- Accounts ----------------

def add_user(username, password, role):
    username = username.strip()
    if not username:
        raise ValueError("Username is required.")
    if role not in (ADMIN, VIEWER):
        raise ValueError("Role must be admin or viewer.")
    password_hash = hash_password(password)
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            (username, password_hash, role),
        )


def set_password(username, password):
    """Change a password and log the account out everywhere."""
    password_hash = hash_password(password)
    with get_connection() as conn:
        updated = conn.execute(
            "UPDATE users SET password_hash = ? WHERE username = ?",
            (password_hash, username),
        ).rowcount
        conn.execute(
            "DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE username = ?)",
            (username,),
        )
    return updated > 0


def remove_user(username):
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE username = ?)",
            (username,),
        )
        return conn.execute("DELETE FROM users WHERE username = ?", (username,)).rowcount > 0


def list_users():
    with get_connection() as conn:
        rows = conn.execute("SELECT username, role FROM users ORDER BY username").fetchall()
    return [dict(row) for row in rows]


# ---------------- Sessions ----------------

def _hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _count_attempt(key):
    """Count this attempt before checking it, so parallel guesses are limited too."""
    now = time.time()
    with _failures_lock:
        for old in [k for k, (_, start) in _failures.items()
                    if now - start > FAILURE_WINDOW_SECONDS]:
            del _failures[old]
        count, start = _failures.get(key, (0, now))
        if count >= MAX_FAILURES:
            raise TooManyAttempts
        _failures[key] = (count + 1, start)


def login(username, password, address):
    """Return (token, user), or None when the name or password is wrong."""
    key = (address, username.strip().lower())
    _count_attempt(key)

    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username.strip(),)
        ).fetchone()
    matches = _password_matches(password, row["password_hash"] if row else _DUMMY_HASH)
    if not row or not matches:
        return None

    with _failures_lock:
        _failures.pop(key, None)
    token = secrets.token_urlsafe(32)
    with get_connection() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (time.time(),))
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
            (_hash_token(token), row["id"], time.time() + SESSION_SECONDS),
        )
    return token, {"username": row["username"], "role": row["role"]}


def user_for_token(token):
    with get_connection() as conn:
        row = conn.execute("""
            SELECT u.username, u.role
            FROM sessions s JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ? AND s.expires_at > ?
        """, (_hash_token(token), time.time())).fetchone()
    return dict(row) if row else None


def logout(token):
    with get_connection() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token),))
