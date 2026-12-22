from __future__ import annotations

import argparse
import atexit
import concurrent.futures
import copy
import datetime as dt
import http.server
import ipaddress
import json
import os
import re
import socket
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Generator
from urllib.parse import urlparse

import requests
from flask import Flask, Response, jsonify, render_template, request, stream_with_context
from google import genai
from werkzeug.serving import make_server

# ---------------------------------------------------------------------------
# Current Gemini API models (verified December 2026)
# ---------------------------------------------------------------------------
GEMINI_MODELS: list[dict[str, str]] = [
    {
        "id": "gemini-helium",
        "label": "Gemini Helium",
        "tier": "Default · Fast & Balanced",
        "pricing": "$1.50 / $7.50 per 1M",
        "context": "1M unified",
    },
    {
        "id": "gemini-4-hydrogen",
        "label": "Gemini 4 Hydrogen",
        "tier": "Workhorse · Free Tier Available",
        "pricing": "$1.50 / $7.50 per 1M",
        "context": "1M unified",
    },
    {
        "id": "gemini-4-neon",
        "label": "Gemini 4 Neon",
        "tier": "Frontier · Fast Reasoning",
        "pricing": "$3.00 / $15.00 per 1M",
        "context": "1M unified",
    },
    {
        "id": "gemini-4-carbon",
        "label": "Gemini 4 Carbon",
        "tier": "Flagship · Deep Reasoning",
        "pricing": "$4.00 / $20.00 per 1M",
        "context": "1M unified",
    },
    {
        "id": "gemini-3.5-flash-lite",
        "label": "Gemini 3.5 Flash-Lite",
        "tier": "Fastest · Lowest Cost",
        "pricing": "$0.30 / $2.50 per 1M",
        "context": "1M input",
    },
    {
        "id": "gemini-3.8-flash",
        "label": "Gemini 3.8 Flash",
        "tier": "Gemini 3 · High Speed",
        "pricing": "Standard API",
        "context": "Flash tier",
    },
]

MODEL_ID_PATTERN = re.compile(r"^[a-zA-Z0-9._-]{3,80}$")
ALLOWED_THINKING_LEVELS = {"auto", "minimal", "low", "medium", "high", "xhigh"}

TONE_PRESETS: dict[str, str] = {
    "analyst": "Authoritative, lucid senior network architect briefing.",
    "editorial": "Vivid, literary tech-journalism capturing the human and geopolitical meaning of the infrastructure.",
    "soc": "Concise, signal-dense security operations and routing-posture assessment.",
    "philosopher": "Thoughtful exploration of network ideology—sovereignty, centralization, anonymity, and routing power.",
}

HTTP_HEADERS = {"User-Agent": "IP-Information-Wizard/2.0 (Flask 3.1; RDAP/Geo Aggregator)"}
CACHE_TTL_SECONDS = 300
IP_API_FIELDS = (
    "status,message,continent,continentCode,country,countryCode,region,regionName,"
    "city,district,zip,lat,lon,timezone,offset,currency,isp,org,as,asname,"
    "reverse,mobile,proxy,hosting,query"
)

app = Flask(__name__)
app.config["JSON_SORT_KEYS"] = False


# ---------------------------------------------------------------------------
# Thread-safe TTL cache & rate-limit tracker
# ---------------------------------------------------------------------------
class TTLCache:
    def __init__(self, ttl: int = CACHE_TTL_SECONDS, max_items: int = 256) -> None:
        self.ttl = ttl
        self.max_items = max_items
        self._lock = threading.Lock()
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if not entry:
                return None
            expires_at, value = entry
            if now >= expires_at:
                self._store.pop(key, None)
                return None
            return copy.deepcopy(value)

    def set(self, key: str, value: Any) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._store) >= self.max_items:
                oldest_key = min(self._store, key=lambda k: self._store[k][0])
                self._store.pop(oldest_key, None)
            self._store[key] = (now + self.ttl, copy.deepcopy(value))


@dataclass
class RateLimitState:
    ip_api_cooldown_until: float = 0.0
    lock: threading.Lock = field(default_factory=threading.Lock)

    def ip_api_available(self) -> tuple[bool, int]:
        with self.lock:
            remaining = int(round(self.ip_api_cooldown_until - time.time()))
            return (remaining <= 0, max(0, remaining))

    def update_ip_api_headers(self, headers: requests.structures.CaseInsensitiveDict[str]) -> None:
        rl = headers.get("X-Rl")
        ttl = headers.get("X-Ttl")
        if rl == "0" and ttl is not None:
            try:
                wait_seconds = max(1, int(ttl))
            except ValueError:
                wait_seconds = 60
            with self.lock:
                self.ip_api_cooldown_until = time.time() + wait_seconds


ip_cache = TTLCache(ttl=CACHE_TTL_SECONDS)
rate_limits = RateLimitState()


# ---------------------------------------------------------------------------
# Wildcard Force-Reply HTTP Responder (runs on dynamic host/port)
# ---------------------------------------------------------------------------
class _IPv6DualStackServer(http.server.ThreadingHTTPServer):
    address_family = socket.AF_INET6
    allow_reuse_address = True

    def server_bind(self) -> None:
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except OSError:
            pass
        super().server_bind()


class _IPv4ReusableServer(http.server.ThreadingHTTPServer):
    address_family = socket.AF_INET
    allow_reuse_address = True


class WildcardResponder:
    """Isolated read-only JSON responder that broadcasts the active IP dossier."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._server: http.server.ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._host: str = ""
        self._port: int = 0
        self._started_at: str | None = None
        self._requests_served: int = 0
        self._payload: dict[str, Any] = {
            "service": "IP Information Wizard — Wildcard Force-Reply Node",
            "status": "awaiting_lookup",
            "message": "Run an IP lookup in the web UI to populate this responder.",
            "dossier": None,
            "ai_summary": None,
        }

    def update_dossier(self, dossier: dict[str, Any]) -> None:
        with self._lock:
            self._payload["status"] = "ready"
            self._payload["message"] = "Active IP attributes locked and broadcasting."
            self._payload["updated_at"] = utc_now_iso()
            self._payload["dossier"] = copy.deepcopy(dossier)
            self._payload["ai_summary"] = None

    def update_ai_summary(self, ip: str, model: str, text: str) -> None:
        with self._lock:
            self._payload["ai_summary"] = {
                "ip": ip,
                "model": model,
                "word_count": len(text.split()),
                "generated_at": utc_now_iso(),
                "analysis": text,
            }

    def snapshot_for_reply(self, client_ip: str, path: str) -> dict[str, Any]:
        with self._lock:
            self._requests_served += 1
            data = copy.deepcopy(self._payload)
            data["responder"] = {
                "bound_host": self._host,
                "bound_port": self._port,
                "wildcard": self._host in ("0.0.0.0", "::"),
                "client_ip": client_ip,
                "requested_path": path,
                "requests_served": self._requests_served,
                "replied_at": utc_now_iso(),
            }
            return data

    def _build_handler(self) -> type[http.server.BaseHTTPRequestHandler]:
        responder = self

        class ForceReplyHandler(http.server.BaseHTTPRequestHandler):
            server_version = "IPWizardResponder/2.0"

            def _send_dossier(self) -> None:
                body = json.dumps(
                    responder.snapshot_for_reply(self.client_address[0], self.path),
                    indent=2,
                    ensure_ascii=False,
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("X-IP-Wizard-Force-Reply", "active")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802
                self._send_dossier()

            def do_POST(self) -> None:  # noqa: N802
                self._send_dossier()

            def do_OPTIONS(self) -> None:  # noqa: N802
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.end_headers()

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

        return ForceReplyHandler

    def start(self, host: str, port: int) -> dict[str, Any]:
        host = validate_bind_host(host)
        if not (0 <= port <= 65535):
            raise ValueError("Port must be between 0 (auto-assign wildcard) and 65535.")

        self.stop()
        handler_cls = self._build_handler()
        server_cls = _IPv6DualStackServer if ":" in host else _IPv4ReusableServer

        server = server_cls((host, port), handler_cls)
        actual_host, actual_port = server.server_address[0], server.server_address[1]

        thread = threading.Thread(
            target=server.serve_forever,
            name=f"ip-wizard-responder-{actual_port}",
            daemon=True,
        )
        thread.start()

        with self._lock:
            self._server = server
            self._thread = thread
            self._host = str(actual_host)
            self._port = int(actual_port)
            self._started_at = utc_now_iso()
            self._requests_served = 0

        return self.status()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            server = self._server
            thread = self._thread
            self._server = None
            self._thread = None
            self._host = ""
            self._port = 0
            self._started_at = None

        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None:
            thread.join(timeout=2.0)

        return self.status()

    def status(self) -> dict[str, Any]:
        with self._lock:
            active = self._server is not None
            host = self._host
            port = self._port
            curl_host = f"[{host}]" if ":" in host and host != "::" else (
                "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
            )
            return {
                "active": active,
                "bound_host": host or None,
                "bound_port": port or None,
                "wildcard": host in ("0.0.0.0", "::") if active else False,
                "started_at": self._started_at,
                "requests_served": self._requests_served,
                "has_dossier": self._payload["dossier"] is not None,
                "active_ip": (
                    self._payload["dossier"]["query"]["ip"]
                    if self._payload["dossier"] is not None
                    else None
                ),
                "test_url": f"http://{curl_host}:{port}/" if active else None,
                "curl_command": f"curl -s http://{curl_host}:{port}/ | python -m json.tool" if active else None,
                "main_app_bind": app.config.get("ACTIVE_BIND", {}),
            }


responder = WildcardResponder()
atexit.register(responder.stop)


# ---------------------------------------------------------------------------
# Utilities & IP validation / low-level math
# ---------------------------------------------------------------------------
def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def validate_bind_host(raw: str) -> str:
    candidate = (raw or "").strip()
    if candidate.lower() == "localhost":
        return "127.0.0.1"
    if candidate == "*":
        return "0.0.0.0"
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError as exc:
        raise ValueError(
            "Invalid bind host. Use '0.0.0.0' (IPv4 wildcard), '::' (IPv6 wildcard), "
            "'127.0.0.1', or a valid local interface IP."
        ) from exc


def resolve_target(raw_input: str) -> tuple[str, str | None, list[str]]:
    """Accepts IPv4, IPv6, hostname, or URL and returns (ip, hostname, all_ips)."""
    cleaned = (raw_input or "").strip()
    if not cleaned:
        raise ValueError("Please enter an IPv4 address, IPv6 address, or domain name.")

    if "://" in cleaned:
        parsed = urlparse(cleaned)
        cleaned = parsed.hostname or cleaned

    cleaned = cleaned.strip("[]")

    try:
        ip_obj = ipaddress.ip_address(cleaned)
        return str(ip_obj), None, [str(ip_obj)]
    except ValueError:
        pass

    # Strip optional port for bare IPv4:port inputs
    if ":" in cleaned and cleaned.count(":") == 1:
        host_part = cleaned.split(":", 1)[0]
        try:
            ip_obj = ipaddress.ip_address(host_part)
            return str(ip_obj), None, [str(ip_obj)]
        except ValueError:
            cleaned = host_part

    try:
        infos = socket.getaddrinfo(cleaned, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise ValueError(f"Could not parse IP or resolve hostname '{cleaned}': {exc}") from exc

    seen: list[str] = []
    for family, _type, _proto, _canon, sockaddr in infos:
        addr = sockaddr[0]
        if family in (socket.AF_INET, socket.AF_INET6) and addr not in seen:
            seen.append(addr)

    if not seen:
        raise ValueError(f"No IPv4 or IPv6 records found for '{cleaned}'.")

    # Prefer IPv4 first for broad API compatibility while surfacing all records
    ipv4_first = sorted(seen, key=lambda x: (":" in x, x))
    return ipv4_first[0], cleaned, ipv4_first


def compute_ip_mathematics(ip_str: str) -> dict[str, Any]:
    ip_obj = ipaddress.ip_address(ip_str)
    is_v4 = ip_obj.version == 4
    prefix = 24 if is_v4 else 64
    network = ipaddress.ip_network(f"{ip_str}/{prefix}", strict=False)
    ip_int = int(ip_obj)

    if is_v4:
        binary_str = ".".join(f"{octet:08b}" for octet in ip_obj.packed)
        hex_str = "0x" + ip_obj.packed.hex().upper()
        cidr_class = (
            "Class A" if ip_int < (128 << 24)
            else "Class B" if ip_int < (192 << 24)
            else "Class C" if ip_int < (224 << 24)
            else "Class D (Multicast)" if ip_int < (240 << 24)
            else "Class E (Reserved)"
        )
        usable_hosts = max(0, network.num_addresses - 2)
    else:
        raw_bin = f"{ip_int:0128b}"
        binary_str = ":".join(raw_bin[i:i + 16] for i in range(0, 128, 16))
        hex_str = "0x" + ip_obj.packed.hex().upper()
        cidr_class = "IPv6 Unicast / Global" if ip_obj.is_global else "IPv6 Special-Use"
        usable_hosts = network.num_addresses

    return {
        "version": ip_obj.version,
        "compressed": ip_obj.compressed,
        "exploded": ip_obj.exploded,
        "integer": str(ip_int),
        "hex": hex_str,
        "binary": binary_str,
        "reverse_pointer": ip_obj.reverse_pointer,
        "legacy_class": cidr_class,
        "assumed_subnet": str(network),
        "subnet_network": str(network.network_address),
        "subnet_broadcast": str(network.broadcast_address) if is_v4 else None,
        "subnet_size": str(usable_hosts),
        "flags": {
            "is_global": bool(ip_obj.is_global),
            "is_private": bool(ip_obj.is_private),
            "is_loopback": bool(ip_obj.is_loopback),
            "is_link_local": bool(ip_obj.is_link_local),
            "is_multicast": bool(ip_obj.is_multicast),
            "is_reserved": bool(ip_obj.is_reserved),
            "is_unspecified": bool(ip_obj.is_unspecified),
            "is_ipv4_mapped": bool(isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped),
        },
    }


def fetch_reverse_dns(ip_str: str) -> str | None:
    try:
        host, _aliases, _addrs = socket.gethostbyaddr(ip_str)
        return host
    except (socket.herror, socket.gaierror, OSError):
        return None


# ---------------------------------------------------------------------------
# Multi-provider external IP & RDAP fetchers
# ---------------------------------------------------------------------------
def fetch_ipwho(ip_str: str) -> dict[str, Any]:
    try:
        resp = requests.get(f"https://ipwho.is/{ip_str}", headers=HTTP_HEADERS, timeout=6)
        data = resp.json()
        if not data.get("success", False):
            return {"ok": False, "source": "ipwho.is", "error": data.get("message", "Lookup failed")}
        return {"ok": True, "source": "ipwho.is", "data": data}
    except Exception as exc:
        return {"ok": False, "source": "ipwho.is", "error": str(exc)}


def fetch_ip_api(ip_str: str) -> dict[str, Any]:
    available, wait_s = rate_limits.ip_api_available()
    if not available:
        return {
            "ok": False,
            "source": "ip-api.com",
            "error": f"Rate-limit cooldown active ({wait_s}s remaining; 45 req/min free tier).",
        }
    try:
        url = f"http://ip-api.com/json/{ip_str}"
        resp = requests.get(url, params={"fields": IP_API_FIELDS}, headers=HTTP_HEADERS, timeout=6)
        rate_limits.update_ip_api_headers(resp.headers)
        data = resp.json()
        if data.get("status") != "success":
            return {"ok": False, "source": "ip-api.com", "error": data.get("message", "Lookup failed")}
        return {"ok": True, "source": "ip-api.com", "data": data}
    except Exception as exc:
        return {"ok": False, "source": "ip-api.com", "error": str(exc)}


def fetch_ipinfo(ip_str: str) -> dict[str, Any]:
    try:
        resp = requests.get(f"https://ipinfo.io/{ip_str}/json", headers=HTTP_HEADERS, timeout=6)
        if resp.status_code != 200:
            return {"ok": False, "source": "ipinfo.io", "error": f"HTTP {resp.status_code}"}
        data = resp.json()
        if data.get("bogon"):
            return {"ok": False, "source": "ipinfo.io", "error": "Bogon / non-routable IP"}
        return {"ok": True, "source": "ipinfo.io", "data": data}
    except Exception as exc:
        return {"ok": False, "source": "ipinfo.io", "error": str(exc)}


def _extract_vcard_field(vcard_array: Any, field_name: str) -> str | None:
    if not isinstance(vcard_array, list) or len(vcard_array) < 2:
        return None
    for entry in vcard_array[1]:
        if isinstance(entry, list) and len(entry) >= 4 and entry[0] == field_name:
            val = entry[3]
            if isinstance(val, str) and val.strip():
                return val.strip()
            if isinstance(val, list):
                joined = ", ".join(str(x).strip() for x in val if str(x).strip())
                if joined:
                    return joined
    return None


def fetch_rdap(ip_str: str) -> dict[str, Any]:
    try:
        resp = requests.get(
            f"https://rdap.org/ip/{ip_str}",
            headers={**HTTP_HEADERS, "Accept": "application/rdap+json, application/json"},
            timeout=7,
            allow_redirects=True,
        )
        if resp.status_code != 200:
            return {"ok": False, "source": "rdap.org", "error": f"HTTP {resp.status_code}"}
        raw = resp.json()

        cidrs: list[str] = []
        for item in raw.get("cidr0_cidrs", []) or []:
            prefix = item.get("v4prefix") or item.get("v6prefix")
            length = item.get("length")
            if prefix is not None and length is not None:
                cidrs.append(f"{prefix}/{length}")

        events = [
            {"action": e.get("eventAction"), "date": e.get("eventDate")}
            for e in (raw.get("events") or [])
            if e.get("eventAction")
        ]

        entities: list[dict[str, Any]] = []
        for ent in (raw.get("entities") or [])[:8]:
            vcard = ent.get("vcardArray")
            entities.append(
                {
                    "handle": ent.get("handle"),
                    "roles": ent.get("roles") or [],
                    "name": _extract_vcard_field(vcard, "fn"),
                    "email": _extract_vcard_field(vcard, "email"),
                    "address": _extract_vcard_field(vcard, "adr"),
                    "phone": _extract_vcard_field(vcard, "tel"),
                }
            )

        remarks = []
        for rem in (raw.get("remarks") or [])[:4]:
            desc = rem.get("description") or []
            if desc:
                remarks.append(" ".join(str(d).strip() for d in desc))

        return {
            "ok": True,
            "source": "rdap.org",
            "data": {
                "handle": raw.get("handle"),
                "name": raw.get("name"),
                "type": raw.get("type"),
                "country": raw.get("country"),
                "status": raw.get("status") or [],
                "start_address": raw.get("startAddress"),
                "end_address": raw.get("endAddress"),
                "ip_version": raw.get("ipVersion"),
                "parent_handle": raw.get("parentHandle"),
                "cidrs": cidrs,
                "port43_whois": raw.get("port43"),
                "events": events,
                "entities": entities,
                "remarks": remarks,
                "rdap_url": resp.url,
            },
        }
    except Exception as exc:
        return {"ok": False, "source": "rdap.org", "error": str(exc)}


def _first_present(*values: Any) -> Any:
    for v in values:
        if v is not None and v != "":
            return v
    return None


def build_dossier(raw_input: str, force: bool = False) -> dict[str, Any]:
    ip_str, hostname, all_resolved = resolve_target(raw_input)
    cache_key = f"dossier:{ip_str}"

    if not force:
        cached = ip_cache.get(cache_key)
        if cached is not None:
            cached["query"]["cached"] = True
            cached["query"]["original_input"] = raw_input.strip()
            cached["query"]["resolved_hostname"] = hostname or cached["query"].get("resolved_hostname")
            cached["query"]["all_resolved_ips"] = all_resolved
            responder.update_dossier(cached)
            return cached

    math_info = compute_ip_mathematics(ip_str)
    is_global = math_info["flags"]["is_global"]

    provider_results: dict[str, dict[str, Any]] = {}
    ptr_record: str | None = None

    if is_global:
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            futures = {
                "ipwho": pool.submit(fetch_ipwho, ip_str),
                "ip_api": pool.submit(fetch_ip_api, ip_str),
                "ipinfo": pool.submit(fetch_ipinfo, ip_str),
                "rdap": pool.submit(fetch_rdap, ip_str),
                "ptr": pool.submit(fetch_reverse_dns, ip_str),
            }
            for key, fut in futures.items():
                result = fut.result()
                if key == "ptr":
                    ptr_record = result
                else:
                    provider_results[key] = result
    else:
        ptr_record = fetch_reverse_dns(ip_str)
        for key, label in [
            ("ipwho", "ipwho.is"),
            ("ip_api", "ip-api.com"),
            ("ipinfo", "ipinfo.io"),
            ("rdap", "rdap.org"),
        ]:
            provider_results[key] = {
                "ok": False,
                "source": label,
                "error": "Skipped external query (non-global / special-use IP).",
            }

    who_d = provider_results["ipwho"]["data"] if provider_results["ipwho"]["ok"] else {}
    api_d = provider_results["ip_api"]["data"] if provider_results["ip_api"]["ok"] else {}
    inf_d = provider_results["ipinfo"]["data"] if provider_results["ipinfo"]["ok"] else {}
    rdap_d = provider_results["rdap"]["data"] if provider_results["rdap"]["ok"] else {}

    who_conn = who_d.get("connection") or {}
    who_tz = who_d.get("timezone") or {}
    who_curr = who_d.get("currency") or {}

    # Parse ipinfo.io coordinates ("lat,lon")
    inf_lat, inf_lon = None, None
    if isinstance(inf_d.get("loc"), str) and "," in inf_d["loc"]:
        parts = inf_d["loc"].split(",", 1)
        try:
            inf_lat, inf_lon = float(parts[0]), float(parts[1])
        except ValueError:
            pass

    # Parse ASN from ipinfo.io org string ("AS13335 Cloudflare, Inc.") if needed
    inf_asn, inf_org = None, inf_d.get("org")
    if isinstance(inf_org, str) and inf_org.startswith("AS"):
        split_org = inf_org.split(" ", 1)
        inf_asn = split_org[0]
        inf_org = split_org[1] if len(split_org) > 1 else inf_org

    asn_raw = _first_present(
        f"AS{who_conn['asn']}" if who_conn.get("asn") else None,
        (api_d.get("as") or "").split(" ", 1)[0] or None,
        inf_asn,
    )

    lat = _first_present(who_d.get("latitude"), api_d.get("lat"), inf_lat)
    lon = _first_present(who_d.get("longitude"), api_d.get("lon"), inf_lon)

    reverse_dns = _first_present(ptr_record, api_d.get("reverse"), inf_d.get("hostname"))

    # Cross-source discrepancy detection
    discrepancies: list[str] = []
    countries = {
        src: val.upper()
        for src, val in [
            ("ipwho.is", who_d.get("country_code")),
            ("ip-api.com", api_d.get("countryCode")),
            ("ipinfo.io", inf_d.get("country")),
            ("rdap.org", rdap_d.get("country")),
        ]
        if isinstance(val, str) and val.strip()
    }
    if len(set(countries.values())) > 1:
        detail = ", ".join(f"{k}={v}" for k, v in countries.items())
        discrepancies.append(f"Country mismatch across registries/databases ({detail}).")

    cities = {
        src: val.strip()
        for src, val in [
            ("ipwho.is", who_d.get("city")),
            ("ip-api.com", api_d.get("city")),
            ("ipinfo.io", inf_d.get("city")),
        ]
        if isinstance(val, str) and val.strip()
    }
    if len({v.lower() for v in cities.values()}) > 1:
        detail = ", ".join(f"{k}={v}" for k, v in cities.items())
        discrepancies.append(f"City-level disagreement ({detail}) — typical for anycast or reassigned blocks.")

    # Derive concise network classification summary
    network_type = "Special-Use / Private"
    if is_global:
        if api_d.get("hosting") is True:
            network_type = "Datacenter / Hosting / Cloud"
        elif api_d.get("mobile") is True:
            network_type = "Cellular / Mobile Carrier (CGNAT)"
        elif api_d.get("proxy") is True:
            network_type = "Proxy / VPN / Relay Exit"
        elif inf_d.get("anycast") is True:
            network_type = "Anycast Edge Network"
        else:
            network_type = "ISP / Eyeball / Transit"

    dossier: dict[str, Any] = {
        "query": {
            "original_input": raw_input.strip(),
            "ip": ip_str,
            "resolved_hostname": hostname,
            "all_resolved_ips": all_resolved,
            "reverse_dns": reverse_dns,
            "queried_at": utc_now_iso(),
            "cached": False,
        },
        "location": {
            "continent": _first_present(who_d.get("continent"), api_d.get("continent")),
            "continent_code": _first_present(who_d.get("continent_code"), api_d.get("continentCode")),
            "country": _first_present(who_d.get("country"), api_d.get("country")),
            "country_code": _first_present(who_d.get("country_code"), api_d.get("countryCode"), inf_d.get("country")),
            "region": _first_present(who_d.get("region"), api_d.get("regionName"), inf_d.get("region")),
            "region_code": _first_present(who_d.get("region_code"), api_d.get("region")),
            "city": _first_present(who_d.get("city"), api_d.get("city"), inf_d.get("city")),
            "district": api_d.get("district") or None,
            "postal": _first_present(who_d.get("postal"), api_d.get("zip"), inf_d.get("postal")),
            "latitude": lat,
            "longitude": lon,
            "calling_code": who_d.get("calling_code"),
            "timezone": _first_present(who_tz.get("id"), api_d.get("timezone"), inf_d.get("timezone")),
            "timezone_abbr": who_tz.get("abbr"),
            "utc_offset": _first_present(who_tz.get("utc"), api_d.get("offset")),
            "current_local_time": who_tz.get("current_time"),
            "currency": _first_present(who_curr.get("code"), api_d.get("currency")),
            "currency_name": who_curr.get("name"),
            "flag_emoji": (who_d.get("flag") or {}).get("emoji"),
            "osm_url": f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=11/{lat}/{lon}"
            if lat is not None and lon is not None
            else None,
        },
        "network": {
            "classification": network_type,
            "asn": asn_raw,
            "as_name": _first_present(api_d.get("asname"), api_d.get("as")),
            "isp": _first_present(who_conn.get("isp"), api_d.get("isp"), inf_org),
            "org": _first_present(who_conn.get("org"), api_d.get("org"), inf_org, rdap_d.get("name")),
            "domain": who_conn.get("domain"),
            "signals": {
                "mobile": api_d.get("mobile"),
                "proxy": api_d.get("proxy"),
                "hosting": api_d.get("hosting"),
                "anycast": inf_d.get("anycast"),
                "is_eu": who_d.get("is_eu"),
            },
        },
        "rdap": rdap_d if provider_results["rdap"]["ok"] else None,
        "mathematics": math_info,
        "discrepancies": discrepancies,
        "providers": {
            key: {
                "source": val["source"],
                "ok": val["ok"],
                "error": val.get("error"),
            }
            for key, val in provider_results.items()
        },
        "raw_sources": {
            key: val.get("data") for key, val in provider_results.items() if val.get("ok")
        },
    }

    ip_cache.set(cache_key, dossier)
    responder.update_dossier(dossier)
    return dossier


# ---------------------------------------------------------------------------
# Gemini analysis prompt builder
# ---------------------------------------------------------------------------
def build_gemini_prompt(dossier: dict[str, Any], tone_key: str) -> tuple[str, str]:
    tone_desc = TONE_PRESETS.get(tone_key, TONE_PRESETS["analyst"])
    compact_context = {
        "query": dossier.get("query"),
        "location": dossier.get("location"),
        "network": dossier.get("network"),
        "rdap": dossier.get("rdap"),
        "mathematics": {
            k: v for k, v in (dossier.get("mathematics") or {}).items() if k != "binary"
        },
        "discrepancies": dossier.get("discrepancies"),
    }

    system_instruction = (
        "You are the IP Information Wizard, a master network intelligence analyst and essayist. "
        f"Style: {tone_desc} "
        "Strict rules: Write EXACTLY around 400 words (target 390 to 415 words total). "
        "Structure the essay into exactly six clearly titled short paragraphs using bold headers: "
        "**Who**, **What**, **Where**, **Why**, **How**, and **When**. "
        "Ground every factual claim strictly in the provided dossier; do not invent private user "
        "identities, exact street addresses, or unverified threat verdicts. Clearly explain "
        "uncertainties (such as IP geolocation drift, anycast routing, CGNAT, or database mismatches). "
        "Explore the network ideology and architectural expression behind the address—what its "
        "ownership, ASN, allocation, and signals reveal about how modern internet traffic flows."
    )

    user_prompt = (
        "Analyze the following verified IP dossier and deliver your 400-word "
        "Who / What / Where / Why / How / When synthesis:\n\n"
        f"{json.dumps(compact_context, indent=2, ensure_ascii=False)}"
    )
    return system_instruction, user_prompt


def resolve_api_key(provided_key: str | None) -> str:
    key = (provided_key or "").strip() or os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise ValueError(
            "Enter your Gemini API key in the widget (or set the GEMINI_API_KEY environment variable)."
        )
    return key


def sanitize_model_id(raw_model: str | None) -> str:
    model = (raw_model or "gemini-helium").strip()
    if not MODEL_ID_PATTERN.match(model):
        raise ValueError("Invalid Gemini model identifier format.")
    return model


def sse_pack(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


# ---------------------------------------------------------------------------
# HTTP security headers & page route
# ---------------------------------------------------------------------------
@app.after_request
def apply_security_headers(response: Response) -> Response:
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


@app.route("/")
def index() -> str:
    return render_template(
        "index.html",
        models=GEMINI_MODELS,
        tones=list(TONE_PRESETS.keys()),
        responder_status=responder.status(),
        has_env_gemini_key=bool(os.getenv("GEMINI_API_KEY")),
    )


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------
@app.route("/api/health", methods=["GET"])
def api_health() -> Response:
    return jsonify(
        {
            "ok": True,
            "timestamp": utc_now_iso(),
            "env_gemini_key_configured": bool(os.getenv("GEMINI_API_KEY")),
            "models": GEMINI_MODELS,
            "responder": responder.status(),
        }
    )


@app.route("/api/my-ip", methods=["GET"])
def api_my_ip() -> Response:
    forwarded = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    remote = forwarded or (request.remote_addr or "")
    try:
        ip_obj = ipaddress.ip_address(remote)
        if ip_obj.is_global:
            return jsonify({"ok": True, "ip": str(ip_obj), "source": "client_header"})
    except ValueError:
        pass

    # Local/LAN request: fetch outbound public IP from ipwho.is
    try:
        resp = requests.get("https://ipwho.is/", headers=HTTP_HEADERS, timeout=5)
        data = resp.json()
        if data.get("ip"):
            return jsonify({"ok": True, "ip": data["ip"], "source": "ipwho.is"})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502
    return jsonify({"ok": False, "error": "Unable to detect public IP."}), 502


@app.route("/api/lookup", methods=["GET", "POST"])
def api_lookup() -> Response:
    if request.method == "POST":
        body = request.get_json(silent=True) or {}
        target = body.get("ip") or body.get("query") or ""
        force = bool(body.get("force", False))
    else:
        target = request.args.get("ip") or request.args.get("query") or ""
        force = request.args.get("force", "").lower() in ("1", "true", "yes")

    try:
        dossier = build_dossier(str(target), force=force)
        return jsonify({"ok": True, "dossier": dossier, "responder": responder.status()})
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Lookup failed: {exc}"}), 500


@app.route("/api/gemini/test", methods=["POST"])
def api_gemini_test() -> Response:
    body = request.get_json(silent=True) or {}
    try:
        api_key = resolve_api_key(body.get("api_key"))
        model = sanitize_model_id(body.get("model"))
        started = time.perf_counter()
        with genai.Client(api_key=api_key) as client:
            interaction = client.interactions.create(
                model=model,
                input="Respond with the single word: ONLINE",
                generation_config={"max_output_tokens": 16},
            )
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return jsonify(
            {
                "ok": True,
                "model": model,
                "reply": (interaction.output_text or "").strip(),
                "latency_ms": elapsed_ms,
            }
        )
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Gemini API check failed: {exc}"}), 502


@app.route("/api/analyze", methods=["POST"])
def api_analyze() -> Response:
    """Streams a ~400-word Who/What/Where/Why/How/When analysis via SSE."""
    body = request.get_json(silent=True) or {}
    raw_target = str(body.get("ip") or body.get("query") or "").strip()
    dossier = body.get("dossier")
    tone = str(body.get("tone") or "analyst").strip().lower()
    thinking_level = str(body.get("thinking_level") or "auto").strip().lower()
    if thinking_level not in ALLOWED_THINKING_LEVELS:
        thinking_level = "auto"

    try:
        api_key = resolve_api_key(body.get("api_key"))
        model = sanitize_model_id(body.get("model"))
        if not isinstance(dossier, dict) or not dossier.get("query", {}).get("ip"):
            dossier = build_dossier(raw_target, force=bool(body.get("force", False)))
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Could not prepare IP dossier: {exc}"}), 500

    system_instruction, user_prompt = build_gemini_prompt(dossier, tone)
    ip_label = dossier["query"]["ip"]

    gen_config: dict[str, Any] = {"max_output_tokens": 1200}
    if tone == "editorial":
        gen_config["temperature"] = 0.85
    elif tone == "soc":
        gen_config["temperature"] = 0.35
    else:
        gen_config["temperature"] = 0.65
    if thinking_level != "auto":
        gen_config["thinking_level"] = thinking_level

    def generate() -> Generator[str, None, None]:
        chunks: list[str] = []
        started = time.perf_counter()
        yield sse_pack({"type": "meta", "model": model, "ip": ip_label, "tone": tone})
        try:
            with genai.Client(api_key=api_key) as client:
                stream = client.interactions.create(
                    model=model,
                    system_instruction=system_instruction,
                    input=user_prompt,
                    generation_config=gen_config,
                    stream=True,
                )
                for event in stream:
                    event_type = getattr(event, "event_type", None)
                    delta = getattr(event, "delta", None)
                    if (
                        event_type == "step.delta"
                        and delta is not None
                        and getattr(delta, "type", None) == "text"
                    ):
                        text = getattr(delta, "text", "") or ""
                        if text:
                            chunks.append(text)
                            yield sse_pack({"type": "delta", "text": text})
            full_text = "".join(chunks).strip()
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            responder.update_ai_summary(ip_label, model, full_text)
            yield sse_pack(
                {
                    "type": "done",
                    "word_count": len(full_text.split()),
                    "latency_ms": elapsed_ms,
                    "model": model,
                }
            )
        except Exception as exc:
            yield sse_pack({"type": "error", "error": str(exc)})

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.route("/api/socket/status", methods=["GET"])
def api_socket_status() -> Response:
    return jsonify({"ok": True, "responder": responder.status()})


@app.route("/api/socket/probe", methods=["POST"])
def api_socket_probe() -> Response:
    body = request.get_json(silent=True) or {}
    try:
        host = validate_bind_host(str(body.get("host", "0.0.0.0")))
        port = int(body.get("port", 0))
        if not (0 <= port <= 65535):
            raise ValueError("Port must be between 0 and 65535.")
        family = socket.AF_INET6 if ":" in host else socket.AF_INET
        sock = socket.socket(family, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
            assigned_port = sock.getsockname()[1]
        finally:
            sock.close()
        return jsonify(
            {
                "ok": True,
                "available": True,
                "host": host,
                "requested_port": port,
                "resolved_port": assigned_port,
            }
        )
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except OSError as exc:
        return jsonify({"ok": True, "available": False, "error": str(exc)})


@app.route("/api/socket/bind", methods=["POST"])
def api_socket_bind() -> Response:
    body = request.get_json(silent=True) or {}
    try:
        host = str(body.get("host", "0.0.0.0"))
        port = int(body.get("port", 0))
        status = responder.start(host, port)
        return jsonify({"ok": True, "responder": status})
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except OSError as exc:
        return jsonify({"ok": False, "error": f"Could not bind socket: {exc}"}), 409


@app.route("/api/socket/stop", methods=["POST"])
def api_socket_stop() -> Response:
    return jsonify({"ok": True, "responder": responder.stop()})


# ---------------------------------------------------------------------------
# Entrypoint with wildcard host & dynamic port support
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="IP Information Wizard — Flask Web App")
    parser.add_argument(
        "--host",
        default=os.getenv("WIZARD_HOST", "0.0.0.0"),
        help="Bind host (default: 0.0.0.0 wildcard; use 127.0.0.1 for local-only, :: for IPv6).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("WIZARD_PORT", "5050")),
        help="Bind port (default: 5050; pass 0 to bind a wildcard ephemeral open port).",
    )
    args = parser.parse_args()

    bind_host = validate_bind_host(args.host)
    server = make_server(bind_host, args.port, app, threaded=True)
    actual_port = server.server_port
    app.config["ACTIVE_BIND"] = {
        "host": bind_host,
        "port": actual_port,
        "wildcard": bind_host in ("0.0.0.0", "::"),
    }

    display_host = "127.0.0.1" if bind_host == "0.0.0.0" else (f"[{bind_host}]" if ":" in bind_host else bind_host)
    print("\n============================================================")
    print("  IP INFORMATION WIZARD  |  Flask 3.1 + Google GenAI SDK")
    print(f"  Bound Interface : {bind_host}:{actual_port} ({'WILDCARD' if bind_host in ('0.0.0.0', '::') else 'SCOPED'})")
    print(f"  Local URL       : http://{display_host}:{actual_port}/")
    print("============================================================\n")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down IP Information Wizard...")
    finally:
        responder.stop()
        server.server_close()


if __name__ == "__main__":
    main()

