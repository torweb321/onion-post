# Onion Post Federation Protocol v1

English | [简体中文](FEDERATION_zh.md)

Onion Post Federation Protocol v1 lets multiple Onion Post nodes exchange mail over Tor while remaining compatible with legacy onion mail services (mail2tor, torbox, etc.).

## 1. Transport layer

- SMTP over Tor: every node exposes port 25 on its hidden service (mapped to local `MAIL_SMTP_PORT`, default `2525`).
- Nodes only accept mail for local users and never act as an open relay; `RCPT TO` for an unknown local user returns `550`.
- Outbound delivery connects to the peer SMTP via the local Tor SOCKS5 proxy (`TOR_SOCKS_HOST:TOR_SOCKS_PORT`, default `127.0.0.1:9050`).
- Legacy onion mail services (domains manually listed in `relays.json`) continue over plain SMTP without signature verification; received mail is marked as unverified external origin.

## 2. Node identity and discovery

### 2.1 Node key

- Each node generates an independent Ed25519 federation key on first start, stored in `fed/key.json` (mode 600):
  - `seed`: base64 of the 32-byte private key seed
  - `pub`: base64 of the 32-byte public key
  - `key_id`: first 16 hex characters of `sha256(pub)`
- This key is separate from the hidden service key; rotating it does not affect the `.onion` address.

### 2.2 Discovery document

- Each node serves its discovery document from its own web service: `http://<onion>/.well-known/onionpost.json` (aliases: `/federation.json`, `/directory.json`).
- Example response:

```json
{
  "protocol": "onionpost-federation",
  "version": 1,
  "domain": "onionpost",
  "name": "onionpost",
  "onion": "<56-char v3 onion>.onion",
  "smtp_port": 25,
  "key_id": "286f3dc989bad6db",
  "fed_key": "<base64 Ed25519 public key>",
  "policy": "open"
}
```

- `policy`: `open` (any federated node with a valid signature may deliver) or `allowlist` (only registered nodes).
- Policy file: `fed/policy.json`, containing `{"policy": "open"}` or `{"policy": "allowlist"}`.

### 2.3 Peer registration

- On the `/peers` page, enter the peer's node name, mail domain and onion hostname. The local node fetches the peer discovery document over Tor and verifies:
  1. `protocol == "onionpost-federation"`;
  2. the document `onion` matches the entered onion address;
  3. the document `domain` matches the entered mail domain;
  4. `fed_key` is a valid 32-byte public key and `key_id == sha256(pub)[:16]`.
- On success the peer is stored in `peers.json` as `name/domain/onion/smtp_port/fed_key/key_id/policy/verified_at/status` and automatically used as a delivery route (no need to edit `relays.json`).
- Unregistered nodes can still be reached directly at `user@<peer-onion>.onion`: the local node fetches and validates the peer's discovery document over Tor, then delivers to its declared `smtp_port`; the recipient's inbound verification likewise resolves the sender's public key from its discovery document when needed.
- A background worker refreshes registered peers' discovery documents every `FED_REFRESH_INTERVAL` seconds (default 600) to detect key rotation and offline status.

### 2.4 User OpenPGP public key lookup

- Every node exposes a public read-only endpoint: `GET http://<onion>/fed/pgp-key/<user>`, returning `{"user": "<user>", "pubkey": "<ASCII-armored public key>"}`; if the user has not published a key it returns `404 {"error":"no key"}`.
- When "Encrypt with recipient's OpenPGP public key" is checked on the compose page, the browser sends the full recipient address to the local node `GET /pgp/key/<address>` (login required):
  - if the address belongs to this node (`domain`, `domain.onion`, or this node's onion address), the local `pgp_keys` table is queried;
  - if the address belongs to a registered federated peer, the local node requests `<user>` from the peer's `/fed/pgp-key/<user>` over Tor and caches the result in memory for 600 seconds; if the peer is unregistered or unreachable, `unknown peer` / `peer unreachable` is returned and the frontend shows the corresponding message.
- Public keys are served directly by the recipient's node over its Tor hidden service; private keys always remain in the user's browser `localStorage` and are never uploaded or transferred across nodes.

### 2.5 Seed directory and automatic registration

- The public node directory is provided by a "seed directory node"; the first public seed node is the phone node `hjgpdipiedartwqgrzjnwluwieyrvdioaimvds7fdnigajjvw2xy4cid.onion`. A seed node enables directory features with environment variable `FED_DIRECTORY=1` (disabled by default on ordinary nodes; related endpoints return `404 {"error":"directory disabled"}`).
- Node announcement: `POST http://<seed>/federation/announce` with a JSON body (fields same as the discovery document: `onion/domain/name/smtp_port/key_id/fed_key/policy`).
  - On receipt the seed fetches the announcing node's `/.well-known/onionpost.json` over Tor and verifies onion address, domain, `key_id` and `fed_key` match before storing it; self-reported keys are never trusted;
  - At most one announcement per onion address per 60 seconds (excess returns `429`); default directory capacity is 500 nodes (`FED_REGISTRY_MAX`, excess returns `507`); verification failure returns `400 {"error":"verification failed: ..."}`;
  - Success returns `200 {"ok": true, "node": {"name": ..., "domain": ..., "onion": ..., "key_id": ...}}`.
  - Node self-removal (v1 extension): before uninstalling, a node can sign a removal request with its own Ed25519 key and `POST` it to `/federation/announce`:
    `{"action":"remove","onion":...,"domain":...,"key_id":...,"ts":<unix seconds>,"sig":"<base64>"}`.
    The signed message is five lines joined by `\n`: `onionpost-unannounce-v1`, `onion:<onion>`, `domain:<domain>`, `key_id:<key_id>`, `ts:<ts>`.
    The seed verifies `ts` is within ±600 seconds, `domain` and `key_id` match the registered record, and `sig` verifies against the stored `fed_key`; it then deletes the node and returns `200 {"ok": true, "removed": true, "onion": ...}`. Unknown nodes return `200 {"ok": true, "removed": false}`; invalid signatures return `403 {"error":"bad signature"}`; domain/key mismatches return `400 {"error":"node info mismatch"}`; stale timestamps return `400 {"error":"stale request"}`; the seed cannot remove itself (`200 {"ok": true, "seed": true, "removed": false}`). Removal also clears the 60-second announce rate limit for that onion address so a reinstall can announce immediately.
- Directory query: `GET http://<seed>/federation/nodes` (aliases: `/federation/nodes.json`, `/.well-known/onionpost-nodes.json`), returning:

```json
{
  "protocol": "onionpost-federation",
  "version": 1,
  "kind": "directory",
  "seed": "<seed onion>",
  "updated": 1798768000.0,
  "nodes": [
    {"name": "onionpost", "domain": "onionpost", "onion": "<seed onion>",
     "key_id": "...", "fed_key": "...", "smtp_port": 25, "policy": "open",
     "verified_at": 1798768000.0, "status": "ok", "seed": true}
  ]
}
```
- Client configuration (`config.env` or environment variables):
  - `FED_SEED_NODES`: comma-separated seed directory onion addresses;
  - `FED_ANNOUNCE=1`: announce automatically after startup (enabled by default whenever `FED_SEED_NODES` is set); failed announcements retry on each worker cycle (about 20 seconds) until success, and after success the node re-announces every `FED_ANNOUNCE_INTERVAL` (default 86400 seconds);
  - `FED_AUTO_PEERS=1`: periodically sync nodes from the seed directory (off by default; enabled by the installer when joining the public directory); runs every `FED_SEED_SYNC_INTERVAL` (default same as `FED_REFRESH_INTERVAL`), and failed initial attempts also retry on each worker cycle until the seed is reachable;
  - During sync each node's discovery document is fetched and verified before being written to `peers.json` with `"source": "seed"`; manually registered peers are kept; at most 50 nodes are added per cycle;
  - CLI: `python3 mail.py --announce` announces immediately and prints JSON; `python3 mail.py --sync-peers` syncs the directory immediately; `python3 mail.py --unannounce` sends the signed removal request immediately (called automatically by `uninstall.sh` before deleting keys).
- The seed node checks its directory every 60 seconds: nodes not re-verified for more than `FED_REGISTRY_REFRESH` (default 21600 seconds) are re-fetched and their `verified_at` / `status` updated; nodes unreachable for more than 30 days are removed automatically.

### 2.6 Directory mirror and GitHub sync

- `nodes.json` in the repository root is a public mirror of the seed directory, using the same format as `GET /federation/nodes` (public node metadata only: display name, domain, onion address, `key_id`, `fed_key`, SMTP port, policy, verification time, status — no users, mail or private keys).
- Sync script: `bash sync-directory.sh` (optional `--out FILE`, `--push`):
  - fetches the seed node's `/federation/nodes` through the local Tor SOCKS proxy, validates the structure and normalizes it into `nodes.json`;
  - when the node list is unchanged (ignoring timestamps such as `updated`/`verified_at`), the file is not rewritten and no commit is created;
  - with `--push`, runs `git add nodes.json` and, if changed, commits and pushes automatically;
  - environment variables `SEED_ONION`, `TOR_SOCKS_HOST`, `TOR_SOCKS_PORT` override the default seed and SOCKS address;
  - the installer's `--push-github` flag invokes `sync-directory.sh --push` automatically after installation/announcement (intended for a sync machine with the repository and GitHub credentials); schedule it with cron/systemd every 10 minutes so newly announced nodes are included in the GitHub mirror automatically.
- When a node is removed from the seed directory, the next sync removes it from `nodes.json`; the GitHub mirror is for public display, manual inspection and as a fallback bootstrap source — live node sync still uses the seed node API.

## 3. Message format and signatures

### 3.1 Message headers

Outbound mail adds the following headers on top of standard RFC 5322 headers:

- `Date`: RFC 2822 time (derived from message creation time; unchanged across retries)
- `Message-ID`: `<32 random hex chars@node domain or onion address>` (generated and stored when the external message is created; unchanged across retries)
- `X-OnionPost-Origin: <sending node onion>`
- `X-OnionPost-Sig: v1; key=<key_id>; bh=<body sha256>; sig=<base64 Ed25519 signature>`
- `X-OnionPost-Enc: 1`: attached only when the body is ciphertext encrypted with the recipient's OpenPGP public key; the receiving node marks the message as encrypted and prompts decryption with the local private key; not included in signature computation, defaults to unencrypted when absent.

### 3.2 Canonical signed content

The signed content is UTF-8 text, joined line by line with `\n`:

```
onionpost-fed-v1
origin:<lowercase origin onion>
from:<lowercase From address>
to:<lowercase To address>
subject:<Subject, consecutive whitespace collapsed to a single space>
date:<Date, consecutive whitespace collapsed to a single space>
message-id:<Message-ID, consecutive whitespace collapsed to a single space>
body-sha256:<body sha256 hex>
```

- Body normalization: `\r\n` and `\r` are converted to `\n`, all trailing `\n` are stripped, then sha256 is computed.
- Signature algorithm: Ed25519 (RFC 8032); `sig` is base64 of the 64-byte signature.
- Implementation: `fedcrypto.py` (pure Python standard library, no third-party dependencies).

### 3.3 Attachments

- Body and attachments are transported using standard MIME `multipart/mixed`.
- Attachment limits match the web UI: at most 10 files, ≤10 MB each, extension allowlist `jpg/jpeg/png/gif/pdf/txt/zip/docx/xlsx`.
- Inbound mail violating these limits is rejected (`550 5.7.1 attachment rejected` / `552 5.3.4 too many attachments`).

## 4. Inbound verification flow

After `DATA`:

1. If `X-OnionPost-Origin` is present (and the connection is not authenticated with a local account):
   - verify origin is a valid 56-character v3 `.onion`;
   - obtain the origin public key: prefer the `peers.json` cache, otherwise fetch the peer discovery document in real time;
   - verify the `From` address domain belongs to that node (`peer.domain`, `peer.domain + ".onion"` or `origin`);
   - verify `X-OnionPost-Sig` has `key` equal to the peer's `key_id`, `bh` equal to the body hash, and a valid Ed25519 signature;
   - any failure: `550 5.7.1 OnionPost federation signature invalid`, nothing stored;
   - if local policy is `allowlist` and origin is not registered: `550 5.7.1 sender node not in allowlist`;
   - rate limit per origin node (default 60 messages per node per hour, `FED_RATE_PER_HOUR`); excess returns `451 4.7.1`.
2. If unsigned and not AUTH:
   - if the `MAIL FROM` domain is a registered federated node (or its onion address): `550 5.7.1 signature required for federation mail`;
   - otherwise treat as a legacy external mail source: accept but mark as unverified (`fed_verified=0`).
3. Idempotent deduplication: if the same recipient + same `Message-ID` already exists, return `250 OK duplicate ignored` without storing a duplicate.
4. Check recipient quota and attachment limits; on success store in `messages` (recording `msgid`, `fed_origin`, `fed_verified`) and save attachments.

## 5. Retries and bounces (DSN)

- Persistent outbound queue: 4xx/network errors retry after `60s / 5m / 15m / 1h / 4h`, up to 5 attempts (`MAX_TRIES`).
- After 5xx or exhausted retries the message is marked `failed=1` and a bounce is delivered to the local sender:
  - From: `postmaster@<DOMAIN>`
  - Subject: `Delivery Status Notification (Failure): <original subject>`
  - Body includes recipient, original subject, error reason, attempt count and original `Message-ID`.

## 6. Database fields

Added to the `messages` table (auto-migrated):

| Field | Description |
|---|---|
| `msgid` | Message-ID; generated when creating outbound mail, taken from headers on inbound |
| `fed_origin` | Verified origin node onion (empty when unverified) |
| `fed_verified` | 1 = federation signature verified, 0 = local/unverified |

Unique index: `(recipient, msgid) WHERE msgid != ''`.

## 7. Test hooks (local integration testing only)

- `FED_DISCOVERY_MAP`: JSON mapping onion addresses to `127.0.0.1:port`, used to fetch discovery documents without Tor; delivery also resolves target hosts to `127.0.0.1` (port still taken from the node's declared `smtp_port`).
- `FED_SMTP_PORT`: SMTP port declared in the discovery document (default 25).
- `MAIL_WORKER_INTERVAL`, `FED_REFRESH_INTERVAL`, `FED_RATE_PER_HOUR`, `FED_DISCOVERY_TIMEOUT`: tunable parameters.

## 8. Versioning and compatibility

- Current version `version: 1`; the signature header starts with `v1` for future extension.
- Legacy onion mail services without signature verification continue over plain SMTP via `relays.json`.
- Future plans: node key rotation announcements, JSON federation API, DMARC/SPF-style domain policies, node reputation.
