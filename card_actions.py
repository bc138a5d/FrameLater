"""Owner-only Telegram interactions with existing Notion cards."""

import re
from uuid import UUID


ACTIONS = {"open", "category", "summary", "viewed"}
PROMPTS = {
    "category": "Ответь названием категории. Можно указать существующую или создать новую.",
    "summary": "Ответь новым текстом для поля «Что сохранить». Исходная подпись останется в «Мой комментарий».",
}


def owner_callback(update, owner, bot_id):
    callback = update.get("callback_query") or {}
    sender = callback.get("from") or {}
    message = callback.get("message") or {}
    chat = message.get("chat") or {}
    author = message.get("from") or {}
    if (sender.get("is_bot") is False and type(sender.get("id")) is int and sender["id"] == owner
            and chat.get("type") == "private" and chat.get("id") == owner
            and author.get("is_bot") is True and author.get("id") == bot_id
            and callback.get("id") and callback.get("data")):
        return callback
    return None


def key(action, page_id):
    return f"{action}:{UUID(page_id).hex}"


def parse_action(data):
    match = re.fullmatch(r"([a-z]+):([0-9a-f]{32})", data)
    if match and match[1] in ACTIONS:
        return match[1], str(UUID(match[2]))
    return None


def keyboard(page_id):
    buttons = [
        {"text": label, "callback_data": key(action, page_id)}
        for label, action in [("Категория", "category"), ("Уточнить суть", "summary"), ("Просмотрено", "viewed")]
    ]
    return {"inline_keyboard": [buttons[:2], buttons[2:]]}


def field(page, name):
    prop = page.get("properties", {}).get(name, {})
    kind = prop.get("type")
    if kind == "select":
        return (prop.get("select") or {}).get("name", "")
    return "".join(run.get("plain_text", "") for run in prop.get(kind, []))


def search_entry(page):
    return [field(page, prop)[:limit] for prop, limit in (
        ("Название", 180), ("Категория", 100), ("Что сохранить", 1900),
        ("Мой комментарий", 1900), ("Источник", 500),
    )]


def semantic_search(query, pages, rank):
    """Score bounded batches and retain up to five results across the entire database."""
    best = []
    batch = []

    def collect():
        scores = rank(query, [search_entry(page) for page in batch])
        for index, score in enumerate(scores):
            if score >= 60:
                best.append((score, batch[index]))
        best.sort(key=lambda hit: hit[0], reverse=True)
        del best[5:]
        batch.clear()

    for page in pages:
        batch.append(page)
        if len(batch) == 16:
            collect()
    if batch:
        collect()
    return [page for _, page in best]
