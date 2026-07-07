"""Send the rendered newsletter. Provider-agnostic: Resend or SMTP (Gmail).

Switch with EMAIL_PROVIDER=resend|smtp. Recipients are loaded from
subscribers.csv. Each recipient is sent individually (or BC-style) so they
never see each other's addresses.
"""
from __future__ import annotations

import csv
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import requests

from . import config

log = logging.getLogger("newsletter.send")


def load_subscribers() -> list[dict]:
    subs = []
    try:
        with open(config.SUBSCRIBERS_FILE, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                email = (row.get("email") or "").strip()
                if email and "@" in email:
                    subs.append({"name": (row.get("name") or "").strip(), "email": email})
    except FileNotFoundError:
        log.error("subscribers.csv not found at %s", config.SUBSCRIBERS_FILE)
    log.info("Loaded %d subscriber(s)", len(subs))
    return subs


def send(subject: str, html: str, text: str, recipients: list[dict]) -> int:
    if not recipients:
        log.warning("No recipients — nothing to send.")
        return 0
    if config.EMAIL_PROVIDER == "resend":
        return _send_resend(subject, html, text, recipients)
    return _send_smtp(subject, html, text, recipients)


def _send_resend(subject, html, text, recipients) -> int:
    if not config.RESEND_API_KEY:
        raise RuntimeError("EMAIL_PROVIDER=resend but RESEND_API_KEY is not set.")
    sent = 0
    for r in recipients:
        payload = {
            "from": f"{config.FROM_NAME} <{config.FROM_EMAIL}>",
            "to": [r["email"]],
            "subject": subject,
            "html": html,
            "text": text,
        }
        resp = requests.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {config.RESEND_API_KEY}"},
            json=payload,
            timeout=30,
        )
        if resp.status_code in (200, 201):
            sent += 1
            log.info("Sent to %s via Resend", r["email"])
        else:
            log.error("Resend failed for %s: %s %s", r["email"], resp.status_code, resp.text[:200])
    return sent


def _send_smtp(subject, html, text, recipients) -> int:
    if not (config.SMTP_USER and config.SMTP_PASS):
        raise RuntimeError("EMAIL_PROVIDER=smtp but SMTP_USER/SMTP_PASS are not set.")
    sent = 0
    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=30) as server:
        server.starttls()
        server.login(config.SMTP_USER, config.SMTP_PASS)
        for r in recipients:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = f"{config.FROM_NAME} <{config.FROM_EMAIL}>"
            msg["To"] = r["email"]
            msg.attach(MIMEText(text, "plain", "utf-8"))
            msg.attach(MIMEText(html, "html", "utf-8"))
            try:
                server.sendmail(config.FROM_EMAIL, [r["email"]], msg.as_string())
                sent += 1
                log.info("Sent to %s via SMTP", r["email"])
            except Exception as e:
                log.error("SMTP failed for %s: %s", r["email"], e)
    return sent
