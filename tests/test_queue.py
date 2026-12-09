from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from queue_store import InboxQueue


class InboxQueueTests(unittest.TestCase):
    def test_cursor_and_pending_job_survive_restart(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "inbox.sqlite3"
            queue = InboxQueue(path)
            queue.record_poll(
                [{"update_id": 41}, {"update_id": 42}],
                lambda update: update["update_id"] == 41,
                lambda update: False,
            )
            queue.close()
            queue = InboxQueue(path)
            try:
                self.assertEqual(queue.offset(), 43)
                job = queue.ready()
                self.assertEqual(job.update_id, 41)
                queue.complete(job)
                self.assertIsNone(queue.ready())
            finally:
                queue.close()

    def test_delayed_retry_does_not_block_next_job(self):
        with TemporaryDirectory() as directory:
            queue = InboxQueue(Path(directory) / "inbox.sqlite3")
            try:
                queue.record_poll(
                    [{"update_id": 51}, {"update_id": 52}],
                    lambda update: True,
                    lambda update: False,
                )
                queue.retry(queue.ready(), 60)
                self.assertEqual(queue.ready().update_id, 52)
                self.assertEqual(queue.counts(), (1, 1, 0))
            finally:
                queue.close()
