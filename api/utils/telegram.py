import re


TELEGRAM_USERNAME = re.compile(r"[A-Za-z0-9_]{1,32}")
TELEGRAM_URL_PREFIX = re.compile(r"^(?:https?://)?t\.me/", re.IGNORECASE | re.ASCII)


def normalize_telegram_contact(value: str) -> str:
    contact = value.strip()
    url = TELEGRAM_URL_PREFIX.match(contact)
    handle = contact[url.end():].removesuffix("/") if url else contact.removeprefix("@")
    if not TELEGRAM_USERNAME.fullmatch(handle):
        raise ValueError("Enter a Telegram username or t.me link with 1 to 32 letters A-Z, digits or underscores")
    return f"https://t.me/{handle}"


def employee_telegram_url(
    username: str | None, telegram_id: int | None, contact_url: str | None = None
) -> str | None:
    if contact_url is not None:
        return contact_url
    if telegram_id is None:
        return None
    handle = (username or "").strip().removeprefix("@")
    if TELEGRAM_USERNAME.fullmatch(handle):
        return f"https://t.me/{handle}"
    return None
