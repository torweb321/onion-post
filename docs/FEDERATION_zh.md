# Onion Post 联邦协议 v1

[English](FEDERATION.md) | 简体中文

洋葱邮局联邦协议 v1：让多台 Onion Post 节点通过 Tor 互相收发邮件，并兼容传统洋葱邮局（mail2tor、torbox 等）。

## 1. 传输层

- 沿用 SMTP over Tor：每个节点在隐藏服务上暴露 25 端口（映射到本机 `MAIL_SMTP_PORT`，默认 2525）。
- 节点只接收发给本站用户的邮件，不做开放中继；`RCPT TO` 查无此人回 `550`。
- 出站通过本机 Tor SOCKS5（`TOR_SOCKS_HOST:TOR_SOCKS_PORT`，默认 `127.0.0.1:9050`）连接对方 SMTP。
- 对传统洋葱邮局（在 `relays.json` 手工登记的域名）继续走普通 SMTP，不做签名校验，收信标记为"未验证外部来源"。

## 2. 节点身份与发现

### 2.1 节点密钥

- 每个节点首次启动时生成独立的 Ed25519 联邦密钥，保存在 `fed/key.json`（权限 600）：
  - `seed`：32 字节私钥种子的 base64
  - `pub`：32 字节公钥的 base64
  - `key_id`：`sha256(pub)` 的前 16 个十六进制字符
- 该密钥与隐藏服务密钥分离，轮换不影响 `.onion` 地址。

### 2.2 发现文档

- 节点在自身 Web 暴露：`http://<onion>/.well-known/onionpost.json`（同时兼容 `/federation.json` 和 `/directory.json`）。
- 响应示例：

```json
{
  "protocol": "onionpost-federation",
  "version": 1,
  "domain": "onionpost",
  "name": "onionpost",
  "onion": "<56 字符 v3 onion>.onion",
  "smtp_port": 25,
  "key_id": "286f3dc989bad6db",
  "fed_key": "<base64 Ed25519 公钥>",
  "policy": "open"
}
```

- `policy`：`open`（任何验签通过的联邦节点都可投递）或 `allowlist`（只接受已登记节点）。
- 策略文件：`fed/policy.json`，内容 `{"policy": "open"}` 或 `{"policy": "allowlist"}`。

### 2.3 节点登记

- 在 `/peers` 页面填写节点名称、邮件域、洋葱主机名后，本节点通过 Tor 拉取对方发现文档并校验：
  1. `protocol == "onionpost-federation"`；
  2. 文档中的 `onion` 与填写的洋葱地址一致；
  3. 文档中的 `domain` 与填写的邮件域一致；
  4. `fed_key` 是合法 32 字节公钥，且 `key_id == sha256(pub)[:16]`。
- 校验通过后写入 `peers.json`：`name/domain/onion/smtp_port/fed_key/key_id/policy/verified_at/status`，并自动作为投递路由（无需再手改 `relays.json`）。
- 未登记节点也可直接投递到 `用户名@<对方洋葱>.onion`：本节点经 Tor 拉取并校验对方发现文档后，按其中 `smtp_port` 投递；收件方入站验签同样可通过对方发现文档动态获取公钥。
- 后台 worker 每 `FED_REFRESH_INTERVAL` 秒（默认 600）刷新一次已登记节点的发现文档，检测密钥轮换与离线状态。

### 2.4 用户 OpenPGP 公钥查询

- 每个节点公开只读接口：`GET http://<onion>/fed/pgp-key/<用户名>`，返回 `{"user": "<用户名>", "pubkey": "<ASCII-armored 公钥>"}`；用户未发布公钥时回 `404 {"error":"no key"}`。
- 写信页勾选“使用收件人 OpenPGP 公钥加密”时，浏览器把完整收件地址交给本节点 `GET /pgp/key/<收件地址>`（需登录）：
  - 收件地址属于本站（`domain`、`domain.onion` 或本站洋葱地址）时，查询本机 `pgp_keys` 表；
  - 属于已登记联邦节点时，本节点经 Tor 请求对方 `/fed/pgp-key/<用户名>`，结果在内存缓存 600 秒；对方节点未登记或不可达时分别返回 `unknown peer` / `peer unreachable`，前端提示对应原因。
- 公钥由对方节点直接提供，传输走 Tor 隐藏服务；私钥始终只保存在用户浏览器 `localStorage` 中，不会上传或跨节点传输。

### 2.5 种子目录与自动登记

- 联邦的公共节点目录由“种子目录节点”提供；首个公共种子节点为手机节点 `hjgpdipiedartwqgrzjnwluwieyrvdioaimvds7fdnigajjvw2xy4cid.onion`。种子节点通过环境变量 `FED_DIRECTORY=1` 开启目录功能（普通节点默认关闭，相关接口返回 `404 {"error":"directory disabled"}`）。
- 节点上报：`POST http://<seed>/federation/announce`，请求体为 JSON（字段与发现文档一致：`onion/domain/name/smtp_port/key_id/fed_key/policy`）。
  - 种子节点收到后经 Tor 反向拉取该节点的 `/.well-known/onionpost.json`，校验洋葱地址、域名、`key_id`、`fed_key` 一致才写入目录，不信任上报方自报的公钥；
  - 同一洋葱地址 60 秒内最多上报一次（超限 `429`）；目录上限默认 500 个节点（`FED_REGISTRY_MAX`，超限 `507`）；校验失败 `400 {"error":"verification failed: ..."}`；
  - 成功返回 `200 {"ok": true, "node": {"name": ..., "domain": ..., "onion": ..., "key_id": ...}}`。
  - 节点下架（v1 扩展）：节点卸载前可用自身 Ed25519 私钥签名向 `POST /federation/announce` 发送：
    `{"action":"remove","onion":...,"domain":...,"key_id":...,"ts":<unix 秒>,"sig":"<base64>"}`。
    签名原文为 5 行（用 `\n` 连接）：`onionpost-unannounce-v1`、`onion:<onion>`、`domain:<domain>`、`key_id:<key_id>`、`ts:<ts>`。
    种子节点校验 `ts` 在 ±600 秒内、`domain` 与 `key_id` 与已登记记录一致、且签名能用记录中的 `fed_key` 验证后删除该节点，返回 `200 {"ok": true, "removed": true, "onion": ...}`；未登记节点返回 `200 {"ok": true, "removed": false}`；签名错误返回 `403 {"error":"bad signature"}`；域名/密钥不匹配返回 `400 {"error":"node info mismatch"}`；时间戳过期返回 `400 {"error":"stale request"}`；种子节点不能移除自己（返回 `200 {"ok": true, "seed": true, "removed": false}`）。删除后同时清除该洋葱地址的 60 秒上报限速，允许重新安装后立即重新上报。
- 目录查询：`GET http://<seed>/federation/nodes`（兼容 `/federation/nodes.json` 与 `/.well-known/onionpost-nodes.json`），返回：

```json
{
  "protocol": "onionpost-federation",
  "version": 1,
  "kind": "directory",
  "seed": "<种子节点 onion>",
  "updated": 1798768000.0,
  "nodes": [
    {"name": "onionpost", "domain": "onionpost", "onion": "<seed onion>",
     "key_id": "...", "fed_key": "...", "smtp_port": 25, "policy": "open",
     "verified_at": 1798768000.0, "status": "ok", "seed": true}
  ]
}
```
- 客户端配置（写入 `config.env` 或环境变量）：
  - `FED_SEED_NODES`：逗号分隔的种子节点洋葱地址；
  - `FED_ANNOUNCE=1`：启动后自动向种子上报（未显式设置时，只要配置了 `FED_SEED_NODES` 就默认开启）；上报失败后每个 worker 周期（约 20 秒）快速重试直到成功，成功后每 `FED_ANNOUNCE_INTERVAL`（默认 86400 秒）续报一次；
  - `FED_AUTO_PEERS=1`：定时从种子目录同步节点（默认关闭，安装脚本加入公共目录时自动开启）；每 `FED_SEED_SYNC_INTERVAL`（默认同 `FED_REFRESH_INTERVAL`）执行一次，首次失败也会按 worker 周期快速重试直到成功；
  - 同步时逐个拉取对方发现文档复验后写入 `peers.json`，并标记 `"source": "seed"`；手工登记的节点保留不动；同一轮最多新增 50 个节点；
  - 命令行：`python3 mail.py --announce` 立即上报一次并输出 JSON；`python3 mail.py --sync-peers` 立即同步一次目录；`python3 mail.py --unannounce` 立即发送签名下架请求（卸载脚本 `uninstall.sh` 会在删除密钥前自动调用）。
- 种子节点后台每 60 秒检查一次目录：对超过 `FED_REGISTRY_REFRESH`（默认 21600 秒）未复验的节点重新拉取发现文档，更新 `verified_at` / `status`；失联超过 30 天的节点自动清理。

### 2.6 目录镜像与 GitHub 同步

- 仓库根目录的 `nodes.json` 是种子目录的公开镜像，格式与 `GET /federation/nodes` 一致（只含节点公开元数据：显示名、域名、洋葱地址、`key_id`、`fed_key`、SMTP 端口、策略、校验时间、状态，不含任何用户、邮件或私钥信息）。
- 同步脚本：`bash sync-directory.sh`（可选 `--out FILE`、`--push`）：
  - 经本机 Tor SOCKS 拉取种子节点的 `/federation/nodes`，校验结构并规范化为 `nodes.json`；
  - 节点列表无变化时（忽略 `updated`/`verified_at` 等时间字段）不重写文件、不产生提交；
  - 加 `--push` 时在仓库内 `git add nodes.json`，有变化则自动提交并 `git push`；
  - 可用环境变量 `SEED_ONION`、`TOR_SOCKS_HOST`、`TOR_SOCKS_PORT` 覆盖默认种子与 SOCKS 地址；
  - 安装脚本的 `--push-github` 参数会在安装/续报完成后自动调用 `sync-directory.sh --push`（仅适合带仓库和 GitHub 凭据的同步机）；同步机可再用 cron/定时任务每 10 分钟执行一次，实现新节点上报后自动收录到 GitHub。
- 节点从种子目录下架后，下次同步 `nodes.json` 会自动移除；GitHub 镜像仅用于公开展示、人工查看和备用引导源，节点同步仍以种子节点接口为准。

## 3. 邮件格式与签名

### 3.1 邮件头

出站邮件在标准 RFC 5322 头之外附加：

- `Date`：RFC 2822 时间（取自消息创建时间，重试保持不变）
- `Message-ID`：`<32 位十六进制随机@节点域名或洋葱地址>`（创建外发时生成并落库，重试保持不变）
- `X-OnionPost-Origin: <发送节点 onion>`
- `X-OnionPost-Sig: v1; key=<key_id>; bh=<正文 sha256>; sig=<base64 Ed25519 签名>`
- `X-OnionPost-Enc: 1`：仅当正文是收件人 OpenPGP 公钥加密后的密文时附加，收件端据此标记该邮件为加密邮件并在阅读页提示用本地私钥解密；不参与签名计算，缺省视为未加密。

### 3.2 规范化签名内容

签名内容为 UTF-8 文本，按行拼接（`\n` 分隔）：

```
onionpost-fed-v1
origin:<origin onion 小写>
from:<From 地址小写>
to:<To 地址小写>
subject:<Subject，连续空白折叠为单个空格>
date:<Date，连续空白折叠为单个空格>
message-id:<Message-ID，连续空白折叠为单个空格>
body-sha256:<正文 sha256 十六进制>
```

- 正文规范化：`\r\n` 与 `\r` 统一为 `\n`，并去掉末尾所有 `\n` 后再计算 sha256。
- 签名算法：Ed25519（RFC 8032），`sig` 为 64 字节签名的 base64。
- 实现：`fedcrypto.py`（纯 Python 标准库，无第三方依赖）。

### 3.3 附件

- 正文与附件使用标准 MIME `multipart/mixed` 传输。
- 附件限制与站内一致：最多 10 个、单个 ≤10MB、扩展名白名单 `jpg/jpeg/png/gif/pdf/txt/zip/docx/xlsx`。
- 入站不符合限制的邮件直接拒收（`550 5.7.1 attachment rejected` / `552 5.3.4 too many attachments`）。

## 4. 入站校验流程

收到 `DATA` 后：

1. 若带 `X-OnionPost-Origin`（且连接未用本站账号 AUTH）：
   - 校验 origin 是合法 56 字符 v3 `.onion`；
   - 获取 origin 公钥：优先用 `peers.json` 缓存，否则实时拉取对方发现文档；
   - 校验 `From` 地址域名属于该节点（`peer.domain`、`peer.domain + ".onion"` 或 `origin`）；
   - 校验 `X-OnionPost-Sig` 的 `key` 等于对方 `key_id`、`bh` 等于正文哈希、Ed25519 签名有效；
   - 任一步失败：`550 5.7.1 OnionPost federation signature invalid`，不落库；
   - 若本节点策略为 `allowlist` 且 origin 未登记：`550 5.7.1 sender node not in allowlist`；
   - 按来源节点限速（默认每节点每小时 60 封，`FED_RATE_PER_HOUR`），超限回 `451 4.7.1`。
2. 若不带签名且未 AUTH：
   - 如果 `MAIL FROM` 的域名是已登记联邦节点（或其洋葱地址）：`550 5.7.1 signature required for federation mail`；
   - 否则视为传统外部邮局来源，接受但标记为未验签（`fed_verified=0`）。
3. 幂等去重：同一收件人 + 同一 `Message-ID` 已存在时回 `250 OK duplicate ignored`，不重复落库。
4. 校验收件人配额与附件限制，通过后写入 `messages`（记录 `msgid`、`fed_origin`、`fed_verified`）并保存附件。

## 5. 重试、退信（DSN）

- 出站队列持久化：4xx/网络错误按 `60s / 5m / 15m / 1h / 4h` 重试，最多 5 次（`MAX_TRIES`）。
- 5xx 或重试耗尽后标记 `failed=1`，并给本地发件人投递一封退信：
  - 发件人：`postmaster@<DOMAIN>`
  - 主题：`Delivery Status Notification (Failure): <原主题>`
  - 正文包含收件人、原主题、错误原因、尝试次数和原 `Message-ID`。

## 6. 数据库字段

`messages` 表新增（自动迁移）：

| 字段 | 说明 |
|---|---|
| `msgid` | Message-ID，外发创建时生成，入站来自邮件头 |
| `fed_origin` | 验签通过的来源节点 onion（未验签为空） |
| `fed_verified` | 1 = 联邦验签通过，0 = 本地/未验签 |

唯一索引：`(recipient, msgid) WHERE msgid != ''`。

## 7. 测试钩子（仅用于本地联调）

- `FED_DISCOVERY_MAP`：JSON，把洋葱地址映射到 `127.0.0.1:端口`，用于在不经过 Tor 的情况下拉取发现文档；投递时也把目标主机解析为 `127.0.0.1`（端口仍取节点声明的 `smtp_port`）。
- `FED_SMTP_PORT`：发现文档里声明的 SMTP 端口（默认 25）。
- `MAIL_WORKER_INTERVAL`、`FED_REFRESH_INTERVAL`、`FED_RATE_PER_HOUR`、`FED_DISCOVERY_TIMEOUT`：可调参数。

## 8. 版本与兼容

- 当前版本 `version: 1`；签名头以 `v1` 开头，便于后续扩展。
- 未实现签名校验的传统洋葱邮局继续通过 `relays.json` 走普通 SMTP。
- 未来版本计划：节点密钥轮换公告、JSON 联邦 API、DMARC/SPF 风格的域策略、节点信誉。
