"""Send the rendered newsletter. Provider-agnostic: Resend or SMTP (Gmail).

Switch with EMAIL_PROVIDER=resend|smtp. Recipients are loaded from the CSV file
or from Supabase (SUBSCRIBER_SOURCE). Each recipient is sent individually so they
never see each other's addresses, and each gets a personalised unsubscribe link.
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

# Placeholder in the rendered HTML/text, swapped per-recipient at send time.
UNSUB_PLACEHOLDER = "__UNSUB_URL__"


def load_subscribers() -> list[dict]:
    """Return active subscribers as [{name, email, token}]. Source is CSV or Supabase."""
    if config.SUBSCRIBER_SOURCE == "supabase":
        return _load_from_supabase()
    return _load_from_csv()


def _load_from_csv() -> list[dict]:
    subs = []
    try:
        with open(config.SUBSCRIBERS_FILE, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                email = (row.get("email") or "").strip()
                if email and "@" in email:
                    subs.append({"name": (row.get("name") or "").strip(), "email": email, "token": ""})
    except FileNotFoundError:
        log.error("subscribers.csv not found at %s", config.SUBSCRIBERS_FILE)
    log.info("Loaded %d subscriber(s) from CSV", len(subs))
    return subs


def _load_from_supabase() -> list[dict]:
    """Fetch active subscribers via Supabase's PostgREST endpoint."""
    if not (config.SUPABASE_URL and config.SUPABASE_SERVICE_ROLE_KEY):
        log.error("SUBSCRIBER_SOURCE=supabase but SUPABASE_URL/SERVICE_ROLE_KEY are not set.")
        return []
    url = f"{config.SUPABASE_URL}/rest/v1/subscribers"
    params = {"select": "name,email,unsubscribe_token", "status": "eq.active"}
    headers = {
        "apikey": config.SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {config.SUPABASE_SERVICE_ROLE_KEY}",
    }
    subs = []
    try:
        r = requests.get(url, params=params, headers=headers, timeout=30)
        r.raise_for_status()
        for row in r.json():
            email = (row.get("email") or "").strip()
            if email and "@" in email:
                subs.append({
                    "name": (row.get("name") or "").strip(),
                    "email": email,
                    "token": row.get("unsubscribe_token") or "",
                })
    except Exception as e:
        log.error("Failed to load subscribers from Supabase: %s", e)
    log.info("Loaded %d subscriber(s) from Supabase", len(subs))
    return subs


def _unsub_url(token: str) -> str:
    """Per-recipient unsubscribe link. Prefers the web app; falls back to a mailto."""
    if config.SITE_URL and token:
        return f"{config.SITE_URL}/api/unsubscribe?token={token}"
    if config.SITE_URL:
        return f"{config.SITE_URL}/unsubscribe"
    return f"mailto:{config.FROM_EMAIL}?subject=unsubscribe"


def _personalize(content: str, token: str) -> str:
    return content.replace(UNSUB_PLACEHOLDER, _unsub_url(token))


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
        token = r.get("token", "")
        payload = {
            "from": f"{config.FROM_NAME} <{config.FROM_EMAIL}>",
            "to": [r["email"]],
            "subject": subject,
            "html": _personalize(html, token),
            "text": _personalize(text, token),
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
            token = r.get("token", "")
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = f"{config.FROM_NAME} <{config.FROM_EMAIL}>"
            msg["To"] = r["email"]
            msg.attach(MIMEText(_personalize(text, token), "plain", "utf-8"))
            msg.attach(MIMEText(_personalize(html, token), "html", "utf-8"))
            try:
                server.sendmail(config.FROM_EMAIL, [r["email"]], msg.as_string())
                sent += 1
                log.info("Sent to %s via SMTP", r["email"])
            except Exception as e:
                log.error("SMTP failed for %s: %s", r["email"], e)
    return sent
