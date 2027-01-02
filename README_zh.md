# Onion Post（洋葱驿站）

[English](README.md) | 简体中文 | [主官网](https://torweb321.github.io/onion-post/)

自托管 Tor Hidden Service 匿名邮件系统：纯 Python 标准库 + SQLite，零 Python 第三方依赖，可运行在任意 Linux 或 Unix 系统上——包括旧安卓手机（Termux，无 root）、Linux 电脑/服务器和 macOS；Windows 可通过 WSL 使用——支持多节点联邦收发与种子目录自动发现。

## 官网与镜像

- **主官网（GitHub Pages）**：https://torweb321.github.io/onion-post/
- **洋葱镜像（手机种子节点）**：http://hjgpdipiedartwqgrzjnwluwieyrvdioaimvds7fdnigajjvw2xy4cid.onion/site/
- 电脑节点在线时也可访问：http://lm4iefzms6bqr5kembc4s3yebick453m4eoo22k2qd4w2i7gu3edprqd.onion/site/
- **洋葱节点根路径（用户主页）**：未登录用户打开 `/` 会看到面向普通用户的简洁主页，突出“注册账号 / 登录邮箱”按钮（分别跳转到 `/register` 和 `/login`），并保留“了解项目”链接跳转到 `/site/`；主页支持中英文，禁用 JavaScript 也能正常显示。已登录用户打开 `/` 仍进入 `/inbox`。
- `/site/` 保留完整的项目官网与自建说明，任何运行新版 mail.py 且目录中带有 site/ 的节点都会在 `/site/` 提供同一份官网镜像；本地或非洋葱 Host 访问 `/` 仍跳转到登录页。
- 官网提供静态中文页 `index.html` 和英文页 `index_en.html`，语言切换与节点目录在禁用 JavaScript 时也能正常使用；邮箱内部界面的图标使用 CSS/PNG 实现，不依赖 SVG。


## 社区

- **SimpleX 群组**：https://smp16.simplex.im/g#DPrh7ZNFcFrrQBZekxwqxXH_W4CnbhbiYjUGq-BlU0g
- **SimpleX 联系管理员**：https://smp16.simplex.im/a#hTQZY7BG5mIpTasffZ0TkfVK2KRTBkzBuNviYTSfU3A
- **GitHub Issues**：https://github.com/torweb321/onion-post/issues

需要先安装 SimpleX Chat；群组链接用于加入公开群组，联系人链接用于私信管理员。

## 捐赠

捐赠完全自愿，用于支持节点托管、开发与维护，不提供付费服务或优先支持。请只发送到本仓库和官网公布的地址，发送前请核对完整地址。

- **Monero (XMR)**：`45u4uhsL1XA6TPJ1Pk5qTuhtCA1BiHz97N3GAp1aUiUifSSZhZHi9hSYCqbbwN4KA37EJJ4teopVrFhM5VfNi4GE4KTVTfe`
- **Bitcoin (BTC)**：`bc1qat4jdakkwxxlmqxjrf85ul7q6hmrjygju7357a`

## 功能特性

- **匿名邮箱**：Tor v3 隐藏服务，无需公网 IP、域名或端口映射
- **Web 邮箱**：注册/登录、改密、恢复码、收件箱、已发送、草稿、归档、垃圾箱、搜索、星标、回复/转发
- **附件与配额**：单个附件 ≤10MB（类型白名单），按用户配额；默认 200MB/用户、单封 20MB
- **标准邮件协议**：SMTP 入站、SMTP 出站、POP3、IMAP（INBOX/SENT/TRASH/ARCHIVE/DRAFTS），可用 Thunderbird 等客户端
- **投递队列**：SQLite 持久化队列，4xx/网络错误自动重试，5xx 或重试耗尽生成 DSN 退信
- **OpenPGP 端到端加密**：浏览器内生成/导入密钥（内置 OpenPGP.js），公钥可跨联邦节点查询，私钥只保存在浏览器本地
- **联邦协议 v1（OnionPost Federation）**：Ed25519 节点签名、发现文档、防伪造/防重放/幂等去重、限速、open/allowlist 策略，兼容传统洋葱邮局（`relays.json`）
- **种子目录与自动发现**：种子节点提供公开节点目录，新节点安装后自动上报，其他节点自动同步已校验节点，无需手工互填
- **旧手机一键安装**：`install-termux.sh` 自动生成隐藏服务密钥与联邦身份、配置 Tor/端口/管理员/自启，并可自动加入公共目录
- **中英双语界面**：按浏览器语言自动切换，可手动切换并记忆
- **注册欢迎信**：自助注册成功后自动收到一封中英文站内欢迎信，管理员可在后台关闭
- **备份与恢复**：`backup.sh` / `restore.sh` 打包数据库、附件、隐藏服务密钥、联邦密钥与配置
- **一键卸载**：`uninstall.sh` 停止服务、自动先备份、清理运行时配置/密钥/数据/日志与 Termux:Boot 自启，可向种子目录发送签名下架请求，同时保留源码、`.git` 与已有备份
- **已有洋葱邮局接入工具**：`tools/onionpost-adapter/` 提供纯 Python 标准库联邦适配器，无需替换原 MTA 即可为已有洋葱邮局增加发现文档、种子上报/同步、出站签名与入站验签转发
- **一次性便签/文件**：`/oneshot` 生成一次性链接 `/s/<token>`；用户数据导出 `/export`（ZIP）

## 一键安装（Linux / Unix 命令行环境）

只要系统是 Linux 或 Unix 并具备 `bash`、`python3`、`tor`、`curl` 即可安装：任意 Linux 发行版、macOS、旧安卓手机 Termux（无需 root）；Windows 可通过 WSL。每个节点必须使用唯一的邮件域名后缀（安装脚本会随机生成类似 `onionpost1a2b` 的默认值；种子目录会拒绝已被其他节点使用的后缀）。把本项目放到一个目录后运行：

```bash
bash install.sh          # 等价于：bash install-termux.sh
```

**先把项目文件放到手机上（重要）**

安装脚本不会自己下载仓库，必须先把整个仓库目录放到手机（不要只复制 \`install.sh\`）。常见方式：

\`\`\`bash
# 方式 A：手机 Termux 直接克隆（推荐）
pkg install git
git clone https://github.com/torweb321/onion-post.git ~/onion-post
cd ~/onion-post
bash install.sh

# 方式 B：下载 GitHub ZIP 后解压
pkg install unzip
curl -L -o onion-post.zip https://github.com/torweb321/onion-post/archive/refs/heads/main.zip
unzip onion-post.zip
cd onion-post-main
bash install.sh
\`\`\`

也可以用电脑通过 ADB 推送（\`adb push\` 到 \`/sdcard/\`，再在 Termux 里复制到 \`~/onion-mail/\`）。**直接在 Termux 安装不需要 ADB、USB 线或 USB 调试**；只有用电脑辅助推送/更新，或使用局域网网桥模式时，才需要 USB 连接、开发者选项里的“USB 调试”、电脑上的 ADB 工具（网桥模式还需要 \`adb reverse tcp:9001 tcp:9001\`）。如果手机浏览器下载 ZIP，可先在 Termux 执行 \`termux-setup-storage\`，文件通常在 \`~/storage/downloads/\`。

**依赖与设备差异**

- 基础依赖：`bash`、`python3`、`tor`、`curl`。
- Termux 上脚本会自动 `pkg install python tor curl termux-tools snowflake-client`。
- Debian/Ubuntu 上若缺少 `python3`/`tor`/`curl`，会询问并尝试用 `sudo apt-get` 安装；其他系统请先用系统包管理器安装（如 macOS 用 Homebrew）。
- **Snowflake 模式**（默认）需要 `snowflake-client`：检测到缺少时会自动尝试安装（Termux 用 `pkg`，Debian/Ubuntu 用 `sudo apt-get install snowflake-client`）；如果检测到 apt 依赖已被其他软件包阻塞，或 apt 安装失败，会自动跳过 apt 并改为 `apt-get download snowflake-client` 把二进制解包到 `~/.local/bin/snowflake-client`（无需 root）；只有所有自动安装方式都失败时，交互模式才会询问是否改用局域网网桥模式，非交互模式则退出并给出手动安装命令。
- **局域网网桥模式**需要一个可连的 Tor 网桥（例如电脑上的 `tor-bridge` 监听 `127.0.0.1:9001`）；手机还需要 `adb reverse tcp:9001 tcp:9001`。
- Termux:Boot 开机自启只在 Termux 上配置；Linux 上可用 systemd/cron 开机执行 `bash start.sh`。

脚本会依次询问（全部有默认值，直接回车即可）：

- **邮局短域名后缀**（默认 `onionpost`，用户地址为 `用户名@后缀`；**安装后锁定，不可修改**）
- **邮局显示名称**（默认“洋葱驿站 / Onion Post”，留空使用默认）
- **管理员用户名与密码**（自动创建账号并打印 8 个恢复码）
- 是否自定义端口（默认 Web `8100`、SMTP `2525`、POP3 `1110`、IMAP `1143`、本机 Tor SOCKS `9050`，隐藏服务对外 Web `80`、SMTP `25`）；端口被占用时会检测：交互模式下会提示重新输入空闲端口（例如系统已有 Tor 占用 `9050` 时默认建议 `9060`），非交互模式会报错退出
- Tor 接入方式：`Snowflake 直连`（默认，无需电脑；缺少 `snowflake-client` 会自动检测并处理）或 `局域网网桥`
- 联邦策略：`open`（默认）或 `allowlist`
- 是否自动上报并加入公共节点目录（默认加入，第一个种子目录节点为 `hjgpdipiedartwqgrzjnwluwieyrvdioaimvds7fdnigajjvw2xy4cid.onion`）
- 是否自动同步目录中的其他节点（默认开启）
- 是否配置 Termux:Boot 开机自启（需先在手机上安装并打开一次 Termux:Boot）

安装完成后脚本会自动生成 `.onion` 隐藏服务地址、联邦 Ed25519 节点密钥、`config.env`、`torrc`、启动与看门狗脚本，启动服务并向种子目录上报，最后打印洋葱地址、管理员恢复码和常用命令。

**手机后台设置（重要，防止节点被系统杀掉）**

在安卓手机上用 Termux 长期运行节点时，需要允许 Termux 在后台运行，否则锁屏或清理后台后 `mail.py` 和 Tor 会被系统杀掉，导致节点离线、收不到信：

- 系统设置 → 应用 → Termux → 电池 → 允许后台活动 / 不受限制（关闭电池优化）。
- 允许 Termux 自启动、关联启动、后台运行；不同品牌（小米/红米、OPPO/一加、vivo、华为、三星等）名称不同，可在应用权限、电池或自启动管理中找到。
- 在最近任务里锁定 Termux，避免一键清理或系统清理把它杀掉。
- 关闭省电模式、超级省电、深度睡眠/睡眠待机等会在待机时限制后台或断网的选项；长期做节点建议保持充电。
- 允许 Wi-Fi/移动网络后台联网，否则锁屏后 Tor 连接可能断开。
- `start.sh` 启动时会自动执行 `termux-wake-lock` 保持 CPU 唤醒；如果系统仍杀后台，请检查上述系统权限。
- 需要手机重启后自动恢复节点：安装并打开一次 Termux:Boot，安装脚本可写入 `~/.termux/boot/onionpost.sh` 自启脚本。

**不可修改项**：邮件后缀（首次启动写入 `fed/domain.lock`，之后配置不一致会拒绝启动）、`.onion` 地址（由 `hs/` 隐藏服务密钥决定，重装/升级不会重新生成）。重跑安装脚本会检测到已安装，只确保服务运行并续报目录，不会覆盖配置与密钥。

在同时拥有本 git 仓库、GitHub 远程和 git 凭据的机器上（比如你自己的电脑），可以加 `--push-github` 参数：安装/续报完成后自动执行 `sync-directory.sh --push`，一步把新节点同步收录到 GitHub 的 `nodes.json`。普通节点不需要 GitHub 凭据，只需要上报到种子目录。

在已有系统 Tor 占用 `127.0.0.1:9050` 的 Linux 电脑上安装时，请改用其他本机 SOCKS 端口（如 `--tor-socks-port 9060`）并使用网桥模式，例如：

```bash
bash install-termux.sh --skip-deps --no-boot \
  --tor bridge --bridge-port 9001 --bridge-fp <网桥指纹> \
  --tor-socks-port 9060 --port 8300 --smtp-port 2700 --pop3-port 1210 --imap-port 1510
```

安装脚本会在写入配置前检查所选 Web/SMTP/POP3/IMAP/SOCKS 端口是否空闲；交互模式下端口被占用会重新询问（`9050` 被占用时默认建议改为 `9060`）。

支持非交互参数（适合批量/服务器部署，完整参数见 `bash install-termux.sh --help`）：

```bash
bash install-termux.sh -y --skip-deps --no-boot \
  --domain onionpost --name "我的洋葱邮局" --admin admin --admin-password '你的密码' \
  --tor snowflake --policy open --seed hjgpdipiedartwqgrzjnwluwieyrvdioaimvds7fdnigajjvw2xy4cid.onion
```

## 手动运行（Linux / Unix 节点）

需要 `python3`（3.9+）、`tor`、`curl`；不需要任何 Python 第三方包。

```bash
# 1) 准备配置（也可以用 install-termux.sh 生成）
mkdir -p hs fed tor-data attachments oneshots
cat > config.env <<'EOF'
MAIL_DOMAIN=onionpost
MAIL_NAME=洋葱驿站
MAIL_PORT=8100
MAIL_SMTP_PORT=2525
MAIL_POP3_PORT=1110
MAIL_IMAP_PORT=1143
FED_SMTP_PORT=25
FED_SEED_NODES=hjgpdipiedartwqgrzjnwluwieyrvdioaimvds7fdnigajjvw2xy4cid.onion
FED_ANNOUNCE=1
FED_AUTO_PEERS=1
EOF
chmod 600 config.env

# 2) 写 torrc（示例见下），启动 Tor 生成隐藏服务地址
tor -f torrc &

# 3) 启动邮件服务与看门狗
bash start.sh
curl -s http://127.0.0.1:8100/_health
cat hs/hostname
```

Snowflake 直连版 `torrc` 示例（Termux 下把路径换成实际目录与 `snowflake-client` 路径）：

```
DataDirectory /path/to/onion-mail/tor-data
SocksPort 127.0.0.1:9050
HiddenServiceDir /path/to/onion-mail/hs
HiddenServicePort 80 127.0.0.1:8100
HiddenServicePort 25 127.0.0.1:2525
HiddenServicePort 110 127.0.0.1:1110
HiddenServicePort 143 127.0.0.1:1143
Log notice file /path/to/onion-mail/tor.log
UseBridges 1
ClientTransportPlugin snowflake exec snowflake-client -url https://snowflake-broker.torproject.net/
Bridge snowflake 192.0.2.3:80 2B280B23E1107BB62ABFC40DDCC8824814F80A72
```

局域网网桥（电脑上运行 Tor bridge，手机通过 `adb reverse tcp:9001 tcp:9001` 连接）：

```
UseBridges 1
Bridge 127.0.0.1:9001 <网桥指纹，可选>
```

## 配置说明

`mail.py` 启动时自动读取同目录 `config.env`（已存在的环境变量优先）：

| 配置项 | 默认值 | 说明 |
|---|---|---|
| `MAIL_DOMAIN` | `onionpost` | 邮件短域名后缀；首次启动写入 `fed/domain.lock` 锁定，之后不一致拒绝启动 |
| `MAIL_NAME` | 空（洋葱驿站 / Onion Post） | 邮局显示名称，用于顶栏、标题与发现文档 |
| `MAIL_PORT` | `8100` | 本机 Web 端口（只监听 `127.0.0.1`） |
| `MAIL_SMTP_PORT` | `2525` | 本机 SMTP 端口 |
| `MAIL_POP3_PORT` | `1110` | 本机 POP3 端口 |
| `MAIL_IMAP_PORT` | `1143` | 本机 IMAP 端口 |
| `FED_SMTP_PORT` | `25` | 发现文档对外声明的 SMTP 端口（隐藏服务映射端口） |
| `FED_DIRECTORY` | `0` | 设为 `1` 时本节点作为种子目录节点，开启 `/federation/announce` 与 `/federation/nodes` |
| `FED_SEED_NODES` | 空 | 逗号分隔的种子目录节点洋葱地址 |
| `FED_ANNOUNCE` | 配置了种子时为 `1` | 自动向种子目录上报 |
| `FED_AUTO_PEERS` | `0` | 自动从种子目录同步节点并写入 `peers.json` |
| `FED_ANNOUNCE_INTERVAL` | `86400` | 续报间隔（秒） |
| `FED_SEED_SYNC_INTERVAL` | 同 `FED_REFRESH_INTERVAL` | 目录同步间隔（秒） |
| `FED_RATE_PER_HOUR` | `60` | 每个来源节点每小时入站邮件上限 |
| `TOR_SOCKS_HOST` / `TOR_SOCKS_PORT` | `127.0.0.1` / `9050` | 本机 Tor SOCKS5 地址 |
| `BRIDGE_PORT` | `9001` | 局域网网桥模式下的网桥端口（`netmode.sh` 使用） |

联邦策略单独存放在 `fed/policy.json`：`{"policy": "open"}` 或 `{"policy": "allowlist"}`。

## 联邦协议 v1（OnionPost Federation）

Onion Post 节点通过 Tor 使用 SMTP 加上轻量级签名与发现层进行联邦。完整规范：**[docs/FEDERATION_zh.md](docs/FEDERATION_zh.md)**（中文） · [English](docs/FEDERATION.md)。

- **传输层**：隐藏服务 25 端口上的 SMTP over Tor；不做开放中继；出站经本机 Tor SOCKS5。
- **节点身份**：每个节点生成 Ed25519 密钥 `fed/key.json`，`key_id = sha256(pub)[:16]`。
- **发现文档**：`GET /.well-known/onionpost.json` 公布 `domain`、`name`、`onion`、`smtp_port`、`key_id`、`fed_key`、`policy`（`open` / `allowlist`）。
- **签名邮件**：出站邮件携带 `X-OnionPost-Origin` 与 `X-OnionPost-Sig: v1; key=<key_id>; bh=<正文 sha256>; sig=<base64 Ed25519>`；规范化签名内容以 `onionpost-fed-v1` 开头，包含 origin/from/to/subject/date/message-id/body-sha256；`X-OnionPost-Enc: 1` 标记 OpenPGP 密文正文。
- **入站校验**：验签与发件域校验、`allowlist` 策略、按来源节点每小时限速、`(收件人, Message-ID)` 幂等去重、永久失败后 DSN 退信。
- **PGP 公钥查询**：`GET /fed/pgp-key/<用户名>` 供其他节点经 Tor 获取用户 OpenPGP 公钥；私钥始终留在浏览器。
- **种子目录**：`POST /federation/announce` + `GET /federation/nodes`；节点自动上报、自动同步已校验节点；目录镜像为 [`nodes.json`](nodes.json)。
- **直连洋葱地址**：向 `用户名@<对方洋葱>.onion` 发信时，即使对方未登记在 `peers.json`，也会经 Tor 拉取并校验对方发现文档后按声明的 SMTP 端口投递。

### 已有洋葱邮局接入联邦

如果你已经运行着其他洋葱邮局（Postfix/Dovecot、Exim 或自定义 SMTP 服务），不想替换原系统，可以使用纯标准库适配器 `tools/onionpost-adapter/` 接入联邦：它提供发现文档、种子目录上报/同步、出站签名网关和入站验签转发网关，原有 MTA 继续负责邮箱、认证和 IMAP/POP3。详细部署与 Postfix 示例见 [tools/onionpost-adapter/README_zh.md](tools/onionpost-adapter/README_zh.md)。

### 种子目录接口

- 每个节点自动生成 Ed25519 联邦密钥 `fed/key.json`，并暴露发现文档 `/.well-known/onionpost.json`。
- 本站地址：`用户名@短后缀`；跨节点地址：`用户名@对方洋葱地址.onion`（发现文档 `domain` 为短后缀）。
- 第一个公共种子目录节点：`hjgpdipiedartwqgrzjnwluwieyrvdioaimvds7fdnigajjvw2xy4cid.onion`
  - 节点上报：`POST /federation/announce`（种子反向校验对方发现文档）
  - 签名下架：`POST /federation/announce` 携带 `action: "remove"` 与节点私钥对节点身份的签名；`uninstall.sh` 会在删除密钥前自动调用，立即从目录下架
  - 目录查询：`GET /federation/nodes`（兼容 `/federation/nodes.json`、`/.well-known/onionpost-nodes.json`）
- 命令行：`python3 mail.py --announce` 立即上报；`python3 mail.py --sync-peers` 立即同步目录节点；`python3 mail.py --unannounce` 立即发送签名下架请求。

## 节点目录镜像（nodes.json / GitHub）

仓库根目录的 `nodes.json` 是种子目录的公开镜像（只包含节点公开元数据，不含用户、邮件或私钥）：

```bash
# 经本机 Tor 拉取种子目录并更新 nodes.json
bash sync-directory.sh

# 拉取后如有变化则自动提交并推送到当前 git remote
bash sync-directory.sh --push

# 自定义种子或 SOCKS
SEED_ONION=<种子洋葱地址> TOR_SOCKS_PORT=9050 bash sync-directory.sh --out nodes.json
```

要让新节点自动出现在 GitHub 上，可以在有 Tor 和 git 凭据的机器上定时执行 `sync-directory.sh --push`，例如：

```cron
*/10 * * * * cd "$HOME/onion-mail" && flock -n /tmp/onionpost-sync.lock bash sync-directory.sh --push >> "$HOME/onion-mail/sync-directory.log" 2>&1
```

节点列表没有变化时（忽略时间戳）脚本不会重写/提交 `nodes.json`，因此定时运行不会产生空提交；新节点上报到种子目录后会在下一次运行自动收录。

## 备份与恢复

```bash
bash backup.sh ~/onion-backups        # 生成分开的 age 加密数据包和密钥包（不落盘明文 tar）
bash restore.sh <解密合并后的备份.tar.gz> --force  # 恢复前会自动备份当前数据并短暂停止服务
```

`watchdog.sh` 每天自动运行一次 `backup.sh`，保留最近 10 份数据和密钥备份。备份拆成两份 age 加密包：`onionpost-data-*.tar.gz.age`（数据库、附件、脚本）和 `onionpost-keys-*.tar.gz.age`（隐藏服务密钥、联邦密钥、会话密钥、配置、管理员列表）。加密在写入时完成，`~/onion-backups/` 不留下明文 tar 包；`backup-recipient.txt` 和 `backup-keys-recipient.txt` 分别保存两把公钥。Termux 上还会把最新加密文件发布到 `/sdcard/onion-backups/`；电脑端 `tools/backup-sync.sh` 通过 ADB 拉取，只把加密文件推送到私有备份仓库。两把 `age` 私钥都必须离线保存，不要放进仓库或节点目录；可用 `tools/export-backup-keys.sh <离线目录>` 导出到 U 盘或密码管理器，校验 `SHA256SUMS` 后再用 `--remove-local` 删除本机私钥。旧的合并备份会从本地备份目录和私有备份仓库历史中清理。恢复：

```bash
age -d -i <data.age.key> backups/onionpost-data-latest.tar.gz.age > data.tar.gz
age -d -i <keys.age.key> backups/onionpost-keys-latest.tar.gz.age > keys.tar.gz
mkdir restore && tar xzf data.tar.gz -C restore && tar xzf keys.tar.gz -C restore
tar czf onionpost-restore.tar.gz -C restore .
bash restore.sh onionpost-restore.tar.gz --force
```

完整威胁模型、密码/恢复码哈希、Ed25519 迁移计划和 Android/Termux 安全基线见 [docs/SECURITY_zh.md](docs/SECURITY_zh.md)。

**务必离线备份 `hs/`（决定 `.onion` 地址）和 `fed/key.json`（联邦身份）**，丢失后地址和节点身份无法恢复。

## 卸载

```bash
bash uninstall.sh                 # 交互确认；先备份，再清理运行时文件
bash uninstall.sh --yes           # 非交互直接卸载
bash uninstall.sh --dry-run       # 只查看会停止/删除哪些内容，不做任何修改
```

默认流程：

1. 在 `~/onion-backups/` 创建卸载前安全备份（`--no-backup` 或 `--purge-backups` 可跳过）；
2. 如果节点加入过公共目录且不是种子节点，在删除密钥前用节点私钥签名向种子目录发送下架请求（`python3 mail.py --unannounce`），立即从目录移除；若发送失败，失联 30 天后种子目录也会自动清理；
3. 停止 `watchdog`、`netmode`、`mail.py`、`tor` 及残留的 `snowflake-client`（pid 文件会校验进程命令行与工作目录，不会误杀复用了旧 PID 的无关进程）；
4. 删除运行时配置/密钥/数据/日志：`config.env`、`torrc*`、`admin.txt`、`peers.json`、`hs/`、`fed/`、`session.key`、`mail.db*`、`attachments/`、`oneshots/`、`tor-data/`、`*.log`、`*.pid` 及网络状态文件；
5. 若 `~/.termux/boot/onionpost.sh` 指向本节点目录则一并移除（`--keep-boot` 可保留）。

源码、`docs/`、`.git/`、`nodes.json`、`sync-directory.sh` 与已有备份永远不会被删除。常用参数：`--keep-data`（保留 `mail.db*`、`attachments/`、`oneshots/`，删除配置与密钥）、`--keep-keys`（保留密钥、配置与邮件数据，只停止服务并清理日志/缓存）、`--purge-backups`（同时删除 `~/onion-backups/onionpost-*.tar.gz`）、`--remove-cron`（移除用户 crontab 中引用本目录 `start.sh` 的启动项）、`--no-unannounce`、`--help`。如果卸载的是种子目录节点，请手动更新 GitHub 的 `nodes.json` 镜像。

## 日常命令

```bash
cd ~/onion-mail
bash start.sh                      # 启动 Tor + mail.py + watchdog
python3 admin_cli.py users         # 用户列表
python3 admin_cli.py quota <用户> 500MB
python3 admin_cli.py queue         # 投递队列
python3 admin_cli.py retry all     # 重试失败邮件
bash backup.sh ~/onion-backups
curl -s http://127.0.0.1:8100/_health
```

## Web 管理后台

管理员登录后打开 \`/admin\`（左侧菜单「管理」），分为五个标签页：

- **概览**：用户/邮件/附件/草稿/一次性/存储统计，数据库与磁盘占用，mail.py / Tor / watchdog 进程与 Tor 引导状态、当前网络模式，以及开放/关闭注册开关。
- **用户**：搜索用户名或显示名；新建用户（密码留空会随机生成并显示一次，同时显示 8 个恢复码）；改配额；禁用/启用（禁用会立即作废旧会话，并阻止网页登录、POP3/IMAP/SMTP）；重置密码（留空随机生成临时密码）；生成新的恢复码；设为/取消管理员；删除用户（同时清理其邮件、附件、草稿、一次性内容和 PGP 公钥；当前登录管理员不能删除或禁用自己）。
- **投递队列**：查看待投递/失败邮件明细（发件人、收件人、尝试次数、下次重试、上次错误），支持单封/全部重试、删除单封待投递邮件或全部失败邮件（同时清理附件）。
- **联邦节点**：查看节点身份与策略、切换开放/白名单联邦、立即上报种子目录、同步种子节点、登记/移除节点；种子目录节点还可查看并移除目录登记。
- **日志**：查看 \`mail.log\`、\`tor.log\`、\`snowflake-client.log\`、\`watchdog.log\`、\`netmode.log\`、\`autopurge.log\`、\`admin_audit.log\`、\`sync-directory.log\` 最近 200 行（仅管理员可访问，自动截断）。

所有管理操作都会校验管理员会话与 CSRF，并写入 \`admin_audit.log\`（权限 600，由 watchdog 自动轮转）。注册开关保存在数据库 \`settings\` 表，重启后仍生效。

## Telegram 管理员告警

在 `config.env` 中配置（权限 600，不要提交到仓库）：

```bash
TELEGRAM_BOT_TOKEN=...        # @BotFather 获取
TELEGRAM_CHAT_ID=...          # 私聊或群组 ID，多个用逗号分隔
TELEGRAM_PROXY=               # 直连留空；Termux/Tor 环境填 socks5h://127.0.0.1:9050
TELEGRAM_ALERTS=1             # 设为 0 可关闭
```

`notify.py` 会在以下事件发送告警：新用户注册、外发邮件永久投递失败、管理员登录、登录失败次数过多/锁定、写入 `admin_audit.log` 的管理员操作、健康检查失败重启、每日备份失败、备份同步失败。可用 `python3 notify.py "测试告警" "内容"` 测试；`--cooldown <秒>` 用于抑制健康检查/备份失败的重复告警。token 不会写入日志或仓库。

## Thunderbird 配置

- 代理：SOCKS `127.0.0.1:9050`，SOCKS v5，开启远程 DNS
- IMAP：`<你的洋葱地址>` 端口 `143`（或自定义 IMAP 端口），无加密，普通密码，用户名 `用户名`
- SMTP：`<你的洋葱地址>` 端口 `25`（隐藏服务对外 SMTP 端口），无加密，普通密码，用户名 `用户名`
- 洋葱地址见 `hs/hostname`

## 目录结构

```
.
├── mail.py              # 主程序：Web 邮箱 + SMTP 入站/出站队列 + 联邦 + 种子目录
├── notify.py            # Telegram 管理员告警（纯标准库，支持直连/SOCKS5）
├── mailproto.py         # POP3 / IMAP 精简实现
├── fedcrypto.py         # Ed25519 后端（libsodium / PyNaCl / cryptography）
├── admin_cli.py         # 管理命令行（配额、队列、重试、自动清理）
├── static/              # 前端样式/脚本与内置 OpenPGP.js
├── docs/FEDERATION.md   # 联邦协议 v1 规范（英文）
├── docs/FEDERATION_zh.md# 联邦协议 v1 规范（中文）
├── install.sh           # 通用一键安装入口（Termux / Linux / macOS）
├── install-termux.sh    # 一键安装脚本实现
├── uninstall.sh         # 一键卸载（停止服务、备份、清理运行时、可选种子目录下架）
├── sync-directory.sh    # 同步种子目录到 nodes.json（可 --push）
├── tools/onionpost-adapter/ # 已有洋葱邮局接入联邦的纯标准库适配器
├── nodes.json           # 公共节点目录公开镜像
├── start.sh             # 启动 Tor / mail.py / watchdog
├── watchdog.sh          # 健康检查、自动重启、日志轮转
├── netmode.sh           # Snowflake / 局域网网桥自动切换
├── backup.sh / restore.sh
├── tools/backup-sync.sh # 通过 ADB 拉取手机加密备份并推送到私有备份仓库
├── tools/export-backup-keys.sh # 导出 age 备份私钥到离线介质
├── tools/static_manifest.py # 生成/校验 static/manifest.sha256（可选 GPG 签名）
├── relays.json          # 传统洋葱邮局域名映射
└── config.env           # 运行时配置（不提交，由安装脚本生成）
```

运行时会生成（均不提交）：`mail.db`、`session.key`、`hs/`、`fed/`、`tor-data/`、`attachments/`、`oneshots/`、`peers.json`、`admin.txt`、`config.env`、`*.log`、`*.pid`。

## 安全与隐私说明

- 所有邮件和密钥数据保存在本机；隐藏服务只暴露 Web（80）、SMTP（25）、POP3（110）、IMAP（143），服务本身监听 `127.0.0.1`。
- 私钥（PGP）只保存在用户浏览器 `localStorage`，不会上传或跨节点传输；服务器只保存公钥。
- 管理员可开启**仅存 PGP 密文模式**，拒绝明文网页/SMTP/队列邮件、附件、草稿和一次性便签，只存储内联 ASCII-armored PGP 正文；外部 PGP 客户端可通过 SMTP 发送，或把加密文本粘贴到网页写邮件中（主题/元数据仍为明文，不支持 PGP/MIME）。
- 页面使用严格的 Content-Security-Policy（`script-src 'self'`、`style-src 'self'`、无内联脚本/样式），并提供 `static/manifest.sha256` 校验静态资源。
- 联邦入站强制验签（已登记节点未签名邮件会被拒收），支持幂等去重与按来源限速；`allowlist` 模式只接受已登记节点。
- 公共节点目录只包含节点公开元数据，节点可自行选择不加入公共目录（`--no-announce` 或 `FED_ANNOUNCE=0`）。
- 本项目不是通用 MTA，不支持 DMARC/SPF/DKIM；向传统公共邮局外发可能被对方拒收。
- 请勿提交 `config.env`、`hs/`、`fed/key.json`、`mail.db`、`session.key`、`admin.txt` 等敏感文件（已写入 `.gitignore`）。

## 许可证

本项目代码采用 [MIT](LICENSE) 许可证。内置的 `static/openpgp.min.js`（OpenPGP.js v5.11.0）为 LGPL-3.0 许可，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
