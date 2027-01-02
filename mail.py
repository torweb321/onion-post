#!/usr/bin/env python3
"""洋葱驿站 Onion Post：任何人可注册的洋葱内部邮箱。sqlite3 + 标准库，无第三方依赖。"""
import base64
import email.utils
import hashlib
import hmac
import html
import io
import json
import os
import re
import secrets
import shutil
import smtplib
import socket
import socketserver
import sqlite3
import sys
import threading
import time
import urllib.parse
import zipfile
import fedcrypto
import notify
from email.message import EmailMessage
from email.parser import BytesParser
from email.policy import default as email_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))


def _load_config_env():
    """读取同目录 config.env（KEY=VALUE），不覆盖已存在的环境变量。"""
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
DB = os.path.join(BASE, "mail.db")
KEY_FILE = os.path.join(BASE, "session.key")
ITER = 150000
LEGACY_ITER = ITER
SCRYPT_N = 2 ** 15
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SCRYPT_MAXMEM = 64 * 1024 * 1024
TTL = 30 * 24 * 3600
HOST, PORT = "127.0.0.1", int(os.environ.get("MAIL_PORT", "8100"))
MAX_BODY = 20000
MAX_SUBJ = 120
DAILY_SEND = 200
REG_PER_HOUR = 30
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,19}$")
DOMAIN = os.environ.get("MAIL_DOMAIN", "onionpost").strip().lower()
NAME = os.environ.get("MAIL_NAME", "").strip()
SMTP_PORT = int(os.environ.get("MAIL_SMTP_PORT", "2525"))
SOCKS = (os.environ.get("TOR_SOCKS_HOST", "127.0.0.1"),
         int(os.environ.get("TOR_SOCKS_PORT", "9050")))
RELAYS_FILE = os.path.join(BASE, "relays.json")
PEERS_FILE = os.path.join(BASE, "peers.json")
STATIC_DIR = os.path.join(BASE, "static")
SITE_DIR = os.path.join(BASE, "site")
SITE_FILES = {"index.html", "index_en.html", "styles.css", "app.js", "nodes.json"}


def _asset_version():
    try:
        v = 0
        for f in ("app.css", "app.js"):
            v = max(v, int(os.path.getmtime(os.path.join(STATIC_DIR, f))))
        return str(v)
    except OSError:
        return "1"


ASSET_V = _asset_version()
ATTACH_DIR = os.path.join(BASE, "attachments")
ONESHOT_DIR = os.path.join(BASE, "oneshots")
MAX_ONESHOT_FILE = 100 * 1024 * 1024
MAX_ONESHOT_TEXT = 100000
MAX_TRIES = 5
MAX_ATTACH_BYTES = 10 * 1024 * 1024
MAX_ATTACH_COUNT = 10
ALLOWED_EXT = {"jpg", "jpeg", "png", "gif", "pdf", "txt", "zip", "docx", "xlsx"}
QUOTA_DEFAULT = 200 * 1024 * 1024
MAX_MSG_BYTES = 20 * 1024 * 1024
LOGIN_MAX_FAILS = 5
LOGIN_WINDOW = 600
LOGIN_FAILS = {}

# ---------- i18n（中文 / English）----------
_LANG = threading.local()
LANGS = ("zh", "en")

TR = {
    # 品牌与导航
    "洋葱驿站": "Onion Post",
    "切换语言": "Switch language",
    "关闭": "Close",
    "菜单": "Menu",
    "邮件": "Mail",
    "工具": "Tools",
    "账户": "Account",
    "收件箱": "Inbox",
    "已发送": "Sent",
    "写邮件": "Compose",
    "草稿": "Drafts",
    "星标": "Starred",
    "归档": "Archive",
    "垃圾箱": "Trash",
    "一次性": "One-time",
    "搜索": "Search",
    "节点": "Peers",
    "导入": "Import",
    "导出": "Export",
    "管理": "Admin",
    "用户": "Users",
    "恢复码": "Recovery codes",
    "改密码": "Change password",
    "退出": "Log out",
    "星标 {n}": "Starred {n}",
    "登录": "Log in",
    "注册": "Register",
    "官网": "Website",
    "已复制": "Copied",
    # 通用
    "未找到": "Not found",
    "上一页": "Previous",
    "下一页": "Next",
    "返回": "Back",
    "删除": "Delete",
    "恢复": "Restore",
    "彻底删除": "Delete forever",
    "取消归档": "Unarchive",
    "取消星标": "Unstar",
    "加星标": "Star",
    "复制": "Copy",
    "复制地址": "Copy address",
    "(无主题)": "(no subject)",
    "返回邮箱": "Back to mailbox",
    "返回收件箱": "Back to inbox",
    "{n} 秒前": "{n}s ago",
    "{n} 分钟前": "{n}m ago",
    "{n} 小时前": "{n}h ago",
    # 登录 / 注册 / 重置 / 改密
    "用户名": "Username",
    "密码": "Password",
    "还没有账号？": "No account yet? ",
    "注册一个": "Create one",
    "用恢复码重置密码": "Reset password with a recovery code",
    "用户名（3-20 位小写字母数字 . _ -）": "Username (3-20 chars: a-z 0-9 . _ -)",
    "密码（至少 8 位）": "Password (at least 8 characters)",
    "注册后你的地址就是 ": "After signing up, your address will be ",
    "不需要邮箱或手机号；这里没有你的 IP，也没有找回密码的途径——请自己记牢。": "No email or phone number needed. We don't store your IP, and there's no password recovery — remember your password.",
    "用户名只能 3-20 位小写字母/数字/. _ -": "Username must be 3-20 chars: lowercase letters, digits, . _ -",
    "密码至少 8 位": "Password must be at least 8 characters",
    "算术题答案不对": "Wrong answer to the arithmetic question",
    "这个用户名已被占用": "That username is already taken",
    "注册太频繁，请稍后再试": "Too many registrations, try again later",
    "账号已创建。请立即离线保存以下 8 个恢复码，它们不会再次显示；每个恢复码只能使用一次。": "Account created. Save these 8 recovery codes offline right now; they will not be shown again, and each code works only once.",
    "进入邮箱": "Go to mailbox",
    "恢复码，如 ABCD-EFGH-IJKL-MNOP": "Recovery code, e.g. ABCD-EFGH-IJKL-MNOP",
    "新密码（至少 8 位）": "New password (at least 8 characters)",
    "重置密码": "Reset password",
    "没有恢复码？无法找回：匿名邮箱无手机号/备用邮箱。": "No recovery code? Then it can't be recovered: this anonymous mailbox has no phone number or backup email.",
    "新密码至少 8 位": "New password must be at least 8 characters",
    "用户名或恢复码不正确": "Wrong username or recovery code",
    "密码已重置，请用新密码登录": "Password reset, log in with your new password",
    "尝试太多次，请稍后再试": "Too many attempts, try again later",
    "用户名或密码不对": "Wrong username or password",
    "当前密码": "Current password",
    "修改": "Change",
    "当前密码不对": "Current password is wrong",
    # 收件箱 / 已发送 / 写信
    "我的地址": "My address",
    "对外：": "External: ",
    "未读 {n} 封 · 空间 {used} / {quota} · 列表可向左滑：归档 / 删除": "{n} unread · Storage {used} / {quota} · Swipe left on a message: archive / delete",
    "收件箱是空的": "Inbox is empty",
    "列表可向左滑：归档 / 删除": "Swipe left on a message: archive / delete",
    " · 已投递": " · delivered",
    " · 失败": " · failed",
    " · 待投递": " · pending",
    "发给 {to} · {ago}{mark}": "To {to} · {ago}{mark}",
    "还没发过邮件": "No sent mail yet",
    "收件人，如 someone@{domain} 或对方洋葱地址": "Recipient, e.g. someone@{domain} or their .onion address",
    "主题": "Subject",
    "正文": "Message",
    "附件（最多 10 个，单个 ≤10MB；支持 jpg/png/gif/pdf/txt/zip/docx/xlsx）": "Attachments (max 10, ≤10MB each; jpg/png/gif/pdf/txt/zip/docx/xlsx)",
    "使用收件人 OpenPGP 公钥加密": "Encrypt with recipient's OpenPGP public key",
    "发送": "Send",
    "保存草稿": "Save draft",
    "收件人没有 PGP 公钥，无法加密发送": "Recipient has no PGP public key; cannot encrypt",
    "对方节点未在联邦节点中登记，无法获取其公钥": "Recipient's node is not listed in federation peers; cannot fetch its public key",
    "无法连接对方节点获取公钥，请稍后重试": "Could not reach the recipient's node to fetch its public key; try again later",
    "PGP 加密失败: ": "PGP encryption failed: ",
    "----- 原邮件 -----": "----- Original message -----",
    "收件人不存在": "Recipient does not exist",
    "地址格式不对": "Invalid address format",
    "无法投递：{dom} 既不是本站 @{domain}，也不在 relays.json 或可用的联邦 Onion Post 节点中": "Cannot deliver: {dom} is not in the relay list (relays.json) and is neither a local @{domain} address nor a reachable federated Onion Post node",
    "收件人不能为空": "Recipient is required",
    "主题和正文不能都为空": "Subject and body cannot both be empty",
    "今天的发送数量到上限了": "Daily send limit reached",
    "不允许的附件类型：{fname}": "Attachment type not allowed: {fname}",
    "附件过大：{fname}（单个最大 10MB）": "Attachment too large: {fname} (max 10MB each)",
    "附件数量过多（最多 10 个）": "Too many attachments (max 10)",
    "你的空间不足，请清理邮件后再试": "Not enough storage space; delete some mail and try again",
    "对方邮箱空间不足，发不进去": "Recipient's mailbox is full",
    "保存附件失败，请重试": "Failed to save attachment, try again",
    # 用户 / 管理
    "{ago}加入": "joined {ago}",
    "已用 {used} / {quota} · {ago}": "Used {used} / {quota} · {ago}",
    "改配额": "Set quota",
    " · 尝试 {n} 次": " · attempts: {n}",
    "没有待投递或失败的邮件": "No pending or failed messages",
    "用户 {n} 个 · 待投递/失败 {m} 封": "{n} users · {m} pending/failed messages",
    "用户与配额": "Users & quotas",
    "投递队列": "Delivery queue",
    "配额格式不对，示例：200MB / 1GB / 1024": "Invalid quota format, e.g. 200MB / 1GB / 1024",
    "用户不存在": "User not found",
    "无权操作": "Permission denied",
    # PGP
    "已发布公钥（更新于 {t}）": "Public key published (updated {t})",
    "尚未发布公钥": "No public key published yet",
    "PGP 状态：": "PGP status: ",
    "私钥只保存在你的浏览器 localStorage 中（由口令加密），不会上传到服务器；服务器只保存公钥。": "Your private key stays in your browser's localStorage (encrypted with your passphrase) and is never uploaded; the server stores only your public key.",
    "浏览器 PGP 由本节点提供 JavaScript：节点被入侵、页面被注入脚本或浏览器被控制时，私钥和明文可能泄露。高敏感场景请使用外部 PGP 客户端并在本地保存私钥。": "Browser PGP runs JavaScript served by this node: if the node is compromised, the page is injected, or the browser is controlled, your key and plaintext can leak. For high-risk use, use an external PGP client with local key storage.",
    "粘贴 ASCII-armored PGP 公钥": "Paste ASCII-armored PGP public key",
    "保存公钥": "Save public key",
    "在浏览器生成 OpenPGP 密钥对": "Generate OpenPGP key pair in browser",
    "本地私钥备份：": "Local private key backup:",
    "导出私钥": "Export private key",
    "导入私钥到浏览器": "Import private key into browser",
    "PGP 密钥": "PGP key",
    "不是有效的 ASCII-armored PGP 公钥": "Not a valid ASCII-armored PGP public key",
    "OpenPGP 库未加载，请刷新页面后重试": "OpenPGP library not loaded; refresh the page and try again",
    "设置 PGP 私钥口令（用于保护本地私钥）": "Set a passphrase to protect your local PGP private key",
    "必须设置口令": "A passphrase is required",
    "正在生成密钥，请稍候…": "Generating key, please wait…",
    "公钥发布失败 HTTP ": "Failed to publish public key: HTTP ",
    "密钥已生成并发布公钥": "Key generated and public key published",
    "生成失败: ": "Generation failed: ",
    "没有找到本地私钥": "No local private key found",
    "请选择私钥文件": "Choose a private key file",
    "私钥已导入浏览器": "Private key imported into browser",
    "私钥格式错误: ": "Invalid private key: ",
    # 恢复码
    "当前保存的可用恢复码：{n} 个。恢复码用于忘记密码时重设密码，每个只能使用一次；生成新恢复码会作废旧恢复码。": "Usable recovery codes saved: {n}. Use a recovery code to reset your password if you forget it; each works only once, and generating new codes invalidates the old ones.",
    "生成新的 8 个恢复码": "Generate 8 new recovery codes",
    "请离线保存以下 8 个恢复码，它们不会再次显示。每个恢复码只能使用一次；生成新码会作废旧码。": "Save these 8 recovery codes offline; they will not be shown again. Each code works only once, and generating new codes invalidates the old ones.",
    # 草稿 / 垃圾箱
    "草稿 · {to} · {ago}": "Draft · {to} · {ago}",
    "未填收件人": "No recipient",
    "没有草稿": "No drafts",
    "列表可向左滑：删除": "Swipe left to delete",
    "垃圾箱是空的": "Trash is empty",
    "彻底删除垃圾箱里的全部邮件？此操作不可恢复": "Delete all messages in Trash forever? This cannot be undone",
    "清空垃圾箱": "Empty Trash",
    "共 {n} 封 · 列表可向左滑：恢复 / 彻底删除": "{n} messages · Swipe left: restore / delete forever",
    # 一次性
    "创建一次性便签或文件：接收方打开链接一次后，内容立即删除；不论是否打开，过期后自动删除。文件最大 100MB，文字最多 100000 字。": "Create a one-time note or file: the content is deleted as soon as the recipient opens the link once, or automatically after it expires. Max file size 100MB, max 100000 characters of text.",
    "要发送的一次性文字（可选）": "One-time text to send (optional)",
    "有效期：": "Expires in: ",
    "1 小时": "1 hour",
    "24 小时": "24 hours",
    "3 天": "3 days",
    "创建一次性链接": "Create one-time link",
    "一次性便签/文件": "One-time note / file",
    "文件超过 100MB 限制": "File exceeds the 100MB limit",
    "文字内容过长": "Text is too long",
    "请填写文字或选择文件": "Enter text or choose a file",
    "创建成功，访问一次后自动销毁（有效期至 {t}）。": "Created. It will be destroyed after one view (expires {t}).",
    "再建一个": "Create another",
    "一次性链接已创建": "One-time link created",
    "链接失效": "Link expired",
    "链接不存在或已过期": "Link does not exist or has expired",
    "此一次性便签查看后已自动删除。": "This one-time note has been deleted after viewing.",
    "一次性便签": "One-time note",
    # 联邦节点
    "域名：{domain} · 节点：{onion}": "Domain: {domain} · Node: {onion}",
    "还没有登记节点": "No peers registered yet",
    "本地节点洋葱地址：": "Local node onion address: ",
    "尚未生成": "not generated yet",
    "节点名称（可选）": "Node name (optional)",
    "本节点是公共种子目录节点，已登记节点：{n}": "This node is a public seed directory; registered nodes: {n}",
    "种子目录节点：{s} · 自动上报：{a} · 自动同步节点：{b}": "Seed directory: {s} · Auto announce: {a} · Auto sync peers: {b}",
    "已启用": "enabled",
    "未启用": "disabled",
    "邮件域，如 onionpost2": "Mail domain, e.g. onionpost2",
    "节点洋葱主机名，以 .onion 结尾": "Node onion hostname ending in .onion",
    "登记节点": "Register peer",
    "联邦节点": "Federated peers",
    "onion 地址必须以 .onion 结尾": "Onion address must end with .onion",
    "域名无效": "Invalid domain",
    "该节点已登记": "That peer is already registered",
    # 导入
    "上传通过 /export 导出的 ZIP，可导入邮件、草稿和附件。重复导入同一个压缩包会产生重复邮件。": "Upload a ZIP exported via /export to import messages, drafts and attachments. Importing the same archive again creates duplicates.",
    "开始导入": "Start import",
    "导入数据": "Import data",
    "导入失败": "Import failed",
    "没有收到 ZIP 文件": "No ZIP file received",
    "ZIP 过大": "ZIP is too large",
    "导入完成：{m} 封邮件，{a} 个附件，{d} 个草稿。": "Import complete: {m} messages, {a} attachments, {d} drafts.",
    "导入结果": "Import result",
    # 搜索 / 归档 / 星标
    "搜索主题、发件人或正文": "Search subject, sender or body",
    "没有匹配的邮件": "No matching messages",
    "共 {n} 封匹配 · 每页 {per} 封": "{n} matches · {per} per page",
    "没有归档邮件": "No archived messages",
    "全部取消归档？邮件会回到收件箱": "Unarchive all? Messages will return to the inbox",
    "全部取消归档": "Unarchive all",
    "共 {n} 封归档邮件 · 列表可向左滑：取消归档 / 删除": "{n} archived messages · Swipe left: unarchive / delete",
    "没有加星标的邮件": "No starred messages",
    "清空全部星标？": "Clear all stars?",
    "清空星标": "Clear stars",
    "共 {n} 封星标邮件 · 列表可向左滑：取消星标 / 删除": "{n} starred messages · Swipe left: unstar / delete",
    # 附件 / 邮件详情
    "附件不存在": "Attachment not found",
    "文件缺失": "File missing",
    "邮件不存在": "Message not found",
    "邮件详情": "Message",
    "状态：已投递到对方中继": "Status: delivered to the recipient's relay",
    "状态：投递失败（{err}）": "Status: delivery failed ({err})",
    "重试投递": "Retry delivery",
    "状态：等待投递（尝试 {n} 次{last}）": "Status: waiting for delivery (attempts: {n}{last})",
    "，上次：{err}": ", last error: {err}",
    "附件：": "Attachments: ",
    "发件人 {s} → 收件人 {r} · {ago}": "From {s} → To {r} · {ago}",
    "回复": "Reply",
    "转发": "Forward",
    "[PGP 加密邮件] 请先在 PGP 页面生成或导入私钥": "[PGP encrypted message] Generate or import your private key on the PGP page first",
    "输入 PGP 私钥口令": "Enter PGP private key passphrase",
    "[PGP 解密失败] ": "[PGP decryption failed] ",
    "CSRF 校验失败，请刷新页面后重试": "CSRF check failed; refresh the page and try again",
    # 联邦协议
    "无法获取对方节点的发现文档：{err}": "Cannot fetch peer discovery document: {err}",
    "发现文档中的 onion 地址与填写的不一致": "Onion address in the discovery document does not match",
    "发现文档中的域名与填写的不一致": "Domain in the discovery document does not match",
    "对方节点公钥无效": "Peer node public key is invalid",
    "对方节点不支持 OnionPost 联邦协议": "Peer node does not support the OnionPost federation protocol",
    "节点策略：{p}": "Node policy: {p}",
    "开放联邦": "Open federation",
    "白名单联邦": "Allowlist federation",
    "公钥指纹：{kid}": "Key ID: {kid}",
    "校验时间：{ts}": "Verified: {ts}",
    "当前不可达": "currently unreachable",
    "本节点公钥指纹：": "This node's key ID: ",
    "联邦验签通过：{origin}": "Federation signature verified: {origin}",
    "外部来源（未验签）": "External sender (unverified)",
    # 管理员后台
    "注册已关闭，请联系管理员": "Registration is closed; contact an administrator",
    "概览": "Overview",
    "日志": "Logs",
    "{free} 可用 / 共 {total}": "{free} free / {total} total",
    "{n} 个（禁用 {d} 个）": "{n} ({d} disabled)",
    "{n} 封（站内 {l} / 外发 {e}）": "{n} ({l} local / {e} external)",
    "外发投递": "External delivery",
    "已投递 {d} · 待投递 {p} · 失败 {f}": "Delivered {d} · Pending {p} · Failed {f}",
    "附件": "Attachments",
    "{n} 个 · {size}": "{n} · {size}",
    "PGP 公钥": "PGP keys",
    "邮件占用": "Message storage",
    "数据库": "Database",
    "磁盘空间": "Disk space",
    "看门狗": "Watchdog",
    "运行中（PID {pid}）": "Running (PID {pid})",
    "未运行": "Stopped",
    "已引导 {n}%": "Bootstrapped {n}%",
    "未知": "Unknown",
    "网络模式": "Network mode",
    "域名": "Domain",
    "显示名": "Display name",
    "洋葱地址": "Onion address",
    "公钥指纹": "Key ID",
    "节点策略": "Node policy",
    "种子目录": "Seed directory",
    "是": "Yes",
    "否": "No",
    "种子节点": "Seed nodes",
    "自动上报": "Auto announce",
    "自动同步节点": "Auto sync peers",
    "开放注册": "Open registration",
    "关闭注册": "Close registration",
    "节点信息": "Node info",
    "统计": "Statistics",
    "服务状态": "Service status",
    "注册设置": "Registration settings",
    "开放注册时允许任何人注册；关闭后只有管理员能创建用户。": "When open, anyone can register; when closed, only administrators can create users.",
    "注册欢迎邮件": "Registration welcome message",
    "注册成功后自动发送一封中英文欢迎站内信。": "Automatically send a bilingual Chinese/English welcome message after registration.",
    "欢迎邮件": "Welcome message",
    "关闭欢迎邮件": "Disable welcome message",
    "开启欢迎邮件": "Enable welcome message",
    "欢迎邮件已开启": "Welcome message enabled",
    "欢迎邮件已关闭": "Welcome message disabled",
    "管理员": "Admin",
    "已禁用": "Disabled",
    "当前账号": "Current account",
    "新密码（留空随机生成）": "New password (blank = random)",
    "启用": "Enable",
    "禁用": "Disable",
    "生成恢复码": "Generate recovery codes",
    "确认生成新的恢复码？旧恢复码会立即作废。": "Generate new recovery codes? Old codes will be invalidated immediately.",
    "取消管理员": "Remove admin",
    "确认取消该用户的管理员权限？": "Remove this user's admin rights?",
    "设为管理员": "Make admin",
    "删除用户": "Delete user",
    "确认删除该用户？其邮件、附件、草稿和密钥都会被删除。": "Delete this user? Their mail, attachments, drafts and keys will be removed.",
    "没有匹配的用户": "No matching users",
    "搜索用户名或显示名": "Search username or display name",
    "创建用户": "Create user",
    "初始密码（留空随机生成）": "Initial password (blank = random)",
    "配额（默认 200MB）": "Quota (default 200MB)",
    "创建": "Create",
    "共 {n} 个用户": "{n} users",
    "共 {n} 封待投递或失败": "{n} pending or failed messages",
    "全部重试": "Retry all",
    "删除失败邮件": "Delete failed messages",
    "确认删除全部失败邮件？": "Delete all failed messages?",
    "发件人：{s} → 收件人：{r}": "From: {s} → To: {r}",
    "尝试 {n} 次": "Attempts: {n}",
    "下次重试：{ts}": "Next retry: {ts}",
    "上次错误：{err}": "Last error: {err}",
    "重试": "Retry",
    "确认删除该待投递邮件？": "Delete this queued message?",
    "保存策略": "Save policy",
    "立即上报": "Announce now",
    "同步节点": "Sync peers",
    "SMTP 端口：{p}": "SMTP port: {p}",
    "正常": "OK",
    "移除": "Remove",
    "确认移除该节点？": "Remove this peer?",
    "状态：{s}": "Status: {s}",
    "确认从种子目录移除该节点？": "Remove this node from the seed directory?",
    "目录中还没有登记节点": "No nodes registered in the directory yet",
    "种子目录登记": "Seed directory registry",
    "本节点不是公共种子目录节点": "This node is not a public seed directory",
    "联邦操作": "Federation actions",
    "日志文件不存在": "Log file not found",
    "大小：{size} · 修改时间：{t} · 最近 {n} 行": "Size: {size} · Modified: {t} · Last {n} lines",
    "刷新": "Refresh",
    "日志文件": "Log files",
    "已把 {u} 的配额设为 {size}": "Quota for {u} set to {size}",
    "已创建用户 {u}，初始密码：{p}": "Created user {u}; initial password: {p}",
    "已创建用户 {u}": "Created user {u}",
    "请立即离线保存以下 8 个恢复码，它们不会再次显示。每个恢复码只能使用一次；生成新码会作废旧码。": "Save these 8 recovery codes offline now; they will not be shown again. Each code works only once, and generating new codes invalidates the old ones.",
    "未知操作": "Unknown action",
    "不能禁用当前登录的管理员": "Cannot disable the currently logged-in admin",
    "已禁用用户 {u}": "Disabled user {u}",
    "已启用用户 {u}": "Enabled user {u}",
    "已重置 {u} 的密码，临时密码：{p}": "Password reset for {u}; temporary password: {p}",
    "已重置 {u} 的密码": "Password reset for {u}",
    "已为 {u} 生成新的恢复码，旧恢复码已作废。": "Generated new recovery codes for {u}; old codes are invalid.",
    "该用户已经是管理员": "That user is already an admin",
    "已把 {u} 设为管理员": "Made {u} an admin",
    "不能移除自己的管理员权限": "Cannot remove your own admin rights",
    "该用户不是管理员": "That user is not an admin",
    "至少保留一个管理员": "At least one admin must remain",
    "已取消 {u} 的管理员权限": "Removed admin rights from {u}",
    "不能删除当前登录的管理员": "Cannot delete the currently logged-in admin",
    "请确认删除操作": "Please confirm the delete operation",
    "已删除用户 {u}": "Deleted user {u}",
    "已重置邮件 #{id} 的投递状态": "Reset delivery state for message #{id}",
    "已重置 {n} 封邮件的投递状态": "Reset delivery state for {n} messages",
    "已删除待投递邮件 #{id}": "Deleted queued message #{id}",
    "已删除 {n} 封失败邮件": "Deleted {n} failed messages",
    "节点不存在": "Peer not found",
    "已移除节点：{onion}": "Removed peer: {onion}",
    "登记节点失败：{err}": "Failed to register peer: {err}",
    "已登记节点：{domain}": "Registered peer: {domain}",
    "目录中没有该节点": "Node not found in directory",
    "已从种子目录移除 {name}": "Removed {name} from the seed directory",
    "节点策略已更新为：{p}": "Node policy updated to: {p}",
    "未配置种子目录节点": "No seed directory node configured",
    "上报失败：{err}": "Announce failed: {err}",
    "已上报到种子目录：{seed}": "Announced to seed directory: {seed}",
    "同步失败：{err}": "Sync failed: {err}",
    "已从种子目录同步，新增 {n} 个节点": "Synced from seed directory; {n} new peers",
    "注册已开放": "Registration opened",
    "注册已关闭": "Registration closed",
    "账号已被禁用": "Account disabled",
    "洋葱驿站 — 匿名邮箱": "Onion Post — Anonymous Mailbox",
    "无需手机号和真实邮箱的匿名邮箱，通过 Tor 网络访问。": "An anonymous mailbox that needs no phone number or real email address, accessed over Tor.",
    "跳到主要内容": "Skip to main content",
    "匿名邮箱": "Anonymous Mailbox",
    "顶部导航": "Top navigation",
    "自己搭一座邮局": "Build your own",
    "开源 · 可自建": "Open source · Self-hostable",
    "这座邮局，你也可以拥有": "This post office can be yours too",
    "洋葱驿站是开源项目。只要系统是 Linux 或 Unix（任意 Linux 发行版、macOS 等），就能搭一座自己的匿名邮局，不需要公网 IP。": "Onion Post is open source. Any Linux or Unix system works — any Linux distribution, macOS and more — so you can run your own anonymous post office with no public IP required.",
    "查看自建教程": "Self-hosting guide",
    "Tor 匿名邮箱 · 无需手机号": "Tor anonymous mailbox · No phone number",
    "一个简单、私密的": "A simple, private",
    "洋葱驿站是一个运行在 Tor 网络上的匿名邮箱。无需手机号、真实邮箱或个人信息，注册一个用户名，就可以开始收发邮件。": "Onion Post is an anonymous mailbox that runs on the Tor network. No phone number, real email address, or personal details required — pick a username and start sending mail.",
    "注册账号": "Create account",
    "登录邮箱": "Log in",
    "仅需用户名和密码 · 无需手机号或真实邮箱": "Just a username and password · No phone number or real email needed",
    "隐私特性": "Privacy features",
    "你的隐私，从注册开始": "Privacy starts at sign-up",
    "只收集运行邮箱所必需的信息": "Only the information needed to run your mailbox",
    "不需要手机号或真实邮箱": "No phone number or real email address",
    "不显示广告，不加载追踪脚本": "No ads and no tracking scripts",
    "通过 Tor 隐藏服务访问": "Accessed through a Tor hidden service",
    "可选 OpenPGP 端到端加密": "Optional OpenPGP end-to-end encryption",
    "邮箱数据保存在当前节点上": "Mailbox data is stored on this node",
    "为什么选择洋葱驿站": "Why Onion Post",
    "简单、私密、属于你的邮箱": "Simple, private, and yours",
    "匿名注册": "Anonymous sign-up",
    "只需要一个用户名和密码，不需要手机号、邮箱地址或真实姓名。": "All you need is a username and password — no phone number, email address, or real name.",
    "隐私优先": "Privacy first",
    "通过 Tor 隐藏服务访问，不暴露你的真实 IP；页面不包含广告和追踪脚本。": "Access through a Tor hidden service without exposing your real IP; pages contain no ads or tracking scripts.",
    "联邦互通": "Federated mail",
    "可以和其他洋葱驿站节点上的用户互相收发邮件，也可通过标准邮件客户端使用。": "Exchange mail with users on other Onion Post nodes, or use it from a standard mail client.",
    "如何开始": "Getting started",
    "三步开始使用": "Get started in three steps",
    "设置用户名和密码，保存好系统生成的恢复码。": "Choose a username and password, and save the recovery codes generated for you.",
    "使用用户名和密码登录，进入你的匿名收件箱。": "Log in with your username and password to open your anonymous inbox.",
    "开始通信": "Start writing",
    "写邮件、添加附件，与朋友或其他节点用户保持联系。": "Write messages, add attachments, and stay in touch with friends and other nodes.",
    "使用前请了解": "Before you start",
    "请务必保存好恢复码：忘记密码时，需要通过恢复码重置。不要在普通浏览器中直接打开 .onion 地址，请使用 Tor Browser。": "Keep your recovery codes safe: you need them to reset your password if you forget it. Do not open .onion addresses in a regular browser — use Tor Browser.",
    "准备好拥有一个匿名邮箱了吗？": "Ready for your anonymous mailbox?",
    "注册只需要一个用户名和密码。": "Signing up only takes a username and a password.",
    "洋葱驿站 · 匿名邮箱": "Onion Post · Anonymous Mailbox",
    "页脚导航": "Footer navigation",
    "了解项目，自建自己的邮局": "About the project & self-hosting",
}


def get_lang():
    return getattr(_LANG, "lang", "zh")


def set_lang(code, path="/"):
    if code not in LANGS:
        code = "en"
    _LANG.lang = code
    _LANG.path = path or "/"


def t(s):
    return TR.get(s, s) if get_lang() == "en" else s


def lang_href():
    nxt = "en" if get_lang() == "zh" else "zh"
    return f"/lang/{nxt}?next={urllib.parse.quote(getattr(_LANG, 'path', '/'))}"


def onion_host():
    try:
        with open(os.path.join(BASE, "hs", "hostname"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def domains():
    """本驿站认可的后缀。"""
    ds = {DOMAIN, DOMAIN + ".onion"}
    h = onion_host()
    if h:
        ds.add(h)
    return ds


def address(user):
    """完整邮箱地址，如 alice@onionpost。"""
    return f"{user}@{DOMAIN}"


def strip_domain(raw):
    """alice@onionpost → alice；外站后缀返回 None。"""
    raw = (raw or "").strip().lower()
    if "@" not in raw:
        return raw
    local, _, dom = raw.rpartition("@")
    return local.strip() if dom.strip() in domains() else None


def disp(name):
    """界面展示用：站内用户名补上后缀，外部地址原样显示。"""
    name = (name or "").strip()
    return name if "@" in name else address(name)


def ext_address(user):
    """给其他洋葱服务看的地址：必须用完整的 .onion 后缀，短后缀它们不认。"""
    user = (user or "").strip()
    if "@" in user:
        return user
    h = onion_host()
    return f"{user}@{h}" if h else address(user)


def load_relays():
    """relays.json: {"mail2tor.email": {"host": "...onion", "port": 25}}"""
    try:
        with open(RELAYS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def relay_for(dom):
    dom = (dom or "").strip().lower()
    rel = load_relays().get(dom)
    if isinstance(rel, str):
        rel = {"host": rel, "port": 25}
    if rel:
        return rel
    p = fed_peer_by_domain(dom)
    if p and p.get("onion"):
        return {"host": p["onion"], "port": int(p.get("smtp_port") or 25)}
    if _ONION_RE.match(dom):
        try:
            doc = fed_fetch_discovery(dom)
            info = fed_validate_doc(doc, dom)
            return {"host": dom, "port": int(info.get("smtp_port") or FED_SMTP_PORT)}
        except Exception:
            return None
    return None


# ---------- 联邦协议（OnionPost Federation v1）----------
FED_DIR = os.path.join(BASE, "fed")
FED_KEY_FILE = os.path.join(FED_DIR, "key.json")
FED_POLICY_FILE = os.path.join(FED_DIR, "policy.json")
FED_VERSION = 1
FED_SMTP_PORT = int(os.environ.get("FED_SMTP_PORT", "25"))
FED_RATE_PER_HOUR = int(os.environ.get("FED_RATE_PER_HOUR", "60"))
FED_DISCOVERY_TIMEOUT = int(os.environ.get("FED_DISCOVERY_TIMEOUT", "20"))
FED_REFRESH_INTERVAL = int(os.environ.get("FED_REFRESH_INTERVAL", "600"))
FED_DIRECTORY = os.environ.get("FED_DIRECTORY", "0") == "1"
FED_SEED_NODES = [x.strip().lower() for x in os.environ.get("FED_SEED_NODES", "").split(",") if x.strip()]
FED_ANNOUNCE = os.environ.get("FED_ANNOUNCE", "1" if FED_SEED_NODES else "0") == "1"
FED_AUTO_PEERS = os.environ.get("FED_AUTO_PEERS", "0") == "1"
FED_ANNOUNCE_INTERVAL = int(os.environ.get("FED_ANNOUNCE_INTERVAL", "86400"))
FED_SEED_SYNC_INTERVAL = int(os.environ.get("FED_SEED_SYNC_INTERVAL", str(FED_REFRESH_INTERVAL)))
FED_REGISTRY_MAX = int(os.environ.get("FED_REGISTRY_MAX", "500"))
FED_REGISTRY_REFRESH = int(os.environ.get("FED_REGISTRY_REFRESH", "21600"))
FED_DOMAIN_EXCEPTIONS = {"s7jva3dk7rflhdu63wz55tyqhwwb7ktbizeu3nl7ytztl6muotkpuqqd.onion"}
DOMAIN_LOCK_FILE = os.path.join(FED_DIR, "domain.lock")
_ONION_RE = re.compile(r"^[a-z2-7]{56}\.onion$")
_FED_RATE = {}
_FED_RATE_LOCK = threading.Lock()
_FED_ANNOUNCE_LAST = {}
_FED_ANNOUNCE_LOCK = threading.Lock()
_FED_SYNC_LAST_OK = 0.0


def domain_lock_check():
    """首次启动时锁定邮件域后缀；之后配置不一致则拒绝启动。"""
    os.makedirs(FED_DIR, exist_ok=True)
    try:
        os.chmod(FED_DIR, 0o700)
    except OSError:
        pass
    try:
        with open(DOMAIN_LOCK_FILE, encoding="utf-8") as f:
            locked = f.read().strip().lower()
    except OSError:
        locked = ""
    if locked and locked != DOMAIN:
        print(f"[mail] 邮件域后缀已锁定为 {locked}，当前配置为 {DOMAIN}，拒绝启动。", flush=True)
        print(f"[mail] MAIL_DOMAIN is locked to {locked}; refusing to start with {DOMAIN}.", flush=True)
        sys.exit(1)
    if not locked:
        with open(DOMAIN_LOCK_FILE, "w", encoding="utf-8") as f:
            f.write(DOMAIN + "\n")
        try:
            os.chmod(DOMAIN_LOCK_FILE, 0o600)
        except OSError:
            pass


def fed_load_key():
    try:
        with open(FED_KEY_FILE, encoding="utf-8") as f:
            data = json.load(f)
        seed = base64.b64decode(data.get("seed") or "")
        if len(seed) == 32 and data.get("key_id") and data.get("pub"):
            return data
    except Exception:
        pass
    raise OSError("node key not found")


def fed_ensure_key():
    os.makedirs(FED_DIR, exist_ok=True)
    try:
        os.chmod(FED_DIR, 0o700)
    except OSError:
        pass
    try:
        return fed_load_key()
    except OSError:
        pass
    seed = os.urandom(32)
    pub = fedcrypto.publickey(seed)
    key_id = hashlib.sha256(pub).hexdigest()[:16]
    data = {"seed": base64.b64encode(seed).decode(),
            "pub": base64.b64encode(pub).decode(),
            "key_id": key_id,
            "created": time.time()}
    tmp = FED_KEY_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, FED_KEY_FILE)
    return data


def fed_policy():
    try:
        with open(FED_POLICY_FILE, encoding="utf-8") as f:
            p = json.load(f)
        if isinstance(p, dict) and p.get("policy") in ("open", "allowlist"):
            return p["policy"]
    except Exception:
        pass
    return "open"


def fed_identity():
    key = fed_ensure_key()
    return {
        "protocol": "onionpost-federation",
        "version": FED_VERSION,
        "domain": DOMAIN,
        "name": NAME or DOMAIN,
        "onion": onion_host(),
        "smtp_port": FED_SMTP_PORT,
        "key_id": key["key_id"],
        "fed_key": key["pub"],
        "policy": fed_policy(),
    }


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


def fed_sign(origin, from_addr, to_addr, subject, date_hdr, msgid, body_text):
    key = fed_ensure_key()
    seed = base64.b64decode(key["seed"])
    data = fed_canonical(origin, from_addr, to_addr, subject, date_hdr, msgid, body_text)
    sig = fedcrypto.sign(seed, data)
    body_norm = _norm_body(body_text)
    body_hash = hashlib.sha256(body_norm.encode("utf-8")).hexdigest()
    return ("v1; key=%s; bh=%s; sig=%s"
            % (key["key_id"], body_hash, base64.b64encode(sig).decode()))


def fed_parse_sig(value):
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


def _fed_http_raw(onion, method, path, body=None, ctype="application/json",
                  timeout=FED_DISCOVERY_TIMEOUT, max_bytes=500000):
    host, port = onion, 80
    override = None
    try:
        m = json.loads(os.environ.get("FED_DISCOVERY_MAP", "{}") or "{}")
        if onion in m:
            override = m[onion]
    except Exception:
        override = None
    if override:
        h, _, p = str(override).partition(":")
        host, port = h, int(p or 80)
        s = socket.create_connection((host, port), timeout=timeout)
    else:
        s = socks5_connect(onion, 80, timeout=timeout)
    try:
        s.settimeout(timeout)
        payload = body or b""
        head = (f"{method} {path} HTTP/1.0\r\nHost: {onion}\r\nConnection: close\r\n")
        if payload:
            head += f"Content-Type: {ctype}\r\nContent-Length: {len(payload)}\r\n"
        head += "\r\n"
        s.sendall(head.encode() + payload)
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


def _fed_http_get(onion, path, timeout=FED_DISCOVERY_TIMEOUT):
    code, body = _fed_http_raw(onion, "GET", path, timeout=timeout, max_bytes=200000)
    if code != 200:
        raise OSError(f"HTTP {code or 'error'}")
    return body


def fed_fetch_discovery(onion):
    onion = (onion or "").strip().lower()
    if not _ONION_RE.match(onion):
        raise ValueError(t("onion 地址必须以 .onion 结尾"))
    body = _fed_http_get(onion, "/.well-known/onionpost.json")
    try:
        doc = json.loads(body.decode("utf-8"))
    except Exception:
        raise ValueError(t("对方节点不支持 OnionPost 联邦协议"))
    if not isinstance(doc, dict) or doc.get("protocol") != "onionpost-federation":
        raise ValueError(t("对方节点不支持 OnionPost 联邦协议"))
    return doc


def fed_validate_doc(doc, onion, domain=None):
    if (doc.get("onion") or "").strip().lower() != onion:
        raise ValueError(t("发现文档中的 onion 地址与填写的不一致"))
    if domain and (doc.get("domain") or "").strip().lower() != domain:
        raise ValueError(t("发现文档中的域名与填写的不一致"))
    try:
        pub = base64.b64decode(doc.get("fed_key") or "")
    except Exception:
        pub = b""
    if len(pub) != 32:
        raise ValueError(t("对方节点公钥无效"))
    key_id = hashlib.sha256(pub).hexdigest()[:16]
    if doc.get("key_id") and doc.get("key_id") != key_id:
        raise ValueError(t("对方节点公钥无效"))
    try:
        smtp_port = int(doc.get("smtp_port") or FED_SMTP_PORT)
    except Exception:
        smtp_port = FED_SMTP_PORT
    return {"fed_key": base64.b64encode(pub).decode(), "key_id": key_id,
            "domain": (doc.get("domain") or "").strip().lower(),
            "smtp_port": smtp_port,
            "policy": doc.get("policy") if doc.get("policy") in ("open", "allowlist") else "open"}


def fed_peer_by_onion(onion):
    onion = (onion or "").strip().lower()
    for p in load_peers():
        if (p.get("onion") or "").strip().lower() == onion:
            return p
    return None


def fed_peer_by_domain(domain):
    domain = (domain or "").strip().lower()
    for p in load_peers():
        dom = (p.get("domain") or "").strip().lower()
        onion = (p.get("onion") or "").strip().lower()
        if dom and domain in (dom, dom + ".onion"):
            return p
        if onion and domain == onion:
            return p
    return None


def fed_get_peer_key(onion, refresh=False):
    onion = (onion or "").strip().lower()
    if not refresh:
        p = fed_peer_by_onion(onion)
        if p and p.get("fed_key") and p.get("key_id"):
            return p
    doc = fed_fetch_discovery(onion)
    info = fed_validate_doc(doc, onion)
    return {"domain": info["domain"], "onion": onion, "fed_key": info["fed_key"],
            "key_id": info["key_id"]}


_PGP_CACHE = {}
_PGP_CACHE_TTL = 600


def fed_pgp_fetch(onion, user):
    """从联邦节点获取用户 OpenPGP 公钥；对方明确无公钥时返回空字符串。"""
    try:
        body = _fed_http_get(onion, "/fed/pgp-key/" + urllib.parse.quote(user, safe=""))
    except OSError as e:
        if re.search(r"\b404\b", str(e)):
            return ""
        raise
    try:
        doc = json.loads(body.decode("utf-8"))
    except Exception:
        raise OSError("invalid pgp key response")
    pub = doc.get("pubkey") if isinstance(doc, dict) else None
    if not isinstance(pub, str) or "BEGIN PGP PUBLIC KEY BLOCK" not in pub:
        raise OSError("invalid pgp key response")
    return pub


def fed_verify(origin, from_addr, to_addr, subject, date_hdr, msgid, body_text, sig_value):
    onion = (origin or "").strip().lower()
    if not _ONION_RE.match(onion):
        return False, "bad origin"
    parsed = fed_parse_sig(sig_value)
    if not parsed:
        return False, "bad signature header"
    try:
        peer = fed_get_peer_key(onion)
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


def fed_rate_ok(origin):
    now = time.time()
    with _FED_RATE_LOCK:
        lst = [t0 for t0 in _FED_RATE.get(origin, []) if now - t0 < 3600]
        if len(lst) >= FED_RATE_PER_HOUR:
            _FED_RATE[origin] = lst
            return False
        lst.append(now)
        _FED_RATE[origin] = lst
        return True


def refresh_peers():
    peers = load_peers()
    if not peers:
        return
    changed = False
    for p in peers:
        onion = (p.get("onion") or "").strip().lower()
        if not _ONION_RE.match(onion):
            continue
        try:
            doc = fed_fetch_discovery(onion)
            info = fed_validate_doc(doc, onion, (p.get("domain") or "").strip().lower())
            if (p.get("fed_key") != info["fed_key"] or p.get("key_id") != info["key_id"]
                    or p.get("smtp_port") != info["smtp_port"] or p.get("policy") != info["policy"]
                    or p.get("status") != "ok"):
                p["fed_key"] = info["fed_key"]
                p["key_id"] = info["key_id"]
                p["smtp_port"] = info["smtp_port"]
                p["policy"] = info["policy"]
                p["status"] = "ok"
                changed = True
            p["verified_at"] = time.time()
            changed = True
        except Exception as e:
            if p.get("status") != "unreachable":
                p["status"] = "unreachable"
                changed = True
            print(f"[fed] refresh peer {onion} failed: {e}", flush=True)
    if changed:
        save_peers(peers)


def fed_directory_nodes():
    ident = fed_identity()
    seed_node = {"name": ident.get("name") or DOMAIN, "domain": DOMAIN,
                 "onion": ident["onion"], "key_id": ident["key_id"],
                 "fed_key": ident["fed_key"], "smtp_port": ident["smtp_port"],
                 "policy": ident["policy"], "verified_at": time.time(),
                 "status": "ok", "seed": True}
    reg = []
    for r in q("SELECT * FROM fed_registry ORDER BY verified_at DESC"):
        reg.append({"name": r["name"] or r["domain"], "domain": r["domain"],
                    "onion": r["onion"], "key_id": r["key_id"], "fed_key": r["fed_key"],
                    "smtp_port": r["smtp_port"], "policy": r["policy"],
                    "verified_at": r["verified_at"], "status": r["status"]})
    counts = {}
    for n in [seed_node] + reg:
        d = (n.get("domain") or "").lower()
        counts[d] = counts.get(d, 0) + 1
    for n in reg:
        d = (n.get("domain") or "").lower()
        if (n.get("onion") or "").lower() in FED_DOMAIN_EXCEPTIONS:
            n["exception"] = True
        elif counts.get(d, 0) > 1:
            n["domain_conflict"] = True
    return [seed_node] + reg


def fed_announce_once(timeout=None):
    """向已配置的种子目录节点上报本站节点信息；成功返回 (seed, response_dict)。"""
    if not FED_SEED_NODES:
        raise OSError("no seed nodes configured")
    timeout = timeout or FED_DISCOVERY_TIMEOUT
    ident = fed_identity()
    own = (ident.get("onion") or "").lower()
    payload = json.dumps(ident, ensure_ascii=False).encode("utf-8")
    last_err = "no seed reachable"
    for seed in FED_SEED_NODES:
        if seed == own:
            continue
        try:
            code, body = _fed_http_raw(seed, "POST", "/federation/announce", body=payload,
                                       timeout=timeout, max_bytes=100000)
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


def fed_unannounce_canonical(onion, domain, key_id, ts):
    lines = [
        "onionpost-unannounce-v1",
        "onion:" + (onion or "").strip().lower(),
        "domain:" + (domain or "").strip().lower(),
        "key_id:" + (key_id or "").strip(),
        "ts:" + str(int(ts)),
    ]
    return "\n".join(lines).encode("utf-8")


def fed_unannounce_once(timeout=None):
    """用节点私钥签名向种子目录请求下架本站节点；成功返回 (seed, response_dict)。"""
    if not FED_SEED_NODES:
        raise OSError("no seed nodes configured")
    timeout = timeout or FED_DISCOVERY_TIMEOUT
    key = fed_load_key()
    onion = onion_host().lower()
    if not _ONION_RE.match(onion):
        raise OSError("onion address not ready")
    domain = DOMAIN.strip().lower()
    ts = int(time.time())
    seed_bytes = base64.b64decode(key["seed"])
    sig = base64.b64encode(fedcrypto.sign(
        seed_bytes, fed_unannounce_canonical(onion, domain, key["key_id"], ts))).decode()
    payload = json.dumps({
        "action": "remove", "onion": onion, "domain": domain,
        "key_id": key["key_id"], "ts": ts, "sig": sig,
    }, ensure_ascii=False).encode("utf-8")
    last_err = "no seed reachable"
    for seed in FED_SEED_NODES:
        if seed == onion:
            continue
        try:
            code, body = _fed_http_raw(seed, "POST", "/federation/announce", body=payload,
                                       timeout=timeout, max_bytes=100000)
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


def fed_seed_sync_once(timeout=None, limit=50):
    """从种子目录拉取节点列表并校验后自动加入 peers。返回新增数量。"""
    global _FED_SYNC_LAST_OK
    if not FED_SEED_NODES:
        return 0
    timeout = timeout or FED_DISCOVERY_TIMEOUT
    own = onion_host().lower()
    peers = load_peers()
    known = {(p.get("onion") or "").strip().lower() for p in peers}
    added = 0
    for seed in FED_SEED_NODES:
        if seed == own:
            continue
        try:
            body = _fed_http_get(seed, "/federation/nodes", timeout=timeout)
            doc = json.loads(body.decode("utf-8"))
        except Exception as e:
            print(f"[fed] seed {seed} sync failed: {e}", flush=True)
            continue
        _FED_SYNC_LAST_OK = time.time()
        nodes = doc.get("nodes") if isinstance(doc, dict) else None
        if not isinstance(nodes, list):
            continue
        for nd in nodes:
            if added >= limit:
                break
            if not isinstance(nd, dict) or nd.get("status") not in (None, "ok"):
                continue
            onion = (nd.get("onion") or "").strip().lower()
            if not _ONION_RE.match(onion) or onion == own or onion in known:
                continue
            try:
                pdoc = fed_fetch_discovery(onion)
                info = fed_validate_doc(pdoc, onion, (nd.get("domain") or "").strip().lower())
            except Exception as e:
                print(f"[fed] seed node {onion} verify failed: {e}", flush=True)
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
        save_peers(peers)
        print(f"[fed] auto-added {added} peer(s) from seed directory", flush=True)
    return added


def fed_registry_refresh(limit=10):
    """种子节点定期复验目录中的节点，更新状态并清理长期失联节点。"""
    if not FED_DIRECTORY:
        return
    cutoff = time.time() - FED_REGISTRY_REFRESH
    rows = q("SELECT * FROM fed_registry WHERE checked_at < ? ORDER BY checked_at LIMIT ?",
             (cutoff, limit))
    for r in rows:
        onion = (r["onion"] or "").strip().lower()
        try:
            doc = fed_fetch_discovery(onion)
            info = fed_validate_doc(doc, onion, (r["domain"] or "").strip().lower())
            q("UPDATE fed_registry SET name=?, fed_key=?, key_id=?, smtp_port=?, policy=?, "
              "verified_at=?, checked_at=?, status='ok' WHERE onion=?",
              ((doc.get("name") or r["name"] or info["domain"] or onion)[:60], info["fed_key"],
               info["key_id"], info["smtp_port"], info["policy"], time.time(), time.time(), onion))
        except Exception as e:
            q("UPDATE fed_registry SET checked_at=?, status='unreachable' WHERE onion=?",
              (time.time(), onion))
            print(f"[fed] registry refresh {onion} failed: {e}", flush=True)
    q("DELETE FROM fed_registry WHERE status='unreachable' AND verified_at < ?",
      (time.time() - 30 * 86400,))


# ---------- 洋葱互连：SOCKS5 + SMTP ----------
def socks5_connect(host, port, timeout=40):
    """通过 Tor SOCKS5 连到 host:port（支持 .onion 域名）。"""
    s = socket.create_connection(SOCKS, timeout=timeout)
    s.settimeout(timeout)
    s.sendall(b"\x05\x01\x00")
    if s.recv(2) != b"\x05\x00":
        raise OSError("SOCKS5 握手失败")
    hb = host.encode()
    s.sendall(b"\x05\x01\x00\x03" + bytes([len(hb)]) + hb + port.to_bytes(2, "big"))
    rep = s.recv(10)
    if len(rep) < 2 or rep[1] != 0:
        raise OSError(f"SOCKS5 连接失败 (代码 {rep[1] if len(rep) > 1 else '?'})")
    return s


class SocksSMTP(smtplib.SMTP):
    """smtplib 变体：底层 socket 走 SOCKS5。"""

    def _get_socket(self, host, port, timeout):
        return socks5_connect(host, port, timeout or 40)


def send_external(sender, recipient, subject, body, host, port=25, attachments=None,
                  msgid="", date_str="", fed_headers=None):
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = recipient
    msg["Subject"] = subject or "(no subject)"
    if date_str:
        msg["Date"] = date_str
    if msgid:
        msg["Message-ID"] = msgid
    for hk, hv in (fed_headers or {}).items():
        msg[hk] = hv
    msg.set_content(body or "")
    for fname, mime, payload in (attachments or []):
        maintype, _, subtype = (mime or "application/octet-stream").partition("/")
        if not subtype:
            maintype, subtype = "application", "octet-stream"
        try:
            msg.add_attachment(payload, maintype=maintype, subtype=subtype, filename=fname)
        except Exception:
            msg.add_attachment(payload, maintype="application", subtype="octet-stream",
                               filename=fname)
    smtp_cls = smtplib.SMTP if host in ("127.0.0.1", "localhost") else SocksSMTP
    with smtp_cls(host, port, timeout=45) as s:
        s.ehlo_or_helo_if_needed()
        if s.has_extn("starttls"):
            s.starttls()
            s.ehlo()
        s.send_message(msg, from_addr=sender, to_addrs=[recipient])


def extract_mime(msg):
    """返回 (正文字符串, [(文件名, mime, 内容bytes)])。"""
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


RETRY_DELAYS = (60, 300, 900, 3600, 14400)
WORKER_INTERVAL = float(os.environ.get("MAIL_WORKER_INTERVAL", "20"))


def _ext_failure(e):
    """返回 (是否永久失败, 错误描述)。4xx/网络错可重试，5xx 为永久失败。"""
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        codes, msgs = [], []
        for code, resp in e.recipients.values():
            codes.append(int(code))
            msgs.append(f"{code} {resp.decode('utf-8', 'replace') if isinstance(resp, bytes) else resp}")
        permanent = bool(codes) and all(500 <= c < 600 for c in codes)
        return permanent, "; ".join(msgs)[:200]
    if isinstance(e, smtplib.SMTPResponseException):
        c = int(getattr(e, "smtp_code", 0))
        m = f"{c} {getattr(e, 'smtp_error', '')}"
        return (500 <= c < 600), m[:200]
    return False, str(e)[:200]


def _dsn_bounce(r, err):
    """投递永久失败时给本地发件人投一封退信（DSN）。"""
    sender = r["sender"]
    if not q("SELECT 1 FROM users WHERE name=?", (sender,), one=True):
        return
    orig_subj = r["subject"] or "(no subject)"
    subj = ("Delivery Status Notification (Failure): " + orig_subj)[:MAX_SUBJ]
    body = ("Your message could not be delivered.\n"
            "您的邮件未能投递。\n\n"
            f"Recipient / 收件人: {r['recipient']}\n"
            f"Subject / 主题: {orig_subj}\n"
            f"Error / 错误: {err}\n"
            f"Attempts / 尝试次数: {int(r['attempts'] or 0) + 1}\n"
            f"Original Message-ID: {r['msgid'] or '-'}\n")
    q_ins("INSERT INTO messages(sender, recipient, subject, body, created, delivered, size_bytes, msgid) "
          "VALUES(?,?,?,?,?,?,?,?)",
          (f"postmaster@{DOMAIN}", sender, subj, body, time.time(), 1,
           message_size(subj, body), f"<dsn-{r['id']}-{secrets.token_hex(6)}@{DOMAIN}>"))


def deliver_pending():
    """把待发的站外邮件投递出去：持久队列、可重试、失败状态落库、联邦签名、退信。"""
    rows = q("SELECT * FROM messages WHERE ext=1 AND delivered=0 AND failed=0 "
             "AND attempts<? AND next_try_at<=?", (MAX_TRIES, time.time()))
    for r in rows:
        dom = (r["recipient"].rpartition("@")[2] or "").lower()
        rel = relay_for(dom)
        if not rel:
            attempts = int(r["attempts"] or 0) + 1
            err = f"no relay for {dom}"
            failed = 1 if attempts >= MAX_TRIES else 0
            delay = RETRY_DELAYS[min(attempts - 1, len(RETRY_DELAYS) - 1)]
            q("UPDATE messages SET attempts=?, last_err=?, failed=?, next_try_at=? WHERE id=?",
              (attempts, err, failed, time.time() + delay, r["id"]))
            if failed:
                _dsn_bounce(r, err)
                notify.notify_admin("外发投递失败", f"收件人 {r['recipient']}，主题 {(r['subject'] or '')[:80]}，原因 {err}")
            continue
        try:
            msgid = r["msgid"] or ""
            if not msgid:
                msgid = f"<{secrets.token_hex(16)}@{onion_host() or DOMAIN}>"
                q("UPDATE messages SET msgid=? WHERE id=?", (msgid, r["id"]))
            date_str = email.utils.formatdate(r["created"], localtime=True)
            origin = onion_host()
            sender = ext_address(r["sender"])
            sig_val = fed_sign(origin, sender, r["recipient"], r["subject"],
                               date_str, msgid, r["body"])
            fed_headers = {"X-OnionPost-Origin": origin, "X-OnionPost-Sig": sig_val}
            if r["enc"]:
                fed_headers["X-OnionPost-Enc"] = "1"
            atts = []
            for a in q("SELECT filename, mime, stored_name FROM attachments WHERE message_id=? ORDER BY id",
                       (r["id"],)):
                fp = os.path.join(ATTACH_DIR, str(r["id"]), os.path.basename(a["stored_name"]))
                try:
                    with open(fp, "rb") as fh:
                        atts.append((a["filename"], a["mime"], fh.read()))
                except OSError:
                    pass
            host, port = rel["host"], int(rel.get("port", 25))
            try:
                m = json.loads(os.environ.get("FED_DISCOVERY_MAP", "{}") or "{}")
                if host in m:
                    h, _, _p = str(m[host]).partition(":")
                    host = h
            except Exception:
                pass
            send_external(sender, r["recipient"], r["subject"], r["body"],
                          host, port,
                          attachments=atts, msgid=msgid, date_str=date_str,
                          fed_headers=fed_headers)
            q("UPDATE messages SET delivered=1, attempts=attempts+1, last_err='', "
              "next_try_at=0 WHERE id=?", (r["id"],))
            print(f"[mail] delivered {r['recipient']}", flush=True)
        except Exception as e:
            permanent, err = _ext_failure(e)
            attempts = int(r["attempts"] or 0) + 1
            if permanent or attempts >= MAX_TRIES:
                q("UPDATE messages SET attempts=?, last_err=?, failed=1, next_try_at=0 WHERE id=?",
                  (attempts, err, r["id"]))
                print(f"[mail] delivery failed permanently {r['recipient']}: {err}", flush=True)
                _dsn_bounce(r, err)
                notify.notify_admin("外发投递失败", f"收件人 {r['recipient']}，主题 {(r['subject'] or '')[:80]}，原因 {err}")
            else:
                delay = RETRY_DELAYS[min(attempts - 1, len(RETRY_DELAYS) - 1)]
                q("UPDATE messages SET attempts=?, last_err=?, next_try_at=? WHERE id=?",
                  (attempts, err, time.time() + delay, r["id"]))
                print(f"[mail] delivery failed (retry {attempts}/{MAX_TRIES}) {r['recipient']}: {err}", flush=True)


def worker():
    last_refresh = 0.0
    last_announce = 0.0
    last_sync = 0.0
    last_registry = 0.0
    announced_ok = False
    synced_ok = _FED_SYNC_LAST_OK > 0
    while True:
        try:
            deliver_pending()
            now = time.time()
            if now - last_refresh > FED_REFRESH_INTERVAL:
                last_refresh = now
                try:
                    refresh_peers()
                except Exception as e:
                    print(f"[mail] refresh_peers: {e}", flush=True)
            if FED_ANNOUNCE and FED_SEED_NODES and now - last_announce >= (
                    FED_ANNOUNCE_INTERVAL if announced_ok else min(5, FED_ANNOUNCE_INTERVAL)):
                last_announce = now
                try:
                    seed, _res = fed_announce_once()
                    announced_ok = True
                    print(f"[fed] announced to seed {seed}", flush=True)
                except Exception as e:
                    announced_ok = False
                    print(f"[fed] announce failed: {e}", flush=True)
            if FED_AUTO_PEERS and FED_SEED_NODES and now - last_sync >= (
                    FED_SEED_SYNC_INTERVAL if synced_ok else min(5, FED_SEED_SYNC_INTERVAL)):
                last_sync = now
                try:
                    fed_seed_sync_once()
                except Exception as e:
                    print(f"[fed] seed sync: {e}", flush=True)
                synced_ok = _FED_SYNC_LAST_OK > 0
            if FED_DIRECTORY and now - last_registry >= 60:
                last_registry = now
                try:
                    fed_registry_refresh()
                except Exception as e:
                    print(f"[fed] registry refresh: {e}", flush=True)
            for one in q("SELECT * FROM oneshots WHERE expires<?", (time.time(),)):
                if one["kind"] == "file" and one["stored_name"]:
                    try:
                        os.remove(os.path.join(ONESHOT_DIR, os.path.basename(one["stored_name"])))
                    except OSError:
                        pass
                q("DELETE FROM oneshots WHERE id=?", (one["id"],))
        except Exception as e:
            print(f"[mail] worker: {e}", flush=True)
        time.sleep(WORKER_INTERVAL)


def _addr_in_angles(s):
    """<a@b> size=123  ->  a@b"""
    s = (s or "").strip()
    if "<" in s and ">" in s:
        return s[s.index("<") + 1:s.index(">")].strip()
    return s.split()[0].strip("<>") if s else ""


class SMTPHandler(socketserver.StreamRequestHandler):
    """SMTP 入站：给本站用户投信；AUTH 之后站内用户也可经此向外投递（Thunderbird 等客户端）。"""

    def w(self, line):
        self.wfile.write((line + "\r\n").encode())

    def handle(self):
        self.w("220 onionpost ESMTP")
        mail_from, targets, muser = "", [], None
        while True:
            raw = self.rfile.readline(4000)
            if not raw:
                return
            line = raw.decode("utf-8", "replace").strip()
            up = line.upper()
            if up.startswith("EHLO"):
                self.w("250-onionpost")
                self.w("250-SIZE 200000")
                self.w("250 AUTH PLAIN LOGIN")
            elif up.startswith("HELO"):
                self.w("250 onionpost")
            elif up.startswith("AUTH PLAIN"):
                token = line[10:].strip()
                try:
                    bits = base64.b64decode(token).split(b"\0")
                    u, p = bits[1].decode("utf-8"), bits[2].decode("utf-8")
                except Exception:
                    self.w("535 5.7.8 bad token")
                    continue
                if check_pw(u.lower(), p):
                    muser = u.lower()
                    self.w("235 2.7.0 Authentication successful")
                else:
                    time.sleep(0.4)
                    self.w("535 5.7.8 Authentication failed")
            elif up.startswith("AUTH LOGIN"):
                self.w("334 VXNlcm5hbWU6")
                try:
                    u = base64.b64decode(self.rfile.readline(300).strip()).decode()
                    self.w("334 UGFzc3dvcmQ6")
                    p = base64.b64decode(self.rfile.readline(300).strip()).decode()
                except Exception as e:
                    print("[dbg] AUTH exc:", repr(e), flush=True)
                    self.w("535 5.7.8 bad token")
                    continue
                if check_pw(u.lower(), p):
                    muser = u.lower()
                    self.w("235 2.7.0 Authentication successful")
                else:
                    time.sleep(0.4)
                    self.w("535 5.7.8 Authentication failed")
            elif up.startswith("MAIL FROM:"):
                mail_from = _addr_in_angles(line[10:])[:80]
                targets = []
                self.w("250 OK")
            elif up.startswith("RCPT TO:"):
                addr = _addr_in_angles(line[8:]).lower()
                local = strip_domain(addr)
                if local is None:
                    lp, _, dp = addr.rpartition("@")
                    if relay_for(dp):
                        local = lp.strip()
                print(f"[smtp] RCPT addr={addr!r} local={local!r} "
                      f"authenticated={bool(muser)} domains={sorted(domains())}", flush=True)
                if local and q("SELECT 1 FROM users WHERE name=?", (local,), one=True):
                    if user_usage(local) >= user_quota(local):
                        self.w("552 5.2.2 Mailbox full")
                    else:
                        targets.append(("local", local))
                        self.w("250 OK")
                elif muser and "@" in addr and relay_for(addr.rpartition("@")[2]):
                    targets.append(("ext", addr))
                    self.w("250 OK")
                elif muser:
                    self.w("550 收件人不在 relays.json 里，无法投递")
                else:
                    self.w("550 本站无此用户")
            elif up == "DATA":
                if not mail_from or not targets:
                    self.w("503 先 MAIL FROM / RCPT TO")
                    continue
                self.w("354 结束用 <CRLF>.<CRLF>")
                buf = []
                total = 0
                too_big = False
                while True:
                    chunk = self.rfile.readline(MAX_BODY * 2)
                    if not chunk or chunk in (b".\r\n", b".\n"):
                        break
                    total += len(chunk)
                    if total > MAX_MSG_BYTES:
                        too_big = True
                        continue
                    buf.append(chunk[1:] if chunk.startswith(b"..") else chunk)
                if too_big:
                    self.w("552 5.3.4 Message size exceeds fixed maximum message size")
                    mail_from, targets = "", []
                    continue
                rawmsg = b"".join(buf)
                msg = BytesParser(policy=email_policy).parsebytes(rawmsg)
                subj = str(msg.get("Subject", "") or "")[:MAX_SUBJ]
                try:
                    body, att_parts = extract_mime(msg)
                except Exception:
                    body, att_parts = rawmsg.decode("utf-8", "replace"), []
                body = (body or "").replace("\r\n", "\n").replace("\r", "\n")[:MAX_BODY]
                msgid = str(msg.get("Message-ID", "") or "").strip()[:200]
                origin = str(msg.get("X-OnionPost-Origin", "") or "").strip().lower()
                sig_val = str(msg.get("X-OnionPost-Sig", "") or "").strip()
                enc_in = 1 if str(msg.get("X-OnionPost-Enc", "") or "").strip() == "1" else 0
                date_hdr = str(msg.get("Date", "") or "").strip()
                sender = muser or mail_from or "unknown"
                fed_origin, fed_verified = "", 0
                if origin and not muser:
                    from_addr = _addr_in_angles(str(msg.get("From", "") or "")) or mail_from
                    to_hdr = str(msg.get("To", "") or "")
                    ok, info = fed_verify(origin, from_addr, to_hdr, subj, date_hdr,
                                          msgid, body, sig_val)
                    if not ok:
                        print(f"[smtp] federation rejected origin={origin} reason={info}", flush=True)
                        self.w("550 5.7.1 OnionPost federation signature invalid")
                        mail_from, targets = "", []
                        continue
                    if fed_policy() == "allowlist" and not fed_peer_by_onion(origin):
                        self.w("550 5.7.1 sender node not in allowlist")
                        mail_from, targets = "", []
                        continue
                    if not fed_rate_ok(origin):
                        self.w("451 4.7.1 too many messages from this node")
                        mail_from, targets = "", []
                        continue
                    fed_origin, fed_verified = origin, 1
                elif not muser:
                    from_dom = (mail_from.rpartition("@")[2] or "").strip().lower()
                    if "@" not in (mail_from or "") or not from_dom:
                        self.w("550 5.7.1 invalid sender address")
                        mail_from, targets = "", []
                        continue
                    if fed_peer_by_domain(from_dom):
                        print(f"[smtp] federation peer {from_dom} sent unsigned mail; rejected", flush=True)
                        self.w("550 5.7.1 signature required for federation mail")
                        mail_from, targets = "", []
                        continue
                    if from_dom in domains():
                        print(f"[smtp] unauthenticated mail claiming local domain {from_dom}; rejected", flush=True)
                        self.w("550 5.7.1 sender address not authenticated")
                        mail_from, targets = "", []
                        continue
                if len(att_parts) > MAX_ATTACH_COUNT:
                    self.w("552 5.3.4 too many attachments")
                    mail_from, targets = "", []
                    continue
                bad_att = None
                for fname, mime, payload in att_parts:
                    ext_ok = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
                    if ext_ok not in ALLOWED_EXT:
                        bad_att = f"attachment type not allowed: {fname}"
                        break
                    if len(payload) > MAX_ATTACH_BYTES:
                        bad_att = f"attachment too large: {fname}"
                        break
                if bad_att:
                    print(f"[smtp] rejected: {bad_att}", flush=True)
                    self.w("550 5.7.1 attachment rejected")
                    mail_from, targets = "", []
                    continue
                att_total = sum(len(p) for _, _, p in att_parts)
                size = message_size(subj, body) + att_total
                full = [val for kind, val in targets
                        if kind == "local" and user_usage(val) + size > user_quota(val)]
                if full:
                    self.w("552 5.2.2 Mailbox full")
                    mail_from, targets = "", []
                    continue
                if msgid:
                    dup = any(
                        kind == "local" and q("SELECT 1 FROM messages WHERE recipient=? AND msgid=?",
                                              (val, msgid), one=True)
                        for kind, val in targets)
                    if dup:
                        print(f"[smtp] duplicate Message-ID {msgid}; ignored", flush=True)
                        self.w("250 OK duplicate ignored")
                        mail_from, targets = "", []
                        continue
                for kind, val in targets:
                    now = time.time()
                    if kind == "local":
                        newid = q_ins(
                            "INSERT INTO messages(sender, recipient, subject, body, created, "
                            "size_bytes, msgid, fed_origin, fed_verified, enc) "
                            "VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (sender, val, subj, body, now, size, msgid, fed_origin, fed_verified, enc_in))
                        if att_parts:
                            try:
                                msgdir = os.path.join(ATTACH_DIR, str(newid))
                                os.makedirs(msgdir, exist_ok=True)
                                for fname, mime, payload in att_parts:
                                    stored = secrets.token_hex(16) + ".bin"
                                    with open(os.path.join(msgdir, stored), "wb") as fh:
                                        fh.write(payload)
                                    q("INSERT INTO attachments(message_id, filename, stored_name, mime, "
                                      "size_bytes, sha256, created) VALUES(?,?,?,?,?,?,?)",
                                      (newid, fname, stored, mime, len(payload),
                                       hashlib.sha256(payload).hexdigest(), time.time()))
                            except Exception as e:
                                print(f"[mail] inbound attachment save failed: {e}", flush=True)
                    else:
                        q_ins("INSERT INTO messages(sender, recipient, subject, body, created, "
                              "ext, size_bytes, msgid) VALUES(?,?,?,?,?,1,?,?)",
                              (sender, val, subj, body, now, size, msgid))
                names = ",".join(v for _, v in targets)
                print(f"[mail] received SMTP mail to {names} from {sender} fed={fed_verified}", flush=True)
                self.w("250 OK")
            elif up == "NOOP":
                self.w("250 OK")
            elif up == "QUIT":
                self.w("221 bye")
                return
            elif up == "RSET":
                mail_from, targets = "", []
                self.w("250 OK")
            else:
                self.w("502 不支持")


class SMTPReuse(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_smtp():
    srv = SMTPReuse(("127.0.0.1", SMTP_PORT), SMTPHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"[mail] SMTP 入站监听 127.0.0.1:{SMTP_PORT}", flush=True)
    return srv


# ---------- 数据库 ----------
def conn():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def q(sql, args=(), one=False):
    c = conn()
    try:
        cur = c.execute(sql, args)
        rows = cur.fetchall()
        c.commit()
        if one:
            return rows[0] if rows else None
        return rows
    finally:
        c.close()


def c_columns():
    return q("PRAGMA table_info(messages)")


def init_db():
    q("""CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE,
        salt TEXT NOT NULL, hash TEXT NOT NULL, created REAL NOT NULL,
        quota_bytes INTEGER NOT NULL DEFAULT 209715200,
        sess_ver INTEGER NOT NULL DEFAULT 0,
        display_name TEXT NOT NULL DEFAULT '',
        status INTEGER NOT NULL DEFAULT 1,
        recovery_codes TEXT NOT NULL DEFAULT '[]')""")
    q("""CREATE TABLE IF NOT EXISTS messages(
        id INTEGER PRIMARY KEY, sender TEXT NOT NULL, recipient TEXT NOT NULL,
        subject TEXT NOT NULL, body TEXT NOT NULL, created REAL NOT NULL,
        read INTEGER NOT NULL DEFAULT 0,
        del_s INTEGER NOT NULL DEFAULT 0, del_r INTEGER NOT NULL DEFAULT 0,
        ext INTEGER NOT NULL DEFAULT 0, delivered INTEGER NOT NULL DEFAULT 0,
        attempts INTEGER NOT NULL DEFAULT 0, last_err TEXT NOT NULL DEFAULT '',
        size_bytes INTEGER NOT NULL DEFAULT 0,
        failed INTEGER NOT NULL DEFAULT 0,
        next_try_at REAL NOT NULL DEFAULT 0,
        star_r INTEGER NOT NULL DEFAULT 0, star_s INTEGER NOT NULL DEFAULT 0,
        arch_r INTEGER NOT NULL DEFAULT 0, arch_s INTEGER NOT NULL DEFAULT 0,
        purge_r INTEGER NOT NULL DEFAULT 0, purge_s INTEGER NOT NULL DEFAULT 0,
        enc INTEGER NOT NULL DEFAULT 0)""")
    uhave = {r[1] for r in q("PRAGMA table_info(users)")}
    for col, ddl in (("quota_bytes", "INTEGER NOT NULL DEFAULT 209715200"),
                     ("sess_ver", "INTEGER NOT NULL DEFAULT 0"),
                     ("display_name", "TEXT NOT NULL DEFAULT ''"),
                     ("status", "INTEGER NOT NULL DEFAULT 1"),
                     ("recovery_codes", "TEXT NOT NULL DEFAULT '[]'")):
        if col not in uhave:
            q(f"ALTER TABLE users ADD COLUMN {col} {ddl}")
    have = {r[1] for r in c_columns()}
    for col, ddl in (("ext", "INTEGER NOT NULL DEFAULT 0"),
                     ("delivered", "INTEGER NOT NULL DEFAULT 0"),
                     ("attempts", "INTEGER NOT NULL DEFAULT 0"),
                     ("last_err", "TEXT NOT NULL DEFAULT ''"),
                     ("size_bytes", "INTEGER NOT NULL DEFAULT 0"),
                     ("failed", "INTEGER NOT NULL DEFAULT 0"),
                     ("next_try_at", "REAL NOT NULL DEFAULT 0"),
                     ("star_r", "INTEGER NOT NULL DEFAULT 0"),
                     ("star_s", "INTEGER NOT NULL DEFAULT 0"),
                     ("arch_r", "INTEGER NOT NULL DEFAULT 0"),
                     ("arch_s", "INTEGER NOT NULL DEFAULT 0"),
                     ("purge_r", "INTEGER NOT NULL DEFAULT 0"),
                     ("purge_s", "INTEGER NOT NULL DEFAULT 0"),
                     ("enc", "INTEGER NOT NULL DEFAULT 0"),
                     ("msgid", "TEXT NOT NULL DEFAULT ''"),
                     ("fed_origin", "TEXT NOT NULL DEFAULT ''"),
                     ("fed_verified", "INTEGER NOT NULL DEFAULT 0")):
        if col not in have:
            q(f"ALTER TABLE messages ADD COLUMN {col} {ddl}")
    q("UPDATE messages SET size_bytes=512+length(CAST(subject AS BLOB))+"
      "length(CAST(body AS BLOB)) WHERE size_bytes=0")
    q("UPDATE messages SET failed=1 WHERE ext=1 AND delivered=0 AND attempts>=?", (MAX_TRIES,))
    q("CREATE INDEX IF NOT EXISTS idx_rcpt ON messages(recipient, del_r, created)")
    q("CREATE UNIQUE INDEX IF NOT EXISTS idx_msg_msgid ON messages(recipient, msgid) "
      "WHERE msgid != ''")
    q("CREATE INDEX IF NOT EXISTS idx_queue ON messages(ext, delivered, failed, next_try_at)")
    q("""CREATE TABLE IF NOT EXISTS attachments(
        id INTEGER PRIMARY KEY, message_id INTEGER NOT NULL,
        filename TEXT NOT NULL, stored_name TEXT NOT NULL,
        mime TEXT NOT NULL, size_bytes INTEGER NOT NULL,
        sha256 TEXT NOT NULL, created REAL NOT NULL)""")
    q("CREATE INDEX IF NOT EXISTS idx_att_msg ON attachments(message_id)")
    q("""CREATE TABLE IF NOT EXISTS drafts(
        id INTEGER PRIMARY KEY, owner TEXT NOT NULL,
        recipient TEXT NOT NULL DEFAULT '', subject TEXT NOT NULL DEFAULT '',
        body TEXT NOT NULL DEFAULT '', created REAL NOT NULL, updated REAL NOT NULL)""")
    q("""CREATE TABLE IF NOT EXISTS oneshots(
        id INTEGER PRIMARY KEY, token TEXT UNIQUE NOT NULL, owner TEXT NOT NULL,
        kind TEXT NOT NULL DEFAULT 'note', filename TEXT NOT NULL DEFAULT '',
        mime TEXT NOT NULL DEFAULT 'text/plain', content BLOB,
        stored_name TEXT NOT NULL DEFAULT '',
        expires REAL NOT NULL, viewed INTEGER NOT NULL DEFAULT 0,
        created REAL NOT NULL)""")
    ohave = {r[1] for r in q("PRAGMA table_info(oneshots)")}
    if "stored_name" not in ohave:
        q("ALTER TABLE oneshots ADD COLUMN stored_name TEXT NOT NULL DEFAULT ''")
    q("CREATE INDEX IF NOT EXISTS idx_oneshot_token ON oneshots(token)")
    os.makedirs(ONESHOT_DIR, exist_ok=True)
    q("""CREATE TABLE IF NOT EXISTS pgp_keys(
        user TEXT PRIMARY KEY, pubkey TEXT NOT NULL, updated REAL NOT NULL)""")
    q("""CREATE TABLE IF NOT EXISTS fed_registry(
        onion TEXT PRIMARY KEY, domain TEXT NOT NULL, name TEXT NOT NULL DEFAULT '',
        fed_key TEXT NOT NULL, key_id TEXT NOT NULL, smtp_port INTEGER NOT NULL DEFAULT 25,
        policy TEXT NOT NULL DEFAULT 'open', first_seen REAL NOT NULL,
        verified_at REAL NOT NULL, checked_at REAL NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'ok')""")
    q("""CREATE TABLE IF NOT EXISTS settings(
        k TEXT PRIMARY KEY, v TEXT NOT NULL)""")
    os.makedirs(ATTACH_DIR, exist_ok=True)
    os.makedirs(STATIC_DIR, exist_ok=True)


# ---------- 密码 / 会话 ----------
def skey():
    try:
        with open(KEY_FILE, "rb") as f:
            k = f.read().strip()
        if len(k) >= 32:
            return k
    except FileNotFoundError:
        pass
    k = secrets.token_hex(32).encode()
    tmp = KEY_FILE + ".tmp"
    with open(tmp, "wb") as f:
        f.write(k)
    os.chmod(tmp, 0o600)
    os.replace(tmp, KEY_FILE)
    return k


def _scrypt_hex(secret, salt_hex, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=SCRYPT_DKLEN):
    maxmem = max(SCRYPT_MAXMEM, 128 * r * n * 2)
    return hashlib.scrypt(secret.encode("utf-8"), salt=bytes.fromhex(salt_hex),
                          n=n, r=r, p=p, maxmem=maxmem, dklen=dklen).hex()


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    d = _scrypt_hex(pw, salt)
    return salt, f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${d}"


def _verify_pw_hash(pw, salt, stored):
    if stored.startswith("scrypt$"):
        parts = stored.split("$")
        if len(parts) != 5:
            return False
        _, n, r, p, digest = parts
        try:
            n, r, p = int(n), int(r), int(p)
            bytes.fromhex(salt)
            bytes.fromhex(digest)
        except Exception:
            return False
        try:
            d = _scrypt_hex(pw, salt, n=n, r=r, p=p, dklen=len(bytes.fromhex(digest)))
        except Exception:
            return False
        return hmac.compare_digest(d, digest)
    try:
        d = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"),
                                bytes.fromhex(salt), LEGACY_ITER).hex()
    except Exception:
        return False
    return hmac.compare_digest(d, stored)


def pw_matches(name, pw):
    row = q("SELECT salt, hash, status FROM users WHERE name=?", (name,), one=True)
    if not row:
        return False, False
    ok = _verify_pw_hash(pw, row["salt"], row["hash"])
    if ok and not row["hash"].startswith("scrypt$"):
        salt, h = hash_pw(pw)
        q("UPDATE users SET salt=?, hash=? WHERE name=?", (salt, h, name))
    return ok, int(row["status"] or 0) == 1


def check_pw(name, pw):
    ok, active = pw_matches(name, pw)
    return ok and active


def csrf_for(name):
    return hmac.new(skey(), f"csrf:{name}".encode(), hashlib.sha256).hexdigest()[:40]


def message_size(subject, body):
    return 512 + len((subject or "").encode("utf-8")) + len((body or "").encode("utf-8"))


def user_quota(name):
    row = q("SELECT quota_bytes FROM users WHERE name=?", (name,), one=True)
    return int(row["quota_bytes"]) if row else QUOTA_DEFAULT


def user_usage(name):
    row = q("SELECT COALESCE(SUM(size_bytes),0) AS s FROM messages "
            "WHERE (recipient=? AND purge_r=0) OR (sender=? AND purge_s=0)",
            (name, name), one=True)
    return int(row["s"]) if row else 0


ADMIN_FILE = os.path.join(BASE, "admin.txt")


def admins():
    """管理员名单：admin.txt 一行一个用户名（# 开头为注释）。"""
    try:
        with open(ADMIN_FILE, encoding="utf-8") as f:
            return {ln.strip().lower() for ln in f
                    if ln.strip() and not ln.lstrip().startswith("#")}
    except OSError:
        return set()


ADMIN_AUDIT_LOG = os.path.join(BASE, "admin_audit.log")
ADMIN_LOGS = ("mail.log", "tor.log", "snowflake-client.log", "watchdog.log",
              "netmode.log", "autopurge.log", "admin_audit.log", "sync-directory.log")


def add_admin(name):
    name = (name or "").strip().lower()
    if not name or name in admins():
        return False
    try:
        with open(ADMIN_FILE, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        lines = ["# 管理员名单：一行一个用户名"]
    if not lines:
        lines = ["# 管理员名单：一行一个用户名"]
    lines.append(name)
    tmp = ADMIN_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, ADMIN_FILE)
    return True


def remove_admin(name):
    name = (name or "").strip().lower()
    try:
        with open(ADMIN_FILE, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return False
    kept, removed = [], False
    for ln in lines:
        if (ln.strip() and not ln.lstrip().startswith("#")
                and ln.strip().lower() == name):
            removed = True
            continue
        kept.append(ln)
    if not removed:
        return False
    tmp = ADMIN_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(kept) + ("\n" if kept else ""))
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, ADMIN_FILE)
    return True


def get_setting(k, default=""):
    row = q("SELECT v FROM settings WHERE k=?", (k,), one=True)
    return row["v"] if row else default


def set_setting(k, v):
    q("INSERT OR REPLACE INTO settings(k, v) VALUES(?, ?)", (k, str(v)))


def audit_log(actor, action, detail=""):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {actor} {action}"
    if detail:
        line += " " + str(detail).replace("\n", " ")[:500]
    try:
        with open(ADMIN_AUDIT_LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        os.chmod(ADMIN_AUDIT_LOG, 0o600)
    except OSError:
        pass
    notify.notify_admin("管理员操作", f"{actor} {action}" + (f" {detail}" if detail else ""))


def pid_alive(pidfile):
    try:
        with open(os.path.join(BASE, pidfile), encoding="utf-8") as f:
            pid = int(f.read().strip())
        if pid <= 0:
            return 0
        os.kill(pid, 0)
        return pid
    except Exception:
        return 0


def tor_bootstrap():
    try:
        with open(os.path.join(BASE, "tor.log"), "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 65536))
            data = f.read().decode("utf-8", "replace")
    except OSError:
        return None
    for ln in reversed(data.splitlines()):
        m = re.search(r"Bootstrapped (\d+)%", ln)
        if m:
            return int(m.group(1))
    return None


def admin_log_path(name):
    name = os.path.basename((name or "").strip())
    if name not in ADMIN_LOGS and not (name.endswith(".1") and name[:-2] in ADMIN_LOGS):
        return None
    return os.path.join(BASE, name)


def tail_text(path, max_lines=200, max_bytes=65536):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            data = f.read().decode("utf-8", "replace")
        lines = data.splitlines()
        return "\n".join(lines[-max_lines:]), size
    except OSError:
        return None, 0


def parse_size(txt):
    """把 '200MB' / '1.5GB' / '1024' 解析成字节数，失败返回 0。"""
    t = (txt or "").strip().upper().replace(" ", "")
    mult = 1
    for suf, m in (("KB", 1024), ("MB", 1024 ** 2), ("GB", 1024 ** 3),
                   ("B", 1)):
        if t.endswith(suf):
            mult = m
            t = t[:-len(suf)]
            break
    try:
        return max(0, int(float(t) * mult))
    except ValueError:
        return 0


def human_bytes(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024


def welcome_message_text(name):
    addr = address(name)
    ext = ext_address(name)
    addr_line = addr if ext == addr else f"{addr} / {ext}"
    quota = human_bytes(user_quota(name))
    cn = f"""欢迎使用洋葱驿站！

你的邮箱地址：{addr_line}

快速上手：
- 收件箱 / 写邮件：直接通过网页收发站内邮件。
- PGP：在「PGP」页面生成或导入公钥；敏感内容建议使用 PGP。
- 一次性便签/文件：在「一次性」页面创建只读一次的内容。
- 节点：在「节点」页面查看联邦节点；对外可使用你的洋葱地址。
- 导出：在「导出」页面下载你的数据。

安全提醒：
- 请立即离线保存注册时显示的 8 个恢复码；没有恢复码无法找回密码。
- 不要复用其他网站的密码。
- 本站默认不是端到端加密；节点运营者可以读取服务器上的邮件。敏感内容请使用 PGP。
- Tor 保护传输，不保护行为；注意元数据、写作风格和附件。
- 当前空间配额：{quota}。

欢迎反馈和建议。"""
    en = f"""Welcome to Onion Post!

Your email address: {addr_line}

Quick start:
- Inbox / Compose: send and receive mail from the web interface.
- PGP: generate or import a public key on the PGP page; use it for sensitive content.
- One-time notes/files: create view-once content on the One-time page.
- Peers: view federated nodes on the Peers page; your .onion address can be used externally.
- Export: download your data on the Export page.

Security notes:
- Save the 8 recovery codes shown at registration offline immediately; password recovery is impossible without them.
- Do not reuse a password from another site.
- This service is not end-to-end encrypted by default; the node operator can read mail stored on the server. Use PGP for sensitive content.
- Tor protects transport, not behavior; watch metadata, writing style and attachments.
- Current storage quota: {quota}.

Feedback welcome."""
    return cn + "\n\n" + ("-" * 48) + "\n\n" + en


def send_welcome_message(name):
    subject = "欢迎使用洋葱驿站 / Welcome to Onion Post"
    body = welcome_message_text(name)
    q_ins("INSERT INTO messages(sender, recipient, subject, body, created, size_bytes) "
          "VALUES(?,?,?,?,?,?)",
          (f"postmaster@{DOMAIN}", name, subject, body, time.time(),
           message_size(subject, body)))


def _norm_recovery(code):
    return (code or "").strip().replace("-", "").replace(" ", "").upper()


def gen_recovery_codes(n=8):
    codes = []
    for _ in range(n):
        raw = secrets.token_hex(16).upper()
        codes.append("-".join(raw[i:i + 4] for i in range(0, len(raw), 4)))
    return codes


def _hash_recovery(code, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = _scrypt_hex("onionpost-recovery:" + _norm_recovery(code), salt)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt}${digest}"


def _verify_recovery_hash(code, stored):
    if stored.startswith("scrypt$"):
        parts = stored.split("$")
        if len(parts) != 6:
            return False
        _, n, r, p, salt, digest = parts
        try:
            n, r, p = int(n), int(r), int(p)
            bytes.fromhex(salt)
            bytes.fromhex(digest)
            d = _scrypt_hex("onionpost-recovery:" + _norm_recovery(code),
                            salt, n=n, r=r, p=p,
                            dklen=len(bytes.fromhex(digest)))
        except Exception:
            return False
        return hmac.compare_digest(d, digest)
    h = hashlib.sha256(("onionpost-recovery:" + _norm_recovery(code)).encode()).hexdigest()
    return hmac.compare_digest(h, stored)


def save_recovery_codes(name, codes):
    hashes = [_hash_recovery(c) for c in codes]
    q("UPDATE users SET recovery_codes=? WHERE name=?", (json.dumps(hashes), name))


def check_recovery_code(name, code):
    row = q("SELECT recovery_codes FROM users WHERE name=?", (name,), one=True)
    if not row:
        return False
    try:
        hashes = json.loads(row["recovery_codes"] or "[]")
    except Exception:
        hashes = []
    if not _norm_recovery(code):
        return False
    for i, stored in enumerate(hashes):
        if _verify_recovery_hash(code, stored):
            hashes.pop(i)
            q("UPDATE users SET recovery_codes=? WHERE name=?", (json.dumps(hashes), name))
            return True
    return False


def load_peers():
    try:
        with open(PEERS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_peers(peers):
    tmp = PEERS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(peers, f, ensure_ascii=False, indent=2)
    os.replace(tmp, PEERS_FILE)
    try:
        os.chmod(PEERS_FILE, 0o600)
    except OSError:
        pass


def register_peer(name, domain, onion):
    peers = load_peers()
    onion = (onion or "").strip().lower().rstrip(".")
    domain = (domain or "").strip().lower()
    name = (name or "").strip()[:60]
    if not _ONION_RE.match(onion):
        raise ValueError(t("onion 地址必须以 .onion 结尾"))
    if not domain or "@" in domain or " " in domain:
        raise ValueError(t("域名无效"))
    for p in peers:
        if p.get("domain") == domain or p.get("onion") == onion:
            raise ValueError(t("该节点已登记"))
    try:
        doc = fed_fetch_discovery(onion)
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(t("无法获取对方节点的发现文档：{err}").format(err=str(e)[:120]))
    info = fed_validate_doc(doc, onion, domain)
    peers.append({
        "name": name or info["domain"] or domain,
        "domain": domain,
        "onion": onion,
        "smtp_port": info["smtp_port"],
        "fed_key": info["fed_key"],
        "key_id": info["key_id"],
        "policy": info["policy"],
        "verified_at": time.time(),
        "status": "ok",
    })
    save_peers(peers)


def q_ins(sql, args=()):
    c = conn()
    try:
        cur = c.execute(sql, args)
        c.commit()
        return cur.lastrowid
    finally:
        c.close()


def remove_attachments(mid):
    rows = q("SELECT stored_name FROM attachments WHERE message_id=?", (mid,))
    for r in rows:
        try:
            os.remove(os.path.join(ATTACH_DIR, str(mid), os.path.basename(r["stored_name"])))
        except OSError:
            pass
    q("DELETE FROM attachments WHERE message_id=?", (mid,))
    try:
        os.rmdir(os.path.join(ATTACH_DIR, str(mid)))
    except OSError:
        pass


def delete_user_account(name):
    row = q("SELECT name FROM users WHERE name=?", (name,), one=True)
    if not row:
        return False
    actual = row["name"]
    mids = [r["id"] for r in q(
        "SELECT id FROM messages WHERE sender=? OR recipient=?", (actual, actual))]
    for mid in mids:
        remove_attachments(mid)
        q("DELETE FROM messages WHERE id=?", (mid,))
    for one in q("SELECT kind, stored_name FROM oneshots WHERE owner=?", (actual,)):
        if one["kind"] == "file" and one["stored_name"]:
            try:
                os.remove(os.path.join(ONESHOT_DIR, os.path.basename(one["stored_name"])))
            except OSError:
                pass
    q("DELETE FROM oneshots WHERE owner=?", (actual,))
    q("DELETE FROM drafts WHERE owner=?", (actual,))
    q("DELETE FROM pgp_keys WHERE user=?", (actual,))
    q("DELETE FROM users WHERE name=?", (actual,))
    remove_admin(actual)
    return True


def make_session(name, ttl=TTL):
    row = q("SELECT sess_ver FROM users WHERE name=?", (name,), one=True)
    ver = int(row["sess_ver"]) if row else 0
    exp = str(int(time.time()) + ttl)
    payload = f"{name}|{ver}|{exp}"
    sig = hmac.new(skey(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}|{sig}"


def read_session(val):
    try:
        name, ver, exp, sig = val.rsplit("|", 3)
        ver, exp = int(ver), int(exp)
    except Exception:
        return None
    want = hmac.new(skey(), f"{name}|{ver}|{exp}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, want) or exp < time.time():
        return None
    row = q("SELECT sess_ver, status FROM users WHERE name=?", (name,), one=True)
    if not row or int(row["sess_ver"]) != ver or int(row["status"] or 0) != 1:
        return None
    return name


def chal():
    """简单算术挑战，防批量注册。"""
    a, b = secrets.randbelow(8) + 2, secrets.randbelow(8) + 2
    k = hmac.new(skey(), str(a + b).encode(), hashlib.sha256).hexdigest()
    return f"{a} + {b} = ?", k


def chal_ok(given, key):
    given = (given or "").strip()
    return bool(given) and hmac.compare_digest(
        hmac.new(skey(), given.encode(), hashlib.sha256).hexdigest(), key or "")


# ---- 8x8 像素图标（CSS PNG mask，不产生任何外部请求，兼容 Tor Browser Safest）----
PIXEL = {
    "menu":    ["........", ".######.", "........", ".######.",
                "........", ".######.", "........", "........"],
    "search":  [".####...", "#....#..", "#....#..", "#....#..",
                ".####...", "...##...", "....##..", ".....##."],
    "close":   ["#......#", ".#....#.", "..#..#..", "...##...",
                "...##...", "..#..#..", ".#....#.", "#......#"],
    "inbox":   ["........", ".######.", ".#....#.", ".#.##.#.",
                ".#....#.", ".######.", "........", "........"],
    "sent":    ["........", "...#....", "...##...", "...###..",
                "...####.", "...###..", "...##...", "...#...."],
    "drafts":  ["......##", ".....###", "....###.", "...###..",
                "..###...", ".###....", ".##.....", "#......."],
    "more":    ["........", "........", "........", ".#..#..#",
                ".#..#..#", "........", "........", "........"],
    "compose": ["......##", ".....###", "....###.", "...###..",
                "..###...", ".###....", ".##.....", "#......."],
    "star":    ["...##...", "...##...", "########", ".######.",
                "..####..", "..####..", ".##..##.", "........"],
    "star_e":  ["...##...", "...##...", "##....##", ".##..##.",
                "..#..#..", "..#..#..", ".##..##.", "........"],
    "onion":   ["...##...", "..####..", ".######.", ".######.",
                "#.####.#", "#.####.#", ".######.", "...##..."],
}


def px(name, cls="pxi"):
    """输出 CSS mask 图标占位元素；图案定义在 static/app.css 的 .px-* 规则中。"""
    if name not in PIXEL:
        return ""
    return f'<span class="{cls} px-{name}" aria-hidden="true"></span>'


def layout(title, body, user=None, bodycls=""):
    esc = html.escape
    html_lang = "zh-CN" if get_lang() == "zh" else "en"
    alt_lang = "EN" if get_lang() == "zh" else "中文"
    lang_link = ('<a class="icon lang" href="%s" aria-label="%s">%s</a>'
                 % (esc(lang_href()), esc(t("切换语言")), esc(alt_lang)))
    if user:
        groups = [
            (t("邮件"), [("/inbox", t("收件箱")), ("/sent", t("已发送")), ("/compose", t("写邮件")),
                     ("/drafts", t("草稿")), ("/starred", t("星标")), ("/archive", t("归档")),
                     ("/trash", t("垃圾箱")), ("/oneshot", t("一次性"))]),
            (t("工具"), [("/search", t("搜索")), ("/peers", t("节点")), ("/pgp", "PGP"),
                     ("/import", t("导入")), ("/export", t("导出"))]
                     + ([("/admin", t("管理"))] if user.lower() in admins() else [])),
            (t("账户"), [("/users", t("用户")), ("/recovery", t("恢复码")), ("/passwd", t("改密码")),
                     ("/logout", t("退出"))]),
        ]
        try:
            _ns = q("SELECT COUNT(*) n FROM messages WHERE (recipient=? AND del_r=0 "
                    "AND star_r=1) OR (sender=? AND del_s=0 AND star_s=1)",
                    (user, user), one=True)["n"]
        except Exception:
            _ns = 0
        if _ns:
            groups = [(g, [(h, t("星标 {n}").format(n=_ns) if h == "/starred" else lbl)
                           for h, lbl in items]) for g, items in groups]
        grps = []
        for gname, items in groups:
            links = "".join(
                '<a href="%s"%s>%s</a>' % (h, ' class="danger"' if h == "/logout" else "",
                                           esc(lbl))
                for h, lbl in items)
            grps.append('<div class="grp"><span class="grp-t">%s</span>%s</div>'
                        % (esc(gname), links))
        drawer = ('<aside class="drawer" id="drawer">'
                  '<div class="dr-head"><span>' + esc(user) + '</span>'
                  '<button class="icon" id="close-btn" aria-label="' + esc(t("关闭")) + '">'
                  + px("close") + '</button></div>'
                  + "".join(grps) + '</aside>'
                  '<div class="scrim" id="scrim"></div>')
        bar = ('<header class="appbar">'
               '<button class="icon" id="menu-btn" aria-label="' + esc(t("菜单")) + '">'
               + px("menu") + '</button>'
               '<span class="ttl">' + esc(title) + '</span>'
               + lang_link +
               '<a class="icon" href="/search" aria-label="' + esc(t("搜索")) + '">'
               + px("search") + '</a></header>')
        tabbar = ('<nav class="tabbar">'
                  '<a href="/inbox">' + px("inbox") + esc(t("收件箱")) + '</a>'
                  '<a href="/sent">' + px("sent") + esc(t("已发送")) + '</a>'
                  '<a href="/drafts">' + px("drafts") + esc(t("草稿")) + '</a>'
                  '<a href="/starred">' + px("star") + esc(t("星标"))
                  + (f'<span class="tb-n">{_ns if _ns < 100 else "99+"}</span>'
                     if _ns else '')
                  + '</a></nav>')
        fab = '<a class="fab" href="/compose">' + px("compose") + esc(t("写邮件")) + '</a>'
    else:
        drawer = tabbar = fab = ""
        bar = ('<header class="appbar"><span class="ttl">' + px("onion") + esc(NAME or t("洋葱驿站")) + '</span>'
               + lang_link +
               '<a class="icon" href="/login" aria-label="' + esc(t("登录")) + '">' + esc(t("登录")) + '</a>'
               '<a class="icon" href="/register" aria-label="' + esc(t("注册")) + '">' + esc(t("注册")) + '</a></header>')
    doc = (f'<!doctype html><html lang="{html_lang}"><head><meta charset="utf-8">'
           f'<meta name="viewport" content="width=device-width,initial-scale=1,'
           f'viewport-fit=cover">'
           f'<title>{esc(title)} · {esc(NAME or t("洋葱驿站"))}</title>'
           f'<link rel="stylesheet" href="/static/app.css?v={_asset_version()}">'
           f'</head><body class="{bodycls}" data-copied="{esc(t("已复制"))}">'
           f'{bar}{drawer}<main>{body}</main>'
           f'{tabbar}{fab}<script src="/static/app.js?v={_asset_version()}" defer></script>'
           '</body></html>')
    return doc.encode("utf-8")


def ago(ts):
    d = int(time.time() - ts)
    if d < 60:
        return t("{n} 秒前").format(n=d)
    if d < 3600:
        return t("{n} 分钟前").format(n=d // 60)
    if d < 86400:
        return t("{n} 小时前").format(n=d // 3600)
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def js_confirm_text(text):
    s = (text or "").replace("\\", "\\\\").replace("'", "\\'")
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


_HOME_CSS = """:root {
  --bg: #070a12;
  --bg-alt: #090e1a;
  --panel: #0d1426;
  --panel-2: #111a30;
  --line: #22304f;
  --line-soft: #17233c;
  --fg: #e9eefb;
  --muted: #9aa9c7;
  --dim: #6d7d9f;
  --acc: #7ef29b;
  --acc-ink: #05160c;
  --amber: #ffcc44;
  --blue: #6c9cff;
  --mono: ui-monospace, "SFMono-Regular", Menlo, Consolas, "Liberation Mono", monospace;
  --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif;
  --wrap: 1060px;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; -webkit-text-size-adjust: 100%; }
body {
  margin: 0;
  color: var(--fg);
  font-family: var(--sans);
  font-size: 16px;
  line-height: 1.7;
  background-color: var(--bg);
  background-image:
    radial-gradient(900px 520px at 78% -8%, rgba(126, 242, 155, .10), transparent 62%),
    radial-gradient(700px 420px at 4% 18%, rgba(108, 156, 255, .08), transparent 62%);
  background-repeat: no-repeat;
  overflow-x: hidden;
}
a { color: var(--acc); text-decoration: none; }
a:hover { color: #a6f7b8; }
:focus-visible { outline: 2px solid var(--amber); outline-offset: 3px; }
.skip {
  position: absolute;
  left: 12px;
  top: -60px;
  z-index: 200;
  padding: 10px 14px;
  background: var(--acc);
  color: var(--acc-ink);
  border-radius: 6px;
  font-family: var(--mono);
  font-size: .8rem;
}
.skip:focus { top: 10px; }
.wrap { width: min(100% - 36px, var(--wrap)); margin-inline: auto; }
.top {
  position: sticky;
  top: 0;
  z-index: 50;
  background: rgba(7, 10, 18, .86);
  border-bottom: 1px solid var(--line-soft);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
}
.top-in { min-height: 66px; display: flex; align-items: center; gap: 18px; }
.brand { display: inline-flex; align-items: center; gap: 10px; color: var(--fg); flex: none; }
.brand:hover { color: var(--fg); }
.brand-mark {
  display: inline-block;
  width: 32px;
  height: 32px;
  flex: none;
  background:
    linear-gradient(#ffcc44, #ffcc44) 14px 8px / 4px 16px no-repeat,
    linear-gradient(#0b2a19, #0b2a19) 10px 12px / 4px 12px no-repeat,
    linear-gradient(#0b2a19, #0b2a19) 18px 12px / 4px 12px no-repeat,
    linear-gradient(var(--acc), var(--acc)) 12px 2px / 8px 4px no-repeat,
    linear-gradient(var(--acc), var(--acc)) 8px 6px / 16px 4px no-repeat,
    linear-gradient(var(--acc), var(--acc)) 4px 10px / 24px 16px no-repeat,
    linear-gradient(var(--acc), var(--acc)) 8px 26px / 16px 4px no-repeat;
  filter: drop-shadow(0 0 10px rgba(126, 242, 155, .28));
}
.brand-text { display: flex; flex-direction: column; line-height: 1.15; }
.brand-text strong { font-family: var(--mono); font-size: .96rem; letter-spacing: .04em; }
.brand-text small { color: var(--muted); font-size: .68rem; letter-spacing: .08em; margin-top: 2px; }
.top-nav { margin-left: auto; display: flex; align-items: center; gap: 10px; }
.top-link {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--amber);
  font-size: .8rem;
  font-weight: 650;
  padding: 6px 10px;
  border: 1px solid rgba(255, 204, 68, .42);
  border-radius: 6px;
  background: rgba(255, 204, 68, .08);
  white-space: nowrap;
  transition: border-color .18s ease, color .18s ease, background .18s ease;
}
.top-link:hover { color: #ffe08a; border-color: var(--amber); background: rgba(255, 204, 68, .14); }
.lang {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 38px;
  padding: 6px 10px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: rgba(17, 26, 48, .55);
  color: var(--fg);
  font-family: var(--mono);
  font-size: .75rem;
  letter-spacing: .04em;
}
.lang:hover { border-color: var(--amber); color: var(--amber); }
.hero { padding: 74px 0 36px; }
.hero-grid { display: grid; grid-template-columns: minmax(0, 1.06fr) minmax(0, .94fr); gap: 52px; align-items: center; }
.hero-grid > * { min-width: 0; }
.eyebrow {
  display: flex;
  align-items: center;
  gap: 9px;
  margin: 0 0 16px;
  color: var(--acc);
  font-family: var(--mono);
  font-size: .73rem;
  letter-spacing: .12em;
  text-transform: uppercase;
}
.eyebrow .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--acc); box-shadow: 0 0 10px rgba(126, 242, 155, .75); flex: none; }
.hero h1 { margin: 0 0 20px; font-size: clamp(2.45rem, 5vw, 3.95rem); line-height: 1.1; font-weight: 800; letter-spacing: -.025em; }
.hero h1 .accent { display: block; color: var(--acc); text-shadow: 0 0 34px rgba(126, 242, 155, .22); }
html[lang="en"] .hero h1 { font-size: clamp(2.2rem, 4.2vw, 3.35rem); letter-spacing: -.03em; }
.lede { margin: 0 0 28px; color: var(--muted); font-size: 1.05rem; line-height: 1.8; max-width: 56ch; }
.actions { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 13px 20px;
  border: 1px solid transparent;
  border-radius: 8px;
  font-weight: 650;
  font-size: .94rem;
  line-height: 1.2;
  text-decoration: none;
  transition: transform .18s ease, border-color .18s ease, background .18s ease, color .18s ease;
}
.btn.primary { background: var(--acc); color: var(--acc-ink); box-shadow: 0 0 0 1px rgba(126, 242, 155, .28), 0 12px 32px rgba(126, 242, 155, .15); }
.btn.primary:hover { background: #96f7ae; color: var(--acc-ink); transform: translateY(-1px); }
.btn.ghost { background: rgba(17, 26, 48, .66); color: var(--fg); border-color: var(--line); }
.btn.ghost:hover { border-color: var(--acc); color: var(--acc); transform: translateY(-1px); }
.btn.amber { background: var(--amber); color: #1a1400; box-shadow: 0 0 0 1px rgba(255, 204, 68, .28), 0 12px 32px rgba(255, 204, 68, .12); white-space: nowrap; }
.btn.amber:hover { background: #ffd966; color: #1a1400; transform: translateY(-1px); }
.fine { margin: 16px 0 0; color: var(--dim); font-size: .8rem; letter-spacing: .02em; }
.card {
  background: linear-gradient(180deg, rgba(17, 26, 48, .88), rgba(10, 15, 28, .9));
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 24px;
  box-shadow: 0 24px 70px rgba(0, 0, 0, .42), 0 0 0 1px rgba(126, 242, 155, .04);
  position: relative;
  overflow: hidden;
}
.card::before { content: ""; position: absolute; inset: 0 0 auto 0; height: 1px; background: linear-gradient(90deg, transparent, rgba(126, 242, 155, .5), transparent); }
.card-head { display: flex; align-items: center; gap: 12px; padding-bottom: 16px; border-bottom: 1px solid var(--line-soft); margin-bottom: 16px; }
.card-head .badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 42px;
  height: 42px;
  border-radius: 11px;
  background: rgba(126, 242, 155, .1);
  border: 1px solid rgba(126, 242, 155, .25);
  color: var(--acc);
  flex: none;
}
.card-head strong { display: block; font-size: .98rem; }
.card-head span { display: block; color: var(--muted); font-size: .78rem; margin-top: 2px; }
.checks { list-style: none; margin: 0; padding: 0; display: grid; gap: 12px; }
.checks li { position: relative; padding-left: 30px; color: var(--fg); font-size: .9rem; line-height: 1.55; }
.checks li::before {
  content: "";
  position: absolute;
  left: 0;
  top: 1px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: rgba(126, 242, 155, .12);
  border: 1px solid rgba(126, 242, 155, .3);
  box-sizing: border-box;
}
.checks li::after {
  content: "";
  position: absolute;
  left: 7px;
  top: 5px;
  width: 5px;
  height: 9px;
  border-right: 2px solid var(--acc);
  border-bottom: 2px solid var(--acc);
  transform: rotate(45deg);
  box-sizing: border-box;
}
.card-foot { margin-top: 18px; padding-top: 14px; border-top: 1px solid var(--line-soft); color: var(--dim); font-size: .78rem; }
.section { padding: 64px 0; }
.section-alt { background: rgba(9, 14, 26, .55); border-top: 1px solid var(--line-soft); border-bottom: 1px solid var(--line-soft); }
.sec-head { margin-bottom: 30px; }
.sec-head .eyebrow { margin-bottom: 10px; }
.sec-head h2 { margin: 0; font-size: clamp(1.65rem, 3vw, 2.15rem); line-height: 1.25; letter-spacing: -.015em; }
.grid3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 18px; }
.feat { background: var(--panel); border: 1px solid var(--line); border-radius: 13px; padding: 22px; }
.feat .ico {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: 10px;
  background: rgba(126, 242, 155, .09);
  border: 1px solid rgba(126, 242, 155, .22);
  color: var(--acc);
  margin-bottom: 14px;
}
.ic { position: relative; display: inline-block; width: 22px; height: 22px; color: var(--acc); }
.ic::before, .ic::after { content: ""; position: absolute; box-sizing: border-box; }
.ic-lock::before { left: 4px; top: 9px; width: 14px; height: 10px; border: 2px solid currentColor; border-radius: 3px; }
.ic-lock::after { left: 7px; top: 3px; width: 8px; height: 8px; border: 2px solid currentColor; border-bottom: 0; border-radius: 5px 5px 0 0; }
.ic-user::before { left: 6px; top: 2px; width: 10px; height: 10px; border: 2px solid currentColor; border-radius: 50%; }
.ic-user::after { left: 2px; top: 14px; width: 18px; height: 8px; border: 2px solid currentColor; border-bottom: 0; border-radius: 9px 9px 0 0; }
.ic-shield { clip-path: polygon(50% 0, 100% 18%, 100% 55%, 50% 100%, 0 55%, 0 18%); background: rgba(126, 242, 155, .22); }
.ic-shield::after { left: 7px; top: 5px; width: 6px; height: 10px; border-right: 2px solid currentColor; border-bottom: 2px solid currentColor; transform: rotate(45deg); }
.ic-mail::before { left: 1px; top: 4px; width: 20px; height: 14px; border: 2px solid currentColor; border-radius: 2px; }
.ic-mail::after { left: 5px; top: 2px; width: 12px; height: 12px; border-right: 2px solid currentColor; border-bottom: 2px solid currentColor; transform: rotate(45deg); }
.feat h3 { margin: 0 0 8px; font-size: 1.02rem; }
.feat p { margin: 0; color: var(--muted); font-size: .88rem; line-height: 1.75; }
.steps-list { list-style: none; margin: 0; padding: 0; }
.step { background: var(--panel); border: 1px solid var(--line); border-radius: 13px; padding: 22px; position: relative; }
.step .num {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: var(--acc);
  color: var(--acc-ink);
  font-family: var(--mono);
  font-weight: 700;
  font-size: .85rem;
  margin-bottom: 14px;
}
.step h3 { margin: 0 0 8px; font-size: 1.02rem; }
.step p { margin: 0; color: var(--muted); font-size: .88rem; line-height: 1.75; }
.selfhost { padding: 0 0 26px; }
.selfhost-in {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 24px 28px;
  border: 1px solid rgba(255, 204, 68, .34);
  border-radius: 16px;
  background: linear-gradient(135deg, rgba(255, 204, 68, .11), rgba(13, 20, 38, .92) 58%);
  box-shadow: 0 20px 60px rgba(0, 0, 0, .32);
}
.selfhost p { margin: 0; color: var(--muted); font-size: .9rem; line-height: 1.7; max-width: 62ch; }
.selfhost .eyebrow { color: var(--amber); font-size: .73rem; line-height: 1.4; margin: 0 0 8px; }
.selfhost h2 { margin: 0 0 6px; font-size: clamp(1.3rem, 2.4vw, 1.7rem); line-height: 1.3; }
.notice-wrap { padding: 0 0 64px; }
.notice { display: flex; gap: 16px; align-items: flex-start; padding: 20px 22px; border: 1px solid rgba(255, 204, 68, .32); border-radius: 13px; background: rgba(255, 204, 68, .055); }
.notice-mark {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: rgba(255, 204, 68, .15);
  border: 1px solid rgba(255, 204, 68, .4);
  color: var(--amber);
  font-family: var(--mono);
  font-weight: 700;
  flex: none;
}
.notice h2 { margin: 0 0 6px; font-size: .98rem; color: var(--amber); }
.notice p { margin: 0; color: var(--muted); font-size: .88rem; line-height: 1.75; }
.cta { padding: 0 0 68px; }
.cta-in {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 28px 30px;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: linear-gradient(135deg, rgba(126, 242, 155, .10), rgba(13, 20, 38, .92) 55%);
  box-shadow: 0 20px 60px rgba(0, 0, 0, .35);
}
.cta h2 { margin: 0 0 4px; font-size: clamp(1.35rem, 2.5vw, 1.75rem); line-height: 1.3; }
.cta p { margin: 0; color: var(--muted); font-size: .9rem; }
.foot { border-top: 1px solid var(--line-soft); padding: 24px 0 30px; color: var(--dim); font-size: .8rem; }
.foot-in { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.foot nav { display: flex; gap: 16px; flex-wrap: wrap; }
.foot a { color: var(--muted); }
.foot a:hover { color: var(--acc); }
@media (max-width: 860px) {
  .hero { padding: 52px 0 30px; }
  .hero-grid { grid-template-columns: 1fr; gap: 32px; }
  .grid3 { grid-template-columns: 1fr; }
  .section { padding: 50px 0; }
  .selfhost-in { align-items: flex-start; flex-direction: column; padding: 22px; }
  .notice-wrap { padding-bottom: 50px; }
  .cta { padding-bottom: 52px; }
  .cta-in { align-items: flex-start; flex-direction: column; padding: 24px; }
}
@media (max-width: 560px) {
  .wrap { width: min(100% - 28px, var(--wrap)); }
  .brand-text small { display: none; }
  .top-in { gap: 10px; }
  .top-nav { gap: 6px; }
  .top-link { display: inline-flex; font-size: .66rem; padding: 5px 6px; gap: 0; }
  .top-link span { display: none; }
  .lang { padding: 5px 8px; font-size: .7rem; }
  .selfhost { padding-bottom: 22px; }
  .selfhost-in { padding: 20px; }
  .selfhost-in .btn { width: 100%; }
  .hero h1 { font-size: clamp(2.05rem, 10.5vw, 2.7rem); }
  html[lang="en"] .hero h1 { font-size: clamp(1.95rem, 9.8vw, 2.55rem); }
  .lede { font-size: .96rem; }
  .actions { align-items: stretch; }
  .actions .btn { flex: 1 1 100%; }
  .card { padding: 20px; }
  .cta-in .actions { width: 100%; }
  .foot-in { align-items: flex-start; flex-direction: column; }
}
@media (prefers-reduced-motion: reduce) {
  html { scroll-behavior: auto; }
  *, *::before, *::after { animation: none !important; transition: none !important; }
}
"""


_SITE_NODE_LABELS = {
    "zh": {"seed": "种子节点", "peer": "联邦节点", "online": "在线", "unreachable": "不可达",
           "conflict": "域名冲突", "exception": "例外", "exception_hint": "历史例外：与种子节点同域名",
           "onion": "洋葱地址", "key": "公钥指纹", "policy": "策略",
           "allowlist": "白名单", "open": "开放", "updated": "更新时间",
           "empty": "目录中还没有节点"},
    "en": {"seed": "Seed node", "peer": "Peer node", "online": "Online", "unreachable": "Unreachable",
           "conflict": "Domain conflict", "exception": "Exception", "exception_hint": "Legacy exception: shares domain with seed",
           "onion": "Onion address", "key": "Key ID", "policy": "Policy",
           "allowlist": "Allowlist", "open": "Open", "updated": "Updated",
           "empty": "No nodes in the directory yet"},
}


def _site_node_card(node, lang):
    labels = _SITE_NODE_LABELS[lang]
    esc = lambda v: html.escape(str(v), quote=True)
    name = node.get("name") or node.get("domain") or "node"
    domain = node.get("domain") or ""
    onion = node.get("onion") or ""
    seed = bool(node.get("seed"))
    online = not node.get("status") or node.get("status") == "ok"
    title = f"<strong>{esc(name)}</strong>"
    if domain:
        title += f'<span class="node-domain">@{esc(domain)}</span>'
    rows = [f'<span class="node-k">{esc(labels["onion"])}</span><span class="node-v">{esc(onion)}</span>']
    if node.get("key_id"):
        rows.append(f'<span class="node-k">{esc(labels["key"])}</span><span class="node-v">{esc(node["key_id"])}</span>')
    if node.get("smtp_port"):
        rows.append(f'<span class="node-k">SMTP</span><span class="node-v">{esc(node["smtp_port"])}</span>')
    if node.get("policy"):
        policy = labels["allowlist"] if node.get("policy") == "allowlist" else labels["open"]
        rows.append(f'<span class="node-k">{esc(labels["policy"])}</span><span class="node-v">{esc(policy)}</span>')
    return (
        '<article class="node-card">'
        '<div class="node-head">'
        f'<div class="node-title">{title}</div>'
        '<div class="node-badges">'
        f'<span class="node-badge {"seed" if seed else "peer"}">{esc(labels["seed"] if seed else labels["peer"])}</span>'
        + (f'<span class="node-badge exception" title="{esc(labels["exception_hint"])}">{esc(labels["exception"])}</span>' if node.get("exception") else (f'<span class="node-badge warn">{esc(labels["conflict"])}</span>' if node.get("domain_conflict") else ""))
        + f'<span class="node-badge"><span class="status-dot{" offline" if not online else ""}"></span>{esc(labels["online"] if online else labels["unreachable"])}</span>'
        '</div></div>'
        f'<div class="node-rows">{"".join(rows)}</div>'
        '</article>'
    )


def _site_nodes_payload():
    if FED_DIRECTORY:
        return {"nodes": fed_directory_nodes(), "updated": time.time()}
    for p in (os.path.join(SITE_DIR, "nodes.json"), os.path.join(BASE, "nodes.json")):
        try:
            with open(p, encoding="utf-8") as fh:
                d = json.load(fh)
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return None


def _inject_site_nodes(text, lang):
    payload = _site_nodes_payload()
    if payload is None:
        return text
    nodes = payload.get("nodes") if isinstance(payload.get("nodes"), list) else []
    labels = _SITE_NODE_LABELS[lang]
    if nodes:
        cards = "\n          ".join(_site_node_card(n, lang) for n in nodes if isinstance(n, dict))
    else:
        cards = f'<p class="nodes-status">{html.escape(labels["empty"])}</p>'
    pattern = r"<!-- NODES_START -->.*?<!-- NODES_END -->"
    if re.search(pattern, text, re.S):
        replacement = "<!-- NODES_START -->\n          " + cards + "\n          <!-- NODES_END -->"
        text = re.sub(pattern, lambda _m: replacement, text, count=1, flags=re.S)
    text = re.sub(r'(<span class="stat-num" id="stat-nodes">)\d+(</span>)',
                  lambda m: m.group(1) + str(len(nodes)) + m.group(2), text, count=1)
    updated = payload.get("updated")
    if updated:
        try:
            when = time.strftime("%Y/%m/%d %H:%M", time.localtime(float(updated)))
        except Exception:
            when = str(updated)
        label = labels["updated"] + " · " + when
        text = re.sub(r'(<span id="nodes-updated" class="muted">).*?(</span>)',
                      lambda m: m.group(1) + html.escape(label) + m.group(2), text, count=1, flags=re.S)
    return text


class Handler(BaseHTTPRequestHandler):
    server_version = "OnionPost/1.0"

    def log_message(self, fmt, *args):
        print("[mail] %s - %s" % (self.address_string(), fmt % args), flush=True)

    # ---- 响应工具 ----
    def _security_headers(self):
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' data: blob:; "
                         "style-src 'self' 'unsafe-inline'; "
                         "script-src 'self' 'unsafe-inline'; "
                         "connect-src 'self'; font-src 'self'; "
                         "object-src 'none'; base-uri 'none'; "
                         "frame-ancestors 'none'; form-action 'self'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")

    def send(self, body, code=200, cookie=None, ctype="text/html; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self._security_headers()
        cookie = cookie or getattr(self, "_lang_cookie", None)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    def send_download(self, data, filename, ctype="application/octet-stream"):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        self.send_header("Content-Disposition",
                         "attachment; filename*=UTF-8''" + urllib.parse.quote(filename))
        self.end_headers()
        self.wfile.write(data)

    def see_other(self, loc, cookie=None):
        self.send_response(303)
        self.send_header("Location", loc)
        cookie = cookie or getattr(self, "_lang_cookie", None)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def req_lang(self):
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        code = (qs.get("lang") or [""])[0].strip().lower()
        if code in LANGS:
            self._lang_cookie = f"lang={code}; Path=/; Max-Age=31536000; SameSite=Lax"
            set_lang(code, self.path)
            return code
        self._lang_cookie = None
        raw = self.headers.get("Cookie", "")
        code = ""
        for part in raw.split(";"):
            k, _, v = part.strip().partition("=")
            if k == "lang":
                code = v.strip()
        if code not in LANGS:
            al = (self.headers.get("Accept-Language") or "").lower()
            code = "zh" if al.startswith("zh") else "en"
        set_lang(code, self.path)
        return code

    def me(self):
        raw = self.headers.get("Cookie", "")
        for part in raw.split(";"):
            k, _, v = part.strip().partition("=")
            if k == "mail_session":
                return read_session(v)
        return None

    def form(self):
        self._files = []
        n = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(n) if n > 0 else b""
        ctype = self.headers.get("Content-Type", "")
        if ctype.lower().startswith("multipart/form-data"):
            return self.parse_multipart(raw, ctype)
        return urllib.parse.parse_qs(raw.decode("utf-8", "replace"))

    def parse_multipart(self, raw, ctype):
        fields = {}
        msg = BytesParser(policy=email_policy).parsebytes(
            b"Content-Type: " + ctype.encode("utf-8", "replace") +
            b"\r\nMIME-Version: 1.0\r\n\r\n" + raw)
        for part in msg.walk():
            if part.get_content_maintype() == "multipart":
                continue
            name = part.get_param("name", header="content-disposition")
            if not name:
                continue
            filename = part.get_filename()
            payload = part.get_payload(decode=True) or b""
            if filename:
                self._files.append((name, filename, part.get_content_type(), payload))
            else:
                try:
                    val = payload.decode(part.get_content_charset() or "utf-8", "replace")
                except Exception:
                    val = payload.decode("utf-8", "replace")
                fields.setdefault(name, []).append(val)
        return fields

    def val(self, d, k, default=""):
        return d.get(k, [default])[0]

    def need_login(self):
        u = self.me()
        if not u:
            self.see_other("/login")
        return u

    # ---- GET ----
    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        self.req_lang()
        if path.startswith("/lang/"):
            code = path[6:].strip("/").lower()
            if code not in LANGS:
                code = "en"
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            nxt = (qs.get("next") or ["/"])[0]
            if not nxt.startswith("/") or nxt.startswith("//"):
                nxt = "/"
            return self.see_other(nxt, f"lang={code}; Path=/; Max-Age=31536000; SameSite=Lax")
        if path == "/_health":
            return self.send(b"ok\n")
        if path.startswith("/static/"):
            return self.page_static(path[8:])
        if path == "/site":
            qs = urllib.parse.urlparse(self.path).query
            return self.see_other("/site/" + ("?" + qs if qs else ""))
        if path.startswith("/site/"):
            return self.page_site(path[6:])
        u = self.me()
        if path == "/":
            if u:
                return self.see_other("/inbox")
            host = (self.headers.get("Host") or "").split(":")[0].strip().lower().rstrip(".")
            if host.endswith(".onion"):
                return self.page_home()
            return self.see_other("/login")
        if path in ("/.well-known/onionpost.json", "/federation.json"):
            return self.page_federation_json()
        if path in ("/federation/nodes", "/federation/nodes.json", "/.well-known/onionpost-nodes.json"):
            return self.page_fed_nodes()
        if path.startswith("/fed/pgp-key/"):
            return self.page_fed_pgp_key(path[len("/fed/pgp-key/"):])
        if path == "/login":
            return self.page_login()
        if path == "/register":
            return self.page_register()
        if path == "/logout":
            return self.see_other("/login", "mail_session=; Path=/; Max-Age=0; HttpOnly")
        if path == "/inbox":
            return self.page_inbox(0)
        if path.startswith("/inbox/"):
            return self.page_inbox(int(re.sub(r"\D", "", path[7:]) or 0))
        if path == "/sent":
            return self.page_sent()
        if path == "/compose":
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            did = (qs.get("draft") or [""])[0]
            if u and did:
                drow = q("SELECT * FROM drafts WHERE id=? AND owner=?",
                         (int(re.sub(r"\D", "", did) or 0), u), one=True)
                if drow:
                    return self.page_compose(drow["recipient"], drow["subject"],
                                             drow["body"], draft_id=drow["id"])
            to = (qs.get("to") or [""])[0]
            rid = (qs.get("re") or [""])[0]
            fid = (qs.get("fwd") or [""])[0]
            subj, btxt = "", ""
            if u and (rid or fid):
                m0 = int(re.sub(r"\D", "", rid or fid) or 0)
                mrow = q("SELECT * FROM messages WHERE id=?", (m0,), one=True)
                if mrow and u in (mrow["recipient"], mrow["sender"]):
                    other = (mrow["sender"] if u == mrow["recipient"]
                             else mrow["recipient"])
                    if not to:
                        to = disp(other)
                    s0 = mrow["subject"] or ""
                    if rid:
                        subj = s0 if s0.lower().startswith("re:") else "Re: " + s0
                    else:
                        subj = s0 if s0.lower().startswith("fwd:") else "Fwd: " + s0
                        btxt = "\n\n" + t("----- 原邮件 -----") + "\n" + (mrow["body"] or "")
            return self.page_compose(to, subj, btxt)
        if path == "/drafts":
            return self.page_drafts()
        if path == "/trash":
            return self.page_trash()
        if path.startswith("/trash/"):
            return self.page_trash(int(re.sub(r"\D", "", path[7:]) or 0))
        if path == "/oneshot":
            return self.page_oneshot()
        if path.startswith("/s/"):
            return self.page_oneshot_view(path[3:])
        if path == "/peers":
            return self.page_peers()
        if path == "/directory.json":
            return self.page_directory_json()
        if path == "/export":
            return self.page_export()
        if path == "/import":
            return self.page_import()
        if path == "/search":
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            _sp = (qs.get("p") or ["0"])[0]
            return self.page_search((qs.get("q") or [""])[0],
                                    int(re.sub(r"\D", "", _sp) or 0))
        if path == "/archive":
            return self.page_archive()
        if path.startswith("/archive/"):
            return self.page_archive(int(re.sub(r"\D", "", path[9:]) or 0))
        if path == "/starred":
            return self.page_starred()
        if path.startswith("/starred/"):
            return self.page_starred(int(re.sub(r"\D", "", path[9:]) or 0))
        if path.startswith("/att/"):
            return self.page_attach(path[5:])
        if path == "/users":
            return self.page_users()
        if path == "/admin":
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            return self.page_admin(tab=(qs.get("tab") or ["system"])[0],
                                    q=(qs.get("q") or [""])[0],
                                    log=(qs.get("f") or [""])[0])
        if path == "/pgp":
            return self.page_pgp()
        if path.startswith("/pgp/key/"):
            return self.page_pubkey(path[len("/pgp/key/"):])
        if path == "/recovery":
            return self.page_recovery()
        if path == "/reset":
            return self.page_reset()
        if path == "/passwd":
            return self.page_passwd()
        if path.startswith("/msg/"):
            return self.page_msg(path[5:])
        return self.send(layout("404", "<p class='muted'>" + t("未找到") + "</p>", u), 404)

    def page_login(self, error="", name=""):
        body = ('<form method="post" action="/login">'
                f'<input type="text" name="u" placeholder="{html.escape(t("用户名"))}" value="{html.escape(name)}" '
                'autocapitalize="off" autocorrect="off" spellcheck="false" required>'
                f'<input type="password" name="p" placeholder="{html.escape(t("密码"))}" required>'
                f'<button type="submit">{html.escape(t("登录"))}</button></form>'
                f'<p class="muted">{html.escape(t("还没有账号？"))}<a href="/register">{html.escape(t("注册一个"))}</a> · '
                f'<a href="/reset">{html.escape(t("用恢复码重置密码"))}</a> · '
                f'<a href="/site/">{html.escape(t("官网"))}</a></p>')
        if error:
            body = f'<p style="color:#ff8080">{html.escape(error)}</p>' + body
        return self.send(layout(t("登录"), body))

    def page_register(self, error="", name=""):
        if get_setting("register_open", "1") != "1":
            body = ('<p class="muted">' + html.escape(t("注册已关闭，请联系管理员")) + '</p>'
                    f'<p><a href="/login">{html.escape(t("登录"))}</a></p>')
            if error:
                body = f'<p style="color:#ff8080">{html.escape(error)}</p>' + body
            return self.send(layout(t("注册"), body))
        cq, ck = chal()
        body = ('<form method="post" action="/register">'
                f'<input type="text" name="u" placeholder="{html.escape(t("用户名（3-20 位小写字母数字 . _ -）"))}" '
                f'value="{html.escape(name)}" autocapitalize="off" autocorrect="off" '
                'spellcheck="false" required>'
                f'<input type="password" name="p" placeholder="{html.escape(t("密码（至少 8 位）"))}" required>'
                f'<input type="text" name="a" placeholder="{cq}" inputmode="numeric" required>'
                f'<input type="hidden" name="k" value="{ck}">'
                f'<button type="submit">{html.escape(t("注册"))}</button></form>'
                f'<p class="muted">{html.escape(t("注册后你的地址就是 "))}<b>{html.escape(t("用户名"))}@{DOMAIN}</b>。'
                + html.escape(t("不需要邮箱或手机号；这里没有你的 IP，也没有找回密码的途径——请自己记牢。")) + '</p>')
        if error:
            body = f'<p style="color:#ff8080">{html.escape(error)}</p>' + body
        return self.send(layout(t("注册"), body))

    def purge_msg(self, u, mid):
        """彻底删除一封（写 purge 标记；双方都已清或对方不在本机则真删）"""
        row = q("SELECT * FROM messages WHERE id=?", (mid,), one=True)
        if not row or u not in (row["sender"], row["recipient"]):
            return
        if u == row["recipient"]:
            q("UPDATE messages SET del_r=1, purge_r=1 WHERE id=?", (mid,))
        else:
            q("UPDATE messages SET del_s=1, purge_s=1 WHERE id=?", (mid,))
        row = q("SELECT * FROM messages WHERE id=?", (mid,), one=True)
        if not row:
            return
        rec_local = bool(q("SELECT 1 FROM users WHERE name=?", (row["recipient"],), one=True))
        sen_local = bool(q("SELECT 1 FROM users WHERE name=?", (row["sender"],), one=True))
        if ((not rec_local) or row["purge_r"]) and ((not sen_local) or row["purge_s"]):
            q("DELETE FROM messages WHERE id=?", (mid,))
            remove_attachments(mid)

    def _valid_back(self, b):
        if b in ("/inbox", "/sent", "/archive", "/trash", "/starred"):
            return True
        return bool(re.fullmatch(r"/(?:starred|archive|trash)/\d+", b or ""))

    def back_to(self, d, default="/inbox"):
        b = self.val(d, "next")
        return b if self._valid_back(b) else default

    def swipe_form(self, u, action, label, mid, back=None, cls="act"):
        nxt = (f'<input type="hidden" name="next" value="{back}">'
               if back else '')
        return (f'<form method="post" action="{action}">'
                f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                f'<input type="hidden" name="id" value="{int(mid)}">'
                + nxt +
                f'<button class="{cls}" type="submit">{label}</button></form>')

    def swipe_acts(self, u, mid, back, items=None):
        items = items or [("/archive", t("归档"), "act"),
                          ("/delete", t("删除"), "act del")]
        return ('<div class="acts">' + "".join(
            self.swipe_form(u, a, lbl, mid, back, cls) for a, lbl, cls in items)
            + '</div>')

    def page_inbox(self, page=0):
        u = self.me()
        if not u:
            return self.see_other("/login")
        per = 30
        rows = q("SELECT id, sender, subject, created, read, star_r FROM messages "
                 "WHERE recipient=? AND del_r=0 AND arch_r=0 ORDER BY created DESC LIMIT ? OFFSET ?",
                 (u, per, page * per))
        unread = q("SELECT COUNT(*) n FROM messages WHERE recipient=? AND del_r=0 AND arch_r=0 AND read=0",
                   (u,), one=True)["n"]
        items = "".join(
            f'<li class="swipe {"unread" if not r["read"] else ""}">'
            f'<div class="row">'
            f'<a href="/msg/{r["id"]}">{html.escape(r["subject"] or t("(无主题)"))}'
            + (px("star", "pxi pxi-in") if r["star_r"] else "") + '</a>'
            f'<div class="muted">{html.escape(r["sender"])} · {ago(r["created"])}</div></div>'
            + self.swipe_acts(u, r["id"], "/inbox") + '</li>'
            for r in rows) or ("<li class='muted'>" + html.escape(t("收件箱是空的")) + "</li>")
        nav = ""
        if page > 0:
            nav += f'<a href="/inbox/{page - 1}">{html.escape(t("上一页"))}</a> '
        nav += f'<a href="/inbox/{page + 1}">{html.escape(t("下一页"))}</a>'
        ext_addr = f"{u}@{onion_host()}" if onion_host() else ""
        local_addr = address(u)
        usage_txt = t("未读 {n} 封 · 空间 {used} / {quota} · 列表可向左滑：归档 / 删除").format(
            n=unread, used=human_bytes(user_usage(u)), quota=human_bytes(user_quota(u)))
        body = (f'<div class="addr"><div>'
                f'<span class="lbl">{html.escape(t("我的地址"))}</span>'
                f'<b class="mono">{html.escape(local_addr)}</b>'
                + (f'<div class="muted">{html.escape(t("对外："))}{html.escape(ext_addr)} '
                   f'<button class="ghost" type="button" '
                   f'data-copy="{html.escape(ext_addr)}">{html.escape(t("复制"))}</button></div>'
                   if ext_addr else '')
                + f'</div><button class="ghost" type="button" '
                  f'data-copy="{html.escape(local_addr)}">{html.escape(t("复制地址"))}</button></div>'
                f'<p class="muted">{html.escape(usage_txt)}</p>'
                f'<ul class="msg">{items}</ul>'
                f'<p class="muted">{nav}</p>')
        return self.send(layout(t("收件箱"), body, u))

    def page_sent(self):
        u = self.me()
        if not u:
            return self.see_other("/login")
        rows = q("SELECT id, recipient, subject, created, ext, delivered, failed, attempts, last_err "
                 "FROM messages WHERE sender=? AND del_s=0 ORDER BY created DESC LIMIT 60", (u,))
        def mark(r):
            if not r["ext"]:
                return ""
            if r["delivered"]:
                return t(" · 已投递")
            if r["failed"]:
                return t(" · 失败")
            return t(" · 待投递")
        items = "".join(
            f'<li class="swipe"><div class="row">'
            f'<a href="/msg/{r["id"]}">{html.escape(r["subject"] or t("(无主题)"))}</a>'
            f'<div class="muted">{html.escape(t("发给 {to} · {ago}{mark}").format(to=disp(r["recipient"]), ago=ago(r["created"]), mark=mark(r)))}</div></div>'
            + self.swipe_acts(u, r["id"], "/sent") + '</li>'
            for r in rows) or ("<li class='muted'>" + html.escape(t("还没发过邮件")) + "</li>")
        body = (f'<p class="muted">{html.escape(t("列表可向左滑：归档 / 删除"))}</p>'
                f'<ul class="msg">{items}</ul>')
        return self.send(layout(t("已发送"), body, u))

    def page_compose(self, to="", subject="", body_text="", error="", draft_id=0):
        u = self.me()
        if not u:
            return self.see_other("/login")
        L = json.dumps({"nopgp": t("收件人没有 PGP 公钥，无法加密发送"),
                        "nopeer": t("对方节点未在联邦节点中登记，无法获取其公钥"),
                        "unreach": t("无法连接对方节点获取公钥，请稍后重试"),
                        "fail": t("PGP 加密失败: ")}, ensure_ascii=False)
        body = ('<form method="post" action="/send" enctype="multipart/form-data">'
                f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                f'<input type="hidden" name="did" value="{int(draft_id or 0)}">'
                f'<input type="text" name="to" placeholder="{html.escape(t("收件人，如 someone@{domain} 或对方洋葱地址").format(domain=DOMAIN))}" '
                f'value="{html.escape(to)}" autocapitalize="off" autocorrect="off">'
                f'<input type="text" name="s" placeholder="{html.escape(t("主题"))}" value="{html.escape(subject)}">'
                f'<textarea name="b" placeholder="{html.escape(t("正文"))}">{html.escape(body_text)}</textarea>'
                f'<p class="muted">{html.escape(t("附件（最多 10 个，单个 ≤10MB；支持 jpg/png/gif/pdf/txt/zip/docx/xlsx）"))}</p>'
                '<input type="file" name="f" multiple>'
                '<input type="hidden" name="enc" value="0">'
                f'<p><label><input type="checkbox" id="pgp-enc"> {html.escape(t("使用收件人 OpenPGP 公钥加密"))}</label></p>'
                f'<p><button type="submit" name="act" value="send">{html.escape(t("发送"))}</button> '
                f'<button type="submit" name="act" value="draft" class="ghost">{html.escape(t("保存草稿"))}</button></p></form>'
                '<script src="/static/openpgp.min.js"></script><script>'
                '(function(){const L=' + L + ';const f=document.querySelector(\'form[action="/send"]\');if(!f)return;'
                'f.addEventListener("submit",async function(ev){const chk=document.getElementById("pgp-enc");'
                'if(!chk||!chk.checked||f.dataset.done==="1")return;ev.preventDefault();'
                'const to=f.querySelector(\'[name="to"]\').value.trim().toLowerCase();'
                'const b=f.querySelector(\'[name="b"]\');const e=f.querySelector(\'[name="enc"]\');'
                'try{const r=await fetch("/pgp/key/"+encodeURIComponent(to));'
                'if(!r.ok){let m=L.nopgp;try{const j=await r.json();if(j.error==="unknown peer")m=L.nopeer;else if(j.error==="peer unreachable")m=L.unreach;}catch(_){}alert(m);return;}'
                'const j=await r.json();const pk=await openpgp.readKey({armoredKey:j.pubkey});'
                'const msg=await openpgp.createMessage({text:b.value});'
                'const armored=await openpgp.encrypt({message:msg,encryptionKeys:pk});'
                'b.value=armored;e.value="1";f.dataset.done="1";'
                'const act=document.createElement("input");act.type="hidden";act.name="act";act.value="send";f.appendChild(act);f.submit();'
                '}catch(err){alert(L.fail+err);}});})();</script>')
        if error:
            body = f'<p style="color:#ff8080">{html.escape(error)}</p>' + body
        return self.send(layout(t("写邮件"), body, u))

    def page_users(self):
        u = self.me()
        if not u:
            return self.see_other("/login")
        rows = q("SELECT name, created FROM users ORDER BY created DESC LIMIT 300")
        items = "".join(f'<li><a href="/compose?to={urllib.parse.quote(address(r["name"]))}">'
                        f'{html.escape(disp(r["name"]))}</a>'
                        f'<span class="muted"> · {html.escape(t("{ago}加入").format(ago=ago(r["created"])))}</span></li>' for r in rows)
        return self.send(layout(t("用户"), f'<ul class="msg">{items}</ul>', u))

    def _admin_form(self, u, action, fields, label, cls="", confirm=None, inputs=""):
        hidden = "".join(
            f'<input type="hidden" name="{html.escape(str(k), quote=True)}" value="{html.escape(str(v), quote=True)}">'
            for k, v in fields.items())
        cls_attr = f' class="{cls}"' if cls else ""
        onsub = f' onsubmit="return confirm(\'{js_confirm_text(confirm)}\')"' if confirm else ""
        return (f'<form method="post" action="{action}" class="inline-form"{onsub}>'
                f'<input type="hidden" name="c" value="{csrf_for(u)}">{hidden}{inputs}'
                f'<button type="submit"{cls_attr}>{html.escape(label)}</button></form>')

    def _admin_tabs(self, active):
        tabs = [("system", t("概览")), ("users", t("用户")), ("queue", t("投递队列")),
                ("federation", t("联邦节点")), ("logs", t("日志"))]
        links = ""
        for k, lbl in tabs:
            cls = ' class="on"' if k == active else ""
            links += f'<a href="/admin?tab={k}"{cls}>{html.escape(lbl)}</a>'
        return f'<nav class="tabs">{links}</nav>'

    def _admin_system(self, u):
        users_total = q("SELECT COUNT(*) n FROM users", one=True)["n"]
        users_disabled = q("SELECT COUNT(*) n FROM users WHERE status!=1", one=True)["n"]
        msg_total = q("SELECT COUNT(*) n FROM messages", one=True)["n"]
        msg_local = q("SELECT COUNT(*) n FROM messages WHERE ext=0", one=True)["n"]
        msg_ext = q("SELECT COUNT(*) n FROM messages WHERE ext=1", one=True)["n"]
        msg_delivered = q("SELECT COUNT(*) n FROM messages WHERE ext=1 AND delivered=1", one=True)["n"]
        q_pending = q("SELECT COUNT(*) n FROM messages WHERE ext=1 AND delivered=0 AND failed=0", one=True)["n"]
        q_failed = q("SELECT COUNT(*) n FROM messages WHERE ext=1 AND delivered=0 AND failed=1", one=True)["n"]
        att = q("SELECT COUNT(*) n, COALESCE(SUM(size_bytes),0) s FROM attachments", one=True)
        drafts = q("SELECT COUNT(*) n FROM drafts", one=True)["n"]
        oneshots = q("SELECT COUNT(*) n FROM oneshots", one=True)["n"]
        pgp = q("SELECT COUNT(*) n FROM pgp_keys", one=True)["n"]
        msg_bytes = q("SELECT COALESCE(SUM(size_bytes),0) s FROM messages", one=True)["s"]
        try:
            db_size = os.path.getsize(DB)
        except OSError:
            db_size = 0
        try:
            du = shutil.disk_usage(BASE)
            disk_txt = t("{free} 可用 / 共 {total}").format(free=human_bytes(du.free), total=human_bytes(du.total))
        except OSError:
            disk_txt = "-"
        ident = fed_identity()
        policy_txt = t("开放联邦") if ident["policy"] == "open" else t("白名单联邦")
        reg_open = get_setting("register_open", "1") == "1"
        welcome_on = get_setting("welcome_mail", "1") == "1"
        cards = [
            (t("用户"), t("{n} 个（禁用 {d} 个）").format(n=users_total, d=users_disabled)),
            (t("邮件"), t("{n} 封（站内 {l} / 外发 {e}）").format(n=msg_total, l=msg_local, e=msg_ext)),
            (t("外发投递"), t("已投递 {d} · 待投递 {p} · 失败 {f}").format(
                d=msg_delivered, p=q_pending, f=q_failed)),
            (t("附件"), t("{n} 个 · {size}").format(n=att["n"], size=human_bytes(att["s"]))),
            (t("草稿"), str(drafts)),
            (t("一次性"), str(oneshots)),
            (t("PGP 公钥"), str(pgp)),
            (t("邮件占用"), human_bytes(msg_bytes)),
            (t("数据库"), human_bytes(db_size)),
            (t("磁盘空间"), disk_txt),
        ]
        cards_html = "".join(
            f'<div class="stat"><span class="muted">{html.escape(lbl)}</span><b>{html.escape(val)}</b></div>'
            for lbl, val in cards)
        svc_items = []
        for label, pf in (("mail.py", "mail.pid"), ("Tor", "tor.pid"), (t("看门狗"), "watchdog.pid")):
            pid = pid_alive(pf)
            st = t("运行中（PID {pid}）").format(pid=pid) if pid else t("未运行")
            svc_items.append(f'<li><b>{html.escape(label)}</b><span class="muted"> · {html.escape(st)}</span></li>')
        pct = tor_bootstrap()
        tor_txt = t("已引导 {n}%").format(n=pct) if pct is not None else t("未知")
        try:
            with open(os.path.join(BASE, ".netmode"), encoding="utf-8") as fh:
                netmode = fh.read().strip()
        except OSError:
            netmode = ""
        if not netmode:
            netmode = os.environ.get("TOR_MODE", "") or "-"
        svc_items.append(f'<li><b>Tor bootstrap</b><span class="muted"> · {html.escape(tor_txt)}</span></li>')
        svc_items.append(f'<li><b>{html.escape(t("网络模式"))}</b><span class="muted"> · {html.escape(netmode)}</span></li>')
        info_rows = [
            (t("域名"), DOMAIN),
            (t("显示名"), NAME or DOMAIN),
            (t("洋葱地址"), ident["onion"] or t("尚未生成")),
            (t("公钥指纹"), ident["key_id"]),
            (t("节点策略"), policy_txt),
            (t("种子目录"), t("是") if FED_DIRECTORY else t("否")),
            (t("种子节点"), ", ".join(FED_SEED_NODES) or "-"),
            (t("自动上报"), t("已启用") if FED_ANNOUNCE else t("未启用")),
            (t("自动同步节点"), t("已启用") if FED_AUTO_PEERS else t("未启用")),
            (t("注册"), t("开放注册") if reg_open else t("关闭注册")),
            (t("欢迎邮件"), t("已启用") if welcome_on else t("未启用")),
        ]
        info_html = "".join(
            f'<tr><th>{html.escape(k)}</th><td>{html.escape(str(v))}</td></tr>'
            for k, v in info_rows)
        reg_form = self._admin_form(
            u, "/admin/settings",
            {"tab": "system", "action": "register_open", "value": "0" if reg_open else "1"},
            t("关闭注册") if reg_open else t("开放注册"))
        welcome_form = self._admin_form(
            u, "/admin/settings",
            {"tab": "system", "action": "welcome_mail", "value": "0" if welcome_on else "1"},
            t("关闭欢迎邮件") if welcome_on else t("开启欢迎邮件"))
        body = (f'<h2>{html.escape(t("节点信息"))}</h2>'
                f'<div class="table-wrap"><table class="admin-table">{info_html}</table></div>'
                f'<h2>{html.escape(t("统计"))}</h2><div class="stat-grid">{cards_html}</div>'
                f'<h2>{html.escape(t("服务状态"))}</h2><ul class="msg">{"".join(svc_items)}</ul>'
                f'<h2>{html.escape(t("注册设置"))}</h2>'
                f'<p class="muted">{html.escape(t("开放注册时允许任何人注册；关闭后只有管理员能创建用户。"))}</p>'
                f'<div class="admin-actions">{reg_form}</div>'
                f'<h2>{html.escape(t("注册欢迎邮件"))}</h2>'
                f'<p class="muted">{html.escape(t("注册成功后自动发送一封中英文欢迎站内信。"))}</p>'
                f'<div class="admin-actions">{welcome_form}</div>')
        return body

    def _admin_users(self, u, qtext):
        rows = q("SELECT name, created, quota_bytes, status, display_name FROM users ORDER BY created")
        if qtext:
            ql = qtext.lower()
            rows = [r for r in rows if ql in (r["name"] or "").lower()
                    or ql in (r["display_name"] or "").lower()]
        admin_set = admins()
        me_low = u.lower()
        items = []
        for r in rows:
            name = r["name"]
            nl = name.lower()
            is_admin = nl in admin_set
            disabled = int(r["status"] or 0) != 1
            badges = ""
            if is_admin:
                badges += '<span class="badge acc">' + html.escape(t("管理员")) + '</span>'
            if disabled:
                badges += '<span class="badge err">' + html.escape(t("已禁用")) + '</span>'
            if nl == me_low:
                badges += '<span class="badge">' + html.escape(t("当前账号")) + '</span>'
            dn = (r["display_name"] or "").strip()
            name_html = html.escape(name)
            if dn:
                name_html += ' <span class="muted">(' + html.escape(dn) + ')</span>'
            usage = t("已用 {used} / {quota} · {ago}").format(
                used=human_bytes(user_usage(name)), quota=human_bytes(r["quota_bytes"]),
                ago=ago(r["created"]))
            quota_input = (f'<input type="text" name="size" value="{html.escape(human_bytes(r["quota_bytes"]), quote=True)}" '
                           'inputmode="text" autocapitalize="off" spellcheck="false">')
            actions = [self._admin_form(
                u, "/admin/user",
                {"tab": "users", "action": "quota", "un": name}, t("改配额"),
                inputs=quota_input)]
            reset_form = (
                f'<details class="admin-details"><summary>{html.escape(t("重置密码"))}</summary>'
                + self._admin_form(
                    u, "/admin/user",
                    {"tab": "users", "action": "resetpw", "un": name}, t("重置密码"),
                    inputs=f'<input type="password" name="pw" placeholder="{html.escape(t("新密码（留空随机生成）"), quote=True)}">')
                + '</details>')
            if nl != me_low:
                if disabled:
                    actions.append(self._admin_form(
                        u, "/admin/user", {"tab": "users", "action": "enable", "un": name}, t("启用")))
                else:
                    actions.append(self._admin_form(
                        u, "/admin/user", {"tab": "users", "action": "disable", "un": name}, t("禁用")))
            actions.append(self._admin_form(
                u, "/admin/user", {"tab": "users", "action": "recovery", "un": name},
                t("生成恢复码"), confirm=t("确认生成新的恢复码？旧恢复码会立即作废。")))
            if nl != me_low:
                if is_admin:
                    actions.append(self._admin_form(
                        u, "/admin/user", {"tab": "users", "action": "admin_remove", "un": name},
                        t("取消管理员"), confirm=t("确认取消该用户的管理员权限？")))
                else:
                    actions.append(self._admin_form(
                        u, "/admin/user", {"tab": "users", "action": "admin_add", "un": name},
                        t("设为管理员")))
                actions.append(self._admin_form(
                    u, "/admin/user",
                    {"tab": "users", "action": "delete", "un": name, "confirm": "1"},
                    t("删除用户"), cls="danger",
                    confirm=t("确认删除该用户？其邮件、附件、草稿和密钥都会被删除。")))
            items.append(
                f'<li><div><b>{name_html}</b> {badges}</div>'
                f'<div class="muted">{html.escape(usage)}</div>'
                f'<div class="admin-actions">{"".join(actions)}</div>'
                f'<div>{reset_form}</div></li>')
        if items:
            users_html = f'<ul class="msg">{"".join(items)}</ul>'
        else:
            users_html = '<ul class="msg"><li class="muted">' + html.escape(t("没有匹配的用户")) + '</li></ul>'
        search = ('<form method="get" action="/admin" class="admin-search">'
                  '<input type="hidden" name="tab" value="users">'
                  f'<input type="text" name="q" value="{html.escape(qtext, quote=True)}" '
                  f'placeholder="{html.escape(t("搜索用户名或显示名"), quote=True)}">'
                  f'<button type="submit">{html.escape(t("搜索"))}</button></form>')
        create_form = (
            f'<details class="admin-details"><summary>{html.escape(t("创建用户"))}</summary>'
            '<form method="post" action="/admin/user" class="admin-form">'
            f'<input type="hidden" name="c" value="{csrf_for(u)}">'
            '<input type="hidden" name="tab" value="users">'
            '<input type="hidden" name="action" value="create">'
            f'<input type="text" name="un" placeholder="{html.escape(t("用户名"), quote=True)}" required>'
            f'<input type="password" name="pw" placeholder="{html.escape(t("初始密码（留空随机生成）"), quote=True)}">'
            f'<input type="text" name="size" placeholder="{html.escape(t("配额（默认 200MB）"), quote=True)}">'
            f'<button type="submit">{html.escape(t("创建"))}</button></form></details>')
        return (f'<p class="muted">{html.escape(t("共 {n} 个用户").format(n=len(rows)))}</p>'
                + search + create_form + users_html)

    def _admin_queue(self, u):
        rows = q("SELECT id, sender, recipient, subject, created, attempts, failed, next_try_at, last_err "
                 "FROM messages WHERE ext=1 AND delivered=0 ORDER BY created DESC LIMIT 200")
        total = q("SELECT COUNT(*) n FROM messages WHERE ext=1 AND delivered=0", one=True)["n"]
        failed_n = q("SELECT COUNT(*) n FROM messages WHERE ext=1 AND delivered=0 AND failed=1", one=True)["n"]
        top = (f'<p class="muted">{html.escape(t("共 {n} 封待投递或失败").format(n=total))}</p>'
               '<div class="admin-actions">'
               + self._admin_form(u, "/admin/queue", {"tab": "queue", "action": "retry_all"}, t("全部重试"))
               + (self._admin_form(
                   u, "/admin/queue",
                   {"tab": "queue", "action": "delete_failed", "confirm": "1"},
                   t("删除失败邮件"), cls="danger", confirm=t("确认删除全部失败邮件？"))
                  if failed_n else "")
               + '</div>')
        items = []
        for r in rows:
            state = t(" · 失败") if r["failed"] else t(" · 待投递")
            line = (f'<b>#{r["id"]}</b> <span>{html.escape(r["subject"] or t("(无主题)"))}</span>'
                    f'<div class="muted">{html.escape(t("发件人：{s} → 收件人：{r}").format(s=disp(r["sender"]), r=disp(r["recipient"])))}'
                    f'{html.escape(state)} · {html.escape(t("尝试 {n} 次").format(n=r["attempts"]))} · {ago(r["created"])}</div>')
            if r["next_try_at"]:
                line += (f'<div class="muted">{html.escape(t("下次重试：{ts}").format(ts=time.strftime("%Y-%m-%d %H:%M", time.localtime(r["next_try_at"]))))}</div>')
            if r["last_err"]:
                line += f'<div class="muted">{html.escape(t("上次错误：{err}").format(err=r["last_err"]))}</div>'
            acts = (self._admin_form(u, "/admin/queue", {"tab": "queue", "action": "retry", "id": r["id"]}, t("重试"))
                    + self._admin_form(
                        u, "/admin/queue",
                        {"tab": "queue", "action": "delete", "id": r["id"], "confirm": "1"},
                        t("删除"), cls="danger", confirm=t("确认删除该待投递邮件？")))
            items.append(f'<li>{line}<div class="admin-actions">{acts}</div></li>')
        if items:
            items_html = f'<ul class="msg">{"".join(items)}</ul>'
        else:
            items_html = '<ul class="msg"><li class="muted">' + html.escape(t("没有待投递或失败的邮件")) + '</li></ul>'
        return '<h2>' + html.escape(t("投递队列")) + '</h2>' + top + items_html

    def _admin_federation(self, u):
        ident = fed_identity()
        peers = load_peers()
        policy_txt = t("开放联邦") if ident["policy"] == "open" else t("白名单联邦")
        info_rows = [
            (t("洋葱地址"), ident["onion"] or t("尚未生成")),
            (t("域名"), DOMAIN),
            (t("显示名"), NAME or DOMAIN),
            (t("公钥指纹"), ident["key_id"]),
            (t("节点策略"), policy_txt),
            (t("种子目录"), t("是") if FED_DIRECTORY else t("否")),
            (t("种子节点"), ", ".join(FED_SEED_NODES) or "-"),
            (t("自动上报"), t("已启用") if FED_ANNOUNCE else t("未启用")),
            (t("自动同步节点"), t("已启用") if FED_AUTO_PEERS else t("未启用")),
        ]
        info_html = "".join(
            f'<tr><th>{html.escape(k)}</th><td>{html.escape(str(v))}</td></tr>'
            for k, v in info_rows)
        policy_form = (
            '<form method="post" action="/admin/policy" class="admin-actions">'
            f'<input type="hidden" name="c" value="{csrf_for(u)}">'
            '<input type="hidden" name="tab" value="federation">'
            '<select name="policy">'
            f'<option value="open"{" selected" if ident["policy"] == "open" else ""}>{html.escape(t("开放联邦"))}</option>'
            f'<option value="allowlist"{" selected" if ident["policy"] == "allowlist" else ""}>{html.escape(t("白名单联邦"))}</option>'
            '</select>'
            f'<button type="submit">{html.escape(t("保存策略"))}</button></form>')
        fed_actions = (
            self._admin_form(u, "/admin/announce", {"tab": "federation"}, t("立即上报"))
            + self._admin_form(u, "/admin/sync_peers", {"tab": "federation"}, t("同步节点")))
        peer_items = []
        for p in peers:
            bits = [t("域名：{domain} · 节点：{onion}").format(
                domain=p.get("domain", ""), onion=p.get("onion", ""))]
            if p.get("key_id"):
                bits.append(t("公钥指纹：{kid}").format(kid=p["key_id"]))
            if p.get("smtp_port"):
                bits.append(t("SMTP 端口：{p}").format(p=p["smtp_port"]))
            bits.append(t("正常") if p.get("status") == "ok" else t("当前不可达"))
            if p.get("verified_at"):
                bits.append(t("校验时间：{ts}").format(
                    ts=time.strftime("%Y-%m-%d %H:%M", time.localtime(p["verified_at"]))))
            rm = self._admin_form(
                u, "/admin/peer",
                {"tab": "federation", "action": "remove", "onion": p.get("onion", "")},
                t("移除"), cls="danger", confirm=t("确认移除该节点？"))
            peer_items.append(
                f'<li><b>{html.escape(p.get("name", ""))}</b>'
                f'<div class="muted">{html.escape(" · ".join(bits))}</div>'
                f'<div class="admin-actions">{rm}</div></li>')
        if peer_items:
            peers_html = f'<ul class="msg">{"".join(peer_items)}</ul>'
        else:
            peers_html = '<ul class="msg"><li class="muted">' + html.escape(t("还没有登记节点")) + '</li></ul>'
        add_form = (
            f'<details class="admin-details"><summary>{html.escape(t("登记节点"))}</summary>'
            '<form method="post" action="/admin/peer" class="admin-form">'
            f'<input type="hidden" name="c" value="{csrf_for(u)}">'
            '<input type="hidden" name="tab" value="federation">'
            '<input type="hidden" name="action" value="add">'
            f'<input type="text" name="name" placeholder="{html.escape(t("节点名称（可选）"), quote=True)}">'
            f'<input type="text" name="domain" placeholder="{html.escape(t("邮件域，如 onionpost2"), quote=True)}" required>'
            f'<input type="text" name="onion" placeholder="{html.escape(t("节点洋葱主机名，以 .onion 结尾"), quote=True)}" required>'
            f'<button type="submit">{html.escape(t("登记节点"))}</button></form></details>')
        if FED_DIRECTORY:
            reg_rows = q("SELECT * FROM fed_registry ORDER BY verified_at DESC LIMIT 500")
            reg_items = []
            for r in reg_rows:
                bits = [t("域名：{domain} · 节点：{onion}").format(domain=r["domain"], onion=r["onion"])]
                if r["key_id"]:
                    bits.append(t("公钥指纹：{kid}").format(kid=r["key_id"]))
                bits.append(t("状态：{s}").format(s=t("正常") if r["status"] == "ok" else t("当前不可达")))
                if r["verified_at"]:
                    bits.append(t("校验时间：{ts}").format(
                        ts=time.strftime("%Y-%m-%d %H:%M", time.localtime(r["verified_at"]))))
                rm = self._admin_form(
                    u, "/admin/registry",
                    {"tab": "federation", "action": "remove", "onion": r["onion"]},
                    t("移除"), cls="danger", confirm=t("确认从种子目录移除该节点？"))
                reg_items.append(
                    f'<li><b>{html.escape(r["name"] or r["domain"])}</b>'
                    f'<div class="muted">{html.escape(" · ".join(bits))}</div>'
                    f'<div class="admin-actions">{rm}</div></li>')
            if reg_items:
                reg_list = f'<ul class="msg">{"".join(reg_items)}</ul>'
            else:
                reg_list = '<ul class="msg"><li class="muted">' + html.escape(t("目录中还没有登记节点")) + '</li></ul>'
            registry_html = (
                f'<h2>{html.escape(t("种子目录登记"))}</h2>'
                f'<p class="muted">{html.escape(t("本节点是公共种子目录节点，已登记节点：{n}").format(n=len(reg_rows)))}</p>'
                + reg_list)
        else:
            registry_html = (f'<h2>{html.escape(t("种子目录登记"))}</h2>'
                             f'<p class="muted">{html.escape(t("本节点不是公共种子目录节点"))}</p>')
        return (f'<h2>{html.escape(t("节点信息"))}</h2>'
                f'<div class="table-wrap"><table class="admin-table">{info_html}</table></div>'
                f'<h2>{html.escape(t("节点策略"))}</h2><div class="admin-actions">{policy_form}</div>'
                f'<h2>{html.escape(t("联邦操作"))}</h2><div class="admin-actions">{fed_actions}</div>'
                f'<h2>{html.escape(t("联邦节点"))}</h2>{peers_html}{add_form}'
                + registry_html)

    def _admin_logs(self, u, logname):
        logname = logname if logname in ADMIN_LOGS else "mail.log"
        links = []
        for name in ADMIN_LOGS:
            path = os.path.join(BASE, name)
            try:
                sz = human_bytes(os.path.getsize(path))
            except OSError:
                sz = "-"
            active = ' class="on"' if name == logname else ""
            links.append(
                f'<a href="/admin?tab=logs&amp;f={urllib.parse.quote(name)}"{active}>{html.escape(name)}</a>'
                f' <span class="muted">({html.escape(sz)})</span>')
        path = admin_log_path(logname)
        text, size = tail_text(path) if path else (None, 0)
        if text is None:
            content = f'<p class="muted">{html.escape(t("日志文件不存在"))}</p>'
        else:
            try:
                mtime = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(path)))
            except OSError:
                mtime = "-"
            content = (
                f'<p class="muted">{html.escape(t("大小：{size} · 修改时间：{t} · 最近 {n} 行").format(size=human_bytes(size), t=mtime, n=200))} '
                f'<a href="/admin?tab=logs&amp;f={urllib.parse.quote(logname)}">{html.escape(t("刷新"))}</a></p>'
                f'<pre class="log">{html.escape(text)}</pre>')
        return ('<h2>' + html.escape(t("日志文件")) + '</h2>'
                '<div class="log-links">' + " ".join(links) + '</div>' + content)

    def page_admin(self, msg="", tab="system", q="", log="", extra="", err=False):
        u = self.me()
        if not u:
            return self.see_other("/login")
        if u.lower() not in admins():
            return self.send(layout("404", "<p class='muted'>" + t("未找到") + "</p>", u), 404)
        if tab not in ("system", "users", "queue", "federation", "logs"):
            tab = "system"
        if tab == "system":
            content = self._admin_system(u)
        elif tab == "users":
            content = self._admin_users(u, q)
        elif tab == "queue":
            content = self._admin_queue(u)
        elif tab == "federation":
            content = self._admin_federation(u)
        else:
            content = self._admin_logs(u, log)
        msg_html = ""
        if msg:
            color = "#ff8080" if err else "var(--acc)"
            msg_html = f'<p style="color:{color}">{html.escape(msg)}</p>'
        body = msg_html + extra + self._admin_tabs(tab) + content
        return self.send(layout(t("管理"), body, u))

    def page_home(self):
        esc = html.escape
        zh = get_lang() == "zh"
        html_lang = "zh-CN" if zh else "en"
        alt_lang = "English" if zh else "中文"
        lang_link = "/lang/%s?next=/" % ("en" if zh else "zh")
        doc = f'''<!doctype html>
<html lang="{html_lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(t("洋葱驿站 — 匿名邮箱"))}</title>
  <meta name="description" content="{esc(t("无需手机号和真实邮箱的匿名邮箱，通过 Tor 网络访问。"))}">
  <meta name="theme-color" content="#070a12">
  <link rel="icon" type="image/png" href="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAAAXklEQVR42mNg5xL6P5CYYcg5oO7TbLx41AHDzwGELKTUQUPXAf/PuKDg4eMAYoOWWAcQctDQcQC3liQKRncAuvyoA0YdMOqAUQeMOmD4OYBaePA7YLRNOOqAEdc7BgD6GO+KN+ovJQAAAABJRU5ErkJggg==">
  <style>
{_HOME_CSS}
  </style>
</head>
<body>
  <a class="skip" href="#main">{esc(t("跳到主要内容"))}</a>
  <header class="top">
    <div class="wrap top-in">
      <a class="brand" href="/" aria-label="{esc(t("洋葱驿站"))}">
        <span class="brand-mark" aria-hidden="true"></span>
        <span class="brand-text">
          <strong>{esc(t("洋葱驿站"))}</strong>
          <small>{esc(t("匿名邮箱"))}</small>
        </span>
      </a>
      <nav class="top-nav" aria-label="{esc(t("顶部导航"))}">
        <a class="top-link" href="/site/">{esc(t("自己搭一座邮局"))}<span aria-hidden="true">→</span></a>
        <a class="lang" href="{esc(lang_link)}" aria-label="{esc(t("切换语言"))}">{esc(alt_lang)}</a>
      </nav>
    </div>
  </header>
  <main id="main">
    <section class="hero">
      <div class="wrap hero-grid">
        <div class="hero-copy">
          <p class="eyebrow"><span class="dot"></span>{esc(t("Tor 匿名邮箱 · 无需手机号"))}</p>
          <h1>{esc(t("一个简单、私密的"))}<span class="accent">{esc(t("匿名邮箱"))}</span></h1>
          <p class="lede">{esc(t("洋葱驿站是一个运行在 Tor 网络上的匿名邮箱。无需手机号、真实邮箱或个人信息，注册一个用户名，就可以开始收发邮件。"))}</p>
          <div class="actions">
            <a class="btn primary" href="/register">{esc(t("注册账号"))}</a>
            <a class="btn ghost" href="/login">{esc(t("登录邮箱"))}</a>
          </div>
          <p class="fine">{esc(t("仅需用户名和密码 · 无需手机号或真实邮箱"))}</p>
        </div>
        <aside class="card" aria-label="{esc(t("隐私特性"))}">
          <div class="card-head">
            <span class="badge" aria-hidden="true"><span class="ic ic-lock"></span></span>
            <div>
              <strong>{esc(t("你的隐私，从注册开始"))}</strong>
              <span>{esc(t("只收集运行邮箱所必需的信息"))}</span>
            </div>
          </div>
          <ul class="checks">
            <li>{esc(t("不需要手机号或真实邮箱"))}</li>
            <li>{esc(t("不显示广告，不加载追踪脚本"))}</li>
            <li>{esc(t("通过 Tor 隐藏服务访问"))}</li>
            <li>{esc(t("可选 OpenPGP 端到端加密"))}</li>
          </ul>
          <div class="card-foot">{esc(t("邮箱数据保存在当前节点上"))}</div>
        </aside>
      </div>
    </section>

    <section class="section section-alt">
      <div class="wrap">
        <div class="sec-head">
          <p class="eyebrow">{esc(t("为什么选择洋葱驿站"))}</p>
          <h2>{esc(t("简单、私密、属于你的邮箱"))}</h2>
        </div>
        <div class="grid3">
          <article class="feat">
            <span class="ico" aria-hidden="true"><span class="ic ic-user"></span></span>
            <h3>{esc(t("匿名注册"))}</h3>
            <p>{esc(t("只需要一个用户名和密码，不需要手机号、邮箱地址或真实姓名。"))}</p>
          </article>
          <article class="feat">
            <span class="ico" aria-hidden="true"><span class="ic ic-shield"></span></span>
            <h3>{esc(t("隐私优先"))}</h3>
            <p>{esc(t("通过 Tor 隐藏服务访问，不暴露你的真实 IP；页面不包含广告和追踪脚本。"))}</p>
          </article>
          <article class="feat">
            <span class="ico" aria-hidden="true"><span class="ic ic-mail"></span></span>
            <h3>{esc(t("联邦互通"))}</h3>
            <p>{esc(t("可以和其他洋葱驿站节点上的用户互相收发邮件，也可通过标准邮件客户端使用。"))}</p>
          </article>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="wrap">
        <div class="sec-head">
          <p class="eyebrow">{esc(t("如何开始"))}</p>
          <h2>{esc(t("三步开始使用"))}</h2>
        </div>
        <ol class="grid3 steps-list">
          <li class="step">
            <span class="num">1</span>
            <h3>{esc(t("注册账号"))}</h3>
            <p>{esc(t("设置用户名和密码，保存好系统生成的恢复码。"))}</p>
          </li>
          <li class="step">
            <span class="num">2</span>
            <h3>{esc(t("登录邮箱"))}</h3>
            <p>{esc(t("使用用户名和密码登录，进入你的匿名收件箱。"))}</p>
          </li>
          <li class="step">
            <span class="num">3</span>
            <h3>{esc(t("开始通信"))}</h3>
            <p>{esc(t("写邮件、添加附件，与朋友或其他节点用户保持联系。"))}</p>
          </li>
        </ol>
      </div>
    </section>

    <section class="selfhost">
      <div class="wrap selfhost-in">
        <div>
          <p class="eyebrow">{esc(t("开源 · 可自建"))}</p>
          <h2>{esc(t("这座邮局，你也可以拥有"))}</h2>
          <p>{esc(t("洋葱驿站是开源项目。只要系统是 Linux 或 Unix（任意 Linux 发行版、macOS 等），就能搭一座自己的匿名邮局，不需要公网 IP。"))}</p>
        </div>
        <a class="btn amber" href="/site/">{esc(t("查看自建教程"))}<span aria-hidden="true">→</span></a>
      </div>
    </section>

    <section class="notice-wrap">
      <div class="wrap">
        <div class="notice">
          <span class="notice-mark" aria-hidden="true">!</span>
          <div>
            <h2>{esc(t("使用前请了解"))}</h2>
            <p>{esc(t("请务必保存好恢复码：忘记密码时，需要通过恢复码重置。不要在普通浏览器中直接打开 .onion 地址，请使用 Tor Browser。"))}</p>
          </div>
        </div>
      </div>
    </section>

    <section class="cta">
      <div class="wrap cta-in">
        <div>
          <h2>{esc(t("准备好拥有一个匿名邮箱了吗？"))}</h2>
          <p>{esc(t("注册只需要一个用户名和密码。"))}</p>
        </div>
        <div class="actions">
          <a class="btn primary" href="/register">{esc(t("注册账号"))}</a>
          <a class="btn ghost" href="/login">{esc(t("登录邮箱"))}</a>
        </div>
      </div>
    </section>
  </main>
  <footer class="foot">
    <div class="wrap foot-in">
      <span>{esc(t("洋葱驿站 · 匿名邮箱"))}</span>
      <nav aria-label="{esc(t("页脚导航"))}">
        <a href="/login">{esc(t("登录"))}</a>
        <a href="/register">{esc(t("注册"))}</a>
        <a href="/site/">{esc(t("了解项目，自建自己的邮局"))}</a>
      </nav>
    </div>
  </footer>
</body>
</html>'''
        return self.send(doc.encode("utf-8"))

    def page_site(self, rel, root=False):
        rel = urllib.parse.unquote(rel or "").strip("/")
        if not rel:
            rel = "index.html"
        if rel == "nodes.json" and FED_DIRECTORY:
            data = {"protocol": "onionpost-federation", "version": FED_VERSION,
                    "kind": "directory", "seed": onion_host(), "updated": time.time(),
                    "nodes": fed_directory_nodes()}
            return self.send(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"),
                             ctype="application/json; charset=utf-8")
        if rel not in SITE_FILES:
            return self.send(layout("404", "<p class='muted'>" + t("未找到") + "</p>"), 404)
        path = os.path.join(SITE_DIR, rel)
        if not os.path.exists(path) and rel == "nodes.json":
            path = os.path.join(BASE, "nodes.json")
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError:
            return self.send(layout("404", "<p class='muted'>" + t("未找到") + "</p>"), 404)
        if rel in ("index.html", "index_en.html"):
            text = data.decode("utf-8")
            text = text.replace(" data-onion-auth hidden", " data-onion-auth")
            text = _inject_site_nodes(text, "en" if rel == "index_en.html" else "zh")
            data = text.encode("utf-8")
        if root:
            data = data.replace(b'href="styles.css"', b'href="/site/styles.css"')
            data = data.replace(b'src="app.js"', b'src="/site/app.js"')
            data = data.replace(b'href="nodes.json"', b'href="/site/nodes.json"')
        ctypes = {"index.html": "text/html; charset=utf-8",
                  "styles.css": "text/css; charset=utf-8",
                  "app.js": "application/javascript; charset=utf-8",
                  "nodes.json": "application/json; charset=utf-8"}
        return self.send(data, ctype=ctypes.get(rel, "application/octet-stream"))

    def page_static(self, name):
        name = os.path.basename(name)
        types = {"openpgp.min.js": "application/javascript; charset=utf-8",
                 "app.js": "application/javascript; charset=utf-8",
                 "app.css": "text/css; charset=utf-8"}
        if name not in types:
            return self.send(b"not found", 404)
        try:
            data = open(os.path.join(STATIC_DIR, name), "rb").read()
        except OSError:
            return self.send(b"not found", 404)
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if name in ("app.css", "app.js") and qs.get("v"):
            # 带版本号：可长期缓存
            cache = "public, max-age=2592000, immutable"
        else:
            cache = "public, max-age=604800"
        self.send_response(200)
        self.send_header("Content-Type", types[name])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(data)

    def page_pgp(self):
        u = self.me()
        if not u:
            return self.see_other("/login")
        row = q("SELECT pubkey, updated FROM pgp_keys WHERE user=?", (u,), one=True)
        status = (t("已发布公钥（更新于 {t}）").format(t=time.strftime("%Y-%m-%d %H:%M", time.localtime(row["updated"])))
                  if row else t("尚未发布公钥"))
        pub = row["pubkey"] if row else ""
        form = ('<p class="muted">' + html.escape(t("PGP 状态：")) + html.escape(status) + '</p>'
                f'<p class="muted">{html.escape(t("私钥只保存在你的浏览器 localStorage 中（由口令加密），不会上传到服务器；服务器只保存公钥。"))}</p>'
                f'<p class="muted">{html.escape(t("浏览器 PGP 由本节点提供 JavaScript：节点被入侵、页面被注入脚本或浏览器被控制时，私钥和明文可能泄露。高敏感场景请使用外部 PGP 客户端并在本地保存私钥。"))}</p>'
                '<form method="post" action="/pgp">'
                f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                f'<textarea name="pubkey" placeholder="{html.escape(t("粘贴 ASCII-armored PGP 公钥"))}">{html.escape(pub)}</textarea>'
                f'<button type="submit">{html.escape(t("保存公钥"))}</button></form>'
                f'<p><button type="button" id="genkey" class="ghost">{html.escape(t("在浏览器生成 OpenPGP 密钥对"))}</button></p>'
                '<p><span id="pgp-msg" class="muted"></span></p>'
                f'<p class="muted">{html.escape(t("本地私钥备份："))}</p>'
                f'<p><button type="button" id="expriv" class="ghost">{html.escape(t("导出私钥"))}</button> '
                '<input type="file" id="privfile" accept=".asc,.txt">'
                f'<button type="button" id="impriv" class="ghost">{html.escape(t("导入私钥到浏览器"))}</button></p>')
        L = json.dumps({
            "lib": t("OpenPGP 库未加载，请刷新页面后重试"),
            "pass": t("设置 PGP 私钥口令（用于保护本地私钥）"),
            "needpass": t("必须设置口令"),
            "gen": t("正在生成密钥，请稍候…"),
            "pubfail": t("公钥发布失败 HTTP "),
            "ok": t("密钥已生成并发布公钥"),
            "fail": t("生成失败: "),
            "nokey": t("没有找到本地私钥"),
            "pick": t("请选择私钥文件"),
            "imported": t("私钥已导入浏览器"),
            "badkey": t("私钥格式错误: "),
        }, ensure_ascii=False)
        script = ('<script src="/static/openpgp.min.js"></script><script>'
                  f'const PGU={json.dumps(u)};const PGA={json.dumps(address(u))};const PGC={json.dumps(csrf_for(u))};const L={L};'
                  'const mst=(t)=>{const e=document.getElementById("pgp-msg");if(e)e.textContent=t;};'
                  'document.getElementById("genkey").onclick=async()=>{'
                  'if(!window.openpgp){alert(L.lib);return;}'
                  'const pass=prompt(L.pass);if(pass===null)return;'
                  'if(!pass){alert(L.needpass);return;}'
                  'try{mst(L.gen);'
                  'const kp=await window.openpgp.generateKey({type:"ecc",curve:"curve25519",userIDs:[{name:PGU}],passphrase:pass,format:"armored"});'
                  'localStorage.setItem("pgp_priv_"+PGU,kp.privateKey);'
                  'const r=await fetch("/pgp",{method:"POST",headers:{"Content-Type":"application/x-www-form-urlencoded"},body:new URLSearchParams({c:PGC,pubkey:kp.publicKey})});'
                  'if(!r.ok){mst(L.pubfail+r.status);alert(L.pubfail+r.status);return;}'
                  'mst(L.ok);alert(L.ok);location.reload();'
                  '}catch(e){mst(L.fail+e);alert(L.fail+e);}};'
                  'document.getElementById("expriv").onclick=()=>{const k=localStorage.getItem("pgp_priv_"+PGU);if(!k){alert(L.nokey);return;}const b=new Blob([k],{type:"application/pgp-keys"});const a=document.createElement("a");a.href=URL.createObjectURL(b);a.download="onionpost-"+PGU+"-private.asc";a.click();};'
                  'document.getElementById("impriv").onclick=()=>{const f=document.getElementById("privfile").files[0];if(!f){alert(L.pick);return;}const fr=new FileReader();fr.onload=async()=>{try{await openpgp.readPrivateKey({armoredKey:fr.result});localStorage.setItem("pgp_priv_"+PGU,fr.result);alert(L.imported);}catch(e){alert(L.badkey+e);}};fr.readAsText(f);};'
                  '</script>')
        return self.send(layout(t("PGP 密钥"), form + script, u))

    def post_pgp(self, d):
        u = self.me()
        if not u:
            return self.see_other("/login")
        pub = self.val(d, "pubkey").strip()
        if "BEGIN PGP PUBLIC KEY BLOCK" not in pub:
            return self.send(layout(t("PGP 密钥"), f"<p style='color:#ff8080'>{html.escape(t('不是有效的 ASCII-armored PGP 公钥'))}</p><p><a href='/pgp'>{html.escape(t('返回'))}</a></p>", u), 400)
        q("INSERT OR REPLACE INTO pgp_keys(user, pubkey, updated) VALUES(?,?,?)",
          (u, pub, time.time()))
        return self.see_other("/pgp")

    def page_pubkey(self, raw):
        if not self.me():
            return self.send(b'{"error":"login required"}', 401, ctype="application/json; charset=utf-8")
        addr = urllib.parse.unquote(raw).strip().lower()
        name, _, dom = addr.partition("@")
        name, dom = name.strip(), dom.strip()
        if not name:
            return self.send(b'{"error":"bad address"}', 400, ctype="application/json; charset=utf-8")
        if dom and dom not in domains():
            peer = fed_peer_by_domain(dom)
            if not peer or not peer.get("onion"):
                return self.send(b'{"error":"unknown peer"}', 404, ctype="application/json; charset=utf-8")
            onion = peer["onion"]
            ck = (name, onion)
            cached = _PGP_CACHE.get(ck)
            if cached and time.time() - cached[1] < _PGP_CACHE_TTL:
                pub = cached[0]
            else:
                try:
                    pub = fed_pgp_fetch(onion, name)
                except Exception as e:
                    print(f"[pgp] fetch {name}@{dom} from {onion} failed: {e}", flush=True)
                    return self.send(b'{"error":"peer unreachable"}', 502, ctype="application/json; charset=utf-8")
                if pub:
                    _PGP_CACHE[ck] = (pub, time.time())
            if not pub:
                return self.send(b'{"error":"no key"}', 404, ctype="application/json; charset=utf-8")
            return self.send(json.dumps({"user": name, "domain": dom, "pubkey": pub}).encode("utf-8"),
                             ctype="application/json; charset=utf-8")
        row = q("SELECT pubkey FROM pgp_keys WHERE user=?", (name,), one=True)
        if not row:
            return self.send(b'{"error":"no key"}', 404, ctype="application/json; charset=utf-8")
        return self.send(json.dumps({"user": name, "pubkey": row["pubkey"]}).encode("utf-8"),
                         ctype="application/json; charset=utf-8")

    def page_recovery(self):
        u = self.me()
        if not u:
            return self.see_other("/login")
        row = q("SELECT recovery_codes FROM users WHERE name=?", (u,), one=True)
        try:
            n = len(json.loads((row["recovery_codes"] if row else "") or "[]"))
        except Exception:
            n = 0
        body = (f'<p class="muted">{html.escape(t("当前保存的可用恢复码：{n} 个。恢复码用于忘记密码时重设密码，每个只能使用一次；生成新恢复码会作废旧恢复码。").format(n=n))}</p>'
                '<form method="post" action="/recovery">'
                f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                f'<button type="submit">{html.escape(t("生成新的 8 个恢复码"))}</button></form>')
        return self.send(layout(t("恢复码"), body, u))

    def page_reset(self, error=""):
        body = ('<form method="post" action="/reset">'
                f'<input type="text" name="u" placeholder="{html.escape(t("用户名"))}" autocapitalize="off" required>'
                f'<input type="text" name="code" placeholder="{html.escape(t("恢复码，如 ABCD-EFGH-IJKL-MNOP"))}" autocapitalize="characters" required>'
                f'<input type="password" name="new" placeholder="{html.escape(t("新密码（至少 8 位）"))}" required>'
                f'<button type="submit">{html.escape(t("重置密码"))}</button></form>'
                f'<p class="muted">{html.escape(t("没有恢复码？无法找回：匿名邮箱无手机号/备用邮箱。"))}</p>')
        if error:
            body = f'<p style="color:#ff8080">{html.escape(error)}</p>' + body
        return self.send(layout(t("重置密码"), body))

    def page_passwd(self, error=""):
        u = self.me()
        if not u:
            return self.see_other("/login")
        body = ('<form method="post" action="/passwd">'
                f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                f'<input type="password" name="old" placeholder="{html.escape(t("当前密码"))}" required>'
                f'<input type="password" name="new" placeholder="{html.escape(t("新密码（至少 8 位）"))}" required>'
                f'<button type="submit">{html.escape(t("修改"))}</button></form>')
        if error:
            body = f'<p style="color:#ff8080">{html.escape(error)}</p>' + body
        return self.send(layout(t("改密码"), body, u))

    def page_drafts(self):
        u = self.me()
        if not u:
            return self.see_other("/login")
        rows = q("SELECT id, recipient, subject, updated FROM drafts WHERE owner=? "
                 "ORDER BY updated DESC LIMIT 100", (u,))
        items = "".join(
            f'<li class="swipe"><div class="row">'
            f'<a href="/compose?draft={r["id"]}">{html.escape(r["subject"] or t("(无主题)"))}</a>'
            f'<div class="muted">{html.escape(t("草稿 · {to} · {ago}").format(to=r["recipient"] or t("未填收件人"), ago=ago(r["updated"])))}'
            '</div></div>'
            + self.swipe_acts(u, r["id"], None,
                              [("/delete_draft", t("删除"), "act del")]) + '</li>'
            for r in rows) or ("<li class='muted'>" + html.escape(t("没有草稿")) + "</li>")
        body = (f'<p class="muted">{html.escape(t("列表可向左滑：删除"))}</p>'
                f'<ul class="msg">{items}</ul>')
        return self.send(layout(t("草稿"), body, u))

    def page_trash(self, page=0):
        u = self.me()
        if not u:
            return self.see_other("/login")
        page = max(0, page)
        per = 30
        where = ("WHERE (recipient=? AND del_r=1 AND purge_r=0) "
                 "OR (sender=? AND del_s=1 AND purge_s=0)")
        rows = q("SELECT id, sender, recipient, subject, created FROM messages "
                 + where + " ORDER BY created DESC LIMIT ? OFFSET ?",
                 (u, u, per + 1, page * per))
        more = len(rows) > per
        rows = rows[:per]
        total = q("SELECT COUNT(*) n FROM messages " + where, (u, u), one=True)["n"]
        back = f"/trash/{page}" if page else "/trash"
        items = "".join(
            f'<li class="swipe"><div class="row">'
            f'<a href="/msg/{r["id"]}">{html.escape(r["subject"] or t("(无主题)"))}</a>'
            f'<div class="muted">{html.escape(disp(r["sender"]))} \u2192 {html.escape(disp(r["recipient"]))}'
            f' \u00b7 {ago(r["created"])}</div></div>'
            + self.swipe_acts(u, r["id"], back,
                              [("/restore", t("恢复"), "act"),
                               ("/purge", t("彻底删除"), "act del")]) + '</li>'
            for r in rows) or ("<li class='muted'>" + html.escape(t("垃圾箱是空的")) + "</li>")
        nav = ""
        if page > 0:
            nav += (f'<a href="/trash">{html.escape(t("上一页"))}</a> ' if page == 1
                    else f'<a href="/trash/{page - 1}">{html.escape(t("上一页"))}</a> ')
        if more:
            nav += f'<a href="/trash/{page + 1}">{html.escape(t("下一页"))}</a>'
        clear = ('' if not total else
                 '<form method="post" action="/trash_clear" class="bulk" '
                 "onsubmit=\"return confirm('" + html.escape(t("彻底删除垃圾箱里的全部邮件？此操作不可恢复"), quote=True).replace("'", "\\'") + "')\">"
                 f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                 f'<button class="ghost del" type="submit">{html.escape(t("清空垃圾箱"))}</button></form>')
        body = (f'<p class="muted">{html.escape(t("共 {n} 封 · 列表可向左滑：恢复 / 彻底删除").format(n=total))}</p>' + clear +
                f'<ul class="msg">{items}</ul>'
                + (f'<p class="muted">{nav}</p>' if nav else ''))
        return self.send(layout(t("垃圾箱"), body, u))

    def page_oneshot(self):
        u = self.me()
        if not u:
            return self.see_other("/login")
        body = (f'<p class="muted">{html.escape(t("创建一次性便签或文件：接收方打开链接一次后，内容立即删除；不论是否打开，过期后自动删除。文件最大 100MB，文字最多 100000 字。"))}</p>'
                '<form method="post" action="/oneshot" enctype="multipart/form-data">'
                f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                f'<textarea name="text" placeholder="{html.escape(t("要发送的一次性文字（可选）"))}"></textarea>'
                '<input type="file" name="f">'
                f'<p><label>{html.escape(t("有效期："))}<select name="hours">'
                f'<option value="1">{html.escape(t("1 小时"))}</option><option value="24" selected>{html.escape(t("24 小时"))}</option>'
                f'<option value="72">{html.escape(t("3 天"))}</option></select></label></p>'
                f'<button type="submit">{html.escape(t("创建一次性链接"))}</button></form>')
        return self.send(layout(t("一次性便签/文件"), body, u))

    def post_oneshot(self, d):
        u = self.me()
        if not u:
            return self.see_other("/login")
        files = getattr(self, "_files", [])
        text = self.val(d, "text")
        try:
            hours = max(1.0, min(168.0, float(self.val(d, "hours") or 24)))
        except ValueError:
            hours = 24.0
        if files:
            _field, fname, mime, payload = files[0]
            if len(payload) > MAX_ONESHOT_FILE:
                return self.send(layout(t("一次性便签/文件"), "<p class='muted'>" + html.escape(t("文件超过 100MB 限制")) + f"</p><p><a href='/oneshot'>{html.escape(t('返回'))}</a></p>", u), 413)
            kind, content = "file", None
            filename = os.path.basename(fname.replace("\\", "/"))[-100:]
        elif text.strip():
            if len(text) > MAX_ONESHOT_TEXT:
                return self.send(layout(t("一次性便签/文件"), "<p class='muted'>" + html.escape(t("文字内容过长")) + f"</p><p><a href='/oneshot'>{html.escape(t('返回'))}</a></p>", u), 413)
            kind, content, filename, mime = "note", text.encode("utf-8"), "", "text/plain"
        else:
            return self.send(layout(t("一次性便签/文件"), "<p class='muted'>" + html.escape(t("请填写文字或选择文件")) + f"</p><p><a href='/oneshot'>{html.escape(t('返回'))}</a></p>", u), 400)
        token = secrets.token_urlsafe(24)
        exp = time.time() + hours * 3600
        stored_name = ""
        if kind == "file":
            stored_name = token + ".bin"
            with open(os.path.join(ONESHOT_DIR, stored_name), "wb") as fh:
                fh.write(files[0][3])
        q_ins("INSERT INTO oneshots(token, owner, kind, filename, mime, content, stored_name, expires, created) "
              "VALUES(?,?,?,?,?,?,?,?,?)", (token, u, kind, filename, mime, content, stored_name, exp, time.time()))
        link = f"http://{onion_host()}/s/{token}" if onion_host() else f"/s/{token}"
        body = (f'<p class="muted">{html.escape(t("创建成功，访问一次后自动销毁（有效期至 {t}）。").format(t=time.strftime("%Y-%m-%d %H:%M", time.localtime(exp))))}</p>'
                f'<p><code>{html.escape(link)}</code></p><p><a href="/oneshot">{html.escape(t("再建一个"))}</a></p>')
        return self.send(layout(t("一次性链接已创建"), body, u))

    def page_oneshot_view(self, token):
        row = q("SELECT * FROM oneshots WHERE token=?", (token.strip(),), one=True)
        if not row or row["expires"] < time.time():
            if row:
                if row["stored_name"]:
                    try:
                        os.remove(os.path.join(ONESHOT_DIR, os.path.basename(row["stored_name"])))
                    except OSError:
                        pass
                q("DELETE FROM oneshots WHERE id=?", (row["id"],))
            return self.send(layout(t("链接失效"), "<p class='muted'>" + html.escape(t("链接不存在或已过期")) + "</p>"), 404)
        q("DELETE FROM oneshots WHERE id=?", (row["id"],))
        if row["kind"] == "file":
            data = row["content"] or b""
            if row["stored_name"]:
                try:
                    fp = os.path.join(ONESHOT_DIR, os.path.basename(row["stored_name"]))
                    data = open(fp, "rb").read()
                    os.remove(fp)
                except OSError:
                    data = b""
            return self.send_download(data, row["filename"] or "file.bin",
                                      row["mime"] or "application/octet-stream")
        text = (row["content"] or b"").decode("utf-8", "replace")
        body = (f'<p class="muted">{html.escape(t("此一次性便签查看后已自动删除。"))}</p>'
                f'<pre>{html.escape(text)}</pre>')
        return self.send(layout(t("一次性便签"), body))

    def page_peers(self):
        u = self.me()
        if not u:
            return self.see_other("/login")
        peers = load_peers()
        ident = fed_identity()

        def _peer_line(p):
            bits = [t("域名：{domain} · 节点：{onion}").format(domain=p.get("domain", ""),
                                                             onion=p.get("onion", ""))]
            if p.get("key_id"):
                bits.append(t("公钥指纹：{kid}").format(kid=p["key_id"]))
            if p.get("verified_at"):
                bits.append(t("校验时间：{ts}").format(
                    ts=time.strftime("%Y-%m-%d %H:%M", time.localtime(p["verified_at"]))))
            if p.get("status") == "unreachable":
                bits.append(t("当前不可达"))
            return " · ".join(bits)

        items = "".join(
            f'<li><b>{html.escape(p.get("name", ""))}</b>'
            f'<div class="muted">{html.escape(_peer_line(p))}</div></li>' for p in peers) or ("<li class='muted'>" + html.escape(t("还没有登记节点")) + "</li>")
        policy_txt = t("开放联邦") if ident["policy"] == "open" else t("白名单联邦")
        extra = ""
        if FED_DIRECTORY:
            cnt = q("SELECT COUNT(*) n FROM fed_registry", one=True)["n"]
            extra += ('<p class="muted">' + html.escape(t("本节点是公共种子目录节点，已登记节点：{n}").format(n=cnt)) +
                      ' <a href="/federation/nodes">/federation/nodes</a></p>')
        if FED_SEED_NODES:
            extra += ('<p class="muted">' + html.escape(t("种子目录节点：{s} · 自动上报：{a} · 自动同步节点：{b}").format(
                s=", ".join(FED_SEED_NODES),
                a=t("已启用") if FED_ANNOUNCE else t("未启用"),
                b=t("已启用") if FED_AUTO_PEERS else t("未启用"))) + '</p>')
        body = ('<p class="muted">' + html.escape(t("本地节点洋葱地址：")) + '<code>' + html.escape(onion_host() or t("尚未生成")) +
                '</code>　<a href="/directory.json">directory.json</a> · '
                '<a href="/.well-known/onionpost.json">.well-known/onionpost.json</a></p>'
                f'<p class="muted">{html.escape(t("节点策略：{p}").format(p=policy_txt))}'
                f' · {html.escape(t("本节点公钥指纹："))}<code>{html.escape(ident["key_id"])}</code></p>'
                + extra +
                f'<ul class="msg">{items}</ul>'
                '<form method="post" action="/peers">'
                f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                f'<input type="text" name="name" placeholder="{html.escape(t("节点名称（可选）"))}">'
                f'<input type="text" name="domain" placeholder="{html.escape(t("邮件域，如 onionpost2"))}" required>'
                f'<input type="text" name="onion" placeholder="{html.escape(t("节点洋葱主机名，以 .onion 结尾"))}" required>'
                f'<button type="submit">{html.escape(t("登记节点"))}</button></form>')
        return self.send(layout(t("联邦节点"), body, u))

    def post_peers(self, d):
        u = self.me()
        if not u:
            return self.see_other("/login")
        try:
            register_peer(self.val(d, "name"), self.val(d, "domain"), self.val(d, "onion"))
        except ValueError as e:
            return self.send(layout(t("联邦节点"), f"<p style='color:#ff8080'>{html.escape(str(e))}</p><p><a href='/peers'>{html.escape(t('返回'))}</a></p>", u), 400)
        return self.see_other("/peers")

    def page_federation_json(self):
        data = fed_identity()
        return self.send(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"),
                         ctype="application/json; charset=utf-8")

    def page_fed_nodes(self):
        if not FED_DIRECTORY:
            return self.send(b'{"error":"directory disabled"}', 404,
                             ctype="application/json; charset=utf-8")
        data = {"protocol": "onionpost-federation", "version": FED_VERSION,
                "kind": "directory", "seed": onion_host(), "updated": time.time(),
                "nodes": fed_directory_nodes()}
        return self.send(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"),
                         ctype="application/json; charset=utf-8")

    def post_fed_unannounce(self, doc):
        onion = (doc.get("onion") or "").strip().lower()
        domain = (doc.get("domain") or "").strip().lower()
        key_id = (doc.get("key_id") or "").strip()
        sig_raw = (doc.get("sig") or "").strip()
        try:
            ts = int(doc.get("ts") or 0)
        except Exception:
            ts = 0
        if not _ONION_RE.match(onion) or not domain or not key_id or not sig_raw:
            return self.send(b'{"error":"invalid node info"}', 400,
                             ctype="application/json; charset=utf-8")
        if onion == onion_host().lower():
            return self.send(json.dumps({"ok": True, "seed": True, "removed": False}).encode("utf-8"),
                             200, ctype="application/json; charset=utf-8")
        if abs(time.time() - ts) > 600:
            return self.send(b'{"error":"stale request"}', 400,
                             ctype="application/json; charset=utf-8")
        row = q("SELECT * FROM fed_registry WHERE onion=?", (onion,), one=True)
        if not row:
            return self.send(json.dumps({"ok": True, "removed": False}).encode("utf-8"),
                             200, ctype="application/json; charset=utf-8")
        if row["domain"] != domain or row["key_id"] != key_id:
            return self.send(b'{"error":"node info mismatch"}', 400,
                             ctype="application/json; charset=utf-8")
        try:
            pub = base64.b64decode(row["fed_key"])
            sig = base64.b64decode(sig_raw)
        except Exception:
            return self.send(b'{"error":"bad signature"}', 400,
                             ctype="application/json; charset=utf-8")
        data = fed_unannounce_canonical(onion, domain, key_id, ts)
        if not fedcrypto.verify(pub, data, sig):
            return self.send(b'{"error":"bad signature"}', 403,
                             ctype="application/json; charset=utf-8")
        q("DELETE FROM fed_registry WHERE onion=?", (onion,))
        with _FED_ANNOUNCE_LOCK:
            _FED_ANNOUNCE_LAST.pop(onion, None)
        print(f"[fed] registry removed: {row['name'] or domain} {domain} {onion}", flush=True)
        return self.send(json.dumps({"ok": True, "removed": True, "onion": onion}).encode("utf-8"),
                         200, ctype="application/json; charset=utf-8")

    def post_fed_announce(self):
        if not FED_DIRECTORY:
            return self.send(b'{"error":"directory disabled"}', 404,
                             ctype="application/json; charset=utf-8")
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except Exception:
            n = 0
        raw = self.rfile.read(min(n, 65536)) if n > 0 else b""
        try:
            doc = json.loads(raw.decode("utf-8"))
        except Exception:
            doc = None
        if not isinstance(doc, dict):
            return self.send(b'{"error":"invalid json"}', 400,
                             ctype="application/json; charset=utf-8")
        if doc.get("action") == "remove":
            return self.post_fed_unannounce(doc)
        onion = (doc.get("onion") or "").strip().lower()
        domain = (doc.get("domain") or "").strip().lower()
        if not _ONION_RE.match(onion) or not domain or "@" in domain or " " in domain:
            return self.send(b'{"error":"invalid node info"}', 400,
                             ctype="application/json; charset=utf-8")
        if onion == onion_host().lower():
            return self.send(json.dumps({"ok": True, "seed": True}).encode("utf-8"), 200,
                             ctype="application/json; charset=utf-8")
        is_exception = onion in FED_DOMAIN_EXCEPTIONS
        same = q("SELECT 1 FROM fed_registry WHERE onion=? AND domain=?", (onion, domain), one=True)
        if domain == DOMAIN.strip().lower() and not same and not is_exception:
            return self.send(json.dumps({"error": "domain is reserved by seed; choose a unique domain"}).encode("utf-8"), 409,
                             ctype="application/json; charset=utf-8")
        dup = q("SELECT onion FROM fed_registry WHERE domain=? AND onion<>?", (domain, onion), one=True)
        if dup and not same and not is_exception:
            return self.send(json.dumps({"error": "domain already registered by another node; choose a unique domain"}).encode("utf-8"), 409,
                             ctype="application/json; charset=utf-8")
        now = time.time()
        with _FED_ANNOUNCE_LOCK:
            if now - _FED_ANNOUNCE_LAST.get(onion, 0) < 60:
                return self.send(b'{"error":"too frequent"}', 429,
                                 ctype="application/json; charset=utf-8")
            _FED_ANNOUNCE_LAST[onion] = now
        existing = q("SELECT 1 FROM fed_registry WHERE onion=?", (onion,), one=True)
        if not existing:
            cnt = q("SELECT COUNT(*) n FROM fed_registry", one=True)["n"]
            if cnt >= FED_REGISTRY_MAX:
                return self.send(b'{"error":"registry full"}', 507,
                                 ctype="application/json; charset=utf-8")
        try:
            pdoc = fed_fetch_discovery(onion)
            info = fed_validate_doc(pdoc, onion, domain)
        except Exception as e:
            print(f"[fed] announce rejected {onion} ({domain}): {e}", flush=True)
            return self.send(json.dumps({"error": "verification failed: " + str(e)[:120]},
                                        ensure_ascii=False).encode("utf-8"),
                             400, ctype="application/json; charset=utf-8")
        name = (pdoc.get("name") or doc.get("name") or info["domain"] or onion)[:60]
        if existing:
            q("UPDATE fed_registry SET domain=?, name=?, fed_key=?, key_id=?, smtp_port=?, "
              "policy=?, verified_at=?, checked_at=?, status='ok' WHERE onion=?",
              (info["domain"], name, info["fed_key"], info["key_id"], info["smtp_port"],
               info["policy"], now, now, onion))
        else:
            q("INSERT INTO fed_registry(onion, domain, name, fed_key, key_id, smtp_port, "
              "policy, first_seen, verified_at, checked_at, status) "
              "VALUES(?,?,?,?,?,?,?,?,?,?,'ok')",
              (onion, info["domain"], name, info["fed_key"], info["key_id"], info["smtp_port"],
               info["policy"], now, now, now))
        print(f"[fed] registry updated: {name} {info['domain']} {onion}", flush=True)
        return self.send(json.dumps({"ok": True, "node": {"name": name, "domain": info["domain"],
                                                          "onion": onion, "key_id": info["key_id"]}},
                                    ensure_ascii=False).encode("utf-8"),
                         200, ctype="application/json; charset=utf-8")

    def page_fed_pgp_key(self, raw):
        name = urllib.parse.unquote(raw).strip().lower().split("@")[0]
        row = q("SELECT pubkey FROM pgp_keys WHERE user=?", (name,), one=True) if name else None
        if not row:
            return self.send(b'{"error":"no key"}', 404, ctype="application/json; charset=utf-8")
        return self.send(json.dumps({"user": name, "pubkey": row["pubkey"]}).encode("utf-8"),
                         ctype="application/json; charset=utf-8")

    def page_directory_json(self):
        data = {"local": {"name": DOMAIN, "domain": DOMAIN, "onion": onion_host()},
                "federation": fed_identity(),
                "peers": load_peers()}
        return self.send(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"),
                         ctype="application/json; charset=utf-8")

    def page_import(self):
        u = self.me()
        if not u:
            return self.see_other("/login")
        body = (f'<p class="muted">{html.escape(t("上传通过 /export 导出的 ZIP，可导入邮件、草稿和附件。重复导入同一个压缩包会产生重复邮件。"))}</p>'
                '<form method="post" action="/import" enctype="multipart/form-data">'
                f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                '<input type="file" name="fzip" accept=".zip" required>'
                f'<button type="submit">{html.escape(t("开始导入"))}</button></form>')
        return self.send(layout(t("导入数据"), body, u))

    def post_import(self, d):
        u = self.me()
        if not u:
            return self.see_other("/login")
        files = getattr(self, "_files", [])
        if not files:
            return self.send(layout(t("导入失败"), "<p class='muted'>" + html.escape(t("没有收到 ZIP 文件")) + f"</p><p><a href='/import'>{html.escape(t('返回'))}</a></p>", u), 400)
        payload = files[0][3]
        if len(payload) > 100 * 1024 * 1024:
            return self.send(layout(t("导入失败"), "<p class='muted'>" + html.escape(t("ZIP 过大")) + f"</p><p><a href='/import'>{html.escape(t('返回'))}</a></p>", u), 413)
        try:
            z = zipfile.ZipFile(io.BytesIO(payload))
            msgs = json.loads(z.read("messages.json").decode("utf-8"))
            drafts = (json.loads(z.read("drafts.json").decode("utf-8"))
                      if "drafts.json" in z.namelist() else [])
        except Exception as e:
            return self.send(layout(t("导入失败"), f"<p class='muted'>{html.escape(str(e))}</p><p><a href='/import'>{html.escape(t('返回'))}</a></p>", u), 400)
        imported, att_count = 0, 0
        for m in msgs:
            if not isinstance(m, dict):
                continue
            oldid = str(m.get("id"))
            sender = str(m.get("sender") or u)[:80]
            recipient = str(m.get("recipient") or u)[:80]
            subj = str(m.get("subject") or "")[:MAX_SUBJ]
            body_text = str(m.get("body") or "")[:MAX_BODY]
            size = message_size(subj, body_text)
            created = float(m.get("created") or time.time())
            newid = q_ins("INSERT INTO messages(sender, recipient, subject, body, created, read, "
                          "del_s, del_r, ext, delivered, attempts, last_err, size_bytes, failed, "
                          "next_try_at, star_r, star_s, arch_r, arch_s, purge_r, purge_s, enc) "
                          "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (sender, recipient, subj, body_text, created,
                           int(m.get("read") or 0), int(m.get("del_s") or 0), int(m.get("del_r") or 0),
                           0, 1, 0, "", size, 0, 0,
                           int(m.get("star_r") or 0), int(m.get("star_s") or 0),
                           int(m.get("arch_r") or 0), int(m.get("arch_s") or 0),
                           0, 0, int(m.get("enc") or 0)))
            imported += 1
            att_total = 0
            for name in z.namelist():
                if not name.startswith(f"attachments/{oldid}_"):
                    continue
                data = z.read(name)
                fname = os.path.basename(name[len(f"attachments/{oldid}_"):])[-100:] or "file.bin"
                msgdir = os.path.join(ATTACH_DIR, str(newid))
                os.makedirs(msgdir, exist_ok=True)
                stored = secrets.token_hex(16) + ".bin"
                with open(os.path.join(msgdir, stored), "wb") as fh:
                    fh.write(data)
                q_ins("INSERT INTO attachments(message_id, filename, stored_name, mime, "
                      "size_bytes, sha256, created) VALUES(?,?,?,?,?,?,?)",
                      (newid, fname, stored, "application/octet-stream", len(data),
                       hashlib.sha256(data).hexdigest(), time.time()))
                att_total += len(data)
                att_count += 1
            if att_total:
                q("UPDATE messages SET size_bytes=size_bytes+? WHERE id=?", (att_total, newid))
        for dr in drafts:
            if not isinstance(dr, dict):
                continue
            q_ins("INSERT INTO drafts(owner, recipient, subject, body, created, updated) "
                  "VALUES(?,?,?,?,?,?)",
                  (u, str(dr.get("recipient") or "")[:120], str(dr.get("subject") or "")[:MAX_SUBJ],
                   str(dr.get("body") or "")[:MAX_BODY],
                   float(dr.get("created") or time.time()),
                   float(dr.get("updated") or time.time())))
        body = (f'<p class="muted">{html.escape(t("导入完成：{m} 封邮件，{a} 个附件，{d} 个草稿。").format(m=imported, a=att_count, d=len(drafts)))}</p>'
                f'<p><a href="/inbox">{html.escape(t("返回收件箱"))}</a></p>')
        return self.send(layout(t("导入结果"), body, u))

    def page_export(self):
        u = self.me()
        if not u:
            return self.see_other("/login")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            rows = q("SELECT * FROM messages WHERE recipient=? OR sender=? ORDER BY id", (u, u))
            items = []
            for r in rows:
                item = {k: r[k] for k in r.keys()}
                items.append(item)
                for a in q("SELECT * FROM attachments WHERE message_id=?", (r["id"],)):
                    fp = os.path.join(ATTACH_DIR, str(r["id"]), os.path.basename(a["stored_name"]))
                    if os.path.exists(fp):
                        z.write(fp, f"attachments/{r['id']}_{a['filename']}")
            z.writestr("messages.json", json.dumps(items, ensure_ascii=False, indent=2, default=str))
            drafts = q("SELECT * FROM drafts WHERE owner=?", (u,))
            z.writestr("drafts.json", json.dumps([{k: d[k] for k in d.keys()} for d in drafts],
                                                   ensure_ascii=False, indent=2, default=str))
            z.writestr("profile.json", json.dumps({
                "name": u, "address": address(u), "onion": onion_host(),
                "exported": time.strftime("%Y-%m-%d %H:%M:%S"),
            }, ensure_ascii=False, indent=2))
        return self.send_download(buf.getvalue(), f"onionpost-{u}.zip", "application/zip")

    def page_search(self, qtext="", page=0):
        u = self.me()
        if not u:
            return self.see_other("/login")
        qtext = (qtext or "").strip()
        page = max(0, page)
        per = 30
        form = ('<form method="get" action="/search">'
                f'<input type="text" name="q" value="{html.escape(qtext)}" placeholder="{html.escape(t("搜索主题、发件人或正文"))}">'
                f'<button type="submit">{html.escape(t("搜索"))}</button></form>')
        items = ""
        if qtext:
            like = f"%{qtext}%"
            where = ("WHERE ((recipient=? AND del_r=0 AND arch_r=0) "
                     "OR (sender=? AND del_s=0)) "
                     "AND (subject LIKE ? OR sender LIKE ? OR recipient LIKE ? "
                     "OR body LIKE ?)")
            args = (u, u, like, like, like, like)
            rows = q("SELECT id, sender, recipient, subject, created FROM messages "
                     + where + " ORDER BY created DESC LIMIT ? OFFSET ?",
                     args + (per + 1, page * per))
            more = len(rows) > per
            rows = rows[:per]
            total = q("SELECT COUNT(*) n FROM messages " + where, args,
                      one=True)["n"]
            items = "".join(
                f'<li><a href="/msg/{r["id"]}">{html.escape(r["subject"] or t("(无主题)"))}</a>'
                f'<div class="muted">{html.escape(disp(r["sender"]))} \u2192 '
                f'{html.escape(disp(r["recipient"]))} \u00b7 {ago(r["created"])}</div></li>'
                for r in rows) or ("<li class='muted'>" + html.escape(t("没有匹配的邮件")) + "</li>")
            e = urllib.parse.quote(qtext)
            count = f'<p class="muted">{html.escape(t("共 {n} 封匹配 · 每页 {per} 封").format(n=total, per=per))}</p>'
            nav = ""
            if page > 0:
                nav += (f'<a href="/search?q={e}">{html.escape(t("上一页"))}</a> ' if page == 1
                        else f'<a href="/search?q={e}&amp;p={page - 1}">{html.escape(t("上一页"))}</a> ')
            if more:
                nav += f'<a href="/search?q={e}&amp;p={page + 1}">{html.escape(t("下一页"))}</a>'
            if nav:
                nav = f'<p class="muted">{nav}</p>'
        body = form + ((count + f'<ul class="msg">{items}</ul>' + nav)
                       if qtext else '')
        return self.send(layout(t("搜索"), body, u))

    def page_archive(self, page=0):
        u = self.me()
        if not u:
            return self.see_other("/login")
        page = max(0, page)
        per = 30
        where = ("WHERE (recipient=? AND del_r=0 AND arch_r=1) "
                 "OR (sender=? AND del_s=0 AND arch_s=1)")
        rows = q("SELECT id, sender, recipient, subject, created FROM messages "
                 + where + " ORDER BY created DESC LIMIT ? OFFSET ?",
                 (u, u, per + 1, page * per))
        more = len(rows) > per
        rows = rows[:per]
        total = q("SELECT COUNT(*) n FROM messages " + where, (u, u), one=True)["n"]
        back = f"/archive/{page}" if page else "/archive"
        items = "".join(
            f'<li class="swipe"><div class="row">'
            f'<a href="/msg/{r["id"]}">{html.escape(r["subject"] or t("(无主题)"))}</a>'
            f'<div class="muted">{html.escape(disp(r["sender"]))} \u2192 '
            f'{html.escape(disp(r["recipient"]))} \u00b7 {ago(r["created"])}</div></div>'
            + self.swipe_acts(u, r["id"], back,
                              [("/archive", t("取消归档"), "act"),
                               ("/delete", t("删除"), "act del")]) + '</li>'
            for r in rows) or ("<li class='muted'>" + html.escape(t("没有归档邮件")) + "</li>")
        nav = ""
        if page > 0:
            nav += (f'<a href="/archive">{html.escape(t("上一页"))}</a> ' if page == 1
                    else f'<a href="/archive/{page - 1}">{html.escape(t("上一页"))}</a> ')
        if more:
            nav += f'<a href="/archive/{page + 1}">{html.escape(t("下一页"))}</a>'
        clear = ('' if not total else
                 '<form method="post" action="/archive_clear" class="bulk" '
                 "onsubmit=\"return confirm('" + html.escape(t("全部取消归档？邮件会回到收件箱"), quote=True).replace("'", "\\'") + "')\">"
                 f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                 f'<button class="ghost" type="submit">{html.escape(t("全部取消归档"))}</button></form>')
        body = (f'<p class="muted">{html.escape(t("共 {n} 封归档邮件 · 列表可向左滑：取消归档 / 删除").format(n=total))}</p>' + clear +
                f'<ul class="msg">{items}</ul>'
                + (f'<p class="muted">{nav}</p>' if nav else ''))
        return self.send(layout(t("归档"), body, u))

    def page_starred(self, page=0):
        u = self.me()
        if not u:
            return self.see_other("/login")
        per = 30
        page = max(0, page)
        rows = q("SELECT id, sender, recipient, subject, created FROM messages "
                 "WHERE (recipient=? AND del_r=0 AND star_r=1) "
                 "OR (sender=? AND del_s=0 AND star_s=1) "
                 "ORDER BY created DESC LIMIT ? OFFSET ?",
                 (u, u, per + 1, page * per))
        more = len(rows) > per
        rows = rows[:per]
        total = q("SELECT COUNT(*) n FROM messages "
                  "WHERE (recipient=? AND del_r=0 AND star_r=1) "
                  "OR (sender=? AND del_s=0 AND star_s=1)", (u, u), one=True)["n"]
        back = f"/starred/{page}" if page else "/starred"
        items = "".join(
            f'<li class="swipe"><div class="row">'
            f'<a href="/msg/{r["id"]}">{html.escape(r["subject"] or t("(无主题)"))}'
            + px("star", "pxi pxi-in") + '</a>'
            f'<div class="muted">{html.escape(disp(r["sender"]))} \u2192 '
            f'{html.escape(disp(r["recipient"]))} \u00b7 {ago(r["created"])}</div></div>'
            + self.swipe_acts(u, r["id"], back,
                              [("/star", t("取消星标"), "act"),
                               ("/delete", t("删除"), "act del")]) + '</li>'
            for r in rows) or ("<li class='muted'>" + html.escape(t("没有加星标的邮件")) + "</li>")
        nav = ""
        if page > 0:
            nav += (f'<a href="/starred">{html.escape(t("上一页"))}</a> ' if page == 1
                    else f'<a href="/starred/{page - 1}">{html.escape(t("上一页"))}</a> ')
        if more:
            nav += f'<a href="/starred/{page + 1}">{html.escape(t("下一页"))}</a>'
        clear = ('' if not total else
                 '<form method="post" action="/star_clear" class="bulk" '
                 "onsubmit=\"return confirm('" + html.escape(t("清空全部星标？"), quote=True).replace("'", "\\'") + "')\">"
                 f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                 f'<button class="ghost" type="submit">{html.escape(t("清空星标"))}</button></form>')
        body = (f'<p class="muted">{html.escape(t("共 {n} 封星标邮件 · 列表可向左滑：取消星标 / 删除").format(n=total))}</p>' + clear +
                f'<ul class="msg">{items}</ul>'
                + (f'<p class="muted">{nav}</p>' if nav else ''))
        return self.send(layout(t("星标"), body, u))

    def page_attach(self, raw_id):
        u = self.me()
        if not u:
            return self.see_other("/login")
        aid = int(re.sub(r"\D", "", raw_id) or 0)
        a = q("SELECT * FROM attachments WHERE id=?", (aid,), one=True)
        if not a:
            return self.send(layout("404", "<p class='muted'>" + html.escape(t("附件不存在")) + "</p>", u), 404)
        m = q("SELECT sender, recipient FROM messages WHERE id=?", (a["message_id"],), one=True)
        if not m or u not in (m["sender"], m["recipient"]):
            return self.send(layout("404", "<p class='muted'>" + html.escape(t("附件不存在")) + "</p>", u), 404)
        fp = os.path.join(ATTACH_DIR, str(a["message_id"]), os.path.basename(a["stored_name"]))
        try:
            data = open(fp, "rb").read()
        except OSError:
            return self.send(layout("404", "<p class='muted'>" + html.escape(t("文件缺失")) + "</p>", u), 404)
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Disposition",
                         "attachment; filename*=UTF-8''" + urllib.parse.quote(a["filename"]))
        self.end_headers()
        self.wfile.write(data)

    def page_msg(self, raw_id):
        u = self.me()
        if not u:
            return self.see_other("/login")
        mid = int(re.sub(r"\D", "", raw_id) or 0)
        row = q("SELECT * FROM messages WHERE id=?", (mid,), one=True)
        if not row or u not in (row["recipient"], row["sender"]):
            return self.send(layout("404", "<p class='muted'>" + html.escape(t("邮件不存在")) + "</p>", u), 404)
        if (u == row["recipient"] and row["purge_r"]) or (u == row["sender"] and row["purge_s"]):
            return self.send(layout("404", "<p class='muted'>" + html.escape(t("邮件不存在")) + "</p>", u), 404)
        if u == row["recipient"] and not row["read"]:
            q("UPDATE messages SET read=1 WHERE id=?", (mid,))
        state = ""
        if row["ext"]:
            if row["delivered"]:
                state = '<p class="muted">' + html.escape(t("状态：已投递到对方中继")) + '</p>'
            elif row["failed"]:
                state = (f'<p class="muted">{html.escape(t("状态：投递失败（{err}）").format(err=row["last_err"]))}'
                         '<form method="post" action="/retry" style="display:inline">'
                         f'<input type="hidden" name="id" value="{mid}">'
                         f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                         f'<button class="ghost" type="submit">{html.escape(t("重试投递"))}</button></form></p>')
            else:
                last = t("，上次：{err}").format(err=row["last_err"]) if row["last_err"] else ''
                state = (f'<p class="muted">{html.escape(t("状态：等待投递（尝试 {n} 次{last}）").format(n=row["attempts"], last=last))}</p>')
        if row["fed_verified"]:
            state = '<p class="muted">' + html.escape(
                t("联邦验签通过：{origin}").format(origin=row["fed_origin"])) + '</p>' + state
        elif row["ext"] == 0 and "@" in (row["sender"] or ""):
            sdom = (row["sender"].rpartition("@")[2] or "").lower()
            if sdom and sdom not in domains():
                state = '<p class="muted">' + html.escape(t("外部来源（未验签）")) + '</p>' + state
        atts = q("SELECT id, filename, size_bytes FROM attachments WHERE message_id=? ORDER BY id", (mid,))
        att_html = ""
        if atts:
            att_html = '<p class="muted">' + html.escape(t("附件：")) + "　".join(
                f'<a href="/att/{a["id"]}">{html.escape(a["filename"])} ({human_bytes(a["size_bytes"])})</a>'
                for a in atts) + '</p>'
        is_rcpt = (u == row["recipient"])
        star_col, arch_col = ("star_r", "arch_r") if is_rcpt else ("star_s", "arch_s")
        starred, archived = row[star_col], row[arch_col]
        actions = ('<form method="post" action="/star" style="display:inline">'
                   f'<input type="hidden" name="id" value="{mid}">'
                   f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                   f'<button class="ghost" type="submit">{html.escape(t("取消星标") if starred else t("加星标"))}</button></form> '
                   '<form method="post" action="/archive" style="display:inline">'
                   f'<input type="hidden" name="id" value="{mid}">'
                   f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                   f'<button class="ghost" type="submit">{html.escape(t("取消归档") if archived else t("归档"))}</button></form> ')
        subj_html = ('<div class="subjrow"><h2 style="font-size:16px">%s</h2>'
                     '<form method="post" action="/star" class="starf">'
                     f'<input type="hidden" name="id" value="{mid}">'
                     f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                     '<button class="ghost star%s" type="submit" aria-label="%s">%s</button>'
                     '</form></div>'
                     % (html.escape(row["subject"] or t("(无主题)")),
                        " on" if starred else "",
                        html.escape(t("取消星标") if starred else t("加星标")),
                        px("star" if starred else "star_e")))
        body = (f'<p class="muted">{html.escape(t("发件人 {s} → 收件人 {r} · {ago}").format(s=disp(row["sender"]), r=disp(row["recipient"]), ago=ago(row["created"])))}</p>' + state + subj_html +
                f'<pre id="msg-body" data-enc="{row["enc"]}" data-user="{html.escape(u)}">'
                f'{html.escape(row["body"])}</pre>' + att_html +
                '<div class="msgacts">' + actions +
                '<form method="post" action="/delete" style="display:inline">'
                f'<input type="hidden" name="id" value="{mid}">'
                f'<input type="hidden" name="c" value="{csrf_for(u)}">'
                f'<button class="ghost" type="submit">{html.escape(t("删除"))}</button></form> '
                f'<a href="/compose?re={mid}">{html.escape(t("回复"))}</a> '
                f'<a href="/compose?fwd={mid}">{html.escape(t("转发"))}</a></div>')
        bar = ('<div class="msgactions">'
               f'<a href="/compose?re={mid}">{html.escape(t("回复"))}</a>'
               f'<a href="/compose?fwd={mid}">{html.escape(t("转发"))}</a>'
               '<form method="post" action="/archive">'
               f'<input type="hidden" name="id" value="{mid}">'
               f'<input type="hidden" name="c" value="{csrf_for(u)}">'
               f'<button type="submit">{html.escape(t("取消归档") if archived else t("归档"))}</button></form>'
               '<form method="post" action="/delete">'
               f'<input type="hidden" name="id" value="{mid}">'
               f'<input type="hidden" name="c" value="{csrf_for(u)}">'
               f'<button class="del" type="submit">{html.escape(t("删除"))}</button></form>'
               '</div>')
        script = ""
        if row["enc"]:
            L = json.dumps({"nokey": t("[PGP 加密邮件] 请先在 PGP 页面生成或导入私钥"),
                            "pass": t("输入 PGP 私钥口令"),
                            "fail": t("[PGP 解密失败] ")}, ensure_ascii=False)
            script = ('<script src="/static/openpgp.min.js"></script><script>'
                      '(async function(){const L=' + L + ';const el=document.getElementById("msg-body");if(!el)return;'
                      'const priv=localStorage.getItem("pgp_priv_"+el.dataset.user);'
                      'if(!priv){el.textContent=L.nokey;return;}'
                      'try{let key=await openpgp.readPrivateKey({armoredKey:priv});'
                      'if(key.isDecrypted&&!key.isDecrypted()){const p=prompt(L.pass);if(p===null)return;'
                      'key=await openpgp.decryptKey({privateKey:key,passphrase:p});}'
                      'const msg=await openpgp.readMessage({armoredMessage:el.textContent});'
                      'const res=await openpgp.decrypt({message:msg,decryptionKeys:key,format:"utf8"});'
                      'el.textContent=res.data;}catch(err){el.textContent=L.fail+err;}})();</script>')
        return self.send(layout(t("邮件详情"), body + script + bar, u, bodycls="reading"))

    def post_admin(self, route, d):
        u = self.me()
        if not u:
            return self.see_other("/login")
        if u.lower() not in admins():
            return self.send(layout("403", "<p class='muted'>" + html.escape(t("无权操作")) + "</p>", u), 403)
        tab = self.val(d, "tab")
        if tab not in ("system", "users", "queue", "federation", "logs"):
            if route in ("/admin/quota", "/admin/user"):
                tab = "users"
            elif route == "/admin/queue":
                tab = "queue"
            elif route in ("/admin/peer", "/admin/registry", "/admin/policy",
                           "/admin/announce", "/admin/sync_peers"):
                tab = "federation"
            elif route == "/admin/settings":
                tab = "system"
            else:
                tab = "system"

        def done(msg, ok=True, extra=""):
            return self.page_admin(msg, tab=tab, extra=extra, err=not ok)

        if route in ("/admin/user", "/admin/quota"):
            action = "quota" if route == "/admin/quota" else self.val(d, "action")
            un = self.val(d, "un").strip().lower()
            if action == "quota":
                size = parse_size(self.val(d, "size"))
                if not un or size <= 0:
                    return done(t("配额格式不对，示例：200MB / 1GB / 1024"), ok=False)
                if not q("SELECT 1 x FROM users WHERE name=?", (un,), one=True):
                    return done(t("用户不存在"), ok=False)
                q("UPDATE users SET quota_bytes=? WHERE name=?", (size, un))
                audit_log(u, "quota", f"{un} {size}")
                return done(t("已把 {u} 的配额设为 {size}").format(u=un, size=human_bytes(size)))
            if action == "create":
                if not NAME_RE.match(un):
                    return done(t("用户名只能 3-20 位小写字母/数字/. _ -"), ok=False)
                if q("SELECT 1 FROM users WHERE name=?", (un,), one=True):
                    return done(t("这个用户名已被占用"), ok=False)
                pw = self.val(d, "pw")
                generated = not bool(pw)
                if generated:
                    pw = secrets.token_urlsafe(9)
                if len(pw) < 8:
                    return done(t("密码至少 8 位"), ok=False)
                size_raw = self.val(d, "size").strip()
                if size_raw:
                    size = parse_size(size_raw)
                    if size <= 0:
                        return done(t("配额格式不对，示例：200MB / 1GB / 1024"), ok=False)
                else:
                    size = QUOTA_DEFAULT
                salt, h = hash_pw(pw)
                q("INSERT INTO users(name, salt, hash, created, quota_bytes) VALUES(?,?,?,?,?)",
                  (un, salt, h, time.time(), size))
                codes = gen_recovery_codes()
                save_recovery_codes(un, codes)
                audit_log(u, "create_user", un)
                msg = (t("已创建用户 {u}，初始密码：{p}").format(u=un, p=pw) if generated
                       else t("已创建用户 {u}").format(u=un))
                extra = ('<p class="muted">' + html.escape(t("请立即离线保存以下 8 个恢复码，它们不会再次显示。每个恢复码只能使用一次；生成新码会作废旧码。")) + '</p><ul class="msg">'
                         + "".join(f'<li><code>{html.escape(c)}</code></li>' for c in codes) + '</ul>')
                return done(msg, extra=extra)
            if action not in ("disable", "enable", "resetpw", "recovery", "delete",
                              "admin_add", "admin_remove"):
                return done(t("未知操作"), ok=False)
            if not un or not q("SELECT 1 x FROM users WHERE name=?", (un,), one=True):
                return done(t("用户不存在"), ok=False)
            if action == "disable":
                if un == u.lower():
                    return done(t("不能禁用当前登录的管理员"), ok=False)
                q("UPDATE users SET status=0, sess_ver=sess_ver+1 WHERE name=?", (un,))
                audit_log(u, "disable_user", un)
                return done(t("已禁用用户 {u}").format(u=un))
            if action == "enable":
                q("UPDATE users SET status=1 WHERE name=?", (un,))
                audit_log(u, "enable_user", un)
                return done(t("已启用用户 {u}").format(u=un))
            if action == "resetpw":
                pw = self.val(d, "pw")
                generated = not bool(pw)
                if generated:
                    pw = secrets.token_urlsafe(9)
                if len(pw) < 8:
                    return done(t("新密码至少 8 位"), ok=False)
                salt, h = hash_pw(pw)
                q("UPDATE users SET salt=?, hash=?, sess_ver=sess_ver+1 WHERE name=?", (salt, h, un))
                audit_log(u, "reset_password", un)
                if generated:
                    return done(t("已重置 {u} 的密码，临时密码：{p}").format(u=un, p=pw))
                return done(t("已重置 {u} 的密码").format(u=un))
            if action == "recovery":
                codes = gen_recovery_codes()
                save_recovery_codes(un, codes)
                audit_log(u, "reset_recovery", un)
                extra = ('<p class="muted">' + html.escape(t("请立即离线保存以下 8 个恢复码，它们不会再次显示。每个恢复码只能使用一次；生成新码会作废旧码。")) + '</p><ul class="msg">'
                         + "".join(f'<li><code>{html.escape(c)}</code></li>' for c in codes) + '</ul>')
                return done(t("已为 {u} 生成新的恢复码，旧恢复码已作废。").format(u=un), extra=extra)
            if action == "admin_add":
                if not add_admin(un):
                    return done(t("该用户已经是管理员"), ok=False)
                audit_log(u, "admin_add", un)
                return done(t("已把 {u} 设为管理员").format(u=un))
            if action == "admin_remove":
                if un == u.lower():
                    return done(t("不能移除自己的管理员权限"), ok=False)
                if un not in admins():
                    return done(t("该用户不是管理员"), ok=False)
                if len(admins() - {un}) == 0:
                    return done(t("至少保留一个管理员"), ok=False)
                remove_admin(un)
                audit_log(u, "admin_remove", un)
                return done(t("已取消 {u} 的管理员权限").format(u=un))
            if action == "delete":
                if un == u.lower():
                    return done(t("不能删除当前登录的管理员"), ok=False)
                if self.val(d, "confirm") != "1":
                    return done(t("请确认删除操作"), ok=False)
                if not delete_user_account(un):
                    return done(t("用户不存在"), ok=False)
                audit_log(u, "delete_user", un)
                return done(t("已删除用户 {u}").format(u=un))
        if route == "/admin/queue":
            action = self.val(d, "action")
            if action == "retry":
                mid = int(re.sub(r"\D", "", self.val(d, "id")) or 0)
                if not mid or not q("SELECT 1 x FROM messages WHERE id=? AND ext=1 AND delivered=0",
                                    (mid,), one=True):
                    return done(t("邮件不存在"), ok=False)
                q("UPDATE messages SET attempts=0, failed=0, last_err='', next_try_at=0 "
                  "WHERE id=? AND ext=1 AND delivered=0", (mid,))
                audit_log(u, "queue_retry", str(mid))
                return done(t("已重置邮件 #{id} 的投递状态").format(id=mid))
            if action == "retry_all":
                n = q("SELECT COUNT(*) n FROM messages WHERE ext=1 AND delivered=0", one=True)["n"]
                q("UPDATE messages SET attempts=0, failed=0, last_err='', next_try_at=0 "
                  "WHERE ext=1 AND delivered=0")
                audit_log(u, "queue_retry_all", str(n))
                return done(t("已重置 {n} 封邮件的投递状态").format(n=n))
            if action == "delete":
                if self.val(d, "confirm") != "1":
                    return done(t("请确认删除操作"), ok=False)
                mid = int(re.sub(r"\D", "", self.val(d, "id")) or 0)
                if not mid or not q("SELECT 1 x FROM messages WHERE id=? AND ext=1 AND delivered=0",
                                    (mid,), one=True):
                    return done(t("邮件不存在"), ok=False)
                remove_attachments(mid)
                q("DELETE FROM messages WHERE id=?", (mid,))
                audit_log(u, "queue_delete", str(mid))
                return done(t("已删除待投递邮件 #{id}").format(id=mid))
            if action == "delete_failed":
                if self.val(d, "confirm") != "1":
                    return done(t("请确认删除操作"), ok=False)
                rows = q("SELECT id FROM messages WHERE ext=1 AND delivered=0 AND failed=1")
                for r in rows:
                    remove_attachments(r["id"])
                    q("DELETE FROM messages WHERE id=?", (r["id"],))
                audit_log(u, "queue_delete_failed", str(len(rows)))
                return done(t("已删除 {n} 封失败邮件").format(n=len(rows)))
            return done(t("未知操作"), ok=False)
        if route == "/admin/peer":
            action = self.val(d, "action")
            if action == "remove":
                onion = self.val(d, "onion").strip().lower()
                peers = load_peers()
                kept = [p for p in peers if (p.get("onion") or "").strip().lower() != onion]
                if len(kept) == len(peers):
                    return done(t("节点不存在"), ok=False)
                save_peers(kept)
                audit_log(u, "peer_remove", onion)
                return done(t("已移除节点：{onion}").format(onion=onion))
            if action == "add":
                name = self.val(d, "name")
                domain = self.val(d, "domain").strip().lower()
                onion = self.val(d, "onion").strip().lower()
                try:
                    register_peer(name, domain, onion)
                except ValueError as e:
                    return done(str(e), ok=False)
                except Exception as e:
                    return done(t("登记节点失败：{err}").format(err=str(e)[:120]), ok=False)
                audit_log(u, "peer_add", f"{domain} {onion}")
                return done(t("已登记节点：{domain}").format(domain=domain))
            return done(t("未知操作"), ok=False)
        if route == "/admin/registry":
            action = self.val(d, "action")
            if action == "remove":
                onion = self.val(d, "onion").strip().lower()
                row = q("SELECT name, domain FROM fed_registry WHERE onion=?", (onion,), one=True)
                if not row:
                    return done(t("目录中没有该节点"), ok=False)
                q("DELETE FROM fed_registry WHERE onion=?", (onion,))
                with _FED_ANNOUNCE_LOCK:
                    _FED_ANNOUNCE_LAST.pop(onion, None)
                audit_log(u, "registry_remove", onion)
                return done(t("已从种子目录移除 {name}").format(
                    name=row["name"] or row["domain"] or onion))
            return done(t("未知操作"), ok=False)
        if route == "/admin/policy":
            val = self.val(d, "policy").strip().lower()
            if val not in ("open", "allowlist"):
                return done(t("未知操作"), ok=False)
            os.makedirs(FED_DIR, exist_ok=True)
            tmp = FED_POLICY_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"policy": val, "updated": time.time()}, f, indent=2)
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            os.replace(tmp, FED_POLICY_FILE)
            audit_log(u, "policy", val)
            p_txt = t("开放联邦") if val == "open" else t("白名单联邦")
            return done(t("节点策略已更新为：{p}").format(p=p_txt))
        if route == "/admin/announce":
            if not FED_SEED_NODES:
                return done(t("未配置种子目录节点"), ok=False)
            try:
                seed, _res = fed_announce_once(timeout=min(max(FED_DISCOVERY_TIMEOUT, 5), 15))
            except Exception as e:
                return done(t("上报失败：{err}").format(err=str(e)[:160]), ok=False)
            audit_log(u, "announce", seed)
            return done(t("已上报到种子目录：{seed}").format(seed=seed))
        if route == "/admin/sync_peers":
            if not FED_SEED_NODES:
                return done(t("未配置种子目录节点"), ok=False)
            try:
                added = fed_seed_sync_once(timeout=min(max(FED_DISCOVERY_TIMEOUT, 5), 15))
            except Exception as e:
                return done(t("同步失败：{err}").format(err=str(e)[:160]), ok=False)
            audit_log(u, "sync_peers", str(added))
            return done(t("已从种子目录同步，新增 {n} 个节点").format(n=added))
        if route == "/admin/settings":
            action = self.val(d, "action")
            if action == "register_open":
                val = "1" if self.val(d, "value") == "1" else "0"
                set_setting("register_open", val)
                audit_log(u, "register_open", val)
                return done(t("注册已开放") if val == "1" else t("注册已关闭"))
            if action == "welcome_mail":
                val = "1" if self.val(d, "value") == "1" else "0"
                set_setting("welcome_mail", val)
                audit_log(u, "welcome_mail", val)
                return done(t("欢迎邮件已开启") if val == "1" else t("欢迎邮件已关闭"))
            return done(t("未知操作"), ok=False)
        return self.send(layout("404", "<p class='muted'>" + t("未找到") + "</p>", u), 404)

    # ---- POST ----
    def do_POST(self):
        route = urllib.parse.urlparse(self.path).path
        self.req_lang()
        if route in ("/federation/announce", "/fed/announce"):
            return self.post_fed_announce()
        d = self.form()
        if (route in ("/send", "/delete", "/retry", "/passwd", "/star", "/archive",
                      "/star_clear", "/archive_clear", "/trash_clear",
                      "/delete_draft", "/restore", "/purge", "/recovery",
                      "/oneshot", "/peers", "/pgp", "/import")
                or route.startswith("/admin/")):
            u = self.me()
            if not u:
                return self.see_other("/login")
            if not hmac.compare_digest(self.val(d, "c"), csrf_for(u)):
                return self.send(layout("403", "<p class='muted'>" + html.escape(t("CSRF 校验失败，请刷新页面后重试")) + "</p>", u), 403)
        if route.startswith("/admin/"):
            return self.post_admin(route, d)
        if route == "/login":
            return self.post_login(d)
        if route == "/register":
            return self.post_register(d)
        if route == "/send":
            return self.post_send(d)
        if route == "/delete":
            return self.post_delete(d)
        if route == "/retry":
            u = self.me()
            if not u:
                return self.see_other("/login")
            mid = int(re.sub(r"\D", "", self.val(d, "id")) or 0)
            q("UPDATE messages SET attempts=0, last_err='', failed=0, next_try_at=0 "
              "WHERE id=? AND sender=? AND ext=1", (mid, u))
            return self.see_other(f"/msg/{mid}")
        if route == "/star":
            u = self.me()
            if not u:
                return self.see_other("/login")
            mid = int(re.sub(r"\D", "", self.val(d, "id")) or 0)
            row = q("SELECT sender, recipient FROM messages WHERE id=?", (mid,), one=True)
            if row and u in (row["sender"], row["recipient"]):
                col = "star_r" if u == row["recipient"] else "star_s"
                q(f"UPDATE messages SET {col}=1-{col} WHERE id=?", (mid,))
            back = self.val(d, "next")
            return self.see_other(back if self._valid_back(back) else f"/msg/{mid}")
        if route == "/archive":
            u = self.me()
            if not u:
                return self.see_other("/login")
            mid = int(re.sub(r"\D", "", self.val(d, "id")) or 0)
            row = q("SELECT sender, recipient FROM messages WHERE id=?", (mid,), one=True)
            if row and u in (row["sender"], row["recipient"]):
                col = "arch_r" if u == row["recipient"] else "arch_s"
                q(f"UPDATE messages SET {col}=1-{col} WHERE id=?", (mid,))
            back = self.val(d, "next")
            return self.see_other(back if self._valid_back(back) else f"/msg/{mid}")
        if route == "/star_clear":
            u = self.me()
            if not u:
                return self.see_other("/login")
            q("UPDATE messages SET star_r=0 WHERE recipient=? AND star_r=1", (u,))
            q("UPDATE messages SET star_s=0 WHERE sender=? AND star_s=1", (u,))
            return self.see_other("/starred")
        if route == "/archive_clear":
            u = self.me()
            if not u:
                return self.see_other("/login")
            q("UPDATE messages SET arch_r=0 WHERE recipient=? AND arch_r=1 "
              "AND del_r=0", (u,))
            q("UPDATE messages SET arch_s=0 WHERE sender=? AND arch_s=1 "
              "AND del_s=0", (u,))
            return self.see_other("/archive")
        if route == "/delete_draft":
            u = self.me()
            if not u:
                return self.see_other("/login")
            did = int(re.sub(r"\D", "", self.val(d, "id")) or 0)
            q("DELETE FROM drafts WHERE id=? AND owner=?", (did, u))
            return self.see_other("/drafts")
        if route == "/restore":
            u = self.me()
            if not u:
                return self.see_other("/login")
            mid = int(re.sub(r"\D", "", self.val(d, "id")) or 0)
            row = q("SELECT sender, recipient FROM messages WHERE id=?", (mid,), one=True)
            if row and u == row["recipient"]:
                q("UPDATE messages SET del_r=0 WHERE id=?", (mid,))
            elif row and u == row["sender"]:
                q("UPDATE messages SET del_s=0 WHERE id=?", (mid,))
            return self.see_other(self.back_to(d))
        if route == "/purge":
            u = self.me()
            if not u:
                return self.see_other("/login")
            mid = int(re.sub(r"\D", "", self.val(d, "id")) or 0)
            self.purge_msg(u, mid)
            return self.see_other("/trash")
        if route == "/trash_clear":
            u = self.me()
            if not u:
                return self.see_other("/login")
            ids = [r["id"] for r in q(
                "SELECT id FROM messages WHERE (recipient=? AND del_r=1 AND purge_r=0) "
                "OR (sender=? AND del_s=1 AND purge_s=0)", (u, u))]
            for mid in ids:
                self.purge_msg(u, mid)
            return self.see_other("/trash")
        if route == "/pgp":
            return self.post_pgp(d)
        if route == "/import":
            return self.post_import(d)
        if route == "/oneshot":
            return self.post_oneshot(d)
        if route == "/peers":
            return self.post_peers(d)
        if route == "/recovery":
            u = self.me()
            if not u:
                return self.see_other("/login")
            codes = gen_recovery_codes()
            save_recovery_codes(u, codes)
            body = ('<p class="muted">' + html.escape(t("请离线保存以下 8 个恢复码，它们不会再次显示。每个恢复码只能使用一次；生成新码会作废旧码。")) + '</p><ul class="msg">' +
                    "".join(f'<li><code>{html.escape(c)}</code></li>' for c in codes) +
                    f'</ul><p><a href="/inbox">{html.escape(t("返回邮箱"))}</a></p>')
            return self.send(layout(t("恢复码"), body, u))
        if route == "/reset":
            name = self.val(d, "u").strip().lower()
            code = self.val(d, "code")
            new = self.val(d, "new")
            now = time.time()
            rkey = "reset:" + name
            fails = [t for t in LOGIN_FAILS.get(rkey, []) if now - t < LOGIN_WINDOW]
            LOGIN_FAILS[rkey] = fails
            if len(fails) >= LOGIN_MAX_FAILS:
                return self.page_reset(t("尝试太多次，请稍后再试"))
            if len(new) < 8:
                return self.page_reset(t("新密码至少 8 位"))
            if not name or not check_recovery_code(name, code):
                fails.append(now)
                LOGIN_FAILS[rkey] = fails
                time.sleep(0.4)
                return self.page_reset(t("用户名或恢复码不正确"))
            LOGIN_FAILS.pop(rkey, None)
            salt, h = hash_pw(new)
            q("UPDATE users SET salt=?, hash=?, sess_ver=sess_ver+1 WHERE name=?", (salt, h, name))
            print(f"[mail] 用户通过恢复码重置密码: {name}", flush=True)
            return self.page_login(t("密码已重置，请用新密码登录"), name)
        if route == "/passwd":
            return self.post_passwd(d)
        return self.send(layout("404", "<p class='muted'>" + html.escape(t("未找到")) + "</p>"), 404)

    def post_login(self, d):
        name = self.val(d, "u").strip().lower()
        pw = self.val(d, "p")
        now = time.time()
        fails = [t for t in LOGIN_FAILS.get(name, []) if now - t < LOGIN_WINDOW]
        LOGIN_FAILS[name] = fails
        if len(fails) >= LOGIN_MAX_FAILS:
            notify.notify_admin("登录失败过多", f"用户 {name} 从 {self.client_address[0]} 多次登录失败，已暂时锁定", cooldown=600)
            return self.page_login(t("尝试太多次，请稍后再试"), name)
        ok, active = pw_matches(name, pw)
        if ok and active:
            LOGIN_FAILS.pop(name, None)
            if name in admins():
                notify.notify_admin("管理员登录", f"管理员 {name} 从 {self.client_address[0]} 登录")
            return self.see_other("/inbox",
                                  f"mail_session={make_session(name)}; Path=/; "
                                  f"Max-Age={TTL}; HttpOnly; SameSite=Lax")
        if ok and not active:
            time.sleep(0.4)
            return self.page_login(t("账号已被禁用"), name)
        fails.append(now)
        LOGIN_FAILS[name] = fails
        time.sleep(0.4)
        print(f"[mail] 登录失败 user={name!r}", flush=True)
        return self.page_login(t("用户名或密码不对"), name)

    def post_register(self, d):
        if get_setting("register_open", "1") != "1":
            return self.page_register(t("注册已关闭，请联系管理员"))
        name = self.val(d, "u").strip().lower()
        pw = self.val(d, "p")
        if not NAME_RE.match(name):
            return self.page_register(t("用户名只能 3-20 位小写字母/数字/. _ -"), name)
        if len(pw) < 8:
            return self.page_register(t("密码至少 8 位"), name)
        if not chal_ok(self.val(d, "a"), self.val(d, "k")):
            return self.page_register(t("算术题答案不对"), name)
        if q("SELECT 1 FROM users WHERE name=?", (name,), one=True):
            return self.page_register(t("这个用户名已被占用"), name)
        recent = q("SELECT COUNT(*) n FROM users WHERE created > ?",
                   (time.time() - 3600,), one=True)["n"]
        if recent >= REG_PER_HOUR:
            return self.page_register(t("注册太频繁，请稍后再试"), name)
        salt, h = hash_pw(pw)
        q("INSERT INTO users(name, salt, hash, created) VALUES(?,?,?,?)",
          (name, salt, h, time.time()))
        codes = gen_recovery_codes()
        save_recovery_codes(name, codes)
        print(f"[mail] 新用户注册: {name}", flush=True)
        if get_setting("welcome_mail", "1") == "1":
            try:
                send_welcome_message(name)
            except Exception as e:
                print(f"[mail] welcome message failed for {name}: {e}", flush=True)
        notify.notify_admin("新用户注册", f"用户名 {name}，域名 @{DOMAIN}，来源 {self.client_address[0]}")
        body = ('<p class="muted">' + html.escape(t("账号已创建。请立即离线保存以下 8 个恢复码，它们不会再次显示；每个恢复码只能使用一次。")) + '</p><ul class="msg">' +
                "".join(f'<li><code>{html.escape(c)}</code></li>' for c in codes) +
                f'</ul><p><a href="/inbox">{html.escape(t("进入邮箱"))}</a></p>')
        return self.send(layout(t("恢复码"), body, name),
                         cookie=f"mail_session={make_session(name)}; Path=/; "
                                f"Max-Age={TTL}; HttpOnly; SameSite=Lax")

    def post_send(self, d):
        u = self.me()
        if not u:
            return self.see_other("/login")
        to_raw = self.val(d, "to").strip().lower()
        to = strip_domain(to_raw)
        subj = self.val(d, "s").strip()[:MAX_SUBJ]
        body = self.val(d, "b")[:MAX_BODY]
        ext = 0
        if to is not None:
            if not q("SELECT 1 FROM users WHERE name=?", (to,), one=True):
                return self.page_compose(to_raw, subj, body, t("收件人不存在"))
            target = to
        else:
            ext = 1
            target = to_raw
            dom = to_raw.rpartition("@")[2]
            if not re.match(r"^[a-z0-9._-]+@[a-z0-9.-]+$", target):
                return self.page_compose(to_raw, subj, body, t("地址格式不对"))
            if not relay_for(dom):
                return self.page_compose(
                    to_raw, subj, body,
                    t("无法投递：{dom} 既不是本站 @{domain}，也不在 relays.json 或可用的联邦 Onion Post 节点中").format(dom=dom, domain=DOMAIN))
        if self.val(d, "act") == "draft":
            return self.post_save_draft(d, to_raw, subj, body)
        if not to_raw:
            return self.page_compose(to_raw, subj, body, t("收件人不能为空"))
        if len(body.strip()) == 0 and not subj:
            return self.page_compose(to_raw, subj, body, t("主题和正文不能都为空"))
        sent = q("SELECT COUNT(*) n FROM messages WHERE sender=? AND created > ?",
                 (u, time.time() - 86400), one=True)["n"]
        if sent >= DAILY_SEND:
            return self.page_compose(to_raw, subj, body, t("今天的发送数量到上限了"))
        files = []
        for _field, fname, mime, payload in getattr(self, "_files", []):
            if not fname or not payload:
                continue
            fname = os.path.basename(fname.replace("\\", "/"))[-100:]
            ext_ok = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
            if ext_ok not in ALLOWED_EXT:
                return self.page_compose(to_raw, subj, body, t("不允许的附件类型：{fname}").format(fname=fname))
            if len(payload) > MAX_ATTACH_BYTES:
                return self.page_compose(to_raw, subj, body, t("附件过大：{fname}（单个最大 10MB）").format(fname=fname))
            files.append((fname, mime or "application/octet-stream", payload))
        if len(files) > MAX_ATTACH_COUNT:
            return self.page_compose(to_raw, subj, body, t("附件数量过多（最多 10 个）"))
        size = message_size(subj, body) + sum(len(p) for _, _, p in files)
        if user_usage(u) + size > user_quota(u):
            return self.page_compose(to_raw, subj, body, t("你的空间不足，请清理邮件后再试"))
        if to is not None and user_usage(to) + size > user_quota(to):
            return self.page_compose(to_raw, subj, body, t("对方邮箱空间不足，发不进去"))
        enc = 1 if self.val(d, "enc") == "1" else 0
        msgid = f"<{secrets.token_hex(16)}@{onion_host() or DOMAIN}>" if ext else ""
        mid = q_ins("INSERT INTO messages(sender, recipient, subject, body, created, ext, size_bytes, enc, msgid) "
                    "VALUES(?,?,?,?,?,?,?,?,?)", (u, target, subj, body, time.time(), ext, size, enc, msgid))
        if files:
            try:
                msgdir = os.path.join(ATTACH_DIR, str(mid))
                os.makedirs(msgdir, exist_ok=True)
                for fname, mime, payload in files:
                    stored = secrets.token_hex(16) + ".bin"
                    with open(os.path.join(msgdir, stored), "wb") as fh:
                        fh.write(payload)
                    q("INSERT INTO attachments(message_id, filename, stored_name, mime, "
                      "size_bytes, sha256, created) VALUES(?,?,?,?,?,?,?)",
                      (mid, fname, stored, mime, len(payload),
                       hashlib.sha256(payload).hexdigest(), time.time()))
            except Exception as e:
                remove_attachments(mid)
                q("DELETE FROM messages WHERE id=?", (mid,))
                print(f"[mail] 附件保存失败: {e}", flush=True)
                return self.page_compose(to_raw, subj, body, t("保存附件失败，请重试"))
        did = int(re.sub(r"\D", "", self.val(d, "did")) or 0)
        if did:
            q("DELETE FROM drafts WHERE id=? AND owner=?", (did, u))
        return self.see_other("/sent")

    def post_save_draft(self, d, to_raw="", subj="", body=""):
        u = self.me()
        if not u:
            return self.see_other("/login")
        did = int(re.sub(r"\D", "", self.val(d, "did")) or 0)
        now = time.time()
        if did:
            row = q("SELECT owner FROM drafts WHERE id=?", (did,), one=True)
            if row and row["owner"] == u:
                q("UPDATE drafts SET recipient=?, subject=?, body=?, updated=? WHERE id=?",
                  (to_raw[:120], subj, body, now, did))
                return self.see_other("/drafts")
        q_ins("INSERT INTO drafts(owner, recipient, subject, body, created, updated) "
              "VALUES(?,?,?,?,?,?)", (u, to_raw[:120], subj, body, now, now))
        return self.see_other("/drafts")

    def post_delete(self, d):
        u = self.me()
        if not u:
            return self.see_other("/login")
        mid = int(re.sub(r"\D", "", self.val(d, "id")) or 0)
        row = q("SELECT * FROM messages WHERE id=?", (mid,), one=True)
        if row:
            if u == row["recipient"]:
                q("UPDATE messages SET del_r=1 WHERE id=?", (mid,))
            elif u == row["sender"]:
                q("UPDATE messages SET del_s=1 WHERE id=?", (mid,))
        return self.see_other(self.back_to(d))

    def post_passwd(self, d):
        u = self.me()
        if not u:
            return self.see_other("/login")
        old, new = self.val(d, "old"), self.val(d, "new")
        if not check_pw(u, old):
            time.sleep(0.4)
            return self.page_passwd(t("当前密码不对"))
        if len(new) < 8:
            return self.page_passwd(t("新密码至少 8 位"))
        salt, h = hash_pw(new)
        q("UPDATE users SET salt=?, hash=?, sess_ver=sess_ver+1 WHERE name=?", (salt, h, u))
        return self.see_other("/inbox",
                              f"mail_session={make_session(u)}; Path=/; "
                              f"Max-Age={TTL}; HttpOnly; SameSite=Lax")


if __name__ == "__main__":
    if "--announce" in sys.argv[1:]:
        init_db()
        fed_ensure_key()
        try:
            seed, data = fed_announce_once(timeout=max(FED_DISCOVERY_TIMEOUT, 30))
            print(json.dumps({"ok": True, "seed": seed, "result": data}, ensure_ascii=False))
            sys.exit(0)
        except Exception as e:
            print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
            sys.exit(1)
    if "--unannounce" in sys.argv[1:]:
        try:
            seed, data = fed_unannounce_once(timeout=max(FED_DISCOVERY_TIMEOUT, 30))
            print(json.dumps({"ok": True, "seed": seed, "result": data}, ensure_ascii=False))
            sys.exit(0)
        except Exception as e:
            print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
            sys.exit(1)
    if "--sync-peers" in sys.argv[1:]:
        init_db()
        added = fed_seed_sync_once(timeout=max(FED_DISCOVERY_TIMEOUT, 30))
        print(json.dumps({"ok": True, "added": added}, ensure_ascii=False))
        sys.exit(0)
    domain_lock_check()
    init_db()
    os.chmod(DB, 0o600)
    fed_ensure_key()
    start_smtp()
    import mailproto
    mailproto.start(q=q, check_pw=check_pw, address=address, domain=DOMAIN,
                    pop3_port=int(os.environ.get("MAIL_POP3_PORT", "1110")),
                    imap_port=int(os.environ.get("MAIL_IMAP_PORT", "1143")))
    threading.Thread(target=worker, daemon=True).start()
    print(f"[mail] 监听 {HOST}:{PORT}", flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
