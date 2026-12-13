import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, call

from queue_db import Queue


class QueueTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.db"
        self.now = 0
        self.open_queue()
        self.read = AsyncMock()
        self.send = AsyncMock()
        self.before = AsyncMock()
        self.q.put("on", True)
        self.q.put("a", {"text": "Brief"})
        self.q.put("b", {"forward": 9})
        self.assertTrue(self.q.enqueue(1, 7, 0))

    def open_queue(self):
        self.q = Queue(self.path, lambda: self.now)
        self.addCleanup(self.q.db.close)

    async def tick(self, second):
        self.now = second
        return await self.q.tick(self.read, self.send, self.before)

    async def test_snapshot_and_order(self):
        self.q.put("a", {"text": "Changed"})
        self.assertFalse(await self.tick(119))
        await self.tick(120)
        self.read.assert_awaited_once_with(1)
        self.assertFalse(await self.tick(149))
        await self.tick(150)
        await self.tick(150)
        self.before.assert_awaited_once_with(1)
        self.assertEqual(self.send.await_args_list, [
            call(1, {"text": "Brief"}), call(1, {"forward": 9})
        ])

    async def test_restart_after_read(self):
        await self.tick(120)
        self.q.db.close()
        self.open_queue()
        await self.tick(150)
        self.read.assert_awaited_once()
        self.send.assert_awaited_once_with(1, {"text": "Brief"})

    async def test_stop_during_read_check(self):
        self.before.side_effect = self.q.stop
        await self.tick(120)
        await self.tick(150)
        self.send.assert_not_awaited()

    async def test_unconfirmed_read(self):
        self.before.side_effect = TimeoutError()
        await self.tick(120)
        with self.assertRaises(TimeoutError):
            await self.tick(150)
        self.send.assert_not_awaited()
        self.assertEqual(self.q.get("error"), "TimeoutError")

    async def test_interrupted_send(self):
        self.q.sql("UPDATE jobs SET stage=4")
        self.q.db.close()
        self.open_queue()
        self.assertFalse(await self.tick(150))
        self.assertEqual(self.q.sql("SELECT stage FROM jobs").fetchone()[0], 5)

    def test_duplicates(self):
        self.assertFalse(self.q.enqueue(1, 7, 0))
        self.assertTrue(self.q.enqueue(1, 8, 0))
        self.assertTrue(self.q.enqueue(2, 7, 0))


if __name__ == "__main__":
    unittest.main()
