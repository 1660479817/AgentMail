"""Owner console auth: external email + OTP → owner_session.

Login is also registration (passwordless): first successful OTP for an unbound
external email creates a verified free org (no inbox yet). Independent from
Agent OTP (`/v0/agent/human` / verify) and from provision_rate.
"""

from __future__ import annotations

import logging
import secrets
from typing import Any, Optional

from auth import hash_token
from config import ENV, MAIL_DOMAIN, PUBLIC_BASE
from db import Store
from errors import raise_error
from timeutil import new_id, parse_utc, utc_after, utc_now

log = logging.getLogger("owner_auth")

OTP_TTL_MINUTES = 10
OTP_MAX_ATTEMPTS = 5
SESSION_TTL_DAYS = 7
DEVICE_TTL_DAYS = 90
MIN_INTERVAL_SEC = 60
MAX_PER_DAY = 10

_REQUEST_OK_MESSAGE = "验证码已发送，请查收邮箱（可能稍有延迟）。"


def _normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def _assert_external(email: str) -> str:
    """Validate syntax + domain MX; return normalized address.

    Can detect: malformed address, domain with no MX / NXDOMAIN, platform domain.
    Cannot detect: mailbox local-part that does not exist at a real provider
    (chenheng123@perfxlab.com still looks deliverable if perfxlab.com has MX).
    """
    if not email or "@" not in email:
        raise_error(
            422,
            "validation_error",
            "请输入有效的邮箱地址",
            code="invalid_email_format",
        )

    local, _, domain = email.partition("@")
    if domain.lower() == MAIL_DOMAIN.lower():
        raise_error(
            422,
            "validation_error",
            f"请使用外部邮箱登录，不能使用 @{MAIL_DOMAIN}",
            code="human_email_platform_domain",
            fix=f"Use the external owner mailbox, not @{MAIL_DOMAIN}",
        )

    try:
        from email_validator import (
            EmailSyntaxError,
            EmailUndeliverableError,
            validate_email,
        )

        # Syntax always; MX/NXDOMAIN when DNS is available.
        info = validate_email(email, check_deliverability=True)
        return str(info.normalized).lower()
    except EmailUndeliverableError:
        raise_error(
            422,
            "validation_error",
            "该邮箱域名无法接收邮件，请检查是否拼写错误",
            code="email_domain_undeliverable",
            fix="Check the domain spelling, or use another mailbox",
        )
    except EmailSyntaxError:
        raise_error(
            422,
            "validation_error",
            "邮箱格式不正确",
            code="invalid_email_format",
            fix="Use a normal address like you@company.com",
        )


def _find_org(store: Store, email: str) -> Optional[dict[str, Any]]:
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM users WHERE email=? COLLATE NOCASE", (email,)
        ).fetchone()
    return dict(row) if row else None


def _rate_check_and_bump(store: Store, email: str, *, bump: bool) -> Optional[int]:
    """Return wait_seconds if blocked; if bump and allowed, increment counters."""
    now = utc_now()
    day = now[:10]
    with store.conn() as c:
        row = c.execute(
            "SELECT last_at, day, day_count FROM owner_otp_rate WHERE human_email=? COLLATE NOCASE",
            (email,),
        ).fetchone()
        if row:
            last = parse_utc(row["last_at"])
            now_dt = parse_utc(now)
            if last and now_dt:
                wait = MIN_INTERVAL_SEC - int((now_dt - last).total_seconds())
                if wait > 0:
                    return wait
            day_count = int(row["day_count"] or 0)
            if row["day"] == day and day_count >= MAX_PER_DAY:
                raise_error(
                    429,
                    "rate_limited",
                    f"max {MAX_PER_DAY} login OTP emails per day for this address",
                    code="owner_otp_daily_limit",
                    fix="Try again tomorrow or use an existing session",
                )
            if not bump:
                return None
            new_count = day_count + 1 if row["day"] == day else 1
            c.execute(
                "UPDATE owner_otp_rate SET last_at=?, day=?, day_count=? WHERE human_email=? COLLATE NOCASE",
                (now, day, new_count, email),
            )
        else:
            if not bump:
                return None
            c.execute(
                "INSERT INTO owner_otp_rate(human_email,last_at,day,day_count) VALUES(?,?,?,1)",
                (email, now, day),
            )
    return None


def _send_otp_email(email: str, otp: str) -> None:
    from services.mail_send import build_and_send
    from services.system_mail_templates import owner_login_otp_email

    from_addr = ENV.get("MAIL_FROM") or f"noreply@{MAIL_DOMAIN}"
    subject, text, html = owner_login_otp_email(
        email=email,
        otp=otp,
        ttl_minutes=OTP_TTL_MINUTES,
        login_url=f"{PUBLIC_BASE}/login",
    )
    build_and_send(
        from_addr=from_addr,
        to=[email],
        subject=subject,
        text=text,
        html=html,
        raise_on_error=True,
    )


def request_login_otp(store: Store, email: str) -> dict[str, Any]:
    """Send login OTP. Unbound emails are allowed — account is created on verify."""
    email = _assert_external(_normalize_email(email))

    org = _find_org(store, email)
    # Placeholder until verify creates/resolves the org (schema: user_id NOT NULL).
    user_id = org["user_id"] if org else ""

    wait = _rate_check_and_bump(store, email, bump=False)
    if wait is not None:
        raise_error(
            429,
            "rate_limited",
            f"wait {wait}s before requesting another login code",
            code="owner_otp_rate_limited",
            fix=f"Retry after {wait} seconds",
            extra={"retry_after_seconds": wait},
        )

    now = utc_now()
    with store.conn() as c:
        existing = c.execute(
            "SELECT * FROM owner_otp WHERE human_email=? COLLATE NOCASE", (email,)
        ).fetchone()
        otp: str
        if (
            existing
            and existing["expires_at"]
            and str(existing["expires_at"]) > now
            and existing["otp"]
        ):
            otp = existing["otp"]
            expires_at = existing["expires_at"]
        else:
            otp = f"{secrets.randbelow(1_000_000):06d}"
            expires_at = utc_after(minutes=OTP_TTL_MINUTES)

    try:
        _send_otp_email(email, otp)
    except Exception as e:
        log.exception("owner OTP send failed: %s", e)
        raise_error(
            502,
            "otp_send_failed",
            "failed to send login code email",
            code="otp_send_failed",
            fix="Retry after a minute; check SMTP / MAIL_FROM",
        )

    # Count only successful deliveries toward the flood budget.
    _rate_check_and_bump(store, email, bump=True)

    with store.conn() as c:
        # Reusing the same OTP must not reset attempts (anti-bruteforce).
        c.execute(
            "INSERT INTO owner_otp(human_email,user_id,otp,expires_at,attempts,last_sent_at,created_at)"
            " VALUES(?,?,?,?,0,?,?)"
            " ON CONFLICT(human_email) DO UPDATE SET"
            " user_id=excluded.user_id, otp=excluded.otp, expires_at=excluded.expires_at,"
            " attempts=CASE WHEN owner_otp.otp=excluded.otp THEN owner_otp.attempts ELSE 0 END,"
            " last_sent_at=excluded.last_sent_at",
            (email, user_id, otp, expires_at, now, now),
        )

    return {
        "ok": True,
        "email": email,
        "message": _REQUEST_OK_MESSAGE,
        "cooldown_seconds": MIN_INTERVAL_SEC,
        "expires_in_minutes": OTP_TTL_MINUTES,
    }


def verify_login_otp(store: Store, email: str, otp_code: str) -> dict[str, Any]:
    # Verify path: syntax only (skip DNS) — OTP already proves mailbox control.
    email = _normalize_email(email)
    if not email or "@" not in email:
        raise_error(422, "validation_error", "请输入有效的邮箱地址", code="invalid_email_format")
    local, _, domain = email.partition("@")
    if not local or domain.lower() == MAIL_DOMAIN.lower():
        raise_error(
            422,
            "validation_error",
            f"请使用外部邮箱登录，不能使用 @{MAIL_DOMAIN}",
            code="human_email_platform_domain",
        )
    try:
        from email_validator import EmailNotValidError, validate_email

        email = str(validate_email(email, check_deliverability=False).normalized).lower()
    except EmailNotValidError:
        raise_error(422, "validation_error", "邮箱格式不正确", code="invalid_email_format")
    otp_code = (otp_code or "").strip()
    if not otp_code.isdigit() or len(otp_code) != 6:
        raise_error(
            422,
            "validation_error",
            "otp_code must be a 6-digit code",
            code="validation_error",
        )

    now = utc_now()
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM owner_otp WHERE human_email=? COLLATE NOCASE", (email,)
        ).fetchone()
        if not row:
            raise_error(
                400,
                "otp_missing",
                "no login code issued; request one first",
                code="otp_missing",
                fix="POST /v0/extensions/llmworld/owner/login/request",
            )
        if row["expires_at"] and str(row["expires_at"]) < now:
            c.execute("DELETE FROM owner_otp WHERE human_email=? COLLATE NOCASE", (email,))
            raise_error(
                410,
                "gone",
                "login code expired; request a new one",
                code="otp_expired",
            )
        attempts = int(row["attempts"] or 0)
        if attempts >= OTP_MAX_ATTEMPTS:
            raise_error(
                429,
                "rate_limited",
                "too many OTP attempts; request a new code after cooldown",
                code="otp_attempts_exceeded",
            )
        if otp_code != row["otp"]:
            c.execute(
                "UPDATE owner_otp SET attempts=? WHERE human_email=? COLLATE NOCASE",
                (attempts + 1, email),
            )
            raise_error(
                401,
                "unauthorized",
                "invalid login code",
                code="otp_invalid",
                fix="Check the email or request a new code",
            )
        pending_user_id = (row["user_id"] or "").strip()
        c.execute("DELETE FROM owner_otp WHERE human_email=? COLLATE NOCASE", (email,))

    # Passwordless signup: first verify for an unbound email creates the org.
    from services.agent_provision import find_or_create_owner_org

    if pending_user_id:
        with store.conn() as c:
            exists = c.execute(
                "SELECT 1 FROM users WHERE user_id=?", (pending_user_id,)
            ).fetchone()
        if exists:
            user_id = pending_user_id
        else:
            user_id, _ = find_or_create_owner_org(store, email)
    else:
        user_id, _ = find_or_create_owner_org(store, email)

    session = _issue_session(store, user_id=user_id, email=email)
    device = _issue_device(store, user_id=user_id, email=email)
    return {
        **session,
        **device,
        "message": "Store owner_session as Bearer; keep device_token for trusted-device login.",
    }


def _issue_session(store: Store, *, user_id: str, email: str) -> dict[str, Any]:
    raw = "ow_" + secrets.token_urlsafe(32)
    session_id = new_id("osess")
    expires_at = utc_after(hours=SESSION_TTL_DAYS * 24)
    created = utc_now()
    with store.conn() as c:
        c.execute(
            "INSERT INTO owner_sessions(session_id,token_hash,user_id,expires_at,created_at)"
            " VALUES(?,?,?,?,?)",
            (session_id, hash_token(raw), user_id, expires_at, created),
        )
    return {
        "owner_session": raw,
        "session_id": session_id,
        "organization_id": user_id,
        "email": email,
        "expires_at": expires_at,
        "base_url": PUBLIC_BASE,
    }


def _issue_device(store: Store, *, user_id: str, email: str) -> dict[str, Any]:
    raw = "od_" + secrets.token_urlsafe(32)
    device_id = new_id("odev")
    expires_at = utc_after(hours=DEVICE_TTL_DAYS * 24)
    created = utc_now()
    with store.conn() as c:
        c.execute(
            "INSERT INTO owner_devices"
            "(device_id,token_hash,user_id,human_email,expires_at,last_used_at,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (device_id, hash_token(raw), user_id, email, expires_at, created, created),
        )
    return {
        "device_token": raw,
        "device_id": device_id,
        "device_expires_at": expires_at,
    }


def login_with_device(store: Store, device_token: str) -> dict[str, Any]:
    """Exchange a trusted device token for a fresh owner_session."""
    token = (device_token or "").strip()
    if not token or not token.startswith("od_"):
        raise_error(
            401,
            "unauthorized",
            "Invalid device token",
            code="device_invalid",
        )
    now = utc_now()
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM owner_devices WHERE token_hash=?", (hash_token(token),)
        ).fetchone()
        if not row:
            raise_error(
                401,
                "unauthorized",
                "Device not recognized; sign in with email OTP",
                code="device_unknown",
            )
        if row["expires_at"] and str(row["expires_at"]) < now:
            c.execute("DELETE FROM owner_devices WHERE device_id=?", (row["device_id"],))
            raise_error(
                401,
                "unauthorized",
                "Trusted device expired; sign in with email OTP",
                code="device_expired",
            )
        user = c.execute(
            "SELECT * FROM users WHERE user_id=?", (row["user_id"],)
        ).fetchone()
        if not user:
            c.execute("DELETE FROM owner_devices WHERE device_id=?", (row["device_id"],))
            raise_error(401, "unauthorized", "Owner account missing", code="unauthorized")
        # Sliding expiry: each successful use extends the device trust window.
        new_expires = utc_after(hours=DEVICE_TTL_DAYS * 24)
        device_id = row["device_id"]
        c.execute(
            "UPDATE owner_devices SET last_used_at=?, expires_at=? WHERE device_id=?",
            (now, new_expires, device_id),
        )
        email = (user["email"] or row["human_email"] or "").strip().lower()
        user_id = row["user_id"]

    session = _issue_session(store, user_id=user_id, email=email)
    return {
        **session,
        "device_token": token,
        "device_id": device_id,
        "device_expires_at": new_expires,
        "message": "Signed in via trusted device.",
    }


def revoke_device(store: Store, device_token: str) -> None:
    token = (device_token or "").strip()
    if not token:
        return
    with store.conn() as c:
        c.execute("DELETE FROM owner_devices WHERE token_hash=?", (hash_token(token),))


def logout_session(store: Store, token: str) -> None:
    if not token:
        return
    with store.conn() as c:
        c.execute("DELETE FROM owner_sessions WHERE token_hash=?", (hash_token(token),))


def resolve_owner_session(store: Store, token: str) -> dict[str, Any]:
    """Return {session_id, user_id, email, ...} or raise 401."""
    if not token:
        raise_error(401, "unauthorized", "Missing owner session", code="unauthorized")
    now = utc_now()
    with store.conn() as c:
        row = c.execute(
            "SELECT * FROM owner_sessions WHERE token_hash=?", (hash_token(token),)
        ).fetchone()
        if not row:
            raise_error(401, "unauthorized", "Invalid owner session", code="unauthorized")
        if row["expires_at"] and str(row["expires_at"]) < now:
            c.execute("DELETE FROM owner_sessions WHERE session_id=?", (row["session_id"],))
            raise_error(401, "unauthorized", "Owner session expired", code="session_expired")
        user = c.execute(
            "SELECT * FROM users WHERE user_id=?", (row["user_id"],)
        ).fetchone()
    if not user:
        raise_error(401, "unauthorized", "Owner account missing", code="unauthorized")
    return {
        "session_id": row["session_id"],
        "user_id": row["user_id"],
        "email": user["email"],
        "plan": user["plan"] if "plan" in user.keys() and user["plan"] else "default",
        "verified": bool(user["verified"]),
        "display_name": user["display_name"] if "display_name" in user.keys() else None,
        "expires_at": row["expires_at"],
    }
