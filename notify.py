#!/usr/bin/env python3
"""管理员 Telegram 告警：纯标准库，支持直连或 SOCKS5 代理。"""
import json
import os
import queue
import socket
import ssl
import struct
import threading
import time
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))


def _load_config_env():
    try:
        with open(os.path.join(BASE, "config.env"), encoding="utf-8") as fh:
            for ln in fh:
                ln = ln.strip()
                if not ln or ln.startswith("#") or "=" not in ln:
                    continue
                k, _, v = ln.partition("=")
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
    except OSError:
        pass


_load_config_env()

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_IDS = [x.strip() for x in os.environ.get("TELEGRAM_CHAT_ID", "").split(",") if x.strip()]
PROXY = os.environ.get("TELEGRAM_PROXY", "").strip()
ENABLED = bool(TOKEN and CHAT_IDS) and os.environ.get("TELEGRAM_ALERTS", "1") != "0"
STATE_FILE = os.path.join(BASE, ".notify_state.json")
NODE_LABEL = (os.environ.get("MAIL_DOMAIN", "").strip()
              or socket.gethostname())

_QUEUE = queue.Queue(maxsize=100)
_WORKER_STARTED = False
_WORKER_LOCK = threading.Lock()
_STATE_LOCK = threading.Lock()


def _redact(value):
    text = str(value)
    if TOKEN:
        text = text.replace(TOKEN, "***")
    return text


def _safe_error(exc):
    return f"{type(exc).__name__}: {_redact(exc)[:200]}"


def _load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _cooldown_ok(event, cooldown):
    if cooldown <= 0:
        return True
    with _STATE_LOCK:
        last = float(_load_state().get(event, 0) or 0)
    return time.time() - last >= cooldown


def _mark_sent(event):
    with _STATE_LOCK:
        state = _load_state()
        state[event] = time.time()
        tmp = STATE_FILE + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(state, fh)
            os.chmod(tmp, 0o600)
            os.replace(tmp, STATE_FILE)
        except OSError:
            pass


def _format(event, detail=""):
    text = f"[{NODE_LABEL}] {event}"
    detail = (detail or "").strip()
    if detail:
        text += "\n" + detail
    text += "\n" + time.strftime("%Y-%m-%d %H:%M:%S")
    text = _redact(text)
    return text[:3900]


def _recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise OSError("SOCKS5 proxy closed connection")
        buf += chunk
    return buf


def _socks5_connect(proxy_host, proxy_port, dest_host, dest_port, timeout):
    sock = socket.create_connection((proxy_host, proxy_port), timeout=timeout)
    sock.settimeout(timeout)
    sock.sendall(b"\x05\x01\x00")
    if _recv_exact(sock, 2) != b"\x05\x00":
        sock.close()
        raise OSError("SOCKS5 auth negotiation failed")
    host_b = dest_host.encode("idna")
    sock.sendall(b"\x05\x01\x00\x03" + bytes([len(host_b)]) + host_b
                 + struct.pack("!H", dest_port))
    hdr = _recv_exact(sock, 4)
    if hdr[0] != 5 or hdr[1] != 0:
        sock.close()
        raise OSError(f"SOCKS5 connect failed ({hdr[1]})")
    atyp = hdr[3]
    if atyp == 1:
        _recv_exact(sock, 4 + 2)
    elif atyp == 3:
        ln = _recv_exact(sock, 1)[0]
        _recv_exact(sock, ln + 2)
    elif atyp == 4:
        _recv_exact(sock, 16 + 2)
    else:
        sock.close()
        raise OSError("SOCKS5 invalid address type")
    return sock


def _post_via_socks(proxy, path, body, timeout):
    p = urllib.parse.urlparse(proxy)
    if p.scheme not in ("socks5", "socks5h") or not p.hostname:
        raise ValueError("unsupported TELEGRAM_PROXY (use socks5h://host:port)")
    port = p.port or 1080
    sock = _socks5_connect(p.hostname, port, "api.telegram.org", 443, timeout)
    ctx = ssl.create_default_context()
    with ctx.wrap_socket(sock, server_hostname="api.telegram.org") as ss:
        req = (f"POST {path} HTTP/1.1\r\nHost: api.telegram.org\r\n"
               "Content-Type: application/x-www-form-urlencoded\r\n"
               f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n").encode() + body
        ss.sendall(req)
        chunks = []
        while True:
            chunk = ss.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
    raw = b"".join(chunks)
    head, _, resp_body = raw.partition(b"\r\n\r\n")
    status = head.split(b"\r\n", 1)[0]
    try:
        return json.loads(resp_body.decode("utf-8", "replace"))
    except Exception:
        raise RuntimeError(f"Telegram HTTP response invalid ({status[:40]!r})")


def _telegram_post(method, payload, timeout=10):
    body = urllib.parse.urlencode(payload).encode()
    path = f"/bot{TOKEN}/{method}"
    if PROXY.lower().startswith(("socks5://", "socks5h://")):
        data = _post_via_socks(PROXY, path, body, timeout)
    else:
        url = "https://api.telegram.org" + path
        req = urllib.request.Request(url, data=body, method="POST")
        if PROXY:
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({"http": PROXY, "https": PROXY}))
        else:
            opener = urllib.request.build_opener()
        with opener.open(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    if not isinstance(data, dict) or not data.get("ok"):
        desc = data.get("description") if isinstance(data, dict) else "invalid response"
        raise RuntimeError(f"Telegram API error: {str(desc)[:200]}")
    return data


def _send(event, text, timeout=10):
    for chat_id in CHAT_IDS:
        _telegram_post("sendMessage", {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": "true",
        }, timeout=timeout)
    _mark_sent(event)


def _worker_loop():
    while True:
        event, text = _QUEUE.get()
        try:
            _send(event, text)
        except Exception as exc:
            print(f"[notify] {_safe_error(exc)}", flush=True)
        finally:
            _QUEUE.task_done()


def _ensure_worker():
    global _WORKER_STARTED
    with _WORKER_LOCK:
        if not _WORKER_STARTED:
            threading.Thread(target=_worker_loop, daemon=True).start()
            _WORKER_STARTED = True


def notify_admin(event, detail="", *, async_=True, cooldown=0):
    if not ENABLED:
        return False
    if not _cooldown_ok(event, cooldown):
        return False
    text = _format(event, detail)
    if async_:
        _ensure_worker()
        try:
            _QUEUE.put_nowait((event, text))
            return True
        except queue.Full:
            return False
    try:
        _send(event, text)
        return True
    except Exception as exc:
        print(f"[notify] {_safe_error(exc)}", flush=True)
        return False


def main(argv):
    args = list(argv)
    cooldown = 0
    while args and args[0].startswith("--"):
        if args[0] == "--cooldown" and len(args) >= 2:
            try:
                cooldown = int(args[1])
            except ValueError:
                cooldown = 0
            args = args[2:]
        else:
            break
    if not args:
        print("usage: notify.py [--cooldown SECONDS] <event> [detail]")
        return 2
    event, detail = args[0], " ".join(args[1:])
    if not ENABLED:
        print("telegram not configured")
        return 0
    ok = notify_admin(event, detail, async_=False, cooldown=cooldown)
    print("telegram sent" if ok else "telegram failed")
    return 0 if ok else 1


if __name__ == "__main__":
    import sys
    sys.exit(main(sys.argv[1:]))
