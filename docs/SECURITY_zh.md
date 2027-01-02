# 洋葱驿站安全模型

本文把经常被混为一谈的三个属性分开：传输安全、内容机密性和匿名性。

## 1. 传输安全

- 网页、SMTP/IMAP/POP3 和联邦接口通过 Tor 洋葱服务访问。
- Tor 保护客户端到洋葱服务之间的链路，不保护终端、服务器，也不保护邮件到达节点之后的内容。
- 联邦消息使用 Ed25519 节点密钥签名，用于验证节点身份、防伪造；签名不加密邮件内容。

## 2. 内容机密性

- 洋葱驿站**默认不是端到端加密**。邮件保存在节点数据库中，节点运营者可以读取。
- 敏感内容请使用 PGP，并通过带外方式核对公钥指纹。
- 浏览器 PGP 只是便利功能，不能对抗恶意节点：私钥虽然在浏览器 localStorage 中，但页面 JavaScript 由节点提供；节点被入侵、页面被注入脚本或浏览器被控制时，私钥和明文仍可能泄露。高风险场景请使用外部 PGP 客户端并在本地保存私钥。
- 管理员可以开启**仅存 PGP 密文模式**：拒绝明文网页发送、明文 SMTP 入站、明文附件、明文草稿、一次性便签和欢迎邮件，并拦截队列中的明文外发邮件；接受的邮件必须是 `enc=1` 且正文为内联 ASCII-armored PGP。外部 PGP 客户端可通过 SMTP 发送内联加密文本，或把加密文本粘贴到网页写邮件中。主题和邮件元数据仍是明文，不支持 PGP/MIME，开启前已存储的明文邮件不会被追溯加密。
- 应用会发送严格的 Content-Security-Policy（`script-src 'self'`、`style-src 'self'`、无内联脚本/样式、`object-src 'none'`、`base-uri 'none'`、`frame-ancestors 'none'`）、`X-Content-Type-Options`、`Referrer-Policy` 和 `X-Frame-Options` 响应头，不加载第三方脚本，并提供 `static/manifest.sha256` 校验静态资源（可用 `tools/static_manifest.py --sign KEYID` 生成 GPG 分离签名）。CSP 只是纵深防御，不能替代对节点的信任或可复现构建/签名发布。
- 密码哈希使用内存硬的 scrypt（`N=32768, r=8, p=1`，32 字节输出）和每用户随机盐。旧的 PBKDF2-HMAC-SHA256 哈希仍可验证，并在成功登录后自动升级。
- 恢复码是 128 位随机值，使用加盐 scrypt 哈希、单次使用，找回密码接口有失败次数限制。旧格式恢复码哈希仍可用于已有账号，直到用户重新生成恢复码。
- 备份拆成两份：**数据包**（邮件数据库、附件、应用脚本）和**密钥/配置包**（隐藏服务密钥、联邦密钥、会话密钥、配置、管理员列表、Tor/节点配置）。两份分别在写入时直接加密到不同的 age 公钥，备份目录中不留下明文 tar 包。两把 age 私钥必须离线保存，不要放在节点或仓库里。可用 `tools/export-backup-keys.sh <离线目录>` 导出，在离线介质上校验 `SHA256SUMS` 后再用 `--remove-local` 删除本机私钥。旧的合并备份会从本地备份目录和私有备份仓库历史中清理。

## 3. 匿名性

- Tor 本身不等于匿名。写作风格、时间、元数据、附件 EXIF、用户名复用、PGP 身份复用、登录模式和设备被入侵都可能关联到真人。
- 公共目录条目会公开节点洋葱地址、域名、公钥 ID 和上报时间，这是设计使然；不想暴露时请运行独立/私有节点。
- 不要在洋葱驿站复用其他场景的密码、用户名、PGP 身份或备份账号。
- 把节点运营者、托管商和备份存储都视为信任边界；高风险场景需要独立设备和身份。

## 密码学迁移说明

联邦签名通过成熟库（`libsodium`、PyNaCl 或 `cryptography`）使用 Ed25519，项目不再内置纯 Python 自写 Ed25519 实现。

2026 年 12 月 30 日 NIST/NSA/CISA 等美国机构发布迁移指引，把 P-256、Ed25519 等短曲线算法列为 deprecated，2027 年 12 月 31 日后不再允许单独用于新密钥/新签名。这是迁移截止时间，不是公开攻破 Ed25519。Tor v3 洋葱服务的身份/盲化密钥属于 Tor 协议层的 Ed25519，洋葱驿站无法单方面替换；应用层联邦签名可以在未来的联邦协议版本中迁移到批准的算法或混合后量子方案，现有 Ed25519 节点密钥暂时保持兼容。

## Android / Termux 安全基线

旧手机部署是可选方案，不是高安全推荐。

- 最低要求：Android 10 或更新版本，且安全补丁不早于 12 个月前。推荐 Android 13+ 或仍在更新的 ROM。
- 使用专用设备，开启锁屏和全盘加密；不要插 SIM 卡，不装 Google 服务/云备份，不登录个人账号，不装无关应用。
- 保持 Termux 及其软件包更新；只为节点和 Termux:Boot 放开必要的后台电池限制。
- 没有近期安全补丁的设备只能当测试机，不要当安全主机。Tor 不能弥补不受支持或被入侵的主机。

## 备份恢复

```bash
age -d -i /path/to/data.age.key backups/onionpost-data-latest.tar.gz.age > data.tar.gz
age -d -i /path/to/keys.age.key backups/onionpost-keys-latest.tar.gz.age > keys.tar.gz
mkdir restore && tar xzf data.tar.gz -C restore && tar xzf keys.tar.gz -C restore
tar czf onionpost-restore.tar.gz -C restore .
bash restore.sh onionpost-restore.tar.gz --force
```

age 私钥必须离线保存。丢失私钥会导致备份无法解密；私钥和备份一起泄露会暴露节点身份和邮件数据。

删除本机私钥前先导出并校验离线副本：

```bash
tools/export-backup-keys.sh /media/usb/onionpost-backup-keys
(cd /media/usb/onionpost-backup-keys && sha256sum -c SHA256SUMS)
# 确认离线副本可用并安全弹出后：
tools/export-backup-keys.sh /media/usb/onionpost-backup-keys --remove-local
```
