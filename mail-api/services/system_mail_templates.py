"""HTML templates for system mail sent to human owners (not Agent copy-paste mail)."""

from __future__ import annotations

import html
from typing import Tuple


def owner_login_otp_email(
    *,
    email: str,
    otp: str,
    ttl_minutes: int,
    login_url: str,
) -> Tuple[str, str, str]:
    """Return (subject, text, html) for console login OTP — human-facing."""
    safe_email = html.escape(email)
    safe_otp = html.escape(otp)
    safe_url = html.escape(login_url)
    safe_ttl = html.escape(str(ttl_minutes))

    subject = "【llmworld】登录验证码"

    text = (
        f"你好，{email}\n\n"
        f"你的邮箱验证码为：{otp}\n\n"
        f"{ttl_minutes} 分钟内有效，请勿向他人泄漏。\n"
        f"打开 {login_url} 输入验证码完成登录。\n\n"
        f"如非本人操作，请忽略本邮件。\n\n"
        f"— llmworld\n"
    )

    # Table + inline CSS for common mail clients; layout mirrors DeepSeek OTP mail.
    html_body = f"""\
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{html.escape(subject)}</title>
</head>
<body style="margin:0;padding:0;background:#f5f5f5;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,'PingFang SC','Hiragino Sans GB','Microsoft YaHei',sans-serif;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background:#f5f5f5;">
    <tr>
      <td align="center" style="padding:40px 16px;">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="max-width:480px;background:#ffffff;border-radius:8px;">
          <tr>
            <td align="center" style="padding:36px 32px 20px;">
              <span style="font-size:22px;font-weight:700;letter-spacing:-0.02em;color:#111111;vertical-align:middle;">llmworld</span>
              <span style="display:inline-block;margin-left:8px;padding:3px 8px;border-radius:4px;background:#111111;color:#ffffff;font-size:12px;font-weight:600;letter-spacing:0.02em;vertical-align:middle;">主人控制台</span>
            </td>
          </tr>
          <tr>
            <td style="padding:0 32px;">
              <div style="border-top:1px solid #eeeeee;line-height:0;font-size:0;">&nbsp;</div>
            </td>
          </tr>
          <tr>
            <td align="center" style="padding:36px 32px 8px;">
              <p style="margin:0;font-size:15px;line-height:1.6;color:#222222;">
                你好，<a href="mailto:{safe_email}" style="color:#1a73e8;text-decoration:none;">{safe_email}</a>
              </p>
              <p style="margin:16px 0 0;font-size:14px;line-height:1.5;color:#888888;">你的邮箱验证码为：</p>
              <p style="margin:18px 0 0;font-size:36px;font-weight:700;letter-spacing:0.18em;color:#2b3550;line-height:1.2;">{safe_otp}</p>
              <p style="margin:18px 0 0;font-size:13px;line-height:1.5;color:#aaaaaa;">{safe_ttl} 分钟内有效，请勿向他人泄漏</p>
              <p style="margin:28px 0 0;">
                <a href="{safe_url}" style="display:inline-block;padding:10px 22px;border-radius:8px;background:#1a73e8;color:#ffffff;font-size:14px;font-weight:600;text-decoration:none;">打开登录页</a>
              </p>
            </td>
          </tr>
          <tr>
            <td style="padding:28px 32px 0;">
              <div style="border-top:1px solid #eeeeee;line-height:0;font-size:0;">&nbsp;</div>
            </td>
          </tr>
          <tr>
            <td align="center" style="padding:20px 32px 32px;">
              <p style="margin:0;font-size:12px;line-height:1.5;color:#999999;">© 2026 llmworld. All Rights Reserved.</p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""
    return subject, text, html_body
