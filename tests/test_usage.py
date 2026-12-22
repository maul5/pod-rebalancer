import json
import os
import unittest
from unittest.mock import patch

from app.domain.models import RebalanceResult
from app.notifier import codex_lines, rebalance_message
from scripts.codex_snapshot import summarize


@patch("app.notifier.time.time", return_value=1800000000)
class UsageTests(unittest.TestCase):
    def test_allowlist(self, clock):
        now = clock()
        window = dict(usedPercent=85, windowDurationMins=10080, resetsAt=now+3600)
        data = summarize(dict(rateLimitsByLimitId={"codex": {"primary": window}},
                              accountId="omit", rateLimitResetCredits={"availableCount": 1}), now)
        self.assertEqual(data, dict(stamp=now, windows=[[10080, 85, now+3600]], credits=1))
        with patch.dict(os.environ, CODEX_SNAPSHOT=json.dumps(data)):
            text = "\n".join(codex_lines())
            self.assertIn("주간 사용 85% · 잔여 15% · 주의", text)
            self.assertIn("무료 초기화 1회", text)
            self.assertIn("KST", text)

    def test_invalid_or_stale(self, clock):
        now = clock()
        for raw in ("", "{}", "null", "invalid", *(
                json.dumps(dict(stamp=stamp, windows=[[300, used, reset]]))
                for stamp, used, reset in ((now-1801, 90, now+100), (now, 80, now),
                                           (now, "bad", now+100), (now, 101, now+100)))):
            with patch.dict(os.environ, CODEX_SNAPSHOT=raw):
                msg = rebalance_message(RebalanceResult("test", 1, [], []))
                self.assertIn("[디스크 점검]", msg)
                self.assertIn("[Codex 사용량] 조회 불가", msg)

    def test_multiple_windows(self, clock):
        data = dict(stamp=clock(), windows=[[300, 80, clock()+300], [10080, 0, clock()+600]])
        with patch.dict(os.environ, CODEX_SNAPSHOT=json.dumps(data)):
            text = "\n".join(codex_lines())
            self.assertIn("5시간 사용 80%", text)
            self.assertIn("잔여 100%", text)
            self.assertNotIn("주의", text)
            self.assertNotIn("무료", text)
