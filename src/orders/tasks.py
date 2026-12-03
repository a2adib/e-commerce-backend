import logging
import smtplib
from email.message import EmailMessage
from celery import Celery
from src.config import settings

logger = logging.getLogger(__name__)

celery_app = Celery(
    "ecommerce_tasks",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)


def _send_smtp_email(to_email: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = settings.SMTP_FROM_EMAIL or settings.SMTP_USER or "noreply@localhost"
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
        if settings.SMTP_USE_TLS:
            server.starttls()
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)


@celery_app.task(name="send_order_confirmation_email")
def send_order_confirmation_email(order_number: str, customer_email: str, total_amount: float):
    """
    Sends an order confirmation email via SMTP when configured; otherwise logs the notification.
    """
    subject = f"Order Confirmation — #{order_number}"
    body = (
        f"Thank you for your order!\n\n"
        f"Order Number: {order_number}\n"
        f"Total Amount: {total_amount:.2f}\n\n"
        f"You can track your order anytime on our website."
    )

    if settings.SMTP_HOST and (settings.SMTP_FROM_EMAIL or settings.SMTP_USER):
        try:
            _send_smtp_email(customer_email, subject, body)
            logger.info(f"[EMAIL] Sent confirmation for Order #{order_number} to {customer_email}")
            return {"status": "sent", "transport": "smtp", "order_number": order_number, "to": customer_email}
        except Exception as exc:
            logger.error(f"[EMAIL] SMTP send failed for Order #{order_number}: {exc}")
            return {"status": "failed", "error": str(exc), "order_number": order_number, "to": customer_email}

    logger.info(
        f"[CELERY] SMTP not configured; logged order confirmation for Order #{order_number} to {customer_email}. Total: {total_amount}"
    )
    return {"status": "logged", "transport": "log", "order_number": order_number, "to": customer_email}
