import json
import tempfile
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

from nexus.api_server import serve
from nexus.config import Settings

class ApiTests(unittest.TestCase):
    def test_health_and_transfer(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "nexus.db"
            settings = Settings(host="127.0.0.1", port=0, database_url=f"sqlite:///{db}", demo_seed=True)
            server = serve(settings, background=True)
            try:
                url = f"http://{server.server_address[0]}:{server.server_address[1]}"
                with urlopen(url + "/healthz", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    payload = json.loads(resp.read().decode())
                    self.assertTrue(payload["ok"])
                body = json.dumps({
                    "source_account_id": "treasury-usd",
                    "destination_account_id": "partner-usd",
                    "asset": "USD",
                    "amount": "50.00",
                    "rail_preference": "bank",
                    "metadata": {"travel_rule_complete": True},
                }).encode()
                req = Request(url + "/v1/transfer-intents", data=body, method="POST", headers={"Content-Type": "application/json"})
                with urlopen(req, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    data = json.loads(resp.read().decode())
                    self.assertEqual(data["state"], "FINALIZED")
            finally:
                server.shutdown()
                server.server_close()

if __name__ == "__main__":
    unittest.main()
