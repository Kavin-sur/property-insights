"""Sending account emails: sign-up codes, password-reset codes and security notices.

Which way mail goes is chosen from environment variables, in this order:
- BREVO_API_KEY (+ MAIL_FROM, optional MAIL_FROM_NAME): Brevo's HTTPS email API. Use this on Render's free plan,
  which blocks the SMTP ports (25, 465 and 587).
- SMTP_HOST (+ SMTP_PORT, SMTP_USER, SMTP_PASSWORD, MAIL_FROM): any SMTP server with STARTTLS, for local runs or
  paid hosting.
- Neither: demonstration mode. Nothing leaves the server. The message is kept in a small in-memory outbox that the
  sign-up page shows to the browser that is signing up, so the flow can still be tried. Demonstration mode switches
  off by itself as soon as a real provider is configured, and can be turned off with MAIL_MODE=off.
"""

from __future__ import annotations

import json
import logging
import os
import smtplib
import ssl
import threading
import urllib.request
from collections import deque
from datetime import UTC, datetime
from email.message import EmailMessage

log = logging.getLogger("mailer")
APP_NAME = "Property Insights"


class MailError(Exception):
    """The provider refused or did not answer."""


def mode() -> str:
    if os.environ.get("BREVO_API_KEY"):
        return "brevo"
    if os.environ.get("SMTP_HOST"):
        return "smtp"
    return "off" if os.environ.get("MAIL_MODE") == "off" else "demo"


_outbox: deque = deque(maxlen=50)
_owners: dict[str, str] = {}  # address -> the browser that signed up with it
_outbox_lock = threading.Lock()


def demo_claim(email: str, browser: str) -> None:
    """Demonstration mode: only the browser that signs up with an address may read that address's messages. Without
    this, anyone could ask for a password-reset code for someone else's account and read it on screen."""
    if mode() == "demo" and browser:
        with _outbox_lock:
            _owners[email.strip().lower()] = browser


def demo_outbox(email: str, browser: str | None) -> list[dict]:
    """Messages kept in demonstration mode for one address, newest first, for the browser that signed up with it."""
    if mode() != "demo":
        return []
    email = email.strip().lower()
    with _outbox_lock:
        if not browser or _owners.get(email) != browser:
            return []
        return [m for m in reversed(_outbox) if m["to"] == email][:5]


def send(to: str, subject: str, text: str) -> None:
    m = mode()
    sender = os.environ.get("MAIL_FROM", "no-reply@propertyinsights.demo")
    name = os.environ.get("MAIL_FROM_NAME", APP_NAME)
    if m == "brevo":
        body = json.dumps(
            {
                "sender": {"email": sender, "name": name},
                "to": [{"email": to}],
                "subject": subject,
                "textContent": text,
            }
        ).encode()
        req = urllib.request.Request(
            "https://api.brevo.com/v3/smtp/email",
            data=body,
            method="POST",
            headers={
                "api-key": os.environ["BREVO_API_KEY"],
                "content-type": "application/json",
                "accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310 - fixed https URL
                if r.status >= 300:
                    raise MailError(f"Brevo answered {r.status}")
        except OSError as e:
            raise MailError(str(e)) from e
    elif m == "smtp":
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = f"{name} <{sender}>", to, subject
        msg.set_content(text)
        try:
            with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "587")), timeout=15) as s:
                s.starttls(context=ssl.create_default_context())
                if os.environ.get("SMTP_USER"):
                    s.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
                s.send_message(msg)
        except (OSError, smtplib.SMTPException) as e:
            raise MailError(str(e)) from e
    elif m == "demo":
        with _outbox_lock:
            _outbox.append(
                {"to": to, "subject": subject, "text": text, "sent_at": datetime.now(UTC).isoformat(timespec="seconds")}
            )
    log.info("mail %s to %s: %s", m, to, subject)


# ---------------------------------------------------------------- the messages
def signup_code(to: str, code: str, minutes: int) -> None:
    send(
        to,
        f"{code} is your {APP_NAME} verification code",
        f"Your verification code is {code}.\n\nEnter it on the sign-up page to confirm this email address. "
        f"It expires in {minutes} minutes and can be used once.\n\nIf you did not try to create an account, you can "
        f"ignore this email. Nobody can use your address without this code.\n\n{APP_NAME}",
    )


def already_registered(to: str) -> None:
    send(
        to,
        f"You already have a {APP_NAME} account",
        f"Someone tried to create a {APP_NAME} account with this email address, but you already have one.\n\n"
        "Log in instead. If you have forgotten your password, choose 'Forgot your password?' on the log-in page.\n\n"
        f"If this was not you, you can ignore this email; your account has not changed.\n\n{APP_NAME}",
    )


def reset_code(to: str, code: str, minutes: int) -> None:
    send(
        to,
        f"{code} is your {APP_NAME} password reset code",
        f"Your password reset code is {code}.\n\nEnter it on the reset page with your new password. It expires in "
        f"{minutes} minutes and can be used once.\n\nIf you did not ask to reset your password, ignore this email; "
        f"your password stays the same.\n\n{APP_NAME}",
    )


def password_changed(to: str) -> None:
    send(
        to,
        f"Your {APP_NAME} password was changed",
        "The password for your account was just changed, and you were signed out on your other devices.\n\n"
        "If you did not do this, reset your password straight away from the log-in page.\n\n"
        f"{APP_NAME}",
    )


def welcome(to: str, name: str) -> None:
    send(
        to,
        f"Welcome to {APP_NAME}",
        f"Hi {name},\n\nYour account is ready. Your dashboard shows the towns you follow and what to look at next.\n\n"
        f"{APP_NAME}",
    )


def support_reset(to: str, code: str, minutes: int) -> None:
    send(
        to,
        f"{code} is your {APP_NAME} password reset code",
        f"Our support team has started a password reset for your account. Your code is {code}.\n\nOn the log-in page, "
        f"choose 'Forgot your password?' and then 'I already have a code'. The code expires in {minutes} minutes.\n\n"
        f"If you did not ask for this, ignore this email; your password stays the same.\n\n{APP_NAME}",
    )


def email_changed(to: str, old: str, new: str) -> None:
    send(
        to,
        f"Your {APP_NAME} email address was changed",
        f"Our support team changed the email address of your account from {old} to {new}. Log in with the new address "
        f"from now on. Your password is the same.\n\nIf you did not ask for this, contact us straight away.\n\n{APP_NAME}",
    )


def account_deleted(to: str) -> None:
    send(
        to,
        f"Your {APP_NAME} account was deleted",
        "Your account has been closed, and your profile, predictions and saved list have been removed.\n\n"
        f"If you did not ask for this, contact us.\n\n{APP_NAME}",
    )
