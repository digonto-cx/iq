import logging
import httpx

logger = logging.getLogger("inspireq.telegram")


async def post_to_telegram_channel(
    bot_token: str | None,
    channel_username: str | None,
    caption: str,
    image_url: str | None = None
) -> dict:
    """
    Posts image + caption (or text message) to a Telegram channel.
    Safely skips when bot_token or channel_username is not configured yet.
    """
    token = (bot_token or "").strip()
    chat_id = (channel_username or "").strip()

    if not token or not chat_id:
        return {"sent": False, "reason": "NOT_CONFIGURED", "message_id": None}

    if not chat_id.startswith("@") and not chat_id.startswith("-100"):
        chat_id = "@" + chat_id

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            if image_url:
                resp = await client.post(
                    f"https://api.telegram.org/bot{token}/sendPhoto",
                    data={
                        "chat_id": chat_id,
                        "photo": image_url,
                        "caption": caption[:1024],
                    },
                )
            else:
                resp = await client.post(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    data={
                        "chat_id": chat_id,
                        "text": caption[:4096],
                    },
                )
            data = resp.json()
            if resp.status_code == 200 and data.get("ok"):
                return {
                    "sent": True,
                    "reason": None,
                    "message_id": (data.get("result") or {}).get("message_id"),
                }
            logger.warning("Telegram post failed: %s", data)
            return {"sent": False, "reason": data.get("description", "TG_ERROR"), "message_id": None}
    except Exception as exc:
        logger.warning("Telegram post exception: %s", exc)
        return {"sent": False, "reason": str(exc)[:150], "message_id": None}
