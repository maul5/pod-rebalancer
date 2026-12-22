import unittest
from unittest.mock import patch
import docker_cleanup as dc


class Maintenance(unittest.TestCase):
    def setUp(self):
        self.host = patch.object(dc, "check_host").start()
        self.usage = patch.object(dc, "usage", return_value=(71, 100)).start()
        self.busy = patch.object(dc, "busy", return_value=False).start()
        self.run = patch.object(dc, "run").start()
        self.dev = patch.object(dc, "dev_candidates", return_value=[]).start()
        self.addCleanup(patch.stopall)

    def test_wrong_server(self):
        self.host.side_effect = RuntimeError()
        with self.assertRaises(RuntimeError):
            dc.maintain(True)
        self.run.assert_not_called()

    def test_no_pressure(self):
        self.usage.return_value = (69.99, 100)
        self.assertEqual(dc.maintain(True)["status"], "below_threshold")
        self.run.assert_not_called()

    def test_active_build(self):
        self.busy.return_value = True
        self.assertEqual(dc.maintain(True)["status"], "busy")
        self.run.assert_not_called()

    def test_preview_filters_container_and_age(self):
        self.run.side_effect = ["a b c", "container", "b",
            "a 2026-12-20T16:00:00.123456789Z 0 0\nb 2026-12-20T15:00:00Z 0 0\n"
            "c 2026-12-20T16:30:00Z 0 0"]
        with patch.object(dc.time, "time", return_value=1797786000):
            result = dc.maintain()
        self.assertEqual(result["status"], "preview")
        self.assertEqual(result["eligible"], 1)
        self.assertEqual(self.run.call_count, 4)

    def test_protected(self):
        for counts in ("0 1", "1 0"):
            self.run.side_effect = ["a", "", "a 2026-12-20T16:00:00Z " + counts]
            with self.assertRaises(RuntimeError):
                dc.inventory(1800000000)

    def test_changed(self):
        with patch.object(dc, "inventory", side_effect=[{"a"}, {"b"}]):
            self.assertEqual(dc.maintain(True)["status"], "deferred")
        self.run.assert_not_called()

    def test_prune_scope(self):
        self.usage.side_effect = [(70, 100), (65, 180)]
        self.run.side_effect = ["", "b"]
        with patch.object(dc, "inventory", return_value={"a"}), patch.object(dc.time, "time", return_value=10000):
            result = dc.maintain(True)
        self.assertEqual(result["removed"], 1)
        self.assertEqual(result["delta"], 80)
        self.assertEqual(self.run.call_args_list[0].args,
                         (*dc.DOCKER, "image", "prune", "--force", "--filter", "until=8200"))

    def test_busy_is_rechecked_but_not_overridden(self):
        self.busy.return_value = True
        with patch.object(dc.time, "sleep") as delay:
            result = dc.scheduled()
        self.assertEqual(result["status"], "busy")
        self.assertEqual(result["attempts"], 4)
        self.assertEqual(delay.call_count, 3)
        self.run.assert_not_called()

    def test_empty(self):
        self.run.return_value = ""
        self.assertEqual(dc.maintain(True)["status"], "nothing_to_do")
        self.assertEqual(self.run.call_count, 1)


class DevelopmentCopies(unittest.TestCase):
    repo = "harbor.local/health/healthflow-backend"
    digest = "sha256:" + "a" * 64
    tag = repo + ":dev-old"
    row = (1, tag, digest, "old")

    def test_retention_and_scope(self):
        rows = [f"{self.repo} dev-{i} {self.digest} id{i} 2026-12-{i:02} 12:00:00 +0000 UTC"
                for i in range(1, 7)]
        rows += [rows[0].replace("dev-1", "oper-1"),
                 rows[0].replace("health/", "other/"),
                 rows[0].replace(self.digest, "<none>")]
        with patch.object(dc, "run", return_value="\n".join(rows)), \
                patch.object(dc, "container_images", return_value={"id2"}):
            self.assertEqual([x[-1] for x in dc.dev_candidates(1800000000)], ["id3"])

    def test_young_images(self):
        rows = [f"{self.repo} dev-{i} {self.digest} id{i} 2026-12-01 12:0{i}:00 +0000 UTC"
                for i in range(4)]
        now = dc.dt.datetime(2026, 12, 2, 11, tzinfo=dc.dt.timezone.utc).timestamp()
        with patch.object(dc, "run", return_value="\n".join(rows)), \
                patch.object(dc, "container_images", return_value=set()):
            self.assertEqual(dc.dev_candidates(now), [])

    def test_harbor_and_local_identity(self):
        remote = dc.json.dumps({"Descriptor": {"digest": self.digest}})
        local = f'old ["{self.tag}"] ["{self.repo}@{self.digest}"]'
        for replies, expected in (([remote, local], True), (["{}"], False),
                ([remote.replace("aaa", "bbb")], False), ([OSError()], False),
                ([remote, local.replace("old ", "new ")], False),
                ([remote, local.replace('["harbor', '["extra","harbor')], False)):
            with patch.object(dc, "run", side_effect=replies):
                self.assertEqual(dc.verified_copy(self.tag, self.digest, "old"), expected)

    def test_deletion_guards(self):
        for apply, verified, active, changed, removed in (
                (False, True, False, False, 0), (True, False, False, False, 0),
                (True, True, True, False, 0), (True, True, False, True, 0),
                (True, True, False, False, 1)):
            with patch.object(dc, "dev_candidates", side_effect=[[self.row], [] if changed else [self.row]]), \
                    patch.object(dc, "verified_copy", return_value=verified), \
                    patch.object(dc, "busy", side_effect=[False, active]), patch.object(dc, "run") as run:
                self.assertEqual(dc.dev_cleanup(1800000000, apply)["dev_removed"], removed)
                if removed:
                    run.assert_called_once_with(*dc.DOCKER, "image", "rm", "--no-prune", self.tag, timeout=60)
                else:
                    run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
