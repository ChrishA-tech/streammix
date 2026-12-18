import sqlite3
import unittest
from unittest.mock import Mock, patch
import audience
import model
import publish


class Tests(unittest.TestCase):
    def test_bad_feed(self):
        row = dict(id="radio", listeners="7")
        for channels in ([], [row, row], [dict(row, listeners=-1)], [dict(row, listeners=True)]):
            with self.assertRaises(ValueError):
                audience.parse(dict(channels=channels))

    def test_retry_limit(self):
        with patch("audience.time.sleep"), patch("audience.urlopen", side_effect=TimeoutError) as get:
            with self.assertRaises(TimeoutError):
                audience.fetch()
            self.assertEqual(get.call_count, 4)

    def test_snapshot(self):
        db = sqlite3.connect(":memory:")
        for _ in range(2):
            audience.save(db, "a", {"station": 5})
        with self.assertRaises(sqlite3.IntegrityError):
            audience.save(db, "b", {"station": 8, "bad": -1})
        self.assertEqual(db.execute("SELECT COUNT(*) FROM audience").fetchone(), (1,))

    def test_ledger(self):
        for index, value in [(1, float("nan")), (4, .5), (5, 0), (6, -1)]:
            rows = list(model.demo())
            rows[1][index] = value
            with self.assertRaises(ValueError):
                model.fit(rows)
        with self.assertRaises(ValueError):
            model.fit(rows[:1]+rows[2:])

    def test_model(self):
        rows = list(model.demo())
        metrics, output = model.fit(rows)
        self.assertLess(metrics["mae"], metrics["baseline_mae"])
        self.assertEqual(len(output), 13)
        rows[-1][4] += 500
        self.assertEqual(output[-1][8], model.fit(rows)[1][-1][8])

    def test_transaction(self):
        cur = Mock()
        cur.fetchone.return_value = (0,)
        with self.assertRaises(ValueError):
            publish.publish(cur, [("date", "radio", 2)], [[1]], "demo")
        cur.execute.assert_called_with("ROLLBACK")

    def test_valid_feed_parses_counts(self):
        payload = {"channels": [{"id": "groovesalad", "listeners": "1644"},
                                {"id": "drone-zone_1", "listeners": 0}]}
        self.assertEqual(audience.parse(payload),
                         {"groovesalad": 1644, "drone-zone_1": 0})
