"""Accounts, passwords and login sessions.

Anyone can sign up, and always gets an analyst account: it can run analyses and
sees only its own results. Admins are made only with manage_users.py, or from
MINEWATCH_ADMIN_USERNAME and MINEWATCH_ADMIN_PASSWORD for the first account.
"""
import hashlib
import hmac
import os
import re
import secrets
import threading
import time

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from database import get_connection

ADMIN = "admin"      # may change everything and sees everything
ANALYST = "analyst"  # runs analyses, sees only its own results (what sign-up gives)
VIEWER = "viewer"    # looks at sites and Sentinel-2 results; runs nothing
ROLES = (ADMIN, ANALYST, VIEWER)

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,40}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Sign-ups from one address in an hour; stops one script making many accounts.
MAX_SIGNUPS_PER_HOUR = 5
_signups = {}

SESSION_SECONDS = 7 * 24 * 3600
MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 200

# After this many failed logins for one name from one address, wait.
MAX_FAILURES = 10
# And for one name from all addresses together, in case addresses are faked or
# many. Higher, so a stranger cannot easily lock someone else out.
MAX_ACCOUNT_FAILURES = 50
FAILURE_WINDOW_SECONDS = 15 * 60

_failures = {}
_failures_lock = threading.Lock()


class TooManyAttempts(Exception):
    pass


class AccountExists(ValueError):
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
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        for name in ("name", "email"):
            if name not in columns:
                conn.execute(f"ALTER TABLE users ADD COLUMN {name} TEXT")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS users_email ON users(email COLLATE NOCASE) "
            "WHERE email IS NOT NULL"
        )
        conn.execute("CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id)")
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

# Argon2id with OWASP's recommended settings (19 MiB, 2 passes): about 50 ms on a
# laptop. The scrypt settings used before took over 600 ms for the same
# protection, which made logins slow on a small server.
_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)


def _scrypt(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5)


def hash_password(password):
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must have {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters."
        )
    return _hasher.hash(password)


def _password_matches(password, stored):
    if stored.startswith("$argon2"):
        try:
            return _hasher.verify(stored, password)
        except (VerificationError, InvalidHashError):
            return False
    # Accounts made before the switch: salt:hash from scrypt.
    salt, expected = (bytes.fromhex(part) for part in stored.split(":"))
    return hmac.compare_digest(_scrypt(password, salt), expected)


def _needs_new_hash(stored):
    return not stored.startswith("$argon2") or _hasher.check_needs_rehash(stored)


# Checked when the username is unknown, so both cases take equally long.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


# ---------------- Accounts ----------------

def add_user(username, password, role, name="", email=None):
    username = username.strip()
    if not username:
        raise ValueError("Username is required.")
    if role not in ROLES:
        raise ValueError("Role must be admin, analyst or viewer.")
    email = email.strip().lower() if email else None
    password_hash = hash_password(password)
    with get_connection() as conn:
        taken = conn.execute(
            "SELECT username = ? COLLATE NOCASE FROM users "
            "WHERE username = ? COLLATE NOCASE OR (email IS NOT NULL AND email = ?)",
            (username, username, email),
        ).fetchone()
        if taken:
            raise AccountExists(
                "That username is taken." if taken[0] else "An account with that email already exists."
            )
        cursor = conn.execute(
            "INSERT INTO users (username, password_hash, role, name, email) VALUES (?, ?, ?, ?, ?)",
            (username, password_hash, role, name.strip(), email),
        )
        return cursor.lastrowid


def sign_up(name, email, username, password, address):
    """Create an analyst account. Public sign-up can never make an admin."""
    name, email, username = name.strip(), email.strip(), username.strip()
    if not 1 <= len(name) <= 100:
        raise ValueError("Enter your name.")
    if len(email) > 254 or not EMAIL_PATTERN.match(email):
        raise ValueError("Enter a valid email address.")
    if not USERNAME_PATTERN.match(username):
        raise ValueError("Username: 3 to 40 letters, numbers, dots, dashes or underscores.")

    now = time.time()
    with _failures_lock:
        recent = [t for t in _signups.get(address, []) if now - t < 3600]
        if len(recent) >= MAX_SIGNUPS_PER_HOUR:
            raise TooManyAttempts
        _signups[address] = recent + [now]
    add_user(username, password, ANALYST, name=name, email=email)
    return start_session(username)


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
        rows = conn.execute(
            "SELECT id, username, role, name, email, created_at FROM users ORDER BY username"
        ).fetchall()
    return [dict(row) for row in rows]


# ---------------- Sessions ----------------

def _hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _count_attempt(limits):
    """Count this attempt before checking it, so parallel guesses are limited too.
    limits: {key: most attempts allowed}."""
    now = time.time()
    with _failures_lock:
        for old in [k for k, (_, start) in _failures.items()
                    if now - start > FAILURE_WINDOW_SECONDS]:
            del _failures[old]
        if any(_failures.get(key, (0, now))[0] >= most for key, most in limits.items()):
            raise TooManyAttempts
        for key in limits:
            count, start = _failures.get(key, (0, now))
            _failures[key] = (count + 1, start)


def login(username, password, address):
    """Return (token, user), or None when the name or password is wrong."""
    with get_connection() as conn:
        # Either the username or the email address works.
        row = conn.execute(
            "SELECT * FROM users WHERE username = ? OR (email IS NOT NULL AND email = ?)",
            (username.strip(), username.strip().lower()),
        ).fetchone()
    # One count per account, whether its username or its email is typed.
    name = (row["username"] if row else username.strip()).lower()
    key, account_key = (address, name), ("any address", name)
    _count_attempt({key: MAX_FAILURES, account_key: MAX_ACCOUNT_FAILURES})
    matches = _password_matches(password, row["password_hash"] if row else _DUMMY_HASH)
    if not row or not matches:
        return None

    with _failures_lock:
        _failures.pop(key, None)
        # Only take back this attempt: the owner logging in must not give
        # someone who is guessing a fresh start.
        if account_key in _failures:
            count, start = _failures[account_key]
            _failures[account_key] = (count - 1, start)
    if _needs_new_hash(row["password_hash"]):
        # Upgrade an older hash now that the password is known to be right.
        with get_connection() as conn:
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                         (_hasher.hash(password), row["id"]))
    return start_session(row["username"])


def _public(row):
    return {"id": row["id"], "username": row["username"], "role": row["role"],
            "name": row["name"] or "", "email": row["email"] or ""}


def start_session(username):
    """Log a user in: return (token, user)."""
    token = secrets.token_urlsafe(32)
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        # Expired sessions are cleared now and then, not at every login.
        if secrets.randbelow(20) == 0:
            conn.execute("DELETE FROM sessions WHERE expires_at < ?", (time.time(),))
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
            (_hash_token(token), row["id"], time.time() + SESSION_SECONDS),
        )
    return token, _public(row)


def user_for_token(token):
    with get_connection() as conn:
        row = conn.execute("""
            SELECT u.id, u.username, u.role, u.name, u.email
            FROM sessions s JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ? AND s.expires_at > ?
        """, (_hash_token(token), time.time())).fetchone()
    return _public(row) if row else None


def logout(token):
    with get_connection() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token),))
