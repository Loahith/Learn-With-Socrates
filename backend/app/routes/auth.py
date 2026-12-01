import hashlib
import secrets
from datetime import timedelta

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import create_access_token, get_jwt, jwt_required
from pymongo.errors import DuplicateKeyError
from werkzeug.security import check_password_hash, generate_password_hash

from ..db import col, insert, one, update, utcnow
from ..extensions import limiter
from ..serializers import user_dict
from ..services.email import is_smtp_configured, send_otp_email
from ..utils import EMAIL_RE, current_user, default_profile, error, notify, password_problem

bp = Blueprint("auth", __name__)


def _issue_otp(collection, email, extra_fields=None):
    """Generate a 6-digit OTP, invalidate prior unused OTPs for email, and store hashed."""
    otp = f"{secrets.randbelow(900000) + 100000:06d}"
    col(collection).update_many({"email": email, "used": False}, {"$set": {"used": True}})
    doc = {
        "email": email,
        "otp_hash": hashlib.sha256(otp.encode()).hexdigest(),
        "expires_at": utcnow() + timedelta(minutes=10),
        "used": False,
        "attempts": 0,
    }
    if extra_fields:
        doc.update(extra_fields)
    insert(collection, doc)
    return otp


def _verify_otp_record(collection, email, otp, mark_used=False):
    """Validate an OTP for email. Returns (record, None) on success or (None, error_response) on failure."""
    record = one(collection, {"email": email, "used": False}, sort=[("created_at", -1)])
    if not record or record.get("expires_at") < utcnow():
        return None, error("This OTP code is invalid or has expired.", 400)
    if record.get("attempts", 0) >= 5:
        col(collection).update_one({"_id": record["_id"]}, {"$set": {"used": True}})
        return None, error("Too many failed attempts. Please request a new OTP code.", 429)
    if record["otp_hash"] != hashlib.sha256(otp.encode()).hexdigest():
        col(collection).update_one({"_id": record["_id"]}, {"$inc": {"attempts": 1}})
        remaining = 5 - (record.get("attempts", 0) + 1)
        return None, error(f"Incorrect OTP code. {remaining} attempt(s) remaining.", 400)
    if mark_used:
        col(collection).update_one({"_id": record["_id"]}, {"$set": {"used": True}})
    return record, None


def _send_otp_response(email, otp, user_name, purpose, success_message, extra_dev=None):
    """Send an OTP email and build the JSON response without exposing OTPs in production."""
    if not is_smtp_configured() and not current_app.debug:
        return error("Email service is not configured on the server. Please contact support.", 503)

    sent, _ = send_otp_email(email, otp, user_name=user_name, purpose=purpose)
    if is_smtp_configured() and not sent:
        return error("Failed to send verification email. Please try again later.", 500)

    resp = {
        "message": success_message,
        "email_sent": sent,
    }
    if current_app.debug and not is_smtp_configured():
        resp["dev_otp"] = otp
        if extra_dev:
            resp.update(extra_dev)
        current_app.logger.info("DEV OTP (%s) for %s: %s", purpose, email, otp)
    return jsonify(resp)


@bp.post("/register/send-otp")
@limiter.limit("10 per hour")
def register_send_otp():
    d = request.get_json(silent=True) or {}
    name = str(d.get("name") or "").strip()
    email = str(d.get("email") or "").strip().lower()
    pw = d.get("password")

    if name and (len(name) < 2 or len(name) > 120):
        return error("Please enter your name (2-120 characters).")
    if not EMAIL_RE.match(email) or len(email) > 255:
        return error("Please enter a valid email address.")
    if pw is not None:
        problem = password_problem(str(pw))
        if problem:
            return error(problem)
    if one("users", {"email": email}):
        return error("An account with this email already exists.", 409)

    otp = _issue_otp("registration_otps", email)
    return _send_otp_response(
        email,
        otp,
        name or None,
        purpose="register",
        success_message="A 6-digit verification code has been sent to your email.",
    )


@bp.post("/register")
@limiter.limit("10 per hour")
def register():
    d = request.get_json(silent=True) or {}
    name = str(d.get("name") or "").strip()
    email = str(d.get("email") or "").strip().lower()
    pw = str(d.get("password") or "")
    otp = str(d.get("otp") or "").strip()
    if len(name) < 2 or len(name) > 120:
        return error("Please enter your name (2-120 characters).")
    if not EMAIL_RE.match(email) or len(email) > 255:
        return error("Please enter a valid email address.")
    problem = password_problem(pw)
    if problem:
        return error(problem)
    if not otp:
        return error("Please enter the 6-digit email verification OTP.")
    if one("users", {"email": email}):
        return error("An account with this email already exists.", 409)

    _, otp_err = _verify_otp_record("registration_otps", email, otp, mark_used=True)
    if otp_err:
        return otp_err

    try:
        user = insert("users", {"name": name, "email": email, "password_hash": generate_password_hash(pw),
                                "is_active": True, "email_verified": True, "profile": default_profile()})
    except DuplicateKeyError:
        return error("An account with this email already exists.", 409)
    notify(user["_id"], "Welcome to Learn with Socrates", "Upload your first study resource to begin learning.", "success")
    return jsonify(token=create_access_token(identity=str(user["_id"])), user=user_dict(user)), 201


@bp.post("/login")
@limiter.limit("20 per hour")
def login():
    d = request.get_json(silent=True) or {}
    email = str(d.get("email") or "").strip().lower()
    user = one("users", {"email": email})
    if not user or not user.get("is_active") or not check_password_hash(user["password_hash"], str(d.get("password") or "")):
        return error("Incorrect email or password.", 401)
    return jsonify(token=create_access_token(identity=str(user["_id"])), user=user_dict(user))


@bp.post("/logout")
@jwt_required()
def logout():
    jti = get_jwt()["jti"]
    if not one("revoked_tokens", {"jti": jti}):
        insert("revoked_tokens", {"jti": jti, "expires_at": utcnow() + timedelta(hours=13)})
    return jsonify(message="Logged out.")


@bp.get("/profile")
@jwt_required()
def profile():
    return jsonify(user=user_dict(current_user()))


@bp.post("/forgot-password")
@limiter.limit("10 per hour")
def forgot_password():
    email = str((request.get_json(silent=True) or {}).get("email") or "").strip().lower()
    if not email or not EMAIL_RE.match(email):
        return error("Please enter a valid email address.")
    user = one("users", {"email": email})
    if not user:
        return error("No account found with this email address. Please check your email or sign up.", 404)
    if not user.get("is_active"):
        return error("This account is inactive. Please contact support.", 403)

    otp = _issue_otp("password_reset_otps", email, {"user_id": user["_id"]})

    # Also store backward-compatible reset token
    raw = secrets.token_urlsafe(32)
    insert("password_reset_tokens", {
        "user_id": user["_id"],
        "token_hash": hashlib.sha256(raw.encode()).hexdigest(),
        "expires_at": utcnow() + timedelta(minutes=30),
        "used": False,
    })
    cors_origin = current_app.config.get("CORS_ORIGINS", ["http://localhost:5173"])
    base_url = cors_origin[0] if isinstance(cors_origin, list) and cors_origin and cors_origin[0] != "*" else "http://localhost:5173"
    link = f"{base_url}/reset-password?token={raw}&email={email}"

    sent_resp = _send_otp_response(
        email,
        otp,
        user.get("name"),
        purpose="password_reset",
        success_message="A 6-digit OTP code has been sent to your email.",
        extra_dev={"dev_reset_link": link},
    )
    return sent_resp


@bp.post("/verify-otp")
@limiter.limit("20 per hour")
def verify_otp():
    d = request.get_json(silent=True) or {}
    email = str(d.get("email") or "").strip().lower()
    otp = str(d.get("otp") or "").strip()
    if not email or not otp:
        return error("Email and OTP code are required.")
    _, err = _verify_otp_record("password_reset_otps", email, otp, mark_used=False)
    if err:
        return err
    return jsonify(valid=True, message="OTP verified successfully.")


@bp.post("/reset-password")
@limiter.limit("10 per hour")
def reset_password():
    d = request.get_json(silent=True) or {}
    pw = str(d.get("password") or "")
    problem = password_problem(pw)
    if problem:
        return error(problem)

    otp = str(d.get("otp") or "").strip()
    email = str(d.get("email") or "").strip().lower()
    token = str(d.get("token") or "").strip()

    # Flow A: Reset via OTP (email + otp)
    if otp:
        if not email:
            return error("Email is required when resetting password with OTP.", 400)
        record, err = _verify_otp_record("password_reset_otps", email, otp, mark_used=True)
        if err:
            return err

        update("users", record["user_id"], {"password_hash": generate_password_hash(pw)})
        col("password_reset_tokens").update_many({"user_id": record["user_id"], "used": False}, {"$set": {"used": True}})
        notify(record["user_id"], "Password Updated", "Your account password was successfully reset using OTP.", "success")
        return jsonify(message="Password updated successfully. You can log in now.")

    # Flow B: Reset via Token link (backward compatibility)
    if token:
        h = hashlib.sha256(token.encode()).hexdigest()
        t = one("password_reset_tokens", {"token_hash": h, "used": False})
        if not t or t["expires_at"] < utcnow():
            return error("This reset link is invalid or has expired.", 400)
        update("users", t["user_id"], {"password_hash": generate_password_hash(pw)})
        col("password_reset_tokens").update_one({"_id": t["_id"]}, {"$set": {"used": True}})
        # Invalidate any open OTPs for this user
        col("password_reset_otps").update_many({"user_id": t["user_id"], "used": False}, {"$set": {"used": True}})
        notify(t["user_id"], "Password Updated", "Your account password was successfully reset.", "success")
        return jsonify(message="Password updated successfully. You can log in now.")

    return error("Reset token or 6-digit OTP code is required.", 400)
