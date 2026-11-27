import tempfile
import unittest
from pathlib import Path

from app import build_quote, initialize, recent_quotes, save_quote


class QuoteTests(unittest.TestCase):
    def setUp(self):
        self.request = {"customer": "Demo Towers", "model": "passenger",
                        "capacity_kg": 630, "stops": 6, "options": ["monitoring", "service"]}

    def test_quote_is_itemized_at_integer_prices(self):
        quote = build_quote(self.request)
        amounts = [720000, 4 * 68000, (630 - 450) * 250, 48000, 39000]
        self.assertEqual([item["amount"] for item in quote["items"]], amounts)
        self.assertEqual(quote["total"], sum(amounts))

    def test_invalid_capacity_boolean_stops_and_duplicate_options(self):
        for change in ({"capacity_kg": 1500}, {"stops": True},
                       {"options": ["monitoring", "monitoring"]}, {"options": ["unknown"]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                build_quote({**self.request, **change})

    def test_saved_snapshot_persists_across_connections(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "quotes.sqlite3"
            initialize(path)
            first = save_quote(path, build_quote(self.request))
            second = save_quote(path, build_quote({**self.request, "stops": 4}))
            initialize(path)
            self.assertEqual(recent_quotes(path), [second, first])
            self.assertNotEqual(first["id"], second["id"])
