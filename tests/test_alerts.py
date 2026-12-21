import sqlite3
import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock
from app.certificates import decide, endpoint, run, KST
from app.notifier import rebalance_message
from app.domain.models import RebalanceResult

NOW = datetime(2030, 1, 1, 9, tzinfo=KST)


class Alerts(unittest.TestCase):
    def test_admin_projection(self):
        from unittest.mock import patch
        from app.certificates import observe
        with patch("pathlib.Path.read_bytes", autospec=True, return_value=b"invalid") as read:
            for env in ("dev", "prod"):
                with self.assertRaises(ValueError):
                    observe(env)
                self.assertEqual(read.call_args.args[0].as_posix(), f"/certs/{env}/tls.crt")

    def test_origin_renewal(self):
        from app.public_certificates import evaluate
        def check(old, revision, days, ready):
            value = dict(id=revision, end=(NOW+timedelta(days=days)).isoformat(), ready=ready)
            return evaluate("jeongsoftware-cert", old, value, NOW)
        state, msg = check({}, 1, -10, False)
        self.assertIn("갱신 실패", msg)
        state, msg = check(state, 2, 90, False)
        self.assertIsNone(msg)
        state, msg = check(state, 2, 90, True)
        self.assertIsNone(msg)
        self.assertIsNone(check(state, 2, 90, True)[1])

    def test_ready_but_renewal_failed(self):
        import json
        from unittest.mock import patch
        from app.public_certificates import evaluate, origin
        name = "jeongsoftware-cert"
        status = dict(revision=1, notAfter=(NOW+timedelta(days=1)).isoformat(),
                      conditions=[dict(type="Ready", status="True")])
        def read(**fields):
            with patch("subprocess.check_output", return_value=json.dumps(dict(status, **fields))):
                return origin(name)
        state, msg = evaluate(name, {}, read(), NOW)
        self.assertIsNone(msg)
        state, msg = evaluate(name, state, read(failedIssuanceAttempts=1), NOW)
        self.assertIn("갱신 실패", msg)
        for sample in (None, read(failedIssuanceAttempts=2), read()):
            state, msg = evaluate(name, state, sample, NOW)
            self.assertIsNone(msg)
        self.assertIn("갱신 실패", evaluate(name, state, read(lastFailureTime=NOW.isoformat()), NOW)[1])

    def test_public_is_not_origin(self):
        from app.public_certificates import edge, evaluate
        with self.assertRaises(ValueError):
            edge("admin.jeongsoftware.com")
        value = dict(id="new", end=(NOW+timedelta(days=80)).isoformat(), ready=True)
        _, msg = evaluate("jeongsoftware.com", {"id":"old"}, value, NOW)
        self.assertIsNone(msg)

    def test_failure_preserves_revision(self):
        from app.public_certificates import evaluate
        state, msg = evaluate("jeongsoftware-cert", {"id":1}, None, NOW)
        self.assertEqual(state["id"], 1)
        self.assertIsNone(msg)
        self.assertIsNone(evaluate("jeongsoftware-cert", state, None, NOW)[1])

    def test_retired_targets(self):
        from app.public_certificates import origin, edge
        with self.assertRaises(ValueError):
            origin("code-tls")
        for host in ("code.jeongsoftware.kr", "api.jeongsoftware.com", "admin.jeongsoftware.com"):
            with self.assertRaises(ValueError):
                edge(host)

    def test_renewal_delivery_retry(self):
        from unittest.mock import patch
        from app.public_certificates import monitor
        now = datetime.now(KST)
        def value(rev):
            return dict(id=1, ready=True, issuance_failed=rev == 2,
                        end=(now+timedelta(days=20)).isoformat())
        db = sqlite3.connect(":memory:")
        send = Mock(side_effect=[False, True])
        with patch.dict("os.environ", CHECK_CERT_MANAGER="1", CHECK_PUBLIC_TLS="0"), \
             patch("app.public_certificates.ORIGINS", ("jeongsoftware-cert",)), \
             patch("app.public_certificates.origin", side_effect=[value(n) for n in (1,2,2,2)]):
            for expected in (True, False, True, True):
                self.assertEqual(monitor(db, send), expected)
        self.assertEqual(send.call_count, 2)
        self.assertIn("갱신 실패", send.call_args.args[0])

    def test_bands(self):
        state = {}
        for days in (31, 30, 29, 14, 13, 7, 6, 1, 0, -1):
            state, msg = decide("개발", state, ("a", NOW), NOW - timedelta(days=days))
            self.assertEqual(bool(msg), days in (30, 14, 7, 1, 0))

    def test_first_and_renew(self):
        state, msg = decide("개발", {}, ("a", NOW + timedelta(days=29)), NOW)
        self.assertIn("D-29", msg)
        self.assertIn("KST", msg)
        self.assertIn("갱신", decide("개발", state, ("b", NOW + timedelta(days=90)), NOW)[1])

    def test_failure(self):
        state, msg = decide("운영", {}, None, NOW)
        self.assertIn("조회실패", msg)
        self.assertIsNone(decide("운영", state, None, NOW)[1])
        self.assertIn("조회복구", decide("운영", state, ("x", NOW+timedelta(days=40)), NOW)[1])

    def test_private_only(self):
        for value in ("8.8.8.8:443", "admin.jeongsoftware.com:443", "169.254.169.254:80"):
            with self.assertRaises(ValueError):
                endpoint(value)

    def test_retry_and_isolation(self):
        db = sqlite3.connect(":memory:")
        targets = {"개발":"10.0.0.1:443", "운영":"10.0.0.2:443"}
        send = Mock(side_effect=[False, True, True])
        read = Mock(return_value=("a", NOW + timedelta(days=5)))
        for expected in (False, True, True):
            self.assertEqual(run(db, targets, read, send, lambda: NOW), expected)
        self.assertEqual(send.call_count, 3)
        self.assertIn("[개발]", send.call_args.args[0])

    def test_pod(self):
        result = RebalanceResult("node", 1, [], [])
        self.assertIn("[재배치 장애]", rebalance_message(result, True))
        self.assertIn("[Pod 재배치]", rebalance_message(result))
