#!/usr/bin/env python3
"""GAIA Network Genesis: fail-closed, standard-library-only discovery and planning.
No arbitrary code execution, IP reassignment, router flashing, or secrets storage.
Local output is written under network/build (never pushed to Git).
"""
from __future__ import annotations
import argparse
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
BUILD = Path(os.environ.get("GAIA_STATE_DIR", str(ROOT / "network" / "build")))


class GateError(Exception):
    pass


def read_json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def validate(site=None, routines=None, binaries=None):
    site = site if site is not None else read_json("network/site.json")
    routines = routines if routines is not None else read_json("network/routines.json")
    binaries = binaries if binaries is not None else read_json("network/binaries.lock.json")
    assert site["schema"] == "gaia.network.v1", "Unknown site schema"
    assert routines["schema"] == "gaia.routines.v1", "Unknown routine schema"
    assert binaries["schema"] == "gaia.binary-source.v1", "Unknown firmware manifest"
    upstream = ipaddress.ip_network(site["upstream"]["subnet"], strict=True)
    assert ipaddress.ip_address(site["upstream"]["expected_gateway"]) in upstream
    zones = site["zones"]
    assert len(zones) == 11, "All eleven designed zones must remain in the blueprint"
    ids, networks = set(), []
    for z in zones:
        assert z["id"] not in ids, "Duplicate zone ID"
        ids.add(z["id"])
        network = ipaddress.ip_network(z["cidr"], strict=True)
        assert ipaddress.ip_address(z["gateway"]) in network
        assert not network.overlaps(upstream), "Overlapping household/project networks"
        assert all(not network.overlaps(other) for other in networks), "Overlapping zones"
        networks.append(network)
        if z["dhcp"]:
            start, end = z["dhcp"].split("-", 1)
            end_ip = end if "." in end else start.rsplit(".", 1)[0] + "." + end
            assert ipaddress.ip_address(start) in network
            assert ipaddress.ip_address(end_ip) in network
            assert int(ipaddress.ip_address(start)) <= int(ipaddress.ip_address(end_ip))
    assert site["edge"]["management_ipv4"] == next(z["gateway"] for z in zones if z["id"] == 10)
    for host in site["protected"]:
        assert ipaddress.ip_address(host["ip"]) in upstream
        assert host["mac"] is None or isinstance(host["mac"], str)
    seen_ports = set()
    for edge in site["ports"]:
        key = (edge["device"], edge["port"])
        assert key not in seen_ports, "Port cannot have two incompatible cable assignments"
        seen_ports.add(key)
    seen_addr = set()
    for d in site["devices"]:
        zone = next(z for z in zones if z["id"] == d["zone"])
        assert ipaddress.ip_address(d["ip"]) in ipaddress.ip_network(zone["cidr"])
        assert d["ip"] not in seen_addr, "Duplicate IP assignment"
        seen_addr.add(d["ip"])
    rules = {r["id"]: r for r in routines["routine_table"]}
    assert len(rules) == len(routines["routine_table"]), "Duplicate routine"
    visiting, visited, order = set(), set(), []
    def walk(key):
        if key in visiting:
            raise GateError("Routine dependency cycle: " + key)
        if key in visited:
            return
        if key not in rules:
            raise GateError("Unknown routine dependency: " + key)
        visiting.add(key)
        for dep in rules[key]["requires"]:
            walk(dep)
        visiting.remove(key)
        visited.add(key)
        order.append(key)
    for key in rules:
        walk(key)
    assert site["safety"]["never_touch_protected"]
    assert site["safety"]["no_unapproved_firmware_flash"]
    for b in binaries["artifacts"]:
        u = urllib.parse.urlparse(b["url"])
        assert u.scheme == "https" and u.netloc == "downloads.openwrt.org"
        assert b["board"] == site["edge"]["expected_board"]
        assert len(b["sha256"]) == 64 and all(c in "0123456789abcdef" for c in b["sha256"])
        assert b["auto_flash"] is False
    for a in binaries["flasher_assets"]:
        u = urllib.parse.urlparse(a["url"])
        assert u.scheme == "https" and u.netloc == "github.com"
        assert u.path.startswith("/jclehner/nmrpflash/releases/download/v0.9.27/")
        assert a["auto_flash"] is False
        assert len(a["sha256"]) == 64 and all(c in "0123456789abcdef" for c in a["sha256"])
    return {"zones": len(zones), "routine_order": order, "binaries": len(binaries["artifacts"]),
            "flasher_distributions": len(binaries["flasher_assets"]),
            "hardware_applicable": False, "production_verified": False}


def cmd_json(cmd):
    try:
        p = subprocess.run(cmd, text=True, capture_output=True, timeout=9, check=True)
        return json.loads(p.stdout)
    except (FileNotFoundError, subprocess.CalledProcessError, ValueError, subprocess.TimeoutExpired):
        return None


def observe():
    links = cmd_json(["ip", "-j", "link", "show"]) or []
    routes = cmd_json(["ip", "-j", "route", "show", "default"]) or []
    return {
        "hostname": socket.gethostname(),
        "platform": platform.system(),
        "timestamp_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "ethernet_links": [{
            "name": x.get("ifname"), "state": x.get("operstate"), "mtu": x.get("mtu"),
            "mac_fingerprint": hashlib.sha256(x.get("address", "").encode()).hexdigest()[:12]
        } for x in links],
        "default_routes": [{
            "interface": x.get("dev"), "metric": x.get("metric"), "gateway": x.get("gateway")
        } for x in routes],
        "capabilities": {
            "iproute2": shutil.which("ip") is not None,
            "ssh": shutil.which("ssh") is not None,
            "curl": shutil.which("curl") is not None,
            "lldpctl": shutil.which("lldpctl") is not None,
            "ethernet_link_mapping_verified": False,
            "independent_secondary_wan_verified": False
        }
    }


def receipt(event, payload):
    BUILD.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(BUILD, 0o700)
    ledger = BUILD / "ledger.jsonl"
    previous = "0" * 64
    if ledger.exists():
        with ledger.open(encoding="utf-8") as stream:
            lines = [s for s in stream if s.strip()]
        if lines:
            last = json.loads(lines[-1])
            old = {k: v for k, v in last.items() if k != "sha256"}
            if hashlib.sha256(canonical(old).encode()).hexdigest() != last["sha256"]:
                raise GateError("Ledger tamper/malformed last receipt")
            previous = last["sha256"]
    item = {"event": event, "created_unix": time.time_ns(), "previous": previous, "data": payload}
    item["sha256"] = hashlib.sha256(canonical(item).encode()).hexdigest()
    fd = os.open(ledger, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as stream:
        stream.write(canonical(item) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    return item["sha256"]


def probe(interface):
    if not interface or not shutil.which("curl"):
        return {"interface": interface, "result": "NOT_TESTED"}
    try:
        p = subprocess.run(
            ["curl", "--interface", interface, "--location", "--max-time", "8",
             "--silent", "--show-error", "--output", os.devnull, "--write-out", "%{http_code}",
             "https://www.cloudflare.com/cdn-cgi/trace"],
            capture_output=True, text=True, timeout=12, check=False
        )
        return {"interface": interface, "result": "PASS" if p.returncode == 0 and
                p.stdout.strip() == "200" else "FAIL", "http_status": p.stdout.strip()}
    except (OSError, subprocess.TimeoutExpired):
        return {"interface": interface, "result": "FAIL"}


def uplink_status():
    observed = observe()
    policy = read_json("network/routines.json")["uplinks"]
    states = []
    for u in policy:
        iface = u.get("interface")
        inferred = False
        if iface == "TO_DISCOVER" and u["id"] == "fiber":
            # Observe exactly one OS default route. This does NOT prove it is
            # physically AT&T fiber, or that the host has independent WAN.
            candidates = {route.get("interface") for route in observed["default_routes"]
                          if route.get("interface")}
            if len(candidates) == 1:
                iface = next(iter(candidates))
                inferred = True
        if not iface or iface == "TO_DISCOVER":
            states.append({"id": u["id"], "state": "UNCONFIGURED", "priority": u["priority"],
                           "physical_identity_verified": False})
            continue
        link = next((x for x in observed["ethernet_links"] if x["name"] == iface), None)
        if not link:
            states.append({"id": u["id"], "state": "ABSENT", "priority": u["priority"],
                           "physical_identity_verified": False})
            continue
        check = probe(iface)
        states.append({"id": u["id"], "state": check["result"],
                       "interface": iface, "inferred_default_route": inferred,
                       "physical_identity_verified": False,
                       "link_state": link["state"], "priority": u["priority"],
                       "independent_uplink_declared": u["independent"]})
    return {"uplinks": states, "local_ethernet_available": any(
        x.get("state") == "UP" and x.get("name", "").startswith(("en", "eth"))
        for x in observed["ethernet_links"]), "routes": observed["default_routes"],
        "automatic_route_mutation": False}


def download_image(kind):
    lock = read_json("network/binaries.lock.json")
    matches = [a for a in (lock["artifacts"] + lock["flasher_assets"])
               if a["role"] == kind]
    if len(matches) != 1:
        raise GateError("Binary role not pinned: " + kind)
    item = matches[0]
    validate()
    if kind.startswith("nmrpflash-"):
        current_os = platform.system()
        current_arch = platform.machine().lower()
        if item["platform"] != current_os:
            raise GateError("Flasher package does not match detected operating system")
        if current_os == "Linux" and current_arch not in ("x86_64", "amd64"):
            raise GateError("This pinned Linux flasher only supports x86_64")
    # Fetch only the approved exact URLs; SHA-256 checks remain mandatory.
    target_dir = BUILD / "downloads"
    target_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = target_dir / item["url"].split("/")[-1]
    part = target.with_name(target.name + ".partial")
    digest = hashlib.sha256()
    with urllib.request.urlopen(item["url"], timeout=40) as src, part.open("wb") as dest:
        while True:
            chunk = src.read(1024 * 256)
            if not chunk:
                break
            digest.update(chunk)
            dest.write(chunk)
    if digest.hexdigest() != item["sha256"]:
        part.unlink(missing_ok=True)
        raise GateError("Binary SHA-256 mismatch: source rejected")
    part.replace(target)
    sha = receipt("verified_binary_download", {"role": kind, "sha256": digest.hexdigest(),
                                                "name": target.name, "flashed": False})
    return {"path": str(target), "sha256": digest.hexdigest(), "receipt": sha, "flashed": False}


def stage_router():
    validate()
    source = ROOT / "network" / "templates" / "r6080_phase1.sh"
    if not source.is_file():
        raise GateError("Router stage template missing")
    out = BUILD / "r6080_phase1.sh"
    BUILD.mkdir(parents=True, exist_ok=True)
    out.write_bytes(source.read_bytes())
    out.chmod(0o700)
    syntax = subprocess.run(["sh", "-n", str(out)], capture_output=True, text=True)
    if syntax.returncode:
        raise GateError("Router script syntax invalid: " + syntax.stderr)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    rid = receipt("router_script_staged", {"sha256": digest, "path": str(out),
                                          "applied": False, "board_match_verified": False})
    return {"staged": str(out), "sha256": digest, "receipt": rid, "applied": False}


def pipeline():
    model = validate()
    obs = observe()
    status = uplink_status()
    events = [receipt("validation", model), receipt("discovery", obs),
              receipt("uplink_health", status)]
    return {"gate": "L1_LOCAL_OBSERVATION", "production": False, "model": model,
            "observed": obs, "uplink_health": status, "receipts": events,
            "next": "Confirm physical cabling and exact router firmware before R3 apply"}


def watch(interval):
    validate()
    print("GAIA local sentinel: no router mutations; CTRL-C stops", flush=True)
    while True:
        try:
            status = uplink_status()
            evidence = receipt("heartbeat", status)
            print(canonical({"receipt": evidence, "status": status}), flush=True)
            time.sleep(max(30, interval))
        except KeyboardInterrupt:
            return


def main(argv=None):
    p = argparse.ArgumentParser(description="GAIA Network Genesis (no automatic destructive operations)")
    p.add_argument("action", choices=("validate", "discover", "plan", "pipeline", "watch",
                                     "download", "stage-router"))
    p.add_argument("--kind", choices=("factory", "sysupgrade", "nmrpflash-linux",
                                      "nmrpflash-windows", "nmrpflash-macos"), default="factory")
    p.add_argument("--interval", type=int, default=60)
    a = p.parse_args(argv)
    try:
        if a.action == "validate":
            result = validate()
        elif a.action == "discover":
            result = observe()
            receipt("discovery", result)
        elif a.action == "plan":
            result = {"validation": validate(), "wiring": read_json("network/site.json")["ports"],
                      "routines": read_json("network/routines.json")["routine_table"]}
        elif a.action == "pipeline":
            result = pipeline()
        elif a.action == "watch":
            return watch(a.interval)
        elif a.action == "download":
            result = download_image(a.kind)
        else:
            result = stage_router()
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except (GateError, AssertionError, KeyError, ValueError, OSError) as e:
        print("GAIA_GATE_BLOCKED: " + str(e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
