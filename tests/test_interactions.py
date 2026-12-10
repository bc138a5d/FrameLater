from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from uuid import UUID

import bot
import card_actions as cards
from queue_store import InboxQueue


OWNER = 72
BOT_ID = 91
PAGE = str(UUID(int=4))


def message(text):
    return {"message": {"chat": {"type": "private", "id": OWNER}, "from": {"is_bot": False, "id": OWNER},
                        "message_id": 45, "text": text}}


def callback(action):
    return {"callback_query": {"id": "test", "data": cards.key(action, PAGE),
                              "from": {"id": OWNER, "is_bot": False},
                              "message": {"chat": {"id": OWNER, "type": "private"},
                                          "from": {"id": BOT_ID, "is_bot": True}}}}


class InteractionTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "inbox.sqlite3"
        self.queue = InboxQueue(self.path)
        self.addCleanup(lambda: self.queue.close())
        self.telegram, self.notion, self.model = Mock(), Mock(), Mock()
        self.telegram.bot_id = BOT_ID
        self.bot = bot.Bot(self.telegram, self.notion, self.model, OWNER)
        self.telegram.send.return_value = {"message_id": 33}
        self.notion.card.return_value = {"id": PAGE}
        self.notion.categories.return_value = [{"id": "old", "name": "Музыка"}]

    def test_owner_only_on_buttons(self):
        for path, key, value in [(("from",), "id", 100), (("from",), "is_bot", True),
                                 (("message", "chat"), "id", 100), (("message", "chat"), "type", "group"),
                                 (("message", "from"), "id", 100)]:
            update = callback("viewed")
            target = update["callback_query"]
            for part in path:
                target = target[part]
            target[key] = value
            self.assertFalse(self.bot.accepts(update))
            self.bot.handle(update, self.queue)
        self.assertEqual(self.telegram.mock_calls, [])
        self.assertEqual(self.notion.mock_calls, [])

    def test_category_reply_after_restart_and_duplicate(self):
        self.bot.handle(callback("category"), self.queue)
        self.queue.close()
        self.queue = InboxQueue(self.path)
        reply = message("музыка")
        reply["message"]["reply_to_message"] = {"message_id": 33}
        self.bot.handle(reply, self.queue)
        self.bot.handle(reply, self.queue)
        self.notion.change.assert_called_once_with(PAGE, "Категория", {"select": {"id": "old"}})

    def test_edit_summary_and_viewed(self):
        self.bot.handle(callback("summary"), self.queue)
        reply = message("Найти запись концерта")
        reply["message"]["reply_to_message"] = {"message_id": 33}
        self.bot.handle(reply, self.queue)
        self.notion.change.assert_called_once_with(PAGE, "Что сохранить",
                                                   {"rich_text": bot.rich_text("Найти запись концерта")})
        self.bot.handle(callback("viewed"), self.queue)
        self.notion.change.assert_called_with(PAGE, "Статус", {"select": {"name": bot.DONE}})

    def test_search_all_batches_and_open(self):
        self.notion.pages.return_value = [{"id": str(UUID(int=n+1))} for n in range(17)]
        self.model.rank.side_effect = [[70] * 16, [99]]
        self.bot.handle(message("/search что послушать"), self.queue)
        rows = self.telegram.send.call_args.args[2]["inline_keyboard"]
        self.assertEqual(len(rows), 6)
        self.assertEqual(cards.parse_action(rows[0][0]["callback_data"]), ("open", str(UUID(int=17))))
        self.bot.handle(callback("open"), self.queue)
        self.assertIn("inline_keyboard", self.telegram.send.call_args.args[2])

    def test_no_search_match(self):
        self.model.rank.return_value = [50]
        self.notion.pages.return_value = [{"id": PAGE}]
        self.bot.handle(message("/search случайный запрос"), self.queue)
        self.assertIn("пока нет", self.telegram.send.call_args.args[1])

    def test_page_parent_and_pagination(self):
        notion = bot.Notion("test", PAGE, PAGE)
        notion.call = Mock(side_effect=[{"has_more": True, "next_cursor": "next", "results": [{"object": "page"}]},
                                        {"has_more": False, "results": [{"object": "page"}]}])
        self.assertEqual(len(list(notion.pages())), 2)
        self.assertEqual(notion.call.call_args.args[1]["start_cursor"], "next")
        notion.call = Mock(return_value={"parent": {"data_source_id": str(UUID(int=5))}})
        with self.assertRaises(bot.ContentError):
            notion.card(PAGE)

    def test_invalid_ranking_and_model(self):
        model = bot.DeepSeek("test")
        with patch("bot.request", return_value={"choices": [{"message": {"content": '{"scores":[true]}'}}]}):
            with self.assertRaises(bot.ContentError):
                model.rank("song", [["example"]])
        with patch("bot.request", return_value={"data": []}):
            with self.assertRaisesRegex(ValueError, "DEEPSEEK_MODEL"):
                model.check_model()

    def test_menu_search_and_queue_refresh(self):
        self.bot.handle(message("/start"), self.queue)
        self.assertTrue(self.telegram.send.call_args.args[2]["is_persistent"])
        self.bot.handle(message(bot.FIND), self.queue)
        reply = message("терминал")
        reply["message"]["reply_to_message"] = {"message_id": 33}
        self.notion.pages.return_value = [{"id": PAGE}]
        self.model.rank.return_value = [99]
        self.bot.handle(reply, self.queue)
        self.assertEqual(self.telegram.send.call_args.args[2]["inline_keyboard"][-1][0]["callback_data"],
                         "search:again")
        self.bot.handle(message(bot.QUEUE), self.queue)
        self.assertEqual(self.telegram.send.call_args.args[2], bot.REFRESH)
        update = callback("open")
        update["callback_query"]["data"] = "queue:refresh"
        update["callback_query"]["message"].update({"message_id": 44, "text": "Old count"})
        self.bot.handle(update, self.queue)
        self.assertEqual(self.telegram.call.call_args.args[0], "editMessageText")
        self.assertEqual(self.telegram.call.call_args.args[1]["message_id"], 44)

    def test_upstream_errors_are_explained(self):
        job = Mock(update=message("example"), attempts=0)
        for service, status, expected in [
            ("DeepSeek", 402, "Закончился баланс DeepSeek API"),
            ("Notion", 403, "недостаточно прав"),
            ("Telegram", 404, "не нашёл файл"),
        ]:
            queue = Mock()
            with patch.object(self.bot, "handle", side_effect=bot.ServiceError(service, status)):
                self.bot.process(queue, job)
            queue.fail.assert_called_once_with(job)
            queue.retry.assert_not_called()
            reply = self.telegram.send.call_args.args[1]
            self.assertIn(expected, reply)
            self.assertNotIn("https://", reply)
        queue = Mock()
        with patch.object(self.bot, "handle", side_effect=bot.ServiceError("DeepSeek", 429)):
            self.bot.process(queue, job)
        queue.retry.assert_called_once_with(job, 15)
        queue.fail.assert_not_called()
