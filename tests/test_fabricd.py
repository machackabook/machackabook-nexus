import importlib.util
import json
import pathlib
import sys
import threading
import unittest
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import fabricd  # noqa: E402


class LiveLoopbackTests(unittest.TestCase):
    def setUp(self):
        self.server = fabricd.create_server(0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:" + str(self.server.server_address[1])

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def test_real_http_health(self):
        with urllib.request.urlopen(self.base + "/health", timeout=3) as rsp:
            state = json.loads(rsp.read())
            self.assertEqual(rsp.status, 200)
            self.assertTrue(state["live"])
            self.assertFalse(state["route_mutations"])
            self.assertEqual(rsp.headers.get("Access-Control-Allow-Origin"), None)

    def test_real_http_routines(self):
        with urllib.request.urlopen(self.base + "/routines", timeout=3) as rsp:
            state = json.loads(rsp.read())
            self.assertEqual(len(state["routines"]), 10)
            self.assertFalse(state["production_verified"])

    def test_mutating_http_rejected(self):
        req = urllib.request.Request(self.base + "/health", method="POST", data=b"x")
        with self.assertRaises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req, timeout=3)
        self.assertEqual(exc.exception.code, 405)


if __name__ == "__main__":
    unittest.main()
