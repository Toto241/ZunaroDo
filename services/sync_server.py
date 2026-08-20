"""
Kleiner HTTP-Sync-Server fuer den Alltagshelfer.

Alternative zu FileSyncProvider, wenn kein geteilter Ordner verfuegbar
ist. Bewusst Minimal-Implementierung mit dem Python-stdlib http.server.

Endpoints (alle JSON):
  GET  /events            -> liefert alle Events (chronologisch)
  GET  /events?since=N    -> Events ab Index N
  POST /events            -> haengt ein Event an, Body = SyncEvent-Dict
  GET  /health            -> { "ok": true }

Auth: Ein gemeinsames Bearer-Token via Header 'X-Sync-Token'.
Bei nicht-lokaler Bindung ist es verpflichtend und wird per Umgebungsvariable
ALLTAGSHELFER_SYNC_TOKEN gesetzt; im Client ebenfalls. Ohne Token ist der
Server ausschließlich auf Loopback-Adressen für lokale Tests zulässig.

Bewusst out of scope:
  - HTTPS (sollte hinter einem Reverse-Proxy laufen)
  - Mehr-Mandanten / Familien-Trennung (ein Server, ein Haushalt)

So startest du den Server:

    python -m services.sync_server --host 0.0.0.0 --port 5151

und im Client:

    ALLTAGSHELFER_SYNC_URL=https://server:5151 python gui.py
"""
from __future__ import annotations

import argparse
import hmac
import ipaddress
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, urlsplit


DEFAULT_MAX_LOG_LINES = 5000
# Obergrenze für eine einzelne Event-Anfrage. Sync-Ereignisse enthalten nur
# kleine Nutzdaten; ein fixes Limit schützt Worker-Threads und Speicher.
DEFAULT_MAX_BODY_BYTES = 64 * 1024
# Rate-Limit: maximal so viele POST-Requests pro IP innerhalb des
# Sliding-Window von DEFAULT_RATE_WINDOW_SEC Sekunden. Konservativ
# gewaehlt - ein normales Geraet erzeugt vielleicht 1 Event pro Minute.
DEFAULT_RATE_LIMIT = 60
DEFAULT_RATE_WINDOW_SEC = 60


class _State:
    """Gemeinsamer Zustand zwischen allen Requests."""

    def __init__(self, log_path: Path, token: Optional[str],
                 max_log_lines: int = DEFAULT_MAX_LOG_LINES,
                 rate_limit: int = DEFAULT_RATE_LIMIT,
                 rate_window_sec: int = DEFAULT_RATE_WINDOW_SEC):
        self.log_path = log_path
        self.token = token
        self.max_log_lines = max_log_lines
        self.rate_limit = max(1, rate_limit)
        self.rate_window_sec = max(1, rate_window_sec)
        self.lock = threading.Lock()
        # Pro Client-IP eine Liste von Timestamps der letzten POSTs.
        # Sliding-Window: alles aelter als rate_window_sec wird verworfen.
        self._request_log: dict[str, list[float]] = {}
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.log_path.exists():
            self.log_path.write_text("", encoding="utf-8")

    def check_rate(self, client_ip: str) -> bool:
        """True = unter dem Limit, False = abgelehnt."""
        import time as _time
        now = _time.time()
        cutoff = now - self.rate_window_sec
        with self.lock:
            # Verwaiste IPs aufraeumen: ein oeffentlich gebundener Server
            # (siehe main(): Bind auf 0.0.0.0 moeglich) wuerde sonst pro
            # einmaliger Quell-IP dauerhaft einen Dict-Eintrag halten -
            # genau der unbegrenzte Speicher-/DoS-Vektor, den das Rate-
            # Limit verhindern soll. Eintraege, deren juengster Timestamp
            # ausserhalb des Fensters liegt, werden verworfen.
            stale = [ip for ip, ts in self._request_log.items()
                     if ip != client_ip and (not ts or ts[-1] < cutoff)]
            for ip in stale:
                del self._request_log[ip]
            timestamps = self._request_log.setdefault(client_ip, [])
            # Alte Eintraege wegwerfen
            while timestamps and timestamps[0] < cutoff:
                timestamps.pop(0)
            if len(timestamps) >= self.rate_limit:
                return False
            timestamps.append(now)
            return True

    def contains_event_id_unlocked(self, event_id: str) -> bool:
        """Prüft unter gehaltenem Lock, ob ein Event bereits gespeichert ist."""
        for line in self.log_path.read_text(encoding="utf-8").splitlines():
            try:
                if json.loads(line).get("event_id") == event_id:
                    return True
            except (AttributeError, json.JSONDecodeError):
                continue
        return False

    def compact_if_needed(self) -> int:
        """
        Wirft die aeltesten Eintraege weg, sobald der Log ueber
        max_log_lines Zeilen waechst. Liefert die Anzahl der entfernten
        Zeilen zurueck.
        """
        # Lock-Aufrufer haelt den Lock bereits - kein erneutes Acquire.
        text = self.log_path.read_text(encoding="utf-8")
        lines = text.splitlines()
        if len(lines) <= self.max_log_lines:
            return 0
        keep = lines[-self.max_log_lines:]
        tmp = self.log_path.with_suffix(".jsonl.tmp")
        tmp.write_text("\n".join(keep) + "\n", encoding="utf-8")
        tmp.replace(self.log_path)
        return len(lines) - len(keep)


class _Handler(BaseHTTPRequestHandler):
    state: _State                        # wird vor dem Start gesetzt

    # ---- Hilfsfunktionen ---------------------------------------------
    def _check_token(self) -> bool:
        if not self.state.token:
            return True
        provided = self.headers.get("X-Sync-Token", "")
        # Konstantzeit-Vergleich: verhindert ein Byte-fuer-Byte-Timing-
        # Orakel auf das Sync-Token (gleiche Haertung wie die Payment-
        # Webhook-Adapter mit hmac.compare_digest).
        return hmac.compare_digest(provided, self.state.token)

    def _send_json(self, status: int, payload) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_request_body(self) -> tuple[Optional[bytes], Optional[str]]:
        """Liest einen begrenzten JSON-Body oder liefert eine 4xx-taugliche Meldung."""
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            return None, "Content-Length fehlt"
        try:
            length = int(raw_length)
        except ValueError:
            return None, "Content-Length ist ungueltig"
        if length < 0:
            return None, "Content-Length darf nicht negativ sein"
        if length > DEFAULT_MAX_BODY_BYTES:
            return None, "Request-Body ist zu gross"
        return self.rfile.read(length), None

    @staticmethod
    def _is_valid_event_payload(payload) -> Optional[str]:
        """Prüft Shape und primitive Datentypen eines eingehenden Sync-Events."""
        if not isinstance(payload, dict):
            return "Event muss ein JSON-Objekt sein"
        required = ("event_id", "device_id", "timestamp", "capability")
        for field in required:
            value = payload.get(field)
            if not isinstance(value, str) or not value.strip():
                return f"Feld '{field}' fehlt oder ist ungueltig"
        if not isinstance(payload.get("args", {}), dict):
            return "Feld 'args' muss ein JSON-Objekt sein"
        lamport = payload.get("lamport", 0)
        if isinstance(lamport, bool):
            return "Feld 'lamport' muss eine ganze Zahl sein"
        try:
            if int(lamport or 0) < 0:
                return "Feld 'lamport' darf nicht negativ sein"
        except (TypeError, ValueError):
            return "Feld 'lamport' muss eine ganze Zahl sein"
        return None

    # ---- GET ----------------------------------------------------------
    def do_GET(self) -> None:                            # noqa: N802
        if not self._check_token():
            return self._send_json(401, {"error": "unauthorized"})
        parsed = urlsplit(self.path)
        if parsed.path == "/health":
            return self._send_json(200, {"ok": True})
        if parsed.path == "/events":
            raw_since = parse_qs(parsed.query).get("since", ["0"])[0]
            try:
                since = int(raw_since)
            except ValueError:
                return self._send_json(400, {"error": "since ist ungueltig"})
            if since < 0:
                return self._send_json(400, {"error": "since darf nicht negativ sein"})
            with self.state.lock:
                lines = self.state.log_path.read_text(
                    encoding="utf-8").splitlines()
            events = []
            for line in lines[since:]:
                line = line.strip()
                if not line:
                    continue
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(payload, dict):
                    events.append(payload)
            return self._send_json(200, {"total": len(lines), "events": events})
        return self._send_json(404, {"error": "not found"})

    # ---- POST ---------------------------------------------------------
    def do_POST(self) -> None:                           # noqa: N802
        if not self._check_token():
            return self._send_json(401, {"error": "unauthorized"})
        # Rate-Limit pro Client-IP: schuetzt auch vor einem
        # kompromittierten Geraet, das den Log mit Muell fluten will (B).
        client_ip = self.client_address[0] if self.client_address else "?"
        if not self.state.check_rate(client_ip):
            return self._send_json(429, {"error": "rate limit exceeded"})
        if urlsplit(self.path).path != "/events":
            return self._send_json(404, {"error": "not found"})
        raw_body, body_error = self._read_request_body()
        if body_error:
            status = 413 if body_error == "Request-Body ist zu gross" else 400
            return self._send_json(status, {"error": body_error})
        try:
            payload = json.loads((raw_body or b"").decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._send_json(400, {"error": "invalid json"})
        payload_error = self._is_valid_event_payload(payload)
        if payload_error:
            return self._send_json(400, {"error": payload_error})
        with self.state.lock:
            if self.state.contains_event_id_unlocked(payload["event_id"]):
                return self._send_json(200, {"status": "duplicate"})
            with self.state.log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
            try:
                self.state.compact_if_needed()
            except OSError:                                # pragma: no cover
                pass
        return self._send_json(201, {"status": "accepted"})

    # log-Meldungen unterdruecken
    def log_message(self, format, *args):                # noqa: A002, ANN001
        pass


def _is_loopback_host(host: str) -> bool:
    """Erkennt Loopback-Adressen für die Sicherheitsvorgabe beim Binding."""
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def serve(log_path: Path, host: str, port: int,
          token: Optional[str],
          max_log_lines: int = DEFAULT_MAX_LOG_LINES,
          certfile: Optional[str] = None,
          keyfile: Optional[str] = None,
          rate_limit: int = DEFAULT_RATE_LIMIT,
          rate_window_sec: int = DEFAULT_RATE_WINDOW_SEC) -> ThreadingHTTPServer:
    """
    Startet den Sync-Server (ungebunden, der Aufrufer muss
    serve_forever() ausfuehren).

    Wenn 'certfile' UND 'keyfile' gesetzt sind, wird das Listening-
    Socket per TLS verschluesselt. Ohne diese Parameter laeuft der
    Server unverschluesselt. Ohne Token ist ausschließlich eine
    Loopback-Bindung erlaubt; bei nicht-lokaler Bindung ist ein Token Pflicht.

    Rate-Limit: max 'rate_limit' POSTs pro Client-IP im Sliding-Window
    'rate_window_sec' Sekunden. Schuetzt vor einem kompromittierten
    Geraet, das den Log voll spammen will.
    """
    if not token and not _is_loopback_host(host):
        raise ValueError("Nicht-lokaler Sync-Server erfordert ein Zugriffstoken")
    _Handler.state = _State(log_path, token, max_log_lines=max_log_lines,
                              rate_limit=rate_limit,
                              rate_window_sec=rate_window_sec)
    server = ThreadingHTTPServer((host, port), _Handler)
    if certfile and keyfile:
        import ssl
        try:
            ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
            ctx.load_cert_chain(certfile=certfile, keyfile=keyfile)
            server.socket = ctx.wrap_socket(server.socket, server_side=True)
        except BaseException:
            # Bei jedem Fehler im TLS-Setup (fehlende Datei, falsches
            # Passwort etc.) muss das frisch geoeffnete Listening-Socket
            # wieder geschlossen werden - sonst leakt es bis zum
            # naechsten GC.
            server.server_close()
            raise
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Alltagshelfer-Sync-Server")
    default_log = os.environ.get("ALLTAGSHELFER_SYNC_LOG")
    sync_dir = os.environ.get("ALLTAGSHELFER_SYNC_DIR")
    if default_log is None and sync_dir:
        default_log = str(Path(sync_dir) / "sync_events.jsonl")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5151)
    parser.add_argument("--log", default=default_log or "sync_events.jsonl",
                         help="Pfad zur Log-Datei auf dem Server")
    parser.add_argument("--token",
                         default=os.environ.get("ALLTAGSHELFER_SYNC_TOKEN"),
                         help="Optionales Bearer-Token (Header X-Sync-Token)")
    parser.add_argument("--max-log-lines", type=int,
                         default=DEFAULT_MAX_LOG_LINES,
                         help=("Weiche Obergrenze fuer Eintraege im Log; "
                                "danach wird automatisch kompaktiert."))
    parser.add_argument("--cert", default=None,
                         help="Pfad zum TLS-Zertifikat (PEM)")
    parser.add_argument("--key", default=None,
                         help="Pfad zum privaten TLS-Schluessel (PEM)")
    parser.add_argument("--self-signed", action="store_true",
                         help="Erzeugt bei Bedarf ein selbstsigniertes "
                              "Zertifikat unter --cert/--key (Default: "
                              "./sync-cert.pem / ./sync-key.pem) und nutzt es.")
    args = parser.parse_args()

    if args.self_signed:
        # Default-Pfade, falls nicht angegeben; dann Cert bei Bedarf erzeugen.
        args.cert = args.cert or "sync-cert.pem"
        args.key = args.key or "sync-key.pem"
        from services.tls_certs import generate_self_signed_cert
        generate_self_signed_cert(args.cert, args.key, common_name=args.host)

    if bool(args.cert) != bool(args.key):
        parser.error("--cert UND --key muessen gemeinsam gesetzt sein")

    if not args.token and not _is_loopback_host(args.host):
        parser.error("Nicht-lokaler Sync-Server erfordert --token")
    server = serve(Path(args.log), args.host, args.port, args.token,
                    max_log_lines=args.max_log_lines,
                    certfile=args.cert, keyfile=args.key)
    scheme = "https" if args.cert else "http"
    print(f"Sync-Server laeuft auf {scheme}://{args.host}:{args.port}")
    print(f"Log:    {args.log}")
    print(f"Token:  {'gesetzt' if args.token else '(keiner)'}")
    print(f"TLS:    {'aktiv' if args.cert else 'aus'}")
    if not args.token:
        print("Hinweis: Ohne Token nur fuer lokale Tests auf Loopback nutzen.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Server beendet.")
        server.shutdown()


if __name__ == "__main__":
    main()
