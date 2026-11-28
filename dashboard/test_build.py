import unittest
from html.parser import HTMLParser

from dashboard.build import EXPECTED_REVISION, render


class DashboardRenderTest(unittest.TestCase):
    def test_render_is_offline_and_keeps_scope_visible(self) -> None:
        payload = {
            "total_jobs": 554,
            "employers": 100,
            "cities": 20,
            "rows_with_city": 500,
            "missing_city_jobs": 54,
            "missing_region_jobs": 300,
            "missing_employer_jobs": 20,
            "jobs_with_pay": 10,
            "missing_pay_jobs": 544,
            "roles": [{"label": "Data", "count": 200}],
            "technologies": [{"label": "Python", "count": 20}],
            "locations": [{"label": "Bangkok", "count": 400}],
            "sources": [{"label": "greenhouse", "count": 100}],
            "quality": [],
            "pay_units": [
                {
                    "currency": "THB",
                    "interval": "month",
                    "status": "complete_range",
                    "count": 10,
                    "minimum": 30_000,
                    "median_lower": 50_000.5,
                    "median_upper": 80_000,
                    "maximum": 100_000,
                }
            ],
            "snapshot_date": "2026-10-19",
            "dataset_revision": EXPECTED_REVISION,
        }

        output = render(payload)
        HTMLParser().feed(output)

        self.assertIn("<h1>Tech jobs in Thailand</h1>", output)
        self.assertIn('<link rel="icon" href="data:,">', output)
        self.assertIn("554 postings. Only 10 listed pay.", output)
        actual_pay_count = {**payload, "jobs_with_pay": 4, "missing_pay_jobs": 550}
        self.assertIn("554 postings. Only 4 listed pay.", render(actual_pay_count))
        opening = output.split('<section id="roles">', 1)[0]
        self.assertIn("Data · 200", opening)
        self.assertIn("Python · 20", opening)
        self.assertIn(">50,000.5</td>", output)
        self.assertIn("Technology mentions", output)
        self.assertIn("Download derivative CSV", output)
        self.assertIn('id="location-feedback" aria-live="polite"', output)
        self.assertIn("No matches among the ${displayedCities.length} displayed cities.", output)
        self.assertNotIn("fetch(", output)
        self.assertNotIn("https://cdn", output)


if __name__ == "__main__":
    unittest.main()
