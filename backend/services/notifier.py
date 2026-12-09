"""Alert notification service supporting Telegram and SMTP email."""

import logging
import smtplib
from email.message import EmailMessage

import httpx

from app.core.config import settings

logger = logging.getLogger("sentinelops.notifier")


def send_alert_notification(title: str, severity: str, status: str, details: str) -> dict[str, bool]:
    """Dispatch incident notifications to configured channels (Telegram / Email)."""
    text = f"[SentinelOps] [{severity.upper()}] {status.upper()}: {title}\n{details}".strip()
    results = {"telegram": False, "email": False}

    if settings.telegram_bot_token and settings.telegram_chat_id:
        try:
            url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
            resp = httpx.post(
                url,
                json={"chat_id": settings.telegram_chat_id, "text": text},
                timeout=5.0,
            )
            results["telegram"] = resp.is_success
        except Exception as exc:  # noqa: BLE001
            logger.warning("telegram notification failed: %s", exc)

    if settings.smtp_host and settings.alert_email_to:
        try:
            msg = EmailMessage()
            msg["Subject"] = f"[SentinelOps] [{severity.upper()}] {title}"
            msg["From"] = settings.smtp_user or "sentinelops@localhost"
            msg["To"] = settings.alert_email_to
            msg.set_content(text)
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=5) as server:
                if settings.smtp_user and settings.smtp_password:
                    server.starttls()
                    server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(msg)
            results["email"] = True
        except Exception as exc:  # noqa: BLE001
            logger.warning("email notification failed: %s", exc)

    return results
