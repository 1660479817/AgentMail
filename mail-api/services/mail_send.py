from __future__ import annotations

import base64
import smtplib
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Any, Optional

from config import ENV, MAIL_DOMAIN


def build_and_send(
    *,
    from_addr: str,
    to: list[str],
    subject: str,
    text: Optional[str] = None,
    html: Optional[str] = None,
    cc: Optional[list[str]] = None,
    bcc: Optional[list[str]] = None,
    reply_to: Optional[list[str]] = None,
    in_reply_to: Optional[str] = None,
    references: Optional[list[str]] = None,
    attachments: Optional[list[dict[str, Any]]] = None,
    message_id: Optional[str] = None,
    raise_on_error: bool = False,
    extra_headers: Optional[dict[str, str]] = None,
    smtp_user: Optional[str] = None,
    smtp_password: Optional[str] = None,
) -> str:
    msg = EmailMessage()
    mid = message_id or make_msgid(domain=MAIL_DOMAIN)
    if not mid.startswith("<"):
        mid = f"<{mid}>"
    msg["Message-ID"] = mid
    msg["From"] = from_addr
    msg["To"] = ", ".join(to)
    if cc:
        msg["Cc"] = ", ".join(cc)
    if reply_to:
        msg["Reply-To"] = ", ".join(reply_to)
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
    if references:
        msg["References"] = " ".join(references)
    msg["Subject"] = subject or ""
    msg["Date"] = formatdate(localtime=False)
    for hk, hv in (extra_headers or {}).items():
        if hk and hv is not None and hk not in msg:
            msg[hk] = str(hv)

    if html and text:
        msg.set_content(text)
        msg.add_alternative(html, subtype="html")
    elif html:
        msg.set_content(html, subtype="html")
    else:
        msg.set_content(text or "")

    for att in attachments or []:
        filename = att.get("filename") or "attachment"
        content_b64 = att.get("content") or att.get("content_base64") or ""
        data = base64.b64decode(content_b64)
        maintype, subtype = "application", "octet-stream"
        ctype = att.get("content_type") or att.get("contentType")
        if ctype and "/" in ctype:
            maintype, subtype = ctype.split("/", 1)
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=filename)

    host = ENV.get("SMTP_HOST", "127.0.0.1")
    port = int(ENV.get("SMTP_PORT", "2525"))
    # Prefer explicit per-mailbox credentials (inbox send); else platform SMTP (OTP / system mail).
    user = ENV.get("SMTP_USER") or "" if smtp_user is None else smtp_user
    password = ENV.get("SMTP_PASS") or "" if smtp_password is None else smtp_password
    recipients = list(to) + list(cc or []) + list(bcc or [])

    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=30) as s:
                if user:
                    s.login(user, password)
                s.send_message(msg, from_addr=from_addr, to_addrs=recipients)
        else:
            with smtplib.SMTP(host, port, timeout=30) as s:
                if port == 587:
                    s.starttls()
                if user:
                    s.login(user, password)
                s.send_message(msg, from_addr=from_addr, to_addrs=recipients)
    except (OSError, smtplib.SMTPException) as e:
        if raise_on_error:
            raise
        # Local / offline: accept into store anyway
        pass

    return mid.strip("<>")
