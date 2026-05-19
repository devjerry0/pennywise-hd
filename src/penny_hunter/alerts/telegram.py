from __future__ import annotations

import structlog
from telegram import Bot
from telegram.constants import ParseMode

from ..config import settings

log = structlog.get_logger(__name__)

_TIER_EMOJI: dict[str, str] = {
    "watch": "🟢",
    "penny_candidate": "🟡",
    "pricing_anomaly": "🔴",
}


def _emoji_for(alert_type: str) -> str:
    return _TIER_EMOJI.get(alert_type, "")


async def send_alert(
    alert_type: str,
    title: str,
    body: str,
    score: float | None = None,
) -> bool:
    emoji = _emoji_for(alert_type)
    score_line = f"\n_score: {score:.2f}_" if score is not None else ""
    text = f"{emoji} *{title}*\n{body}{score_line}".strip()

    if not (settings.telegram_bot_token and settings.telegram_chat_id):
        log.info(
            "telegram_alert_skipped",
            alert_type=alert_type,
            title=title,
            body=body,
            score=score,
            reason="telegram_not_configured",
        )
        return False

    bot = Bot(token=settings.telegram_bot_token)
    await bot.send_message(
        chat_id=settings.telegram_chat_id,
        text=text,
        parse_mode=ParseMode.MARKDOWN,
    )
    log.info("telegram_alert_sent", alert_type=alert_type, title=title, score=score)
    return True
