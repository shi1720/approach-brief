import datetime as dt
import unittest
from unittest.mock import patch

import app


class BriefTests(unittest.TestCase):
    def setUp(self):
        self.day = dt.date(2025, 5, 14)

    def test_filters_deduplicates_and_sorts(self):
        def obj(tag, km, orbit="Earth"):
            return {"name": "<Asteroid>", "neo_reference_id": tag, "close_approach_data": [{
                "close_approach_date": str(self.day), "orbiting_body": orbit,
                "miss_distance": {"kilometers": km},
                "relative_velocity": {"kilometers_per_second": "8.3"},
                "epoch_date_close_approach": 1747180800000,
            }]}

        data = {"near_earth_objects": {str(self.day): [
            obj("1", 12), obj("2", 3), obj("2", 3),
            obj("3", 1, "Mars"), obj("4", "nan"),
        ]}}
        rows = app.approaches(data, self.day, self.day)
        self.assertEqual([r["km"] for r in rows], [3, 12])
        rendered = app.page(self.day, rows)
        self.assertIn("&lt;Asteroid&gt;", rendered)
        self.assertIn("sstr=2", rendered)
        self.assertNotIn("<Asteroid>", rendered)

    def test_cache_reuses_result_without_a_connector_call(self):
        with patch.dict(app.cache, {self.day: (float("inf"), [])}, clear=True):
            with patch("app.get_gateway", side_effect=AssertionError):
                self.assertEqual(app.brief(self.day), [])

    def test_unavailable_data_is_not_an_empty_result(self):
        self.assertIn("temporarily unavailable", app.page(self.day, [], failed=True))
        self.assertIn("no Earth approaches", app.page(self.day, []))


if __name__ == "__main__":
    unittest.main()
