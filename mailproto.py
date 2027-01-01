#!/usr/bin/env python3
"""极简 POP3 / IMAP 服务，给洋葱驿站用（纯标准库）。

只支持 INBOX，但足以让 Thunderbird / mutt / K-9 读信、标记、删除。
用法（由 mail.py 调用）：

    import mailproto
    mailproto.start(q=q, check_pw=check_pw, address=address,
                    pop3_port=1110, imap_port=1143)
"""
import base64
import re
import socketserver
import threading
import time
from datetime import datetime, timezone

H = {}  # 依赖注入


def _q(sql, args=(), one=False):
    return H["q"](sql, args, one)


def _check_pw(user, pw):
    return H["check_pw"](user, pw)


def _address(user):
    return H["address"](user)


def _row_to_rfc822(row):
    """把一条 messages 记录拼成 RFC822 文本（bytes）。"""
    dt = datetime.fromtimestamp(row["created"], timezone.utc)
    date = dt.strftime("%a, %d %b %Y %H:%M:%S +0000")
    frm = row["sender"] if "@" in row["sender"] else _address(row["sender"])
    to = row["recipient"] if "@" in row["recipient"] else _address(row["recipient"])
    subj = row["subject"] or "(无主题)"
    body = (row["body"] or "").replace("\r\n", "\n").replace("\n", "\r\n")
    head = (
        f"From: {frm}\r\n"
        f"To: {to}\r\n"
        f"Subject: {subj}\r\n"
        f"Date: {date}\r\n"
        f"Message-ID: <{row['id']}@{H.get('domain', 'onionpost')}>\r\n"
        f"MIME-Version: 1.0\r\n"
        f"Content-Type: text/plain; charset=utf-8\r\n"
        f"Content-Transfer-Encoding: 8bit\r\n"
    )
    return head.encode("utf-8") + b"\r\n" + body.encode("utf-8")


MAILBOXES = ("INBOX", "SENT", "TRASH", "ARCHIVE", "DRAFTS")


def _inbox(user):
    return _q("SELECT * FROM messages WHERE recipient=? AND del_r=0 AND arch_r=0 ORDER BY id", (user,))


def _rows_for(user, mailbox="INBOX"):
    mb = (mailbox or "INBOX").upper()
    if mb == "SENT":
        return _q("SELECT * FROM messages WHERE sender=? AND del_s=0 AND arch_s=0 ORDER BY id", (user,))
    if mb == "TRASH":
        return _q("SELECT * FROM messages WHERE (recipient=? AND del_r=1 AND purge_r=0) "
                  "OR (sender=? AND del_s=1 AND purge_s=0) ORDER BY id", (user, user))
    if mb == "ARCHIVE":
        return _q("SELECT * FROM messages WHERE (recipient=? AND arch_r=1 AND del_r=0) "
                  "OR (sender=? AND arch_s=1 AND del_s=0) ORDER BY id", (user, user))
    if mb == "DRAFTS":
        return _q("SELECT id, owner AS sender, recipient, subject, body, created, "
                  "0 AS read, 0 AS del_r, 0 AS del_s, 0 AS arch_r, 0 AS arch_s "
                  "FROM drafts WHERE owner=? ORDER BY id", (user,))
    return _q("SELECT * FROM messages WHERE recipient=? AND del_r=0 AND arch_r=0 ORDER BY id", (user,))


def _subject_tokens(subj):
    return [t for t in re.findall(r"[^\s]+", subj or "")][:6]


# ---------------------------------------------------------------- POP3
class _Pop3H(socketserver.StreamRequestHandler):
    timeout = 600

    def ok(self, s="+OK"):
        if not s.startswith("+OK"):
            s = "+OK " + s
        self.wfile.write((s + "\r\n").encode())

    def err(self, s="-ERR"):
        self.wfile.write((s + "\r\n").encode())

    def handle(self):
        self.ok("+OK onionpost POP3 ready")
        user, authed = None, False
        rows, deleted = [], set()
        while True:
            try:
                line = self.rfile.readline(2000)
            except Exception:
                return
            if not line:
                return
            parts = line.decode("utf-8", "replace").strip().split()
            if not parts:
                self.err("empty")
                continue
            cmd, args = parts[0].upper(), parts[1:]
            if cmd == "QUIT":
                if authed:
                    for i in deleted:
                        _q("UPDATE messages SET del_r=1 WHERE id=?", (rows[i - 1]["id"],))
                self.ok("bye")
                return
            if cmd == "USER":
                user = (args[0].lower() if args else "").split("@")[0]
                self.ok()
            elif cmd == "PASS":
                pw = args[0] if args else ""
                if user and _check_pw(user, pw):
                    authed = True
                    rows = _inbox(user)
                    self.ok(f"{len(rows)} messages")
                else:
                    time.sleep(0.3)
                    self.err("bad password")
            elif not authed:
                self.err("login first")
            elif cmd == "STAT":
                self.ok(f"{len(rows)} {sum(len(r['body'] or '') for r in rows)}")
            elif cmd == "LIST":
                if args:
                    i = int(args[0])
                    self.ok(f"{i} {len(rows[i-1]['body'] or '')}")
                else:
                    self.ok(f"{len(rows)} messages")
                    for i, r in enumerate(rows, 1):
                        self.wfile.write(f"{i} {len(r['body'] or '')}\r\n".encode())
                    self.wfile.write(b".\r\n")
            elif cmd == "UIDL":
                self.ok()
                for i, r in enumerate(rows, 1):
                    self.wfile.write(f"{i} {r['id']}\r\n".encode())
                self.wfile.write(b".\r\n")
            elif cmd == "RETR":
                i = int(args[0])
                raw = _row_to_rfc822(rows[i - 1])
                self.ok(f"{len(raw)} octets")
                for ln in raw.split(b"\r\n"):
                    if ln.startswith(b"."):
                        ln = b"." + ln
                    self.wfile.write(ln + b"\r\n")
                self.wfile.write(b".\r\n")
            elif cmd == "TOP":
                i, n = int(args[0]), int(args[1])
                raw = _row_to_rfc822(rows[i - 1]).split(b"\r\n\r\n", 1)[0]
                self.ok()
                for ln in raw.split(b"\r\n")[: n + 2]:
                    self.wfile.write(ln + b"\r\n")
                self.wfile.write(b".\r\n")
            elif cmd == "DELE":
                deleted.add(int(args[0]))
                self.ok()
            elif cmd == "RSET":
                deleted.clear()
                self.ok()
            elif cmd == "NOOP":
                self.ok()
            elif cmd == "CAPA":
                self.ok("capability list follows")
                for c in ("USER", "UIDL", "TOP", "RESP-CODES"):
                    self.wfile.write((c + "\r\n").encode())
                self.wfile.write(b".\r\n")
            else:
                self.err(f"unknown {cmd}")


class _Pop3Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


# ---------------------------------------------------------------- IMAP
class _ImapSession:
    def __init__(self):
        self.user = None
        self.mailbox = "INBOX"

    def rows(self):
        if not self.user:
            return []
        return _rows_for(self.user, self.mailbox)


def _quote(s):
    return '"' + (s or "").replace("\\", "\\\\").replace('"', '\\"') + '"'


def _unfold(v):
    return (v or "").replace("\r", "").replace("\n", "")


def _imagable(r):
    """消息的地址姓名对。"""
    frm = r["sender"] if "@" in r["sender"] else _address(r["sender"])
    to = r["recipient"] if "@" in r["recipient"] else _address(r["recipient"])
    return frm, to


class _ImapH(socketserver.StreamRequestHandler):
    timeout = 1800

    def w(self, s):
        self.wfile.write((s + "\r\n").encode())

    def lit(self, data):
        self.wfile.write(b"{" + str(len(data)).encode() + b"}\r\n" + data)

    # -------- 命令入口 --------
    def handle(self):
        self.sess = _ImapSession()
        self.w(" * OK [CAPABILITY IMAP4rev1 AUTH=PLAIN LITERAL+ I18NLEVEL=1] onionpost ready".lstrip())
        while True:
            try:
                line = self.rfile.readline(8000)
            except Exception:
                return
            if not line:
                return
            s = line.decode("utf-8", "replace").rstrip("\r\n")
            if not s.strip():
                continue
            try:
                self.dispatch(s)
            except Exception as e:  # 出错也要回一句，别把客户端挂着
                tag = s.split(" ", 1)[0] or "*"
                self.w(f"{tag} BAD internal {type(e).__name__}: {e}".replace("\r\n", " "))

    # -------- 各类命令 --------
    def dispatch(self, s):
        if s.startswith("*"):
            return
        tag, rest = (s.split(" ", 1) + [""])[:2]
        cmd, args = (rest.split(" ", 1) + [""])[:2]
        cmd = cmd.upper()
        uids = cmd == "UID"
        if uids:
            cmd, args = (args.split(" ", 1) + [""])[:2]
            cmd = cmd.upper()
        if cmd == "CAPABILITY":
            self.w("* CAPABILITY IMAP4rev1 AUTH=PLAIN LITERAL+ I18NLEVEL=1")
            self.w(f"{tag} OK CAPABILITY completed")
        elif cmd == "NOOP":
            self.w(f"{tag} OK NOOP")
        elif cmd == "LOGOUT":
            self.w("* BYE bye")
            self.w(f"{tag} OK LOGOUT")
            raise SystemExit
        elif cmd == "LOGIN":
            user, pw = self.parse_login(args)
            if user and _check_pw(user, pw):
                self.sess.user = user
                self.w(f"{tag} OK LOGIN completed")
            else:
                self.w(f"{tag} NO LOGIN failed")
        elif cmd == "LIST":
            for mb in MAILBOXES:
                self.w(f'* LIST (\\HasNoChildren) "/" "{mb}"')
            self.w(f'{tag} OK LIST completed')
        elif cmd == "LSUB":
            for mb in MAILBOXES:
                self.w(f'* LSUB () "/" "{mb}"')
            self.w(f"{tag} OK LSUB completed")
        elif cmd in ("SELECT", "EXAMINE"):
            if not self.sess.user:
                return self.w(f"{tag} NO LOGIN first")
            mb = (args or "").strip().strip('"').upper() or "INBOX"
            if mb not in MAILBOXES:
                return self.w(f"{tag} NO [NONEXISTENT] Mailbox does not exist")
            self.sess.mailbox = mb
            rows = self.sess.rows()
            n = len(rows)
            unseen = sum(1 for r in rows if not r["read"])
            self.w(f"* {n} EXISTS")
            self.w("* 0 RECENT")
            self.w("* FLAGS (\\Seen \\Deleted \\Answered \\Draft)")
            self.w("* OK [PERMANENTFLAGS (\\Seen \\Deleted)] flags")
            self.w(f"* OK [UIDVALIDITY 1] uidvalidity")
            self.w(f"* OK [UIDNEXT {max([r['id'] for r in rows] or [0]) + 1}] uidnext")
            self.w(f"* OK [UNSEEN {unseen}] unseen")
            self.w(f"{tag} OK [{cmd} completed]")
        elif cmd == "STATUS":
            if not self.sess.user:
                return self.w(f"{tag} NO LOGIN first")
            mb = (args or "").strip().split(" ", 1)[0].strip('"').upper() or "INBOX"
            rows = _rows_for(self.sess.user, mb)
            unseen = sum(1 for r in rows if not r["read"])
            self.w(f'* STATUS {mb} (MESSAGES {len(rows)} UNSEEN {unseen})')
            self.w(f"{tag} OK STATUS")
        elif cmd == "FETCH":
            self.do_fetch(tag, args, uids)
        elif cmd == "SEARCH":
            self.do_search(tag, args, uids)
        elif cmd == "STORE":
            self.do_store(tag, args, uids)
        elif cmd == "EXPUNGE":
            self.w(f"{tag} OK EXPUNGE completed")
        elif cmd == "CLOSE":
            self.sess.mailbox = None
            self.w(f"{tag} OK CLOSE completed")
        elif cmd in ("UID",):
            self.w(f"{tag} BAD")
        else:
            self.w(f"{tag} BAD unknown command {cmd}")

    def parse_login(self, args):
        # 支持 "user" "pass" 与字面量
        toks = []
        i = 0
        while i < len(args):
            if args[i] == '"':
                j = i + 1
                buf = ""
                while j < len(args) and args[j] != '"':
                    buf += args[j]
                    j += 1
                toks.append(buf)
                i = j + 1
            elif args[i] == " ":
                i += 1
            else:
                j = args.find(" ", i)
                if j < 0:
                    j = len(args)
                toks.append(args[i:j])
                i = j
        if len(toks) >= 2:
            return toks[0].split("@")[0].lower(), toks[1]
        return None, None

    def seq_ids(self, spec, rows):
        """把 "1:*" / "1,3" / "2" 解析成 1-based 序号列表。"""
        out = []
        for part in spec.split(","):
            if ":" in part:
                a, b = part.split(":", 1)
                a = 1 if a == "*" else int(a)
                b = len(rows) if b == "*" else int(b)
                if a > b:
                    a, b = b, a
                out += list(range(a, b + 1))
            elif part == "*":
                out.append(len(rows))
            elif part.isdigit():
                out.append(int(part))
        return [i for i in out if 1 <= i <= len(rows)]

    def match_ids(self, spec, rows, uids):
        """UID 命令的 spec 是 UID 集合；返回匹配的 1-based 行号。"""
        if not uids:
            return self.seq_ids(spec, rows)
        if not rows:
            return []
        max_uid = max(r["id"] for r in rows)
        out = []
        for part in spec.split(","):
            if ":" in part:
                a, b = part.split(":", 1)
                lo = max_uid if a == "*" else int(a)
                hi = max_uid if b == "*" else int(b)
                if lo > hi:
                    lo, hi = hi, lo
                out += [i for i, r in enumerate(rows, 1) if lo <= r["id"] <= hi]
            elif part == "*":
                out += [i for i, r in enumerate(rows, 1) if r["id"] == max_uid]
            elif part.isdigit():
                val = int(part)
                out += [i for i, r in enumerate(rows, 1) if r["id"] == val]
        return sorted(set(out))

    def do_fetch(self, tag, args, uids):
        if not self.sess.user:
            return self.w(f"{tag} NO LOGIN first")
        rows = self.sess.rows()
        if not rows:
            return self.w(f"{tag} OK FETCH completed")
        spec, _, items = args.partition(" ")
        items = items.strip()
        if items.startswith("(") and items.endswith(")"):
            items = items[1:-1]
        ids = self.match_ids(spec, rows, uids)
        for n in ids:
            r = rows[n - 1]
            self.w_fetch_resp(n, r, items, uids)
        self.w(f"{tag} OK FETCH completed")

    def w_fetch_resp(self, n, r, items, uids):
        raw = _row_to_rfc822(r)
        flags = "\\Seen" if r["read"] else ""
        frm, to = _imagable(r)
        parts = ["UID" if uids else "UID", f"{r['id']}"]
        # 处理 BODY[] / BODY.PEEK[] / RFC822 之类
        want_full = any(k in items.upper() for k in
                        ("BODY[]", "BODY.PEEK[]", "RFC822", "BODY[TEXT]"))
        head_only = "HEADER" in items.upper()
        self.wfile.write(
            f"* {n} FETCH (UID {r['id']} FLAGS ({flags}) "
            f'INTERNALDATE "{datetime.fromtimestamp(r["created"], timezone.utc).strftime("%d-%b-%Y %H:%M:%S +0000")}" '
            f'SIZE {len(raw)}'.encode())
        if want_full:
            self.wfile.write(b" BODY[] ")
            self.lit(raw)
        elif head_only:
            self.wfile.write(b" BODY[HEADER] ")
            self.lit(raw.split(b"\r\n\r\n", 1)[0] + b"\r\n\r\n")
        if "ENVELOPE" in items.upper():
            dt = _quote(datetime.fromtimestamp(r["created"], timezone.utc).strftime(
                "%a, %d %b %Y %H:%M:%S +0000"))
            self.wfile.write(
                (f' ENVELOPE ({dt} {_quote(r["subject"] or "(无主题)")} '
                 f'((null null "{frm.split("@")[0]}" "{frm.split("@")[-1]}")) '
                 f'((null null "{frm.split("@")[0]}" "{frm.split("@")[-1]}")) '
                 f'((null null "{frm.split("@")[0]}" "{frm.split("@")[-1]}")) '
                 f'((null null "{to.split("@")[0]}" "{to.split("@")[-1]}")) '
                 f'null null null "<{r["id"]}@{H.get("domain","onionpost")}>")'
                 ).encode())
        self.wfile.write(b")\r\n")

    def do_search(self, tag, args, uids=False):
        if not self.sess.user:
            return self.w(f"{tag} NO LOGIN first")
        rows = self.sess.rows()
        hits = []
        up = args.upper()
        for i, r in enumerate(rows, 1):
            ok = True
            if "UNSEEN" in up and r["read"]:
                ok = False
            if "SEEN" in up and not r["read"]:
                ok = False
            m = re.search(r'(FROM|TO|SUBJECT|BODY)\s+"?([^" ]+)"?', args)
            if m:
                key, val = m.group(1).upper(), m.group(2)
                field = {"FROM": r["sender"], "TO": r["recipient"],
                         "SUBJECT": r["subject"], "BODY": r["body"]}[key]
                if val.lower() not in (field or "").lower():
                    ok = False
            if ok:
                hits.append(r["id"] if uids else i)
        self.w("* SEARCH " + " ".join(map(str, hits)))
        self.w(f"{tag} OK SEARCH completed")

    def do_store(self, tag, args, uids):
        if not self.sess.user:
            return self.w(f"{tag} NO LOGIN first")
        mb = self.sess.mailbox
        if mb == "DRAFTS":
            return self.w(f"{tag} OK STORE completed")
        rows = self.sess.rows()
        ids = self.match_ids(args.split(" ")[0], rows, uids)
        op = args.upper()
        for i in ids:
            r = rows[i - 1]
            if "SEEN" in op:
                _q("UPDATE messages SET read=? WHERE id=?",
                   (0 if "-FLAGS" in op else 1, r["id"]))
            if "DELETED" in op and "-FLAGS" not in op:
                if mb == "INBOX":
                    _q("UPDATE messages SET del_r=1 WHERE id=? AND recipient=?", (r["id"], self.sess.user))
                elif mb == "SENT":
                    _q("UPDATE messages SET del_s=1 WHERE id=? AND sender=?", (r["id"], self.sess.user))
        self.w(f"{tag} OK STORE completed")


class _ImapServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


# ---------------------------------------------------------------- 启动
def start(q, check_pw, address, pop3_port=1110, imap_port=1143, domain="onionpost"):
    H.update(q=q, check_pw=check_pw, address=address, domain=domain)
    out = []
    for cls, port, name in ((_Pop3Server, pop3_port, "POP3"),
                            (_ImapServer, imap_port, "IMAP")):
        srv = cls(("127.0.0.1", port), _Pop3H if name == "POP3" else _ImapH)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        print(f"[mail] {name} 监听 127.0.0.1:{port}", flush=True)
        out.append(srv)
    return out
