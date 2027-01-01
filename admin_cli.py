#!/usr/bin/env python3
"""Onion Post 管理员命令行（不查看密码、不读取正文）。

用法：
  python3 admin_cli.py users
  python3 admin_cli.py quota <用户名> <容量，如 200MB / 1GB / 字节数>
  python3 admin_cli.py queue
  python3 admin_cli.py retry <邮件ID|all>
  python3 admin_cli.py autopurge [天数，默认 7]
"""
import os
import sqlite3
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("ONIONPOST_DB", os.path.join(BASE, "mail.db"))


def conn():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def parse_size(s):
    s = str(s).strip().upper()
    mult = 1
    for suf, m in (("KB", 1024), ("MB", 1024 ** 2), ("GB", 1024 ** 3)):
        if s.endswith(suf):
            mult = m
            s = s[:-len(suf)]
            break
    return int(float(s) * mult)


def human(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024


def usage(c, name):
    row = c.execute(
        "SELECT COALESCE(SUM(size_bytes),0) s FROM messages "
        "WHERE (recipient=? AND purge_r=0) OR (sender=? AND purge_s=0)",
        (name, name)).fetchone()
    return int(row["s"])


def cmd_users(c):
    rows = c.execute("SELECT name, created, quota_bytes FROM users ORDER BY created").fetchall()
    for r in rows:
        print(f"{r['name']:<22} 已用 {human(usage(c, r['name'])):<9} / 配额 {human(r['quota_bytes'])}")
    print(f"共 {len(rows)} 个用户")


def cmd_quota(c, args):
    if len(args) != 2:
        print("用法：quota <用户名> <容量>")
        return 2
    name, size = args[0], parse_size(args[1])
    cur = c.execute("UPDATE users SET quota_bytes=? WHERE name=?", (size, name))
    c.commit()
    if cur.rowcount == 0:
        print("用户不存在")
        return 1
    print(f"{name} 配额已设为 {human(size)}")
    return 0


def cmd_queue(c):
    rows = c.execute(
        "SELECT id, recipient, attempts, failed, delivered, next_try_at, last_err "
        "FROM messages WHERE ext=1 AND delivered=0 ORDER BY created DESC LIMIT 100").fetchall()
    if not rows:
        print("没有待投递或失败的邮件")
        return 0
    for r in rows:
        state = "失败" if r["failed"] else ("已投递" if r["delivered"] else "待投递")
        nxt = time.strftime("%m-%d %H:%M", time.localtime(r["next_try_at"])) if r["next_try_at"] else "-"
        print(f"#{r['id']} {r['recipient']} [{state}] 尝试 {r['attempts']} 次 下次 {nxt} 错误: {r['last_err']}")
    return 0


def cmd_retry(c, args):
    if len(args) != 1:
        print("用法：retry <邮件ID|all>")
        return 2
    if args[0] == "all":
        cur = c.execute("UPDATE messages SET attempts=0, failed=0, next_try_at=0 "
                        "WHERE ext=1 AND delivered=0")
    else:
        cur = c.execute("UPDATE messages SET attempts=0, failed=0, next_try_at=0 "
                        "WHERE id=? AND ext=1 AND delivered=0", (int(args[0]),))
    c.commit()
    print(f"已重置 {cur.rowcount} 封邮件的投递状态")
    return 0


def cmd_autopurge(c, args):
    """垃圾箱里超过 N 天（按邮件时间）的邮件做彻底删除。"""
    days = 7
    if args:
        try:
            days = max(1, int(args[0]))
        except ValueError:
            print("用法：autopurge [天数]")
            return 2
    cutoff = time.time() - days * 86400
    users = {r[0] for r in c.execute("SELECT name FROM users")}
    rows = c.execute(
        "SELECT id, sender, recipient, del_r, del_s, purge_r, purge_s FROM messages "
        "WHERE created < ? AND ((del_r=1 AND purge_r=0) OR (del_s=1 AND purge_s=0))",
        (cutoff,)).fetchall()
    marked = deleted = 0
    for r in rows:
        pr, ps = r["purge_r"], r["purge_s"]
        if r["del_r"] and r["recipient"] in users:
            pr = 1
        if r["del_s"] and r["sender"] in users:
            ps = 1
        c.execute("UPDATE messages SET purge_r=?, purge_s=? WHERE id=?",
                  (pr, ps, r["id"]))
        marked += 1
        if (r["recipient"] not in users or pr) and (r["sender"] not in users or ps):
            for a in c.execute("SELECT stored_name FROM attachments WHERE message_id=?",
                               (r["id"],)).fetchall():
                try:
                    os.remove(os.path.join(BASE, "attachments", str(r["id"]),
                                           os.path.basename(a["stored_name"])))
                except OSError:
                    pass
            c.execute("DELETE FROM attachments WHERE message_id=?", (r["id"],))
            c.execute("DELETE FROM messages WHERE id=?", (r["id"],))
            try:
                os.rmdir(os.path.join(BASE, "attachments", str(r["id"])))
            except OSError:
                pass
            deleted += 1
    c.commit()
    print(f"自动清理：超过 {days} 天的垃圾箱邮件处理 {marked} 封，彻底删除 {deleted} 封")
    return 0


def cmd_keys(args):
    import tarfile
    dest = args[0] if args else os.path.join(BASE, "onionpost-hs-backup.tar.gz")
    hs = os.path.join(BASE, "hs")
    if not os.path.isdir(hs):
        print("hs 目录不存在")
        return 1
    with tarfile.open(dest, "w:gz") as tar:
        tar.add(hs, arcname="hs")
    try:
        os.chmod(dest, 0o600)
    except OSError:
        pass
    print(f"洋葱隐藏服务密钥已备份：{dest}")
    return 0


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = conn()
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "users":
        cmd_users(c)
    elif cmd == "quota":
        return cmd_quota(c, args)
    elif cmd == "queue":
        cmd_queue(c)
    elif cmd == "retry":
        return cmd_retry(c, args)
    elif cmd == "keys":
        return cmd_keys(args)
    elif cmd == "autopurge":
        return cmd_autopurge(c, args)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
