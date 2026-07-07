"""Central configuration. Reads from environment / .env file."""
import os
from dotenv import load_dotenv

load_dotenv()


def _get(key, default=None):
    val = os.environ.get(key, default)
    return val.strip() if isinstance(val, str) else val


def _get_int(key, default):
    """Parse an int env var, tolerating blank/garbage values (common in CI)."""
    raw = _get(key, "")
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


# --- The writer (LLM) ---
# Which LLM writes the newsletter: "anthropic" | "openrouter" | "gemini".
LLM_PROVIDER = _get("LLM_PROVIDER", "anthropic").lower()

ANTHROPIC_API_KEY = _get("ANTHROPIC_API_KEY")
OPENROUTER_API_KEY = _get("OPENROUTER_API_KEY")
GEMINI_API_KEY = _get("GEMINI_API_KEY")

# Sensible per-provider default model if NEWSLETTER_MODEL isn't set explicitly.
_DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-4-6",
    "openrouter": "google/gemini-2.5-flash",
    "gemini": "gemini-2.5-flash",
}
NEWSLETTER_MODEL = _get("NEWSLETTER_MODEL") or _DEFAULT_MODELS.get(LLM_PROVIDER, "claude-sonnet-4-6")


def active_llm_key():
    """The API key for the configured LLM_PROVIDER (None if unset)."""
    return {
        "anthropic": ANTHROPIC_API_KEY,
        "openrouter": OPENROUTER_API_KEY,
        "gemini": GEMINI_API_KEY,
    }.get(LLM_PROVIDER)

# --- Email ---
EMAIL_PROVIDER = _get("EMAIL_PROVIDER", "smtp").lower()
FROM_NAME = _get("FROM_NAME", "The 5-Minute Investor")
FROM_EMAIL = _get("FROM_EMAIL", "newsletter@example.com")

RESEND_API_KEY = _get("RESEND_API_KEY")

SMTP_HOST = _get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = _get_int("SMTP_PORT", 587)
SMTP_USER = _get("SMTP_USER")
SMTP_PASS = _get("SMTP_PASS")

# Gmail (and most providers) reject or spam-file a From: that doesn't match the
# authenticated account. If the sender wasn't set (or is left as the placeholder),
# fall back to the SMTP login so a copy-paste setup still delivers.
_PLACEHOLDER_FROMS = {"newsletter@example.com", "you@example.com", ""}
if EMAIL_PROVIDER == "smtp" and SMTP_USER and (FROM_EMAIL in _PLACEHOLDER_FROMS):
    FROM_EMAIL = SMTP_USER

# --- Behaviour ---
DRY_RUN = _get("DRY_RUN", "0") == "1"

# Where rendered issues are saved (also used by DRY_RUN)
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "out")
SUBSCRIBERS_FILE = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "subscribers.csv"
)
