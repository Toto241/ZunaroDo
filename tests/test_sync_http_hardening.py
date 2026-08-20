from __future__ import annotations

import http.client
import json
import shutil
import socket
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path

from services.sync import HttpSyncProvider, SyncEvent
from services.sync_server import DEFAULT_MAX_BODY_BYTES, serve


class TestHttpSyncOutbox(unittest.TestCase):
    """Lokale Änderungen müssen einen vorübergehend offlineen Server überleben."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="ah_sync_outbox_"))
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        probe.bind(("127.0.0.1", 0))
        self.offline_port = probe.getsockname()[1]
        probe.close()
        self.server = None
        self.thread = None

    def tearDown(self) -> None:
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
        if self.thread is not None:
            self.thread.join(timeout=2)
        shutil.rmtree(self.tmp)

    def _start_server(self) -> int:
        self.server = serve(self.tmp / "events.jsonl", "127.0.0.1", 0, token=None)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self.server.server_address[1]

    def test_offline_event_is_persisted_and_delivered_after_restart(self) -> None:
        state_dir = self.tmp / "state"
        event = SyncEvent(
            event_id="offline-1", device_id="phone-a",
            timestamp="2026-08-20T10:00:00+00:00",
            capability="family.add_member", args={"name": "Anna"}, lamport=1)
        offline = HttpSyncProvider(
            f"http://127.0.0.1:{self.offline_port}", "phone-a",
            local_state_path=state_dir / "seen.json")

        with self.assertRaises(urllib.error.URLError):
            offline.append(event)
        self.assertTrue((state_dir / "sync_outbox.json").exists())

        port = self._start_server()
        restarted = HttpSyncProvider(
            f"http://127.0.0.1:{port}", "phone-a",
            local_state_path=state_dir / "seen.json")
        self.assertEqual(restarted.flush_pending(), 1)

        other = HttpSyncProvider(
            f"http://127.0.0.1:{port}", "phone-b",
            local_state_path=self.tmp / "other" / "seen.json")
        self.assertEqual([item.event_id for item in other.unseen_events()], ["offline-1"])
        self.assertEqual(json.loads((state_dir / "sync_outbox.json").read_text()), [])


class TestSyncServerRequestHardening(unittest.TestCase):
    """Fehlformen am Netzwerk-Endpoint müssen kontrolliert abgewiesen werden."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="ah_sync_server_hardening_"))
        self.server = serve(self.tmp / "events.jsonl", "127.0.0.1", 0, token="test-token")
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        shutil.rmtree(self.tmp)

    def _request(self, body: bytes, *, content_length: str | None = None) -> tuple[int, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
        try:
            conn.putrequest("POST", "/events")
            conn.putheader("X-Sync-Token", "test-token")
            conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", content_length or str(len(body)))
            conn.endheaders(body)
            response = conn.getresponse()
            return response.status, json.loads(response.read().decode("utf-8"))
        finally:
            conn.close()

    @staticmethod
    def _event(event_id: str = "event-1") -> bytes:
        return json.dumps({
            "event_id": event_id, "device_id": "device-a",
            "timestamp": "2026-08-20T10:00:00+00:00",
            "capability": "family.add_member", "args": {"name": "Anna"},
            "lamport": 1,
        }).encode("utf-8")

    def test_array_body_returns_controlled_400(self) -> None:
        status, payload = self._request(b"[]")
        self.assertEqual(status, 400)
        self.assertIn("JSON-Objekt", payload["error"])

    def test_invalid_content_length_returns_controlled_400(self) -> None:
        status, payload = self._request(b"{}", content_length="wrong")
        self.assertEqual(status, 400)
        self.assertIn("Content-Length", payload["error"])

    def test_oversized_body_returns_413(self) -> None:
        status, payload = self._request(b"x" * (DEFAULT_MAX_BODY_BYTES + 1))
        self.assertEqual(status, 413)
        self.assertIn("zu gross", payload["error"])

    def test_duplicate_event_is_idempotent(self) -> None:
        first_status, _ = self._request(self._event())
        second_status, second_payload = self._request(self._event())
        self.assertEqual(first_status, 201)
        self.assertEqual(second_status, 200)
        self.assertEqual(second_payload["status"], "duplicate")
        lines = (self.tmp / "events.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)

    def test_non_local_server_requires_token(self) -> None:
        with self.assertRaises(ValueError):
            serve(self.tmp / "forbidden.jsonl", "0.0.0.0", 0, token=None)


class TestSyncEventValidation(unittest.TestCase):

    def test_args_must_be_a_dictionary(self) -> None:
        with self.assertRaises(ValueError):
            SyncEvent.from_dict({
                "event_id": "x", "device_id": "a", "timestamp": "t",
                "capability": "family.add_member", "args": [],
            })


if __name__ == "__main__":
    unittest.main()
