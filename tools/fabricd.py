#!/usr/bin/env python3
"""GAIA local-first Ethernet service. Real loopback HTTP, no WAN requirement.
Intentionally read-only; no CORS wildcard, remote admin, eval or shell endpoint.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time
import gaia_net as net


def health_state():
    snapshot = net.uplink_status()
    return {
        "service": "gaia-local-fabric",
        "live": True,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "local_fabric": "RUNNING",
        "wan": snapshot["uplinks"],
        "local_ethernet": snapshot["local_ethernet_available"],
        "route_mutations": False,
        "promoted": False,
    }


def routine_state():
    net.validate()
    manifest = net.read_json("network/routines.json")
    return {
        "source": "network/routines.json",
        "execution_policy": "dependency-ordered, apply-requires-approval",
        "routines": [{
            "id": r["id"], "depends_on": r["requires"],
            "class": r["class"],
            "implementation": (
                "ACTIVE_LOCAL" if (r["id"] in ("R00", "R40", "R50") or (r["id"] == "R30" and (net.BUILD / "ledger.jsonl").exists()))
                else "DESIRED_NOT_YET_DEPLOYED"
            )
        } for r in manifest["routine_table"]],
        "production_verified": False,
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "GAIAFabric/0.1"
    sys_version = ""

    def do_GET(self):
        if self.path == "/health":
            payload = health_state()
            code = 200
        elif self.path == "/routines":
            payload = routine_state()
            code = 200
        else:
            payload = {"error": "not_found"}
            code = 404
        data = json.dumps(payload, sort_keys=True).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        self.send_error(405, "read-only service")

    def log_message(self, *_args):
        return


def create_server(port=8877):
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def monitor(interval):
    while True:
        try:
            state = health_state()
            net.receipt("fabric_heartbeat", state)
        except Exception as e:
            print("GAIA local receipt error: " + str(e), flush=True)
        time.sleep(max(30, interval))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8877)
    p.add_argument("--interval", type=int, default=60)
    args = p.parse_args()
    net.validate()
    server = create_server(args.port)
    threading.Thread(target=monitor, args=(args.interval,), daemon=True).start()
    print(f"GAIA local fabric ACTIVE on http://127.0.0.1:{args.port}/health", flush=True)
    try:
        server.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
