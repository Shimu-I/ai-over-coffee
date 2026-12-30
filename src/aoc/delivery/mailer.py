"""Send the PDF by SMTP (Gmail works with an App Password). Retries transient failures only."""

from __future__ import annotations

import os
import smtplib
import ssl
import time
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path
from typing import Callable, Mapping

TIMEOUT = 30
PHOTO_ID = "front-page"
GMAIL_HINT = ("Login rejected. For Gmail, use an App Password (it needs 2-Step Verification), "
              "not your normal password. Run: scripts/aoc setup")


@dataclass
class MailSettings:
    host: str
    port: int
    user: str
    password: str
    sender: str
    recipients: list[str]

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> MailSettings:
        env = os.environ if env is None else env
        user = env.get("AOC_SMTP_USER", "").strip()
        port_text = env.get("AOC_SMTP_PORT", "").strip() or "587"
        try:
            port = int(port_text)
        except ValueError:
            port = 0
        recipients = [r.strip() for r in env.get("AOC_MAIL_TO", "").replace(";", ",").split(",") if r.strip()]
        return cls(
            host=env.get("AOC_SMTP_HOST", "").strip() or "smtp.gmail.com",
            port=port,
            user=user,
            password=env.get("AOC_SMTP_PASSWORD", "").replace(" ", "").strip(),
            sender=env.get("AOC_MAIL_FROM", "").strip() or user,
            recipients=recipients,
        )

    def missing(self) -> list[str]:
        out = []
        if not self.user:
            out.append("AOC_SMTP_USER")
        if not self.password:
            out.append("AOC_SMTP_PASSWORD")
        if not self.recipients:
            out.append("AOC_MAIL_TO")
        if not self.port:
            out.append("AOC_SMTP_PORT (not a number)")
        return out


@dataclass
class SendResult:
    ok: bool
    attempts: int
    error: str | None = None
    permanent: bool = False


def build_message(settings: MailSettings, pdf_path: Path, subject: str, body: str,
                  html: str | None = None, photo: bytes = b"") -> EmailMessage:
    msg = build_plain_message(settings, subject, body)
    if html:
        msg.add_alternative(html, subtype="html")
        if photo:          # travels inside the email, so nothing is loaded from a server and opening it is not tracked
            msg.get_payload()[-1].add_related(photo, "image", "jpeg", cid=f"<{PHOTO_ID}>", disposition="inline", filename="front-page.jpg")
    msg.add_attachment(pdf_path.read_bytes(), maintype="application", subtype="pdf", filename=pdf_path.name)
    return msg


def connect(settings: MailSettings):
    ctx = ssl.create_default_context()
    if settings.port == 465:
        server = smtplib.SMTP_SSL(settings.host, settings.port, timeout=TIMEOUT, context=ctx)
    else:
        server = smtplib.SMTP(settings.host, settings.port, timeout=TIMEOUT)
        server.ehlo()
        server.starttls(context=ctx)
        server.ehlo()
    return server


def _classify(exc: Exception) -> tuple[str, bool]:
    """Return (message, permanent)."""
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return GMAIL_HINT, True
    if isinstance(exc, (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPNotSupportedError)):
        return f"{type(exc).__name__}: {exc}"[:300], True
    if isinstance(exc, smtplib.SMTPResponseException):
        return f"SMTP {exc.smtp_code}: {exc.smtp_error!r}"[:300], not (400 <= exc.smtp_code < 500)
    if isinstance(exc, (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError, TimeoutError, OSError)):
        return f"{type(exc).__name__}: {exc}"[:300], False
    return f"{type(exc).__name__}: {exc}"[:300], True


def send_email(
    settings: MailSettings,
    msg: EmailMessage,
    *,
    retries: int = 3,
    delays: tuple[float, ...] = (10, 30),
    sleep: Callable[[float], None] = time.sleep,
    connect_fn: Callable[[MailSettings], object] = connect,
) -> SendResult:
    """Try up to `retries` times. Only temporary problems (network, 4xx) are retried; a rejected
    login or recipient stops at once. Once the server has accepted the message we never resend."""
    last = ""
    for attempt in range(1, max(1, retries) + 1):
        server = None
        try:
            server = connect_fn(settings)
            server.login(settings.user, settings.password)
            server.send_message(msg)
        except Exception as exc:  # noqa: BLE001 - classified below
            last, permanent = _classify(exc)
            try:
                if server is not None:
                    server.close()
            except Exception:  # noqa: BLE001
                pass
            if permanent or attempt >= retries:
                return SendResult(False, attempt, last, permanent)
            sleep(delays[min(attempt - 1, len(delays) - 1)] if delays else 0)
            continue
        try:  # the message is already accepted; a failing goodbye must not trigger a resend
            server.quit()
        except Exception:  # noqa: BLE001
            pass
        return SendResult(True, attempt)
    return SendResult(False, retries, last)


def build_plain_message(settings: MailSettings, subject: str, body: str) -> EmailMessage:
    """A text-only email: health alerts as they are, editions before the PDF and HTML are added."""
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.sender if "<" in settings.sender else formataddr(("AI Over Coffee", settings.sender))
    msg["To"] = ", ".join(settings.recipients)
    msg["Date"] = formatdate(localtime=True)
    domain = settings.sender.split("@")[-1] if "@" in settings.sender else "localhost"
    msg["Message-ID"] = make_msgid(domain=domain)
    msg.set_content(body)
    return msg
