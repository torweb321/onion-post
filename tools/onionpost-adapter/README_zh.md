# Onion Post 联邦适配器（已有洋葱邮局接入工具）

给已经运行的洋葱邮局（Postfix/Dovecot、Exim、自定义 SMTP 服务等）加一个轻量联邦适配器，让它在**不替换原有邮件系统**的前提下接入 Onion Post Federation v1。

- 纯 Python 标准库 + 仓库自带 `fedcrypto.py`，Ed25519 使用成熟后端（`libsodium`、PyNaCl 或 `cryptography`）
- 不修改原有邮件系统、不接管原有用户数据库
- 适配器负责：节点身份/发现文档、种子目录上报/同步、出站签名、入站验签/策略/限速/去重、转发给原有 SMTP
- 原有 MTA 继续负责：邮箱存储、用户认证、Webmail、IMAP/POP3、本地投递和队列重试

## 工作方式

```
                  Tor 隐藏服务 80 端口
联邦节点  <---->  adapter HTTP  /.well-known/onionpost.json
                  (127.0.0.1:8180)

                  Tor 隐藏服务 25 端口
联邦节点  ------> adapter 入站 SMTP (127.0.0.1:2526)
                    验签 / allowlist / 限速 / 去重
                    ------> 原有 MTA 本地 SMTP (127.0.0.1:25) -> 用户邮箱

原有 MTA   ------> adapter 出站中继 (127.0.0.1:2527)
(对联邦目标域)      解析目标节点、加 X-OnionPost-Origin / X-OnionPost-Sig
                    ------> 经 Tor SOCKS 投递到对方隐藏服务 25 端口
```

适配器**只处理联邦邮件**：入站 2526 端口只接受带有效 Onion Post 签名的邮件；原有 MTA 如果还需要接收传统未签名邮件，请保留原来的入站端口/隐藏服务入口，不要把全部 25 端口流量都切走。

## 文件

- `adapter.py`：适配器主程序（`--serve` 同时运行 HTTP 发现、入站 SMTP、出站中继和后台 worker）
- `fedcrypto.py`：通过 libsodium / PyNaCl / cryptography 实现 Ed25519（与主项目一致，不再使用自写密码学）
- `adapter.example.json`：配置示例
- `onionpost-adapter.service.example`：systemd 服务示例

## 快速开始

### 1. 准备目录与配置

把本目录放到服务器上（例如 `/opt/onionpost-adapter`），复制配置并编辑：

```bash
cp adapter.example.json adapter.json
```

至少要修改：

- `domain`：你邮局的邮件短域名（例如 `legacyonion`）；联邦验签时发件地址域名需要是这个域名、`<domain>.onion` 或你的洋葱地址
- `name`：节点显示名称
- `onion` 或 `onion_file`：你的 v3 `.onion` 地址（可以直接填，或指向现有隐藏服务的 `hostname` 文件）
- `key_file`：节点 Ed25519 密钥保存路径（首次运行自动生成，权限 600）
- `seed_nodes`：种子目录节点（默认第一个公共种子 `hjgpdipiedartwqgrzjnwluwieyrvdioaimvds7fdnigajjvw2xy4cid.onion`）
- `legacy_smtp_host` / `legacy_smtp_port`：原有 MTA 的本地 SMTP 地址（适配器把验签通过的入站邮件转发到这里）
- `local_domains`：本邮局认可的收件域名（默认自动包含 `domain`、`domain.onion`、你的 `.onion`）
- `smtp_port`：发现文档对外声明的 SMTP 端口，通常是 `25`
- 端口监听地址：`http_listen`、`inbound_listen`、`outbound_listen`（默认只监听 `127.0.0.1`）

### 2. 配置 Tor 隐藏服务

在原有隐藏服务（或新建一个隐藏服务）中把端口映射到适配器：

```text
HiddenServiceDir /path/to/your/hs
HiddenServicePort 80 127.0.0.1:8180
HiddenServicePort 25 127.0.0.1:2526
```

- 80 端口必须能访问 `http://<你的 onion>/.well-known/onionpost.json`；如果 80 端口已被原有 Web 服务占用，可以用 Nginx/Caddy 把 `/.well-known/onionpost.json`、`/federation.json`、`/directory.json`、`/fed/pgp-key/` 反代到 `127.0.0.1:8180`，其余路径继续给原 Web 服务。
- 25 端口指向适配器入站 SMTP（`127.0.0.1:2526`）。原有 MTA 仍监听本地 `127.0.0.1:25`（或你配置的 `legacy_smtp_port`）接收适配器转发。
- 如果原来 25 端口直接指向旧 MTA，需要改成指向适配器；旧 MTA 只保留本地监听即可。

### 3. 配置原有 MTA 把联邦邮件交给适配器

适配器对旧 MTA 来说就是一个本地 SMTP smarthost（`127.0.0.1:2527`）。把**非本地**的 Onion Post 目标交给它，例如：

**Postfix 示例**

`/etc/postfix/transport`：

```text
# Onion Post 节点短域名
onionpost   smtp:[127.0.0.1]:2527
bluemails   smtp:[127.0.0.1]:2527
# 传统洋葱邮局域名（如果也想经适配器出站，可选）
mail2tor.email  smtp:[127.0.0.1]:2527
```

`/etc/postfix/transport_regexp`（匹配任意 `.onion` 目标，`transport_maps` 同时包含 regexp 表）：

```text
/\.onion$/   smtp:[127.0.0.1]:2527
```

然后：

```bash
postmap /etc/postfix/transport
postconf -e 'transport_maps = hash:/etc/postfix/transport, regexp:/etc/postfix/transport_regexp'
systemctl reload postfix
```

确保 `mydestination`/`virtual_mailbox_domains` 里的本地域名不会被 transport 表抢走；本地域名的邮件仍然本地投递。

**适配器入站转发到旧 MTA 的收件人域名**

如果旧 MTA 只接受本地域名 `legacyonion`，而联邦节点发到 `bob@<你的洋葱>.onion`，可以设置：

```json
"recipient_domain_map": {"legacyonion.onion": "legacyonion"},
"forward_recipient_domain": ""
```

或者直接：

```json
"forward_recipient_domain": "legacyonion"
```

适配器会把转发给旧 MTA 的信封收件人域名改成配置值，原始邮件头保持不变。

### 4. 检查、上报并启动

```bash
cd /opt/onionpost-adapter
python3 adapter.py --config adapter.json --check       # 校验配置/密钥并打印发现文档
python3 adapter.py --config adapter.json --show        # 只打印发现文档 JSON
python3 adapter.py --config adapter.json --announce    # 向种子目录上报
python3 adapter.py --config adapter.json --sync-peers  # 从种子目录同步节点到 peers.json
python3 adapter.py --config adapter.json --serve       # 启动 HTTP + 入站/出站 SMTP + worker
```

`--serve` 启动后后台 worker 会自动上报、同步节点并定期刷新 peers；首次失败会快速重试直到成功。用 systemd 托管可参考 `onionpost-adapter.service.example`。

本机验证：

```bash
curl -s http://127.0.0.1:8180/.well-known/onionpost.json
curl -s http://127.0.0.1:8180/_health
```

从外部（经 Tor）验证：

```bash
curl -s --socks5-hostname 127.0.0.1:9050 \
  http://<你的洋葱>/.well-known/onionpost.json
```

### 5. 下线/退出联邦

```bash
python3 adapter.py --config adapter.json --unannounce
```

会用节点私钥签名向种子目录发送下架请求；之后可停止适配器。若只是临时停机，也可以不发送，失联超过 30 天种子目录会自动清理。

## 配置说明

| 字段 | 默认值 | 说明 |
|---|---|---|
| `domain` | 必填 | 邮件短域名（例如 `legacyonion`） |
| `name` | 同 domain | 节点显示名称 |
| `onion` / `onion_file` | 必填其一 | 你的 v3 `.onion` 地址，或包含地址的 `hostname` 文件 |
| `key_file` | `fed/key.json` | Ed25519 节点密钥文件，自动生成，权限 600 |
| `smtp_port` | `25` | 发现文档声明的对外 SMTP 端口 |
| `policy` | `open` | `open` 或 `allowlist`（只接受 `peers.json` 中已登记节点） |
| `seed_nodes` | `[]` | 种子目录节点洋葱地址列表 |
| `announce` | `true` | 是否自动向种子上报 |
| `tor_socks_host` / `tor_socks_port` | `127.0.0.1:9050` | 本机 Tor SOCKS5 地址 |
| `discovery_timeout` | `20` | 发现文档/种子请求超时秒数 |
| `discovery_map` | `{}` | 仅测试/特殊环境用：`{"onion": "127.0.0.1:port"}` 覆盖 HTTP 发现地址 |
| `http_listen` | `127.0.0.1:8180` | 发现文档 HTTP 监听地址 |
| `inbound_listen` | `127.0.0.1:2526` | 联邦入站 SMTP 网关监听地址（隐藏服务 25 指向它） |
| `outbound_listen` | `127.0.0.1:2527` | 供旧 MTA 使用的出站签名中继监听地址 |
| `legacy_smtp_host` / `legacy_smtp_port` | `127.0.0.1:25` | 原有 MTA 的本地 SMTP 地址，验签通过后转发到这里 |
| `legacy_smtp_timeout` | `30` | 转发到旧 MTA 的超时秒数 |
| `local_domains` | 自动包含 domain/onion | 入站只接受这些收件域，防止开放中继 |
| `recipient_domain_map` | `{}` | 转发给旧 MTA 时替换信封收件人域名 |
| `forward_recipient_domain` | `""` | 转发给旧 MTA 时统一强制收件人域名（优先级高于 map） |
| `relays` | `{}` | 传统洋葱邮局域名映射，格式同 `relays.json`：`{"domain": {"host": "xxx.onion", "port": 25}}` |
| `peers_file` | `peers.json` | 已登记/同步节点列表 |
| `db_file` | `adapter.db` | 去重记录 SQLite（Message-ID 幂等） |
| `rate_per_hour` | `60` | 每个来源节点每小时最多入站邮件数 |
| `max_message_bytes` | `20971520` | 单封邮件大小上限 |
| `pgp_proxy_url` | `""` | 可选：把 `/fed/pgp-key/<user>` 代理到旧系统公钥接口，URL 中用 `{user}` 占位 |
| `announce_interval` / `sync_interval` / `refresh_interval` | `86400/600/600` | 续报、同步节点、刷新 peers 的间隔秒数 |
| `worker_interval` | `20` | 后台 worker 轮询间隔秒数 |
| `outbound_user` / `outbound_pass` | `""` | 可选：要求旧 MTA 连接出站中继时做 SMTP AUTH（默认只监听本机、无需认证） |
| `log_file` | `""` | 可选：追加日志文件 |

## 命令行

```bash
python3 adapter.py --config adapter.json --serve
python3 adapter.py --config adapter.json --announce
python3 adapter.py --config adapter.json --unannounce
python3 adapter.py --config adapter.json --sync-peers
python3 adapter.py --config adapter.json --show
python3 adapter.py --config adapter.json --check
```

## 行为与安全说明

- 适配器只监听 `127.0.0.1`（除非你修改监听地址），对外只通过 Tor 隐藏服务暴露 80/25；不要直接暴露到公网。
- 入站网关只接受收件域在 `local_domains` 的邮件，并强制验证 `X-OnionPost-Origin` / `X-OnionPost-Sig`，拒绝未签名、伪造签名、来源域不匹配的邮件；支持 `allowlist`、按来源限速和 `(recipient, Message-ID)` 去重。
- 出站中继默认信任本机旧 MTA；如果监听地址不止本机，请设置 `outbound_user` / `outbound_pass` 或防火墙限制。
- 出站发件地址的域名必须是你的节点 `domain`、`domain.onion` 或 `.onion` 地址；否则联邦收件方会验签失败，适配器会直接返回 550 并提示原因。
- 适配器不做持久化发信队列：投递失败会返回 4xx/5xx 给旧 MTA，由旧 MTA 自己的队列重试；联邦收件方也有 Message-ID 去重，重试不会产生重复邮件。
- 旧 MTA 需要自己负责本地用户认证、反垃圾、病毒扫描和邮箱配额；适配器只负责联邦协议层。
- 密钥 `key_file` 和 `peers_file`、`adapter.db` 请做好权限控制和备份；密钥丢失后节点身份和签名会失效，需要重新生成并重新上报。

## 故障排查

- **`--check` 报 onion 无效**：确认 `onion` 或 `onion_file` 是 56 位 v3 `.onion` 地址，不是自定义短名字。
- **`--announce` 超时**：确认本机 Tor SOCKS 端口（`tor_socks_port`）可用，且隐藏服务 80 端口已经指向 `http_listen`；可以先在本机 `curl http://127.0.0.1:8180/.well-known/onionpost.json` 验证，再经 Tor 验证。
- **种子节点校验失败**：种子节点会经 Tor 反向请求你的 `/.well-known/onionpost.json`；确认你的隐藏服务 80 端口能从 Tor 访问，并且发现文档里 `onion` 与真实洋葱地址一致。
- **联邦发不进来**：确认隐藏服务 25 端口指向 `inbound_listen`（适配器），而不是直接指向旧 MTA；查看适配器日志里的拒绝原因（缺少签名、来源域不匹配、allowlist、限速等）。
- **旧 MTA 收不到转发邮件**：确认 `legacy_smtp_host:legacy_smtp_port` 可连接，并且 `local_domains` / `recipient_domain_map` 能让旧 MTA 接受收件人域名。
- **发出去对方验签失败**：发件地址域名必须是 `domain`、`domain.onion` 或 `.onion`；确认旧 MTA 没有在交给适配器后再次改写 From/To/Subject/Date/Message-ID 或正文（适配器在签名后会把邮件直接投递给对方，不再经过旧 MTA）。
