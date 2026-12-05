import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request

from .db import connect


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 250_000)
    return salt + ":" + digest.hex()


def verify_password(password, stored):
    try:
        salt, digest = stored.split(":")
        return hmac.compare_digest(password_hash(password, salt).split(":")[1], digest)
    except (ValueError, TypeError):
        return False


def create_session(user_id):
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat()
    with connect() as db:
        db.execute("INSERT INTO sessions VALUES (?,?,?)", (hashlib.sha256(token.encode()).hexdigest(), user_id, expires))
    return token


def current_user(request: Request):
    token = request.cookies.get("session")
    if not token:
        raise HTTPException(401, "Sign in required")
    with connect() as db:
        user = db.execute("""SELECT u.* FROM users u JOIN sessions s ON u.id=s.user_id
            WHERE s.token_hash=? AND s.expires_at>?""", (hashlib.sha256(token.encode()).hexdigest(), datetime.now(timezone.utc).isoformat())).fetchone()
    if user is None:
        raise HTTPException(401, "Session expired")
    return dict(user)


def require_admin(user):
    if user["role"] != "admin":
        raise HTTPException(403, "Admin access required")


def can_see(user, doc):
    import json
    return user["role"] in ("admin", "head_office") or doc["package"] == "all" or doc["package"] in json.loads(user["packages"])
