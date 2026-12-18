"""Exercise the running demo stack with the standard library."""

import json
import unittest
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8081"


def _request(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    request = Request(BASE + path, data, {"Content-Type": "application/json"})
    with urlopen(request, timeout=5) as response:
        return response.status, json.load(response)


class QueueTests(unittest.TestCase):
    """Check validation, submission and recovery with a real worker."""

    def test_invalid(self):
        """Reject blank input before publishing."""
        with self.assertRaises(HTTPError) as error:
            _request("/tasks", {"question": " "})
        self.assertEqual(error.exception.code, 422)

    def test_diagnosis(self):
        """Return the expected diagnosis on the first attempt."""
        self._check(False)

    def test_retry(self):
        """Recover from a temporary failure under the original ID."""
        self._check(True)

    def _check(self, fail):
        self.assertEqual(_request("/config")[1]["mode"], "demo")
        status, task = _request("/tasks", {"question": "#1842", "fail_once": fail})
        self.assertEqual(status, 202)
        deadline = monotonic() + 25
        while monotonic() < deadline:
            _, result = _request(task["status_url"])
            if result["state"] in ("SUCCESS", "FAILURE"):
                break
            sleep(0.25)
        self.assertEqual(result["task_id"], task["task_id"])
        self.assertEqual(result["state"], "SUCCESS")
        self.assertEqual(result["attempt"], 2 if fail else 1)
        self.assertGreaterEqual(result["wait_s"], 0)
        self.assertIn("OOMKilled", result["diagnosis"])


class FailureTests(unittest.TestCase):
    """Check that permanent errors escape the worker without retries."""

    def test_permanent_error(self):
        """Do not retry invalid configuration."""
        from unittest.mock import patch

        from agent_job import diagnose_ci

        with (
            patch.dict("os.environ", CI_AGENT_MODE="invalid"),
            patch.object(diagnose_ci, "update_state"),
            patch.object(diagnose_ci, "retry") as retry,
            self.assertRaises(ValueError),
        ):
            diagnose_ci.run("#1842")
        retry.assert_not_called()
