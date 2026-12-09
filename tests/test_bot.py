import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import bot


OWNER = 123456789
PNG = b"\x89PNG\r\n\x1a\nexample"
OPTIONS = [{"id": "existing", "name": "ИИ"}]


def photo_update(sender=OWNER, chat_id=OWNER, chat_type="private", is_bot=False):
    return {"update_id": 88, "message": {
        "from": {"id": sender, "is_bot": is_bot},
        "chat": {"id": chat_id, "type": chat_type},
        "message_id": 17,
        "caption": "Интересует метод",
        "photo": [
            {"file_id": "small", "width": 100, "height": 100},
            {"file_id": "large", "width": 800, "height": 800},
        ],
    }}


class BotTests(unittest.TestCase):
    def setUp(self):
        self.telegram, self.notion, self.model = Mock(), Mock(), Mock()
        self.telegram.download.return_value = PNG
        self.notion.existing.return_value = None
        self.notion.categories.return_value = OPTIONS
        self.notion.save.return_value = {"url": "https://example.com/note"}
        self.bot = bot.Bot(self.telegram, self.notion, self.model, OWNER)

    def test_denies_others_groups_and_invalid_updates_before_any_api(self):
        for update in (photo_update(sender=2), photo_update(chat_id=2),
                       photo_update(chat_type="group"), photo_update(is_bot=True),
                       photo_update(sender=str(OWNER)), {"channel_post": photo_update()["message"]}):
            self.bot.handle(update)
        self.assertEqual(self.telegram.mock_calls, [])
        self.assertEqual(self.notion.mock_calls, [])
        self.assertEqual(self.model.mock_calls, [])

    def test_reuses_an_existing_category(self):
        record = bot.Record("Как оценивать саммари", "Посмотреть метод оценки", "", "existing", None, False)
        self.model.classify.return_value = record
        self.bot.handle(photo_update())
        self.telegram.download.assert_called_once_with("large")
        self.model.classify.assert_called_once_with(PNG, "Интересует метод", OPTIONS)
        self.notion.save.assert_called_once_with(record, {"id": "existing"}, "Интересует метод", f"{OWNER}:17")

    def test_creates_a_new_category_when_none_matches(self):
        record = bot.Record("Идея для ужина", "Рецепт рагу", "", None, "Рецепты", False)
        self.model.classify.return_value = record
        self.bot.handle(photo_update())
        self.notion.save.assert_called_once_with(record, {"name": "Рецепты"}, "Интересует метод", f"{OWNER}:17")

    def test_new_category_name_can_match_an_existing_name(self):
        record = bot.Record("Пример", "Описание", "", None, "  ии  ", False)
        self.assertEqual(bot.select_category(record, OPTIONS), {"id": "existing"})

    def test_unclear_record_gives_notion_a_review_status(self):
        notion = bot.Notion("placeholder", "test", "test-source")
        notion.call = Mock()
        record = bot.Record("Нужны подробности", "Из кадра не видно", "", None, None, True)
        notion.save(record, None, "", "1:17")
        properties = notion.call.call_args.args[1]["properties"]
        self.assertEqual(properties["Статус"], {"select": {"name": "Разобрать"}})
        self.assertEqual(properties["Категория"], {"select": None})
        self.assertNotIn("image", str(properties))

    def test_duplicate_is_detected_before_downloading(self):
        self.notion.existing.return_value = {"url": "https://example.com/note"}
        self.bot.handle(photo_update())
        self.telegram.download.assert_not_called()
        self.model.classify.assert_not_called()
        self.notion.save.assert_not_called()

    def test_temporary_notion_write_failure_can_be_retried(self):
        self.model.classify.return_value = bot.Record("Пример", "Описание", "", "existing", None, False)
        self.notion.save.side_effect = bot.ServiceError("Notion", 503)
        with self.assertRaises(bot.ServiceError):
            self.bot.handle(photo_update())
        self.telegram.send.assert_not_called()


class ConfigTests(unittest.TestCase):
    def test_missing_owner_fails_closed(self):
        with TemporaryDirectory() as directory:
            with patch.dict(os.environ, {}, clear=True), patch.object(bot, "ROOT", Path(directory)):
                with self.assertRaisesRegex(ValueError, "TELEGRAM_ALLOWED_USER_ID"):
                    bot.config()

    def test_notion_database_id_uses_page_path_not_view_id(self):
        link = "https://www.notion.so/workspace/Saved-123456781234123412341234567890ab?v=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        self.assertEqual(bot.notion_id(link), "12345678-1234-1234-1234-1234567890ab")
