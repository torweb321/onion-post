#!/usr/bin/env python3
"""Onion Post Federation adapter for existing onion mail services.

Pure Python standard library (plus the bundled fedcrypto.py Ed25519 module).
It gives an existing onion SMTP mail server an Onion Post Federation v1 identity:
  - Ed25519 node key and /.well-known/onionpost.json discovery document
  - seed directory announce / unannounce / sync-peers
  - outbound SMTP relay that signs messages for federated delivery over Tor
  - inbound SMTP gateway that verifies federation signatures, policy, rate limit,
    deduplication, then forwards verified mail to the existing SMTP server
"""
import argparse
import base64
import email.policy
import email.utils
import hashlib
import json
import os
import re
import secrets
import signal
import smtplib
import socket
import socketserver
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import fedcrypto

ONION_RE = re.compile(r"^[a-z2-7]{56}\.onion$")
DOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]{0,62})$")
MAX_SUBJ = 120
MAX_BODY = 20000
MAX_ATTEMPTS = 5
DEFAULT_CONFIG = "adapter.json"

DEFAULTS = {
    "domain": "",
    "name": "",
    "onion": "",
    "onion_file": "",
    "key_file": "fed/key.json",
    "smtp_port": 25,
    "policy": "open",
    "seed_nodes": [],
    "announce": True,
    "tor_socks_host": "127.0.0.1",
    "tor_socks_port": 9050,
    "discovery_timeout": 20,
    "discovery_map": {},
    "http_listen": "127.0.0.1:8180",
    "inbound_listen": "127.0.0.1:2526",
    "outbound_listen": "127.0.0.1:2527",
    "legacy_smtp_host": "127.0.0.1",
    "legacy_smtp_port": 25,
    "legacy_smtp_timeout": 30,
    "local_domains": [],
    "recipient_domain_map": {},
    "forward_recipient_domain": "",
    "relays": {},
    "peers_file": "peers.json",
    "db_file": "adapter.db",
    "rate_per_hour": 60,
    "max_message_bytes": 20 * 1024 * 1024,
    "pgp_proxy_url": "",
    "announce_interval": 86400,
    "sync_interval": 600,
    "refresh_interval": 600,
    "worker_interval": 20,
    "outbound_user": "",
    "outbound_pass": "",
    "log_file": "",
}

_LOG_LOCK = threading.Lock()
_PEER_CACHE = {}
_PEER_CACHE_LOCK = threading.Lock()
_PEER_CACHE_TTL = 600
_RATE = {}
_RATE_LOCK = threading.Lock()
_SYNC_LAST_OK = 0.0


class ConfigError(Exception):
    pass


def log(msg, cfg=None):
    line = time.strftime("[%Y-%m-%d %H:%M:%S] ") + str(msg)
    with _LOG_LOCK:
        try:
            print(line, flush=True)
        except Exception:
            pass
        path = (cfg or {}).get("log_file")
        if path:
            try:
                with open(path, "a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
            except OSError:
                pass


def _base_dir(config_path):
    return os.path.dirname(os.path.abspath(config_path))


def _resolve_path(base, p):
    if not p:
        return ""
    p = os.path.expanduser(str(p))
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(base, p))


def load_config(path):
    try:
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
    except OSError as e:
        raise ConfigError(f"cannot read config {path}: {e}")
    except Exception as e:
        raise ConfigError(f"invalid config JSON {path}: {e}")
    if not isinstance(raw, dict):
        raise ConfigError("config root must be a JSON object")
    cfg = dict(DEFAULTS)
    cfg.update(raw)
    base = _base_dir(path)
    cfg["_config_dir"] = base
    cfg["_config_path"] = os.path.abspath(path)
    domain = str(cfg.get("domain") or "").strip().lower()
    if not domain or "@" in domain or " " in domain or not DOMAIN_RE.match(domain):
        raise ConfigError("config.domain must be a valid mail domain suffix")
    cfg["domain"] = domain
    cfg["name"] = str(cfg.get("name") or domain).strip()[:60]
    onion = str(cfg.get("onion") or "").strip().lower()
    onion_file = _resolve_path(base, cfg.get("onion_file") or "")
    cfg["onion_file"] = onion_file
    if not onion and onion_file:
        try:
            with open(onion_file, encoding="utf-8") as fh:
                onion = fh.read().strip().lower()
        except OSError:
            onion = ""
    if onion and not ONION_RE.match(onion):
        raise ConfigError("config.onion (or onion_file content) must be a 56-char v3 .onion address")
    cfg["onion"] = onion
    cfg["smtp_port"] = int(cfg.get("smtp_port") or 25)
    policy = str(cfg.get("policy") or "open").strip().lower()
    if policy not in ("open", "allowlist"):
        raise ConfigError("config.policy must be open or allowlist")
    cfg["policy"] = policy
    seeds = cfg.get("seed_nodes") or []
    if isinstance(seeds, str):
        seeds = [x.strip() for x in seeds.split(",") if x.strip()]
    cfg["seed_nodes"] = [str(x).strip().lower() for x in seeds if str(x).strip()]
    for s in cfg["seed_nodes"]:
        if not ONION_RE.match(s):
            raise ConfigError(f"invalid seed onion address: {s}")
    cfg["announce"] = bool(cfg.get("announce", True))
    cfg["tor_socks_host"] = str(cfg.get("tor_socks_host") or "127.0.0.1")
    cfg["tor_socks_port"] = int(cfg.get("tor_socks_port") or 9050)
    cfg["discovery_timeout"] = int(cfg.get("discovery_timeout") or 20)
    dmap = cfg.get("discovery_map") or {}
    if not isinstance(dmap, dict):
        dmap = {}
    env_map = os.environ.get("FED_DISCOVERY_MAP")
    if env_map:
        try:
            extra = json.loads(env_map)
            if isinstance(extra, dict):
                dmap = {**dmap, **{str(k).lower(): str(v) for k, v in extra.items()}}
        except Exception:
            pass
    cfg["discovery_map"] = {str(k).lower(): str(v) for k, v in dmap.items()}
    cfg["key_file"] = _resolve_path(base, cfg.get("key_file") or "fed/key.json")
    cfg["peers_file"] = _resolve_path(base, cfg.get("peers_file") or "peers.json")
    cfg["db_file"] = _resolve_path(base, cfg.get("db_file") or "adapter.db")
    cfg["log_file"] = _resolve_path(base, cfg.get("log_file") or "")
    local_domains = cfg.get("local_domains") or []
    if isinstance(local_domains, str):
        local_domains = [x.strip() for x in local_domains.split(",") if x.strip()]
    loc = {domain, domain + ".onion"}
    if onion:
        loc.add(onion)
    for d in local_domains:
        d = str(d).strip().lower()
        if d:
            loc.add(d)
    cfg["local_domains"] = sorted(loc)
    cfg["recipient_domain_map"] = {
        str(k).strip().lower(): str(v).strip().lower()
        for k, v in (cfg.get("recipient_domain_map") or {}).items()
        if str(k).strip() and str(v).strip()
    }
    cfg["forward_recipient_domain"] = str(cfg.get("forward_recipient_domain") or "").strip().lower()
    cfg["relays"] = cfg.get("relays") or {}
    if not isinstance(cfg["relays"], dict):
        cfg["relays"] = {}
    cfg["rate_per_hour"] = int(cfg.get("rate_per_hour") or 60)
    cfg["max_message_bytes"] = int(cfg.get("max_message_bytes") or 20 * 1024 * 1024)
    cfg["announce_interval"] = int(cfg.get("announce_interval") or 86400)
    cfg["sync_interval"] = int(cfg.get("sync_interval") or 600)
    cfg["refresh_interval"] = int(cfg.get("refresh_interval") or 600)
    cfg["worker_interval"] = float(cfg.get("worker_interval") or 20)
    cfg["legacy_smtp_host"] = str(cfg.get("legacy_smtp_host") or "127.0.0.1")
    cfg["legacy_smtp_port"] = int(cfg.get("legacy_smtp_port") or 25)
    cfg["legacy_smtp_timeout"] = int(cfg.get("legacy_smtp_timeout") or 30)
    cfg["outbound_user"] = str(cfg.get("outbound_user") or "")
    cfg["outbound_pass"] = str(cfg.get("outbound_pass") or "")
    return cfg


def require_onion(cfg):
    if not cfg.get("onion"):
        raise ConfigError("config.onion or config.onion_file is required for federation operations")
    if not ONION_RE.match(cfg["onion"]):
        raise ConfigError("node onion address is not a valid v3 .onion address")


# ---------- Ed25519 identity ----------
def load_or_create_key(cfg):
    path = cfg["key_file"]
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        seed = base64.b64decode(data.get("seed") or "")
        if len(seed) == 32 and data.get("key_id") and data.get("pub"):
            return data
    except Exception:
        pass
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    try:
        os.chmod(os.path.dirname(path) or ".", 0o700)
    except OSError:
        pass
    seed = os.urandom(32)
    pub = fedcrypto.publickey(seed)
    key_id = hashlib.sha256(pub).hexdigest()[:16]
    data = {
        "seed": base64.b64encode(seed).decode(),
        "pub": base64.b64encode(pub).decode(),
        "key_id": key_id,
        "created": time.time(),
    }
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return data


def discovery_doc(cfg, key):
    require_onion(cfg)
    return {
        "protocol": "onionpost-federation",
        "version": 1,
        "domain": cfg["domain"],
        "name": cfg["name"] or cfg["domain"],
        "onion": cfg["onion"],
        "smtp_port": cfg["smtp_port"],
        "key_id": key["key_id"],
        "fed_key": key["pub"],
        "policy": cfg["policy"],
    }


# ---------- Federation helpers ----------
def _norm_ws(v):
    return " ".join((v or "").split())


def _norm_body(body_text):
    return (body_text or "").replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")


def fed_canonical(origin, from_addr, to_addr, subject, date_hdr, msgid, body_text):
    body_norm = _norm_body(body_text)
    body_hash = hashlib.sha256(body_norm.encode("utf-8")).hexdigest()
    lines = [
        "onionpost-fed-v1",
        "origin:" + (origin or "").strip().lower(),
        "from:" + (from_addr or "").strip().lower(),
        "to:" + (to_addr or "").strip().lower(),
        "subject:" + _norm_ws(subject),
        "date:" + _norm_ws(date_hdr),
        "message-id:" + _norm_ws(msgid),
        "body-sha256:" + body_hash,
    ]
    return "\n".join(lines).encode("utf-8")


def fed_unannounce_canonical(onion, domain, key_id, ts):
    lines = [
        "onionpost-unannounce-v1",
        "onion:" + (onion or "").strip().lower(),
        "domain:" + (domain or "").strip().lower(),
        "key_id:" + (key_id or "").strip(),
        "ts:" + str(int(ts)),
    ]
    return "\n".join(lines).encode("utf-8")


def sign_mail(key, origin, from_addr, to_addr, subject, date_hdr, msgid, body_text):
    seed = base64.b64decode(key["seed"])
    data = fed_canonical(origin, from_addr, to_addr, subject, date_hdr, msgid, body_text)
    sig = fedcrypto.sign(seed, data)
    body_hash = hashlib.sha256(_norm_body(body_text).encode("utf-8")).hexdigest()
    return "v1; key=%s; bh=%s; sig=%s" % (
        key["key_id"], body_hash, base64.b64encode(sig).decode())


def parse_sig(value):
    parts = [p.strip() for p in (value or "").split(";") if p.strip()]
    if not parts or parts[0] != "v1":
        return None
    out = {"version": "v1"}
    for part in parts[1:]:
        k, _, v = part.partition("=")
        out[k.strip().lower()] = v.strip()
    if not out.get("key") or not out.get("sig"):
        return None
    return out


def socks5_connect(cfg, host, port, timeout=40):
    s = socket.create_connection((cfg["tor_socks_host"], cfg["tor_socks_port"]), timeout=timeout)
    s.settimeout(timeout)
    s.sendall(b"\x05\x01\x00")
    if s.recv(2) != b"\x05\x00":
        s.close()
        raise OSError("SOCKS5 handshake failed")
    hb = host.encode("utf-8")
    s.sendall(b"\x05\x01\x00\x03" + bytes([len(hb)]) + hb + port.to_bytes(2, "big"))
    rep = s.recv(10)
    if len(rep) < 2 or rep[1] != 0:
        code = rep[1] if len(rep) > 1 else "?"
        s.close()
        raise OSError(f"SOCKS5 connect failed (code {code})")
    return s


def http_raw(cfg, onion, method, path, body=None, ctype="application/json", timeout=None, max_bytes=500000):
    timeout = timeout or cfg["discovery_timeout"]
    host, port = onion, 80
    override = cfg["discovery_map"].get(onion)
    if override:
        h, _, p = str(override).partition(":")
        host, port = h, int(p or 80)
        s = socket.create_connection((host, port), timeout=timeout)
    else:
        s = socks5_connect(cfg, onion, 80, timeout=timeout)
    try:
        s.settimeout(timeout)
        payload = body or b""
        head = f"{method} {path} HTTP/1.0\r\nHost: {onion}\r\nConnection: close\r\n"
        if payload:
            head += f"Content-Type: {ctype}\r\nContent-Length: {len(payload)}\r\n"
        head += "\r\n"
        s.sendall(head.encode("utf-8") + payload)
        chunks = []
        total = 0
        while True:
            b = s.recv(8192)
            if not b:
                break
            chunks.append(b)
            total += len(b)
            if total > max_bytes:
                break
        raw = b"".join(chunks)
    finally:
        try:
            s.close()
        except OSError:
            pass
    hd, _, resp = raw.partition(b"\r\n\r\n")
    if not hd:
        hd, _, resp = raw.partition(b"\n\n")
    status = hd.split(b"\n", 1)[0].strip() if hd else b""
    try:
        code = int(status.split()[1])
    except Exception:
        code = 0
    return code, resp


def http_get(cfg, onion, path, timeout=None):
    code, body = http_raw(cfg, onion, "GET", path, timeout=timeout, max_bytes=200000)
    if code != 200:
        raise OSError(f"HTTP {code or 'error'}")
    return body


def fetch_discovery(cfg, onion):
    body = http_get(cfg, onion, "/.well-known/onionpost.json")
    try:
        doc = json.loads(body.decode("utf-8"))
    except Exception:
        raise ValueError("peer discovery document is not valid JSON")
    if not isinstance(doc, dict) or doc.get("protocol") != "onionpost-federation":
        raise ValueError("peer does not support OnionPost Federation v1")
    return doc


def validate_doc(doc, onion, domain=None):
    if (doc.get("onion") or "").strip().lower() != onion:
        raise ValueError("discovery onion mismatch")
    if domain and (doc.get("domain") or "").strip().lower() != domain:
        raise ValueError("discovery domain mismatch")
    try:
        pub = base64.b64decode(doc.get("fed_key") or "")
    except Exception:
        pub = b""
    if len(pub) != 32:
        raise ValueError("invalid peer public key")
    key_id = hashlib.sha256(pub).hexdigest()[:16]
    if doc.get("key_id") and doc.get("key_id") != key_id:
        raise ValueError("invalid peer key_id")
    try:
        smtp_port = int(doc.get("smtp_port") or 25)
    except Exception:
        smtp_port = 25
    return {
        "fed_key": base64.b64encode(pub).decode(),
        "key_id": key_id,
        "domain": (doc.get("domain") or "").strip().lower(),
        "smtp_port": smtp_port,
        "policy": doc.get("policy") if doc.get("policy") in ("open", "allowlist") else "open",
        "name": (doc.get("name") or "").strip()[:60],
    }


def load_peers(cfg):
    try:
        with open(cfg["peers_file"], encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_peers(cfg, peers):
    path = cfg["peers_file"]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(peers, fh, ensure_ascii=False, indent=2)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)


def peer_by_onion(cfg, onion):
    onion = (onion or "").strip().lower()
    for p in load_peers(cfg):
        if (p.get("onion") or "").strip().lower() == onion:
            return p
    return None


def peer_by_domain(cfg, domain):
    domain = (domain or "").strip().lower()
    for p in load_peers(cfg):
        dom = (p.get("domain") or "").strip().lower()
        onion = (p.get("onion") or "").strip().lower()
        if dom and domain in (dom, dom + ".onion"):
            return p
        if onion and domain == onion:
            return p
    return None


def get_peer_key(cfg, onion, refresh=False):
    onion = (onion or "").strip().lower()
    if not refresh:
        p = peer_by_onion(cfg, onion)
        if p and p.get("fed_key") and p.get("key_id"):
            return p
        now = time.time()
        with _PEER_CACHE_LOCK:
            hit = _PEER_CACHE.get(onion)
        if hit and hit[0] > now:
            return hit[1]
    doc = fetch_discovery(cfg, onion)
    info = validate_doc(doc, onion)
    with _PEER_CACHE_LOCK:
        _PEER_CACHE[onion] = (time.time() + _PEER_CACHE_TTL, info)
    return info


def fed_announce_once(cfg, key):
    require_onion(cfg)
    if not cfg["seed_nodes"]:
        raise OSError("no seed nodes configured")
    ident = discovery_doc(cfg, key)
    payload = json.dumps(ident, ensure_ascii=False).encode("utf-8")
    last_err = "no seed reachable"
    for seed in cfg["seed_nodes"]:
        if seed == ident["onion"]:
            continue
        try:
            code, body = http_raw(cfg, seed, "POST", "/federation/announce", payload,
                                  timeout=max(cfg["discovery_timeout"], 30), max_bytes=100000)
            if code == 200:
                try:
                    data = json.loads(body.decode("utf-8"))
                except Exception:
                    data = {}
                return seed, data
            last_err = f"seed {seed} HTTP {code}"
        except Exception as e:
            last_err = f"seed {seed}: {str(e)[:120]}"
    raise OSError(last_err)


def fed_unannounce_once(cfg, key):
    require_onion(cfg)
    if not cfg["seed_nodes"]:
        raise OSError("no seed nodes configured")
    onion = cfg["onion"]
    domain = cfg["domain"]
    ts = int(time.time())
    seed_bytes = base64.b64decode(key["seed"])
    sig = base64.b64encode(fedcrypto.sign(
        seed_bytes, fed_unannounce_canonical(onion, domain, key["key_id"], ts))).decode()
    payload = json.dumps({
        "action": "remove", "onion": onion, "domain": domain,
        "key_id": key["key_id"], "ts": ts, "sig": sig,
    }, ensure_ascii=False).encode("utf-8")
    last_err = "no seed reachable"
    for seed in cfg["seed_nodes"]:
        if seed == onion:
            continue
        try:
            code, body = http_raw(cfg, seed, "POST", "/federation/announce", payload,
                                  timeout=max(cfg["discovery_timeout"], 30), max_bytes=100000)
            if code == 200:
                try:
                    data = json.loads(body.decode("utf-8"))
                except Exception:
                    data = {}
                return seed, data
            last_err = f"seed {seed} HTTP {code}"
        except Exception as e:
            last_err = f"seed {seed}: {str(e)[:120]}"
    raise OSError(last_err)


def fed_seed_sync_once(cfg, limit=50):
    global _SYNC_LAST_OK
    if not cfg["seed_nodes"]:
        return 0
    own = cfg.get("onion") or ""
    peers = load_peers(cfg)
    known = {(p.get("onion") or "").strip().lower() for p in peers}
    added = 0
    for seed in cfg["seed_nodes"]:
        if seed == own:
            continue
        try:
            body = http_get(cfg, seed, "/federation/nodes", timeout=cfg["discovery_timeout"])
            doc = json.loads(body.decode("utf-8"))
        except Exception as e:
            log(f"[adapter] seed {seed} sync failed: {e}", cfg)
            continue
        _SYNC_LAST_OK = time.time()
        nodes = doc.get("nodes") if isinstance(doc, dict) else None
        if not isinstance(nodes, list):
            continue
        for nd in nodes:
            if added >= limit:
                break
            if not isinstance(nd, dict) or nd.get("status") not in (None, "ok"):
                continue
            onion = (nd.get("onion") or "").strip().lower()
            if not ONION_RE.match(onion) or onion == own or onion in known:
                continue
            try:
                pdoc = fetch_discovery(cfg, onion)
                info = validate_doc(pdoc, onion, (nd.get("domain") or "").strip().lower())
            except Exception as e:
                log(f"[adapter] seed node {onion} verify failed: {e}", cfg)
                continue
            peers.append({
                "name": (pdoc.get("name") or nd.get("name") or info["domain"] or onion)[:60],
                "domain": info["domain"],
                "onion": onion,
                "smtp_port": info["smtp_port"],
                "fed_key": info["fed_key"],
                "key_id": info["key_id"],
                "policy": info["policy"],
                "verified_at": time.time(),
                "status": "ok",
                "source": "seed",
            })
            known.add(onion)
            added += 1
    if added:
        save_peers(cfg, peers)
        log(f"[adapter] auto-added {added} peer(s) from seed directory", cfg)
    return added


def refresh_peers(cfg):
    peers = load_peers(cfg)
    changed = False
    for p in peers:
        onion = (p.get("onion") or "").strip().lower()
        if not ONION_RE.match(onion):
            continue
        try:
            doc = fetch_discovery(cfg, onion)
            info = validate_doc(doc, onion, (p.get("domain") or "").strip().lower())
            p.update({
                "name": (doc.get("name") or p.get("name") or info["domain"] or onion)[:60],
                "fed_key": info["fed_key"],
                "key_id": info["key_id"],
                "smtp_port": info["smtp_port"],
                "policy": info["policy"],
                "verified_at": time.time(),
                "status": "ok",
            })
            changed = True
        except Exception:
            if p.get("status") != "unreachable":
                p["status"] = "unreachable"
                changed = True
    if changed:
        save_peers(cfg, peers)


# ---------- Message parsing / verification ----------
def extract_mime(msg):
    body_text, html_text = "", ""
    atts = []
    for part in msg.walk():
        if part.is_multipart():
            continue
        ctype = part.get_content_type()
        filename = part.get_filename()
        disp = part.get_content_disposition()
        payload = part.get_payload(decode=True) or b""
        if disp == "attachment" or (filename and ctype not in ("text/plain", "text/html")):
            atts.append((os.path.basename((filename or "attachment.bin").replace("\\", "/"))[-100:] or "attachment.bin",
                         ctype, payload))
        elif ctype == "text/plain" and not body_text:
            body_text = payload.decode(part.get_content_charset() or "utf-8", "replace")
        elif ctype == "text/html" and not html_text:
            html_text = payload.decode(part.get_content_charset() or "utf-8", "replace")
    if not body_text and html_text:
        body_text = html_text
    return body_text, atts


def _addr_in_angles(s):
    s = (s or "").strip()
    if "<" in s and ">" in s:
        return s[s.index("<") + 1:s.index(">")].strip()
    return s.split()[0].strip("<>") if s else ""


def parse_message_fields(rawmsg, mail_from):
    msg = BytesParser(policy=email.policy.default).parsebytes(rawmsg)
    subj = str(msg.get("Subject", "") or "")[:MAX_SUBJ]
    try:
        body, _atts = extract_mime(msg)
    except Exception:
        body = rawmsg.decode("utf-8", "replace")
    body = (body or "").replace("\r\n", "\n").replace("\r", "\n")[:MAX_BODY]
    msgid = str(msg.get("Message-ID", "") or "").strip()[:200]
    origin = str(msg.get("X-OnionPost-Origin", "") or "").strip().lower()
    sig_val = str(msg.get("X-OnionPost-Sig", "") or "").strip()
    date_hdr = str(msg.get("Date", "") or "").strip()
    from_addr = _addr_in_angles(str(msg.get("From", "") or "")) or (mail_from or "")
    to_hdr = str(msg.get("To", "") or "")
    return msg, {
        "subject": subj, "body": body, "msgid": msgid, "origin": origin,
        "sig": sig_val, "date_hdr": date_hdr, "from_addr": from_addr,
        "to_hdr": to_hdr,
    }


def verify_signature(cfg, origin, from_addr, to_addr, subject, date_hdr, msgid, body_text, sig_value):
    onion = (origin or "").strip().lower()
    if not ONION_RE.match(onion):
        return False, "bad origin"
    parsed = parse_sig(sig_value)
    if not parsed:
        return False, "bad signature header"
    try:
        peer = get_peer_key(cfg, onion)
    except Exception as e:
        return False, "origin key unavailable: " + str(e)[:100]
    from_dom = (from_addr or "").rpartition("@")[2].strip().lower()
    peer_dom = (peer.get("domain") or "").strip().lower()
    allowed_doms = {d for d in (peer_dom, peer_dom + ".onion", onion) if d}
    if not from_dom or from_dom not in allowed_doms:
        return False, "from domain mismatch"
    if parsed.get("key") != peer.get("key_id"):
        return False, "key id mismatch"
    try:
        pub = base64.b64decode(peer["fed_key"])
        sig = base64.b64decode(parsed.get("sig") or "")
    except Exception:
        return False, "bad encoding"
    body_norm = _norm_body(body_text)
    bh = hashlib.sha256(body_norm.encode("utf-8")).hexdigest()
    if parsed.get("bh") and parsed["bh"] != bh:
        return False, "body hash mismatch"
    data = fed_canonical(onion, from_addr, to_addr, subject, date_hdr, msgid, body_text)
    if not fedcrypto.verify(pub, data, sig):
        return False, "signature invalid"
    return True, peer_dom or from_dom


def rate_ok(cfg, origin):
    now = time.time()
    with _RATE_LOCK:
        lst = [t for t in _RATE.get(origin, []) if now - t < 3600]
        if len(lst) >= cfg["rate_per_hour"]:
            _RATE[origin] = lst
            return False
        lst.append(now)
        _RATE[origin] = lst
        return True


def _db_conn(cfg):
    os.makedirs(os.path.dirname(cfg["db_file"]) or ".", exist_ok=True)
    conn = sqlite3.connect(cfg["db_file"], timeout=10)
    conn.execute("CREATE TABLE IF NOT EXISTS seen("
                 "recipient TEXT NOT NULL, msgid TEXT NOT NULL, ts REAL NOT NULL, "
                 "PRIMARY KEY(recipient, msgid))")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_seen_ts ON seen(ts)")
    return conn


def seen_check_and_mark(cfg, recipient, msgid, mark=True):
    if not msgid:
        return False
    conn = _db_conn(cfg)
    try:
        row = conn.execute("SELECT 1 FROM seen WHERE recipient=? AND msgid=?", (recipient, msgid)).fetchone()
        if row:
            return True
        if mark:
            conn.execute("INSERT OR REPLACE INTO seen(recipient, msgid, ts) VALUES(?,?,?)",
                         (recipient, msgid, time.time()))
            conn.execute("DELETE FROM seen WHERE ts < ?", (time.time() - 30 * 86400,))
            conn.commit()
        return False
    finally:
        conn.close()


# ---------- SMTP routing and transport ----------
def resolve_route(cfg, domain):
    dom = (domain or "").strip().lower()
    if not dom:
        return None
    if dom in cfg["local_domains"]:
        return None
    rel = cfg["relays"].get(dom)
    if rel:
        if isinstance(rel, str):
            return {"host": rel, "port": 25}
        host = rel.get("host") or rel.get("onion")
        if host:
            return {"host": str(host).strip().lower(), "port": int(rel.get("port") or 25)}
    p = peer_by_domain(cfg, dom)
    if p and p.get("onion"):
        return {"host": p["onion"], "port": int(p.get("smtp_port") or 25)}
    if ONION_RE.match(dom):
        try:
            doc = fetch_discovery(cfg, dom)
            info = validate_doc(doc, dom)
            return {"host": dom, "port": int(info.get("smtp_port") or 25)}
        except Exception:
            return None
    return None


def _mapped_host(cfg, host):
    override = cfg["discovery_map"].get(host)
    if override:
        return str(override).partition(":")[0]
    if host in ("127.0.0.1", "localhost"):
        return host
    return None


class SocksSMTP(smtplib.SMTP):
    def __init__(self, cfg, host, port, timeout=45):
        self._cfg = cfg
        self._target = host
        super().__init__(host, port, timeout=timeout)

    def _get_socket(self, host, port, timeout):
        mapped = _mapped_host(self._cfg, self._target)
        if mapped:
            return socket.create_connection((mapped, port), timeout=timeout or 45)
        return socks5_connect(self._cfg, host, port, timeout=timeout or 45)


def send_smtp(cfg, host, port, from_addr, recipients, rawmsg):
    mapped = _mapped_host(cfg, host)
    if mapped:
        with smtplib.SMTP(mapped, port, timeout=45) as s:
            s.ehlo_or_helo_if_needed()
            s.sendmail(from_addr, recipients, rawmsg)
    else:
        with SocksSMTP(cfg, host, port, timeout=45) as s:
            s.ehlo_or_helo_if_needed()
            if s.has_extn("starttls"):
                s.starttls()
                s.ehlo()
            s.sendmail(from_addr, recipients, rawmsg)


def map_recipient_domain(cfg, addr):
    if "@" not in addr:
        return addr
    local, _, dom = addr.rpartition("@")
    dom = dom.lower()
    if cfg.get("forward_recipient_domain"):
        return local + "@" + cfg["forward_recipient_domain"]
    if dom in cfg.get("recipient_domain_map", {}):
        return local + "@" + cfg["recipient_domain_map"][dom]
    return addr


def is_local_recipient(cfg, addr):
    if "@" not in addr:
        return False
    local, _, dom = addr.rpartition("@")
    return bool(local.strip()) and dom.strip().lower() in cfg["local_domains"]


# ---------- Outbound signing ----------
def _split_headers(rawmsg):
    for sep in (b"\r\n\r\n", b"\n\n"):
        idx = rawmsg.find(sep)
        if idx >= 0:
            return rawmsg[:idx], sep, rawmsg[idx + len(sep):]
    return rawmsg, b"", b""


def _strip_fed_headers(header_bytes):
    lines = header_bytes.splitlines()
    out = []
    skip = False
    for ln in lines:
        if skip and (ln.startswith(b" ") or ln.startswith(b"\t")):
            continue
        skip = False
        low = ln.lower()
        if low.startswith(b"x-onionpost-origin:") or low.startswith(b"x-onionpost-sig:"):
            skip = True
            continue
        out.append(ln)
    return b"\r\n".join(out)


def process_outbound(cfg, key, rawmsg, mail_from, rcpts):
    """Sign a message from the legacy MTA and deliver it to federated targets."""
    msg = BytesParser(policy=email.policy.default).parsebytes(rawmsg)
    from_hdr = str(msg.get("From", "") or "")
    from_addr = _addr_in_angles(from_hdr) or (mail_from or "")
    if "@" not in from_addr:
        return 550, "5.1.7 invalid sender address"
    from_dom = from_addr.rpartition("@")[2].strip().lower()
    allowed_from = {cfg["domain"], cfg["domain"] + ".onion", cfg["onion"]}
    if from_dom not in allowed_from:
        return 550, "5.7.1 sender domain must match node domain or onion address"
    date_hdr = str(msg.get("Date", "") or "").strip()
    msgid = str(msg.get("Message-ID", "") or "").strip()[:200]
    to_hdr = str(msg.get("To", "") or "")
    subj = str(msg.get("Subject", "") or "")[:MAX_SUBJ]
    try:
        body, _atts = extract_mime(msg)
    except Exception:
        body = rawmsg.decode("utf-8", "replace")
    body = (body or "").replace("\r\n", "\n").replace("\r", "\n")[:MAX_BODY]
    header_block, sep, body_bytes = _split_headers(rawmsg)
    header_block = _strip_fed_headers(header_block)
    added = []
    if not msg.get("Date"):
        date_hdr = email.utils.formatdate(localtime=True)
        added.append(("Date", date_hdr))
    if not msg.get("Message-ID"):
        msgid_full = f"<{secrets.token_hex(16)}@{cfg['onion'] or cfg['domain']}>"
        msgid = msgid_full[:200]
        added.append(("Message-ID", msgid_full))
    if not msg.get("From"):
        added.append(("From", from_addr))
    if not msg.get("To"):
        to_hdr = ", ".join(r for r, _route in rcpts)
        added.append(("To", to_hdr))
    sig_val = sign_mail(key, cfg["onion"], from_addr, to_hdr, subj, date_hdr, msgid, body)
    added.append(("X-OnionPost-Origin", cfg["onion"]))
    added.append(("X-OnionPost-Sig", sig_val))
    out_headers = [header_block] if header_block else []
    for k, v in added:
        out_headers.append(f"{k}: {v}".encode("utf-8"))
    final_raw = b"\r\n".join(out_headers) + b"\r\n\r\n" + body_bytes
    last_err = ""
    for recipient, route in rcpts:
        try:
            send_smtp(cfg, route["host"], int(route["port"]), from_addr, [recipient], final_raw)
            log(f"[adapter] delivered {recipient} via {route['host']}:{route['port']}", cfg)
        except Exception as e:
            last_err = str(e)[:200]
            log(f"[adapter] delivery failed {recipient} via {route['host']}:{route['port']}: {last_err}", cfg)
            return 451, "4.4.1 upstream delivery failed: " + last_err
    return 250, "OK"


# ---------- Inbound verification ----------
def process_inbound(cfg, rawmsg, mail_from, rcpts):
    _msg, f = parse_message_fields(rawmsg, mail_from)
    if not f["origin"]:
        return 550, "5.7.1 missing X-OnionPost-Origin"
    if not f["sig"]:
        return 550, "5.7.1 missing X-OnionPost-Sig"
    ok, info = verify_signature(cfg, f["origin"], f["from_addr"], f["to_hdr"], f["subject"],
                                f["date_hdr"], f["msgid"], f["body"], f["sig"])
    if not ok:
        log(f"[adapter] rejected federation mail origin={f['origin']}: {info}", cfg)
        return 550, "5.7.1 OnionPost federation signature invalid"
    if cfg["policy"] == "allowlist" and not peer_by_onion(cfg, f["origin"]):
        return 550, "5.7.1 sender node not in allowlist"
    if not rate_ok(cfg, f["origin"]):
        return 451, "4.7.1 too many messages from this node"
    targets = []
    for r in rcpts:
        if f["msgid"] and seen_check_and_mark(cfg, r, f["msgid"], mark=False):
            continue
        targets.append(r)
    if not targets:
        return 250, "OK duplicate ignored"
    received = (f"Received: from {f['origin']} by {cfg['domain']} with OnionPost; "
                f"{email.utils.formatdate(localtime=True)}\r\n").encode("utf-8")
    raw_fwd = received + rawmsg
    env_from = mail_from or f["from_addr"] or f"postmaster@{cfg['domain']}"
    try:
        with smtplib.SMTP(cfg["legacy_smtp_host"], cfg["legacy_smtp_port"],
                          timeout=cfg["legacy_smtp_timeout"]) as s:
            s.ehlo_or_helo_if_needed()
            for r in targets:
                rcpt = map_recipient_domain(cfg, r)
                s.sendmail(env_from, [rcpt], raw_fwd)
    except smtplib.SMTPRecipientsRefused as e:
        codes = [int(code) for code, _resp in e.recipients.values()]
        if codes and all(500 <= c < 600 for c in codes):
            return 550, "5.1.1 legacy server rejected recipient"
        return 451, "4.3.0 legacy server temporarily unavailable"
    except smtplib.SMTPResponseException as e:
        if 500 <= int(getattr(e, "smtp_code", 0)) < 600:
            return 550, "5.3.0 legacy server rejected message"
        return 451, "4.3.0 legacy server temporarily unavailable"
    except Exception as e:
        log(f"[adapter] legacy SMTP forward failed: {str(e)[:160]}", cfg)
        return 451, "4.3.0 legacy server unavailable"
    for r in targets:
        if f["msgid"]:
            seen_check_and_mark(cfg, r, f["msgid"], mark=True)
    log(f"[adapter] accepted {f['origin']} -> {', '.join(targets)} subject={f['subject']!r}", cfg)
    return 250, "OK"


# ---------- SMTP servers ----------
class ThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class InboundSMTPHandler(socketserver.StreamRequestHandler):
    def send(self, line):
        self.wfile.write((line + "\r\n").encode("utf-8"))
        self.wfile.flush()

    def handle(self):
        cfg = self.server.cfg
        self.send("220 " + cfg["domain"] + " OnionPost Federation Gateway ESMTP")
        mail_from = None
        rcpts = []
        while True:
            line = self.rfile.readline(65536)
            if not line:
                break
            text = line.decode("utf-8", "replace").rstrip("\r\n")
            up = text.upper()
            if up.startswith("EHLO"):
                self.wfile.write(("250-" + cfg["domain"] + " OnionPost Federation Gateway\r\n"
                                  "250 8BITMIME\r\n").encode("utf-8"))
                self.wfile.flush()
            elif up.startswith("HELO"):
                self.send("250 " + cfg["domain"])
            elif up.startswith("MAIL FROM:"):
                mail_from = _addr_in_angles(text[10:])[:200]
                rcpts = []
                self.send("250 OK")
            elif up.startswith("RCPT TO:"):
                addr = _addr_in_angles(text[8:]).lower()
                if not is_local_recipient(cfg, addr):
                    self.send("550 5.1.1 relay denied")
                    continue
                rcpts.append(addr)
                self.send("250 OK")
            elif up == "DATA":
                if not mail_from or not rcpts:
                    self.send("503 5.5.1 MAIL FROM and RCPT TO first")
                    continue
                self.send("354 End data with <CR><LF>.<CR><LF>")
                chunks = []
                total = 0
                too_big = False
                while True:
                    line2 = self.rfile.readline(65536)
                    if not line2 or line2 in (b".\r\n", b".\n", b".\r"):
                        break
                    total += len(line2)
                    if total > cfg["max_message_bytes"]:
                        too_big = True
                        continue
                    chunks.append(line2[1:] if line2.startswith(b"..") else line2)
                if too_big:
                    self.send("552 5.3.4 message too large")
                    mail_from = None
                    rcpts = []
                    continue
                code, resp = process_inbound(cfg, b"".join(chunks), mail_from, rcpts)
                self.send(f"{code} {resp}")
                mail_from = None
                rcpts = []
            elif up == "RSET":
                mail_from = None
                rcpts = []
                self.send("250 OK")
            elif up == "NOOP":
                self.send("250 OK")
            elif up == "QUIT":
                self.send("221 Bye")
                break
            else:
                self.send("502 Command not implemented")


class OutboundSMTPHandler(socketserver.StreamRequestHandler):
    def send(self, line):
        self.wfile.write((line + "\r\n").encode("utf-8"))
        self.wfile.flush()

    def _auth_ok(self, text, cfg):
        if not cfg["outbound_user"]:
            return True
        up = text.upper()
        try:
            if up.startswith("AUTH PLAIN"):
                parts = text.split()
                token = parts[2] if len(parts) > 2 else ""
                if not token:
                    self.send("334 ")
                    token = self.rfile.readline(4096).decode("utf-8", "replace").strip()
                raw = base64.b64decode(token).decode("utf-8", "replace")
                _authz, user, pw = (raw.split("\0") + ["", ""])[:3]
                return user == cfg["outbound_user"] and pw == cfg["outbound_pass"]
            if up.startswith("AUTH LOGIN"):
                self.send("334 VXNlcm5hbWU6")
                user = base64.b64decode(self.rfile.readline(4096).strip()).decode("utf-8", "replace")
                self.send("334 UGFzc3dvcmQ6")
                pw = base64.b64decode(self.rfile.readline(4096).strip()).decode("utf-8", "replace")
                return user == cfg["outbound_user"] and pw == cfg["outbound_pass"]
        except Exception:
            return False
        return False

    def handle(self):
        cfg = self.server.cfg
        key = self.server.key
        authed = not cfg["outbound_user"]
        self.send("220 " + cfg["domain"] + " OnionPost Federation Relay ESMTP")
        mail_from = None
        rcpts = []
        while True:
            line = self.rfile.readline(65536)
            if not line:
                break
            text = line.decode("utf-8", "replace").rstrip("\r\n")
            up = text.upper()
            if up.startswith("EHLO"):
                caps = ["250-" + cfg["domain"] + " OnionPost Federation Relay"]
                caps.append("250-8BITMIME")
                caps.append("250-SIZE " + str(cfg["max_message_bytes"]))
                if cfg["outbound_user"]:
                    caps.append("250-AUTH PLAIN LOGIN")
                caps.append("250 OK")
                self.wfile.write(("\r\n".join(caps) + "\r\n").encode("utf-8"))
                self.wfile.flush()
            elif up.startswith("HELO"):
                self.send("250 " + cfg["domain"])
            elif up.startswith("AUTH "):
                if self._auth_ok(text, cfg):
                    authed = True
                    self.send("235 2.7.0 Authentication successful")
                else:
                    self.send("535 5.7.8 Authentication failed")
            elif up.startswith("MAIL FROM:"):
                if not authed:
                    self.send("530 5.7.0 Authentication required")
                    continue
                mail_from = _addr_in_angles(text[10:])[:200]
                rcpts = []
                self.send("250 OK")
            elif up.startswith("RCPT TO:"):
                if not authed:
                    self.send("530 5.7.0 Authentication required")
                    continue
                if not mail_from:
                    self.send("503 5.5.1 MAIL FROM first")
                    continue
                addr = _addr_in_angles(text[8:]).lower()
                if "@" not in addr:
                    self.send("501 5.1.3 invalid recipient")
                    continue
                dom = addr.rpartition("@")[2]
                if dom in cfg["local_domains"]:
                    self.send("550 5.1.1 local recipient is not relayed by the adapter")
                    continue
                route = resolve_route(cfg, dom)
                if not route:
                    self.send("550 5.1.1 unknown or unreachable destination")
                    continue
                rcpts.append((addr, route))
                self.send("250 OK")
            elif up == "DATA":
                if not mail_from or not rcpts:
                    self.send("503 5.5.1 MAIL FROM and RCPT TO first")
                    continue
                self.send("354 End data with <CR><LF>.<CR><LF>")
                chunks = []
                total = 0
                too_big = False
                while True:
                    line2 = self.rfile.readline(65536)
                    if not line2 or line2 in (b".\r\n", b".\n", b".\r"):
                        break
                    total += len(line2)
                    if total > cfg["max_message_bytes"]:
                        too_big = True
                        continue
                    chunks.append(line2[1:] if line2.startswith(b"..") else line2)
                if too_big:
                    self.send("552 5.3.4 message too large")
                    mail_from = None
                    rcpts = []
                    continue
                code, resp = process_outbound(cfg, key, b"".join(chunks), mail_from, rcpts)
                self.send(f"{code} {resp}")
                mail_from = None
                rcpts = []
            elif up == "RSET":
                mail_from = None
                rcpts = []
                self.send("250 OK")
            elif up == "NOOP":
                self.send("250 OK")
            elif up == "QUIT":
                self.send("221 Bye")
                break
            else:
                self.send("502 Command not implemented")


# ---------- HTTP discovery server ----------
class AdapterHTTPHandler(BaseHTTPRequestHandler):
    server_version = "OnionPostAdapter/1.0"

    def log_message(self, fmt, *args):
        log("[adapter-http] " + (fmt % args), self.server.cfg)

    def _send_json(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        cfg = self.server.cfg
        path = urllib.parse.urlparse(self.path).path
        if path in ("/.well-known/onionpost.json", "/federation.json", "/directory.json"):
            return self._send_json(200, discovery_doc(cfg, self.server.key))
        if path == "/_health":
            data = b"ok"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if path in ("/federation/nodes", "/federation/nodes.json", "/.well-known/onionpost-nodes.json"):
            return self._send_json(404, {"error": "directory disabled"})
        if path.startswith("/fed/pgp-key/"):
            if not cfg.get("pgp_proxy_url"):
                return self._send_json(404, {"error": "no key"})
            user = urllib.parse.unquote(path[len("/fed/pgp-key/"):]).strip().lower()
            if not user or "/" in user or ".." in user:
                return self._send_json(400, {"error": "invalid user"})
            url = cfg["pgp_proxy_url"].replace("{user}", urllib.parse.quote(user, safe=""))
            try:
                with urllib.request.urlopen(url, timeout=10) as resp:
                    body = resp.read(200000)
                    code = resp.status
                    ctype = resp.headers.get("Content-Type", "application/json")
            except urllib.error.HTTPError as e:
                body = e.read(200000)
                code = e.code
                ctype = e.headers.get("Content-Type", "application/json") if e.headers else "application/json"
            except Exception as e:
                return self._send_json(502, {"error": "pgp proxy failed: " + str(e)[:120]})
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        return self._send_json(404, {"error": "not found"})


# ---------- Worker / serve ----------
def worker_loop(cfg, key, stop_event):
    last_announce = 0.0
    last_sync = 0.0
    last_refresh = 0.0
    announced_ok = False
    synced_ok = _SYNC_LAST_OK > 0
    while not stop_event.is_set():
        now = time.time()
        if cfg["announce"] and cfg["seed_nodes"] and now - last_announce >= (
                cfg["announce_interval"] if announced_ok else min(5, cfg["announce_interval"])):
            last_announce = now
            try:
                seed, _res = fed_announce_once(cfg, key)
                announced_ok = True
                log(f"[adapter] announced to seed {seed}", cfg)
            except Exception as e:
                announced_ok = False
                log(f"[adapter] announce failed: {e}", cfg)
        if cfg["seed_nodes"] and now - last_sync >= (
                cfg["sync_interval"] if synced_ok else min(5, cfg["sync_interval"])):
            last_sync = now
            try:
                fed_seed_sync_once(cfg)
            except Exception as e:
                log(f"[adapter] seed sync: {e}", cfg)
            synced_ok = _SYNC_LAST_OK > 0
        if now - last_refresh >= cfg["refresh_interval"]:
            last_refresh = now
            try:
                refresh_peers(cfg)
            except Exception as e:
                log(f"[adapter] refresh_peers: {e}", cfg)
        stop_event.wait(cfg["worker_interval"])


def _parse_addr(value):
    host, _, port = str(value).rpartition(":")
    if not host or not port.isdigit():
        raise ConfigError(f"invalid listen address: {value}")
    return host, int(port)


def run_servers(cfg, key):
    require_onion(cfg)
    http_addr = _parse_addr(cfg["http_listen"])
    in_addr = _parse_addr(cfg["inbound_listen"])
    out_addr = _parse_addr(cfg["outbound_listen"])
    httpd = ThreadingHTTPServer(http_addr, AdapterHTTPHandler)
    httpd.cfg = cfg
    httpd.key = key
    in_srv = ThreadingTCPServer(in_addr, InboundSMTPHandler)
    in_srv.cfg = cfg
    in_srv.key = key
    out_srv = ThreadingTCPServer(out_addr, OutboundSMTPHandler)
    out_srv.cfg = cfg
    out_srv.key = key
    stop_event = threading.Event()
    threads = []
    for target in (httpd.serve_forever, in_srv.serve_forever, out_srv.serve_forever):
        t = threading.Thread(target=target, daemon=True)
        t.start()
        threads.append(t)
    wt = threading.Thread(target=worker_loop, args=(cfg, key, stop_event), daemon=True)
    wt.start()
    log(f"[adapter] node {cfg['name']} ({cfg['domain']}) onion={cfg['onion']} key_id={key['key_id']}", cfg)
    log(f"[adapter] discovery HTTP {cfg['http_listen']} | inbound SMTP {cfg['inbound_listen']} -> legacy "
        f"{cfg['legacy_smtp_host']}:{cfg['legacy_smtp_port']} | outbound relay {cfg['outbound_listen']}", cfg)

    def _stop(_signum, _frame):
        stop_event.set()

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    try:
        while not stop_event.is_set():
            stop_event.wait(0.5)
    finally:
        stop_event.set()
        for srv in (httpd, in_srv, out_srv):
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass
        log("[adapter] stopped", cfg)
    return 0


def self_check(cfg, key):
    require_onion(cfg)
    problems = []
    if not ONION_RE.match(cfg["onion"]):
        problems.append("invalid onion address")
    if not cfg["seed_nodes"]:
        problems.append("no seed_nodes configured")
    for s in cfg["seed_nodes"]:
        if not ONION_RE.match(s):
            problems.append(f"invalid seed onion: {s}")
    if not os.path.isfile(cfg["key_file"]):
        problems.append(f"key file missing: {cfg['key_file']}")
    else:
        try:
            os.chmod(cfg["key_file"], 0o600)
        except OSError:
            pass
    if not cfg["local_domains"]:
        problems.append("no local_domains configured")
    return {
        "ok": not problems,
        "problems": problems,
        "config_file": cfg.get("_config_path", ""),
        "key_file": cfg["key_file"],
        "discovery": discovery_doc(cfg, key),
        "local_domains": cfg["local_domains"],
        "inbound_listen": cfg["inbound_listen"],
        "outbound_listen": cfg["outbound_listen"],
        "http_listen": cfg["http_listen"],
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Onion Post Federation adapter for existing onion mail services")
    ap.add_argument("--config", default=DEFAULT_CONFIG, help="path to adapter JSON config")
    ap.add_argument("--serve", action="store_true", help="run discovery HTTP, inbound/outbound SMTP gateways and worker")
    ap.add_argument("--announce", action="store_true", help="announce this node to configured seed directory and exit")
    ap.add_argument("--unannounce", action="store_true", help="send signed removal request to seed directory and exit")
    ap.add_argument("--sync-peers", action="store_true", help="sync verified peers from seed directory and exit")
    ap.add_argument("--show", action="store_true", help="print discovery document JSON and exit")
    ap.add_argument("--check", action="store_true", help="validate configuration/key and print self-check JSON")
    args = ap.parse_args(argv)
    try:
        cfg = load_config(args.config)
        key = load_or_create_key(cfg)
    except ConfigError as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return 2
    if args.show:
        try:
            print(json.dumps(discovery_doc(cfg, key), ensure_ascii=False, indent=2))
            return 0
        except ConfigError as e:
            print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
            return 2
    if args.check:
        try:
            res = self_check(cfg, key)
        except ConfigError as e:
            print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
            return 2
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1
    if args.announce:
        try:
            seed, data = fed_announce_once(cfg, key)
            print(json.dumps({"ok": True, "seed": seed, "result": data}, ensure_ascii=False))
            return 0
        except Exception as e:
            print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
            return 1
    if args.unannounce:
        try:
            seed, data = fed_unannounce_once(cfg, key)
            print(json.dumps({"ok": True, "seed": seed, "result": data}, ensure_ascii=False))
            return 0
        except Exception as e:
            print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
            return 1
    if args.sync_peers:
        try:
            added = fed_seed_sync_once(cfg)
            print(json.dumps({"ok": True, "added": added}, ensure_ascii=False))
            return 0
        except Exception as e:
            print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
            return 1
    if args.serve:
        try:
            return run_servers(cfg, key)
        except ConfigError as e:
            print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
            return 2
        except OSError as e:
            print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
            return 1
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
