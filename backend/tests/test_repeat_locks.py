from unittest import TestCase
import httpx
from evaluation.repeat_locks import check_mode, summary


class RepeatTests(TestCase):
    def test_guard(self):
        transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"lock_bypassed": False}))
        with httpx.Client(base_url="http://localhost", transport=transport) as c:
            check_mode(c, False)
            with self.assertRaises(RuntimeError):
                check_mode(c, True)

    def test_groups_and_failure(self):
        rows = [dict(client_ms=5, ms={}, failures=[]),
                dict(client_ms=120, ms={"embed": 1}, failures=[])]
        run = dict(samples=rows, warmup_samples=[], passed_per_second=10,
                   overall=dict(passed=2, client_ms=dict(p95=120)))
        result = summary(run)
        self.assertEqual((result["no_search_p95"], result["search_p95"], result["above_100ms"]),
                         (5, 120, 1))
        rows[1]["failures"].append("trace")
        with self.assertRaises(ValueError):
            summary(run)
