"""SMTP sending with retry/backoff, HTML + plaintext multipart emails."""
import smtplib
import ssl
import time
import logging
from email.message import EmailMessage
from dataclasses import dataclass

logger = logging.getLogger("secret_santa.mailer")


@dataclass
class SendResult:
    receiver_email: str
    ok: bool
    error: str | None = None
    attempts: int = 1


def build_message(sender, receiver_email, giver_name, recipient_name, recipient_wishlist, budget, reveal_date) -> EmailMessage:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender, receiver_email, "🎁 Tu Amigo Invisible ya fue asignado"

    extras = "".join(f"\n{label}: {val}" for label, val in (
        ("Su lista de deseos", recipient_wishlist), ("Presupuesto sugerido", budget), ("Fecha de intercambio", reveal_date)
    ) if val)
    msg.set_content(f"¡Hola!\n\nTu Amigo Invisible es: {recipient_name}\n{extras}\n\n¡Feliz Navidad! 🎄", charset="utf-8")

    extras_html = "".join(f"<p><em>{label}:</em> {val}</p>" for label, val in (
        ("Lista de deseos", recipient_wishlist), ("Presupuesto sugerido", budget), ("Fecha de intercambio", reveal_date)
    ) if val)
    msg.add_alternative(f"""\
<html><body style="font-family:Arial,sans-serif;color:#333;padding:20px;">
<h2 style="color:#c0392b;">🎁 Tu Amigo Invisible</h2>
<p>¡Hola! Le regalarás a: <strong style="font-size:1.2em;">{recipient_name}</strong></p>
{extras_html}<p style="margin-top:24px;">¡Feliz Navidad! 🎄</p>
</body></html>""", subtype="html")
    return msg


def send_with_retry(sender, password, msg, max_retries=3, base_delay_seconds=2.0, debug_smtp=False) -> SendResult:
    """Retries transient SMTP/network errors with exponential backoff; auth errors fail immediately."""
    receiver, last_error = msg["To"], None
    for attempt in range(1, max_retries + 1):
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context()) as server:
                if debug_smtp:
                    server.set_debuglevel(1)
                server.login(sender, password)
                server.send_message(msg)
            return SendResult(receiver, ok=True, attempts=attempt)
        except smtplib.SMTPAuthenticationError as e:
            logger.error("Auth error sending to %s: %s", receiver, e)
            return SendResult(receiver, ok=False, error=str(e), attempts=attempt)
        except (smtplib.SMTPException, OSError) as e:
            last_error = str(e)
            logger.warning("Transient error to %s (attempt %d/%d): %s", receiver, attempt, max_retries, e)
            if attempt < max_retries:
                time.sleep(base_delay_seconds * (2 ** (attempt - 1)))
    return SendResult(receiver, ok=False, error=last_error, attempts=max_retries)