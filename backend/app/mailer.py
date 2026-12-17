"""Send plain-text email over SMTP with STARTTLS (see Settings.smtp_*).

Without SMTP settings, a local run logs the message instead, so password reset can be tried without an email
account. Deployed servers without SMTP never get here: password reset is switched off there.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from app.config import get_settings

logger = logging.getLogger("smarty")


def send_email(to: str, subject: str, body: str) -> None:
    settings = get_settings()
    if not settings.smtp_host:
        logger.info("Email not sent (no SMTP_HOST). To: %s | %s\n%s", to, subject, body)
        return
    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
            smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException):
        # Never shown to the caller (the reset endpoint answers the same either way), but visible in the logs.
        logger.exception("Sending email failed")
