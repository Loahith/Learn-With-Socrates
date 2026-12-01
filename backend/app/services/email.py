"""Email service for Learn with Socrates.
Supports HTTPS Email APIs (Brevo, Resend, or Google Apps Script webhook over port 443 —
required on Render Free Tier where SMTP ports 25/465/587 are blocked) as well as SMTP
with STARTTLS/SSL for local development or paid hosting.
"""
import logging
import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import requests
from flask import current_app

log = logging.getLogger("learn_with_socrates.email")


def is_email_configured():
    cfg = current_app.config
    return bool(
        (cfg.get("BREVO_API_KEY") or "").strip()
        or (cfg.get("RESEND_API_KEY") or "").strip()
        or (cfg.get("EMAIL_WEBHOOK_URL") or "").strip()
        or (cfg.get("MAIL_SERVER") or "").strip()
    )


def is_smtp_configured():
    return is_email_configured()


def _sender_parts():
    raw = (
        current_app.config.get("MAIL_DEFAULT_SENDER")
        or current_app.config.get("MAIL_USERNAME")
        or ""
    ).strip()
    m = re.match(r"^(.*?)\s*<([^>]+)>$", raw)
    if m:
        name = m.group(1).strip() or "Learn with Socrates"
        email = m.group(2).strip()
        return name, email
    if raw and "@" in raw:
        return "Learn with Socrates", raw
    return "Learn with Socrates", "no-reply@learnwithsocrates.com"


def get_default_sender():
    name, email = _sender_parts()
    return f"{name} <{email}>"


_OTP_COPY = {
    "password_reset": {
        "subject": "Your Password Reset Code - Learn with Socrates",
        "title": "Password Reset OTP",
        "subtitle": "Password Reset Request",
        "intro": "We received a request to reset the password for your <strong>Learn with Socrates</strong> account. Use the One-Time Password (OTP) below to proceed:",
        "text_intro": "We received a request to reset your password for Learn with Socrates.",
        "instruction": "Enter this 6-digit code on the reset password screen along with your new password.",
        "disclaimer": "If you did not request this password reset, please ignore this email or change your password if you suspect unauthorized access. Your account remains secure.",
        "text_disclaimer": "If you did not request this reset, please ignore this email.",
    },
    "register": {
        "subject": "Verify Your Email Address - Learn with Socrates",
        "title": "Email Verification OTP",
        "subtitle": "Email Verification",
        "intro": "Welcome to <strong>Learn with Socrates</strong>! Use the One-Time Password (OTP) below to verify your email address and complete your registration:",
        "text_intro": "Welcome to Learn with Socrates! Please verify your email address to complete your registration.",
        "instruction": "Enter this 6-digit code on the registration screen to activate your account.",
        "disclaimer": "If you did not attempt to create an account with Learn with Socrates, you can safely ignore this email.",
        "text_disclaimer": "If you did not attempt to create an account, please ignore this email.",
    },
}


def build_otp_email_html(otp, user_name=None, purpose="password_reset"):
    copy = _OTP_COPY.get(purpose, _OTP_COPY["password_reset"])
    greeting = f"Hello {user_name}," if user_name else "Hello,"
    return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{copy['title']}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #f4f6f8; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #2d3748;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background-color: #f4f6f8; padding: 40px 16px;">
    <tr>
      <td align="center">
        <table width="100%" max-width="520" cellpadding="0" cellspacing="0" style="max-width: 520px; background-color: #ffffff; border-radius: 16px; overflow: hidden; box-shadow: 0 4px 20px rgba(0, 0, 0, 0.06); border: 1px solid #e2e8f0;">
          <!-- Header -->
          <tr>
            <td style="background-color: #1b4332; padding: 28px 32px; text-align: center;">
              <h1 style="margin: 0; color: #ffffff; font-size: 22px; font-weight: 700; letter-spacing: -0.3px;">Learn with Socrates</h1>
              <p style="margin: 6px 0 0; color: #95d5b2; font-size: 13px;">{copy['subtitle']}</p>
            </td>
          </tr>

          <!-- Body -->
          <tr>
            <td style="padding: 36px 32px;">
              <p style="margin: 0 0 16px; font-size: 16px; font-weight: 600; color: #1a202c;">{greeting}</p>
              <p style="margin: 0 0 24px; font-size: 14px; line-height: 1.6; color: #4a5568;">
                {copy['intro']}
              </p>

              <!-- OTP Box -->
              <div style="background-color: #f0fdf4; border: 2px dashed #86efac; border-radius: 12px; padding: 20px; text-align: center; margin: 28px 0;">
                <span style="font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 1.5px; color: #166534; display: block; margin-bottom: 8px;">Your Verification Code</span>
                <span style="font-family: 'Courier New', Courier, monospace; font-size: 36px; font-weight: 800; letter-spacing: 10px; color: #1b4332; display: inline-block;">{otp}</span>
                <span style="font-size: 12px; color: #15803d; display: block; margin-top: 8px;">⏱ Valid for 10 minutes</span>
              </div>

              <p style="margin: 0 0 16px; font-size: 13px; line-height: 1.5; color: #718096;">
                {copy['instruction']}
              </p>
              <p style="margin: 0; font-size: 12px; line-height: 1.5; color: #a0aec0;">
                {copy['disclaimer']}
              </p>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="background-color: #f8fafc; border-top: 1px solid #edf2f7; padding: 20px 32px; text-align: center;">
              <p style="margin: 0; font-size: 12px; color: #718096;">
                Learn with Socrates &bull; Learn Smarter. Think Deeper.
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""


def build_otp_email_text(otp, user_name=None, purpose="password_reset"):
    copy = _OTP_COPY.get(purpose, _OTP_COPY["password_reset"])
    greeting = f"Hello {user_name}," if user_name else "Hello,"
    return f"""{greeting}

{copy['text_intro']}

Your One-Time Password (OTP) verification code is:

    {otp}

This code is valid for 10 minutes.

{copy['text_disclaimer']}

--
Learn with Socrates
Learn Smarter. Think Deeper.
"""


def _send_via_brevo(api_key, to_email, subject, html_content, text_content):
    sender_name, sender_email = _sender_parts()
    resp = requests.post(
        "https://api.brevo.com/v3/smtp/email",
        headers={"api-key": api_key, "Content-Type": "application/json", "Accept": "application/json"},
        json={
            "sender": {"name": sender_name, "email": sender_email},
            "to": [{"email": to_email}],
            "subject": subject,
            "htmlContent": html_content,
            "textContent": text_content,
        },
        timeout=10,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Brevo API {resp.status_code}: {resp.text[:200]}")


def _send_via_resend(api_key, to_email, subject, html_content, text_content):
    resp = requests.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "from": get_default_sender(),
            "to": [to_email],
            "subject": subject,
            "html": html_content,
            "text": text_content,
        },
        timeout=10,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Resend API {resp.status_code}: {resp.text[:200]}")


def _send_via_webhook(webhook_url, secret, to_email, subject, html_content, text_content):
    payload = {
        "to": to_email,
        "subject": subject,
        "html": html_content,
        "text": text_content,
    }
    if secret:
        payload["secret"] = secret
    resp = requests.post(webhook_url, json=payload, timeout=15)
    if resp.status_code >= 400:
        raise RuntimeError(f"Email webhook {resp.status_code}: {resp.text[:200]}")
    ct = (resp.headers.get("Content-Type") or "").lower()
    if "application/json" in ct:
        data = resp.json()
        if data.get("ok") is False:
            raise RuntimeError(f"Email webhook error: {data.get('error', 'unknown error')}")
    elif "text/html" in ct:
        raise RuntimeError("Email webhook returned HTML instead of JSON/OK (ensure Google Apps Script access is set to Anyone).")


def _send_via_smtp(to_email, subject, html_content, text_content):
    cfg = current_app.config
    server_host = cfg.get("MAIL_SERVER")
    server_port = int(cfg.get("MAIL_PORT") or 587)
    username = cfg.get("MAIL_USERNAME") or ""
    password = cfg.get("MAIL_PASSWORD") or ""
    use_tls = cfg.get("MAIL_USE_TLS", True)
    use_ssl = cfg.get("MAIL_USE_SSL", False)

    mime_msg = MIMEMultipart("alternative")
    mime_msg["Subject"] = subject
    mime_msg["From"] = get_default_sender()
    mime_msg["To"] = to_email
    mime_msg.attach(MIMEText(text_content, "plain", "utf-8"))
    mime_msg.attach(MIMEText(html_content, "html", "utf-8"))

    if use_ssl:
        server = smtplib.SMTP_SSL(server_host, server_port, timeout=10)
    else:
        server = smtplib.SMTP(server_host, server_port, timeout=10)
        if use_tls:
            server.starttls()

    if username and password:
        server.login(username, password)

    server.send_message(mime_msg)
    server.quit()


def send_otp_email(to_email, otp, user_name=None, purpose="password_reset"):
    """Sends an OTP email to the recipient via HTTPS API (Brevo/Resend/Webhook) or SMTP.
    Returns (success: bool, info_or_error: str)
    """
    to_email = (to_email or "").strip().lower()
    if not to_email:
        return False, "Recipient email address is required."

    copy = _OTP_COPY.get(purpose, _OTP_COPY["password_reset"])
    subject = copy["subject"]
    html_content = build_otp_email_html(otp, user_name, purpose=purpose)
    text_content = build_otp_email_text(otp, user_name, purpose=purpose)

    if not is_email_configured():
        msg = f"[DEV / EMAIL NOT CONFIGURED] OTP for {to_email}: {otp}"
        log.info(msg)
        print(f"\n========================================\n{msg}\n========================================\n")
        return False, "Email is not configured on the server. The OTP has been logged to server console for local testing."

    cfg = current_app.config
    brevo_key = (cfg.get("BREVO_API_KEY") or "").strip()
    resend_key = (cfg.get("RESEND_API_KEY") or "").strip()
    webhook_url = (cfg.get("EMAIL_WEBHOOK_URL") or "").strip()
    webhook_secret = (cfg.get("EMAIL_WEBHOOK_SECRET") or "").strip()

    try:
        if brevo_key:
            _send_via_brevo(brevo_key, to_email, subject, html_content, text_content)
        elif resend_key:
            _send_via_resend(resend_key, to_email, subject, html_content, text_content)
        elif webhook_url:
            _send_via_webhook(webhook_url, webhook_secret, to_email, subject, html_content, text_content)
        else:
            _send_via_smtp(to_email, subject, html_content, text_content)

        log.info("Successfully sent OTP email to %s", to_email)
        return True, "Email sent successfully."
    except Exception as exc:
        err_msg = f"Failed to send email to {to_email}: {exc}"
        log.error(err_msg)
        if not brevo_key and not resend_key and not webhook_url and isinstance(exc, (TimeoutError, OSError)):
            log.error(
                "SMTP connection failed (%s). Note: Render Free Tier blocks outbound SMTP ports 25/465/587; "
                "configure BREVO_API_KEY, RESEND_API_KEY, or EMAIL_WEBHOOK_URL (HTTPS port 443) instead.",
                exc,
            )
        return False, err_msg
