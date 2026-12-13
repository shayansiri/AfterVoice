import unittest

from demo import Demo


class TimingTests(unittest.TestCase):
    def setUp(self):
        self.demo = Demo()
        self.demo.voice(0, "Alex", 1, "Brief", "Sample")

    def test_late_message(self):
        self.demo.incoming(40, "Alex")
        self.demo.incoming(145, "Alex")
        self.assertEqual(list(self.demo.run()), [
            (40, "Alex", "New message"),
            (120, "Alex", "Marked as read"),
            (145, "Alex", "New message"),
            (150, "Alex", "Marked as read"),
            (150, "Alex", "Brief"),
            (150, "Alex", "Sample"),
        ])

    def test_silence(self):
        self.assertEqual(list(self.demo.run()), [
            (150, "Alex", "Brief"), (150, "Alex", "Sample")
        ])

    def test_duplicate_event_and_second_voice(self):
        for number in (1, 2):
            self.demo.voice(5, "Alex", number, "New brief", "New sample")
        self.assertEqual([t for t, _, _ in self.demo.run()], [150, 150, 155, 155])

    def test_exclusion(self):
        self.demo.excluded.add("Alex")
        self.assertEqual(list(self.demo.run()), [])

    def test_failed_check_only_stops_one_chat(self):
        self.demo.voice(0, "Sam", 1, "Brief", "Sample")
        self.demo.incoming(150, "Alex")
        result = list(self.demo.run(confirm=lambda chat: False))
        self.assertEqual(result[-2:], [(150, "Sam", "Brief"), (150, "Sam", "Sample")])
        self.assertEqual(result[1], (150, "Alex", "Read not confirmed"))


if __name__ == "__main__":
    unittest.main()
