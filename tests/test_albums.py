from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from queue_store import InboxQueue


def frame(number, caption=""):
    return {"update_id": number, "message": {
        "message_id": number, "media_group_id": "sample-album", "caption": caption,
    }}


class AlbumQueueTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "inbox.sqlite3"
        self.queue = InboxQueue(self.path)
        self.addCleanup(lambda: self.queue.close())

    def poll(self, at, *updates):
        with patch("queue_store.time.time", return_value=at):
            self.queue.record_poll(updates, lambda update: True, lambda update: False)

    def test_caption_on_later_photo_combines_after_restart(self):
        self.poll(100, frame(1))
        self.poll(103, frame(2, "В одну карточку:\nДва ракурса"))
        self.queue.close()
        self.queue = InboxQueue(self.path)
        with patch("queue_store.time.time", return_value=104):
            self.assertIsNone(self.queue.ready())
        with patch("queue_store.time.time", return_value=107):
            job = self.queue.ready()
            self.assertEqual([part["message_id"] for part in job.update["album"]], [1, 2])
            self.queue.retry(job, 15)
            self.assertIsNone(self.queue.ready())
        with patch("queue_store.time.time", return_value=122):
            self.queue.complete(self.queue.ready())
            self.assertIsNone(self.queue.ready())

    def test_without_marker_photos_stay_separate(self):
        self.poll(100, frame(1), frame(2))
        with patch("queue_store.time.time", return_value=104):
            jobs = []
            for _ in range(2):
                job = self.queue.ready()
                self.assertNotIn("album", job.update)
                jobs.append(job.update_id)
                self.queue.complete(job)
            self.assertEqual(jobs, [1, 2])


class AlbumProcessingTests(unittest.TestCase):
    def test_caption_and_order_across_combined_frames(self):
        from unittest.mock import Mock
        import bot

        owner = 42
        tg, notion, model = Mock(), Mock(), Mock()
        item = {"message_id": 8, "chat": {"id": owner, "type": "private"},
                "from": {"id": owner, "is_bot": False}, "media_group_id": "album",
                "document": {"file_id": "a"}}
        part = dict(item, message_id=9, document={"file_id": "b"}, caption="В одну карточку:\nВот припев")
        tg.download.side_effect = [b"a", b"b"]
        notion.existing.return_value = None
        notion.categories.return_value = []
        notion.save.return_value = {"id": "52155015-321f-40f0-986e-686018f17375", "url": "test"}
        record = bot.Record("Песня", "Найти запись", "", None, None, True)
        model.classify.return_value = record
        bot.Bot(tg, notion, model, owner).handle({"message": item, "album": [item, part]})
        model.classify.assert_called_once_with([b"a", b"b"], "Вот припев", [])
        notion.save.assert_called_once_with(record, None, "Вот припев", "42:album:album")
