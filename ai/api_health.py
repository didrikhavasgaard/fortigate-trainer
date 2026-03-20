"""
API health checker: validates Anthropic key, tracks token usage, sends Telegram alerts.

Status values:
  ACTIVE   – key works, credits available
  NO_CREDS – key valid but billing error (no credits)
  INVALID  – key rejected (auth error)
  OFFLINE  – cannot reach Anthropic API
  UNKNOWN  – not yet checked
"""
import json
import os
import ssl
import time
import urllib.request
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional

import anthropic

USAGE_PATH = Path(__file__).parent.parent / "data" / "token_usage.json"

# Alert thresholds (cumulative tokens across all sessions)
ALERT_THRESHOLDS = [100_000, 250_000, 500_000, 1_000_000]

# Minimum seconds between Telegram messages of the same type
TELEGRAM_COOLDOWN = 3600  # 1 hour


@dataclass
class UsageStats:
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    session_input_tokens: int = 0
    session_output_tokens: int = 0
    last_check_status: str = "UNKNOWN"
    last_check_ts: float = 0.0
    last_alert_threshold: int = 0
    last_telegram_ts: float = 0.0
    billing_error_count: int = 0

    @property
    def total_tokens(self) -> int:
        return self.total_input_tokens + self.total_output_tokens

    @property
    def session_tokens(self) -> int:
        return self.session_input_tokens + self.session_output_tokens

    def add_usage(self, input_tokens: int, output_tokens: int):
        self.total_input_tokens  += input_tokens
        self.total_output_tokens += output_tokens
        self.session_input_tokens += input_tokens
        self.session_output_tokens += output_tokens

    def save(self):
        USAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
        USAGE_PATH.write_text(json.dumps(asdict(self), indent=2))

    @classmethod
    def load(cls) -> "UsageStats":
        if USAGE_PATH.exists():
            try:
                data = json.loads(USAGE_PATH.read_text())
                s = cls()
                for k, v in data.items():
                    if hasattr(s, k):
                        setattr(s, k, v)
                # Reset session counters on load (new session)
                s.session_input_tokens = 0
                s.session_output_tokens = 0
                return s
            except Exception:
                pass
        return cls()


# ─── Singleton stats instance ─────────────────────────────────────────────────
_stats: Optional[UsageStats] = None


def get_stats() -> UsageStats:
    global _stats
    if _stats is None:
        _stats = UsageStats.load()
    return _stats


def record_usage(input_tokens: int, output_tokens: int):
    """Call after every Anthropic API response to track token consumption."""
    stats = get_stats()
    stats.add_usage(input_tokens, output_tokens)
    stats.save()
    _check_alert_threshold(stats)


def _check_alert_threshold(stats: UsageStats):
    for threshold in sorted(ALERT_THRESHOLDS, reverse=True):
        if stats.total_tokens >= threshold and stats.last_alert_threshold < threshold:
            stats.last_alert_threshold = threshold
            stats.save()
            msg = (
                f"⚠️ <b>FortiGate Trainer – Token Usage Alert</b>\n\n"
                f"Cumulative tokens have reached <b>{threshold:,}</b>\n"
                f"Total used: <b>{stats.total_tokens:,}</b> "
                f"({stats.total_input_tokens:,} in / {stats.total_output_tokens:,} out)\n\n"
                f"<i>Check your Anthropic billing at console.anthropic.com</i>"
            )
            send_telegram(msg, force=True)
            break


# ─── Anthropic API key health check ──────────────────────────────────────────
def check_api_key(force: bool = False) -> str:
    """
    Returns one of: ACTIVE, NO_CREDS, INVALID, OFFLINE, UNKNOWN.
    Result is cached for 5 minutes unless force=True.
    """
    stats = get_stats()
    age = time.time() - stats.last_check_ts

    if not force and stats.last_check_status != "UNKNOWN" and age < 300:
        return stats.last_check_status

    api_key = os.getenv("ANTHROPIC_API_KEY", "")
    if not api_key:
        stats.last_check_status = "INVALID"
        stats.last_check_ts = time.time()
        stats.save()
        return "INVALID"

    try:
        client = anthropic.Anthropic(api_key=api_key)
        # Cheapest possible call — 1 output token on Haiku
        r = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=1,
            messages=[{"role": "user", "content": "1"}],
        )
        record_usage(r.usage.input_tokens, r.usage.output_tokens)
        status = "ACTIVE"

    except anthropic.AuthenticationError:
        status = "INVALID"
    except anthropic.APIStatusError as e:
        err = str(e).lower()
        if "credit" in err or "billing" in err or "402" in str(e.status_code):
            status = "NO_CREDS"
            stats.billing_error_count += 1
            _alert_low_credits(stats)
        else:
            status = "OFFLINE"
    except (anthropic.APIConnectionError, anthropic.APITimeoutError):
        status = "OFFLINE"
    except Exception:
        status = "UNKNOWN"

    stats.last_check_status = status
    stats.last_check_ts = time.time()
    stats.save()
    return status


def _alert_low_credits(stats: UsageStats):
    cooldown_ok = (time.time() - stats.last_telegram_ts) > TELEGRAM_COOLDOWN
    if not cooldown_ok:
        return
    msg = (
        "🚨 <b>FortiGate Trainer – API Credits Exhausted</b>\n\n"
        "The Anthropic API returned a billing error.\n"
        f"Total tokens used this install: <b>{stats.total_tokens:,}</b>\n\n"
        "➡️ <a href='https://console.anthropic.com/settings/billing'>Top up at console.anthropic.com</a>\n\n"
        "<i>Built-in question bank is active as fallback.</i>"
    )
    if send_telegram(msg):
        stats.last_telegram_ts = time.time()
        stats.save()


def status_label(status: str) -> str:
    return {
        "ACTIVE":   "✔ ACTIVE",
        "NO_CREDS": "✘ NO CREDITS",
        "INVALID":  "✘ INVALID KEY",
        "OFFLINE":  "~ OFFLINE",
        "UNKNOWN":  "? UNKNOWN",
    }.get(status, status)


def status_color(status: str) -> str:
    return {
        "ACTIVE":   "#00FF41",
        "NO_CREDS": "#FF6600",
        "INVALID":  "#FF3333",
        "OFFLINE":  "#FFD700",
        "UNKNOWN":  "#888888",
    }.get(status, "#888888")


# ─── Telegram sender ──────────────────────────────────────────────────────────
def send_telegram(message: str, force: bool = False) -> bool:
    """
    Send a message via Telegram bot. Returns True on success.
    Uses SSL verification bypass for corporate proxy environments.
    """
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        return False

    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        payload = json.dumps({
            "chat_id": chat_id,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }).encode()

        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        resp = urllib.request.urlopen(req, context=ctx, timeout=8)
        result = json.loads(resp.read())
        return result.get("ok", False)

    except Exception:
        return False


def send_session_start_notification(player_level: str, xp: int):
    """Notify Telegram that a study session has started."""
    stats = get_stats()
    status = stats.last_check_status
    msg = (
        f"📚 <b>FortiGate Trainer – Session Started</b>\n\n"
        f"Player: <b>{player_level}</b> ({xp:,} XP)\n"
        f"API Status: <b>{status_label(status)}</b>\n"
        f"Total tokens used: <b>{stats.total_tokens:,}</b>"
    )
    send_telegram(msg)


def send_session_summary(correct: int, total: int, xp_earned: int, mode: str, chapter: str = ""):
    """Send a post-session summary to Telegram."""
    stats = get_stats()
    pct = int(correct / max(total, 1) * 100)
    ch_info = f" — {chapter}" if chapter else ""
    msg = (
        f"🎯 <b>FortiGate Trainer – {mode}{ch_info}</b>\n\n"
        f"Score: <b>{correct}/{total} ({pct}%)</b>\n"
        f"XP earned: <b>+{xp_earned}</b>\n"
        f"Session tokens: <b>{stats.session_tokens:,}</b>\n"
        f"Cumulative tokens: <b>{stats.total_tokens:,}</b>"
    )
    send_telegram(msg)
