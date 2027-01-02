# Onion Post Federation Adapter (for existing onion mail services)

A lightweight federation adapter for an existing onion mail service (Postfix/Dovecot, Exim, custom SMTP server, etc.) so it can join Onion Post Federation v1 **without replacing its mail stack**.

- Pure Python standard library + bundled `fedcrypto.py`, which uses a vetted Ed25519 backend (`libsodium`, PyNaCl or `cryptography`)
- Does not modify or replace your existing mail server or user database
- Adapter responsibilities: node identity/discovery document, seed directory announce/sync, outbound signing, inbound signature verification/policy/rate-limit/dedup, forwarding to the existing SMTP server
- Existing MTA keeps handling: mailboxes, user auth, webmail, IMAP/POP3, local delivery and queue retries

## How it works

```
                 Tor hidden service port 80
federated nodes <----> adapter HTTP  /.well-known/onionpost.json
                       (127.0.0.1:8180)

                 Tor hidden service port 25
federated nodes ------> adapter inbound SMTP (127.0.0.1:2526)
                        verify signature / allowlist / rate limit / dedup
                        ------> existing MTA local SMTP (127.0.0.1:25) -> user mailboxes

existing MTA    ------> adapter outbound relay (127.0.0.1:2527)
(for federated targets) resolve target node, add X-OnionPost-Origin / X-OnionPost-Sig
                        ------> deliver over Tor SOCKS to peer hidden service port 25
```

The adapter handles **federated mail only**: inbound port 2526 only accepts messages with a valid Onion Post signature. If your existing MTA still needs to receive legacy unsigned mail, keep its original inbound path/port; do not route all port 25 traffic through the adapter.

## Files

- `adapter.py`: adapter main program (`--serve` runs discovery HTTP, inbound SMTP, outbound relay and background worker)
- `fedcrypto.py`: Ed25519 via libsodium / PyNaCl / cryptography (same as the main project; no custom crypto)
- `adapter.example.json`: example config
- `onionpost-adapter.service.example`: example systemd unit

## Quick start

### 1. Prepare directory and config

Copy this directory to your server (e.g. `/opt/onionpost-adapter`) and edit the config:

```bash
cp adapter.example.json adapter.json
```

At minimum set:

- `domain`: your short mail domain suffix (e.g. `legacyonion`); federated verification expects sender addresses at this domain, `<domain>.onion` or your onion address
- `name`: node display name
- `onion` or `onion_file`: your v3 `.onion` address (direct value or path to your hidden service `hostname` file)
- `key_file`: node Ed25519 key path (generated on first run, mode 600)
- `seed_nodes`: seed directory nodes (default public seed: `hjgpdipiedartwqgrzjnwluwieyrvdioaimvds7fdnigajjvw2xy4cid.onion`)
- `legacy_smtp_host` / `legacy_smtp_port`: your existing MTA's local SMTP address (verified inbound mail is forwarded here)
- `local_domains`: recipient domains accepted by this node (defaults include `domain`, `domain.onion`, your `.onion`)
- `smtp_port`: advertised SMTP port in the discovery document, usually `25`
- listeners: `http_listen`, `inbound_listen`, `outbound_listen` (bind `127.0.0.1` by default)

### 2. Configure Tor hidden service

Map ports to the adapter in your existing hidden service (or a new one):

```text
HiddenServiceDir /path/to/your/hs
HiddenServicePort 80 127.0.0.1:8180
HiddenServicePort 25 127.0.0.1:2526
```

- Port 80 must serve `http://<your-onion>/.well-known/onionpost.json`; if an existing web server already owns port 80, reverse-proxy `/.well-known/onionpost.json`, `/federation.json`, `/directory.json` and `/fed/pgp-key/` to `127.0.0.1:8180` with Nginx/Caddy and keep other paths on the old web server.
- Port 25 points to the adapter inbound SMTP (`127.0.0.1:2526`). Your existing MTA listens locally on `127.0.0.1:25` (or `legacy_smtp_port`) to receive forwarded mail.
- If port 25 used to point directly to the old MTA, change it to the adapter; keep the old MTA on localhost only.

### 3. Route federated outbound mail from the existing MTA to the adapter

To the existing MTA the adapter is a local SMTP smarthost (`127.0.0.1:2527`). Route non-local Onion Post targets to it, for example:

**Postfix example**

`/etc/postfix/transport`:

```text
# Onion Post short domains
onionpost   smtp:[127.0.0.1]:2527
bluemails   smtp:[127.0.0.1]:2527
# Legacy onion mail domains (optional)
mail2tor.email  smtp:[127.0.0.1]:2527
```

`/etc/postfix/transport_regexp` (match any `.onion` destination; include both maps):

```text
/\.onion$/   smtp:[127.0.0.1]:2527
```

Then:

```bash
postmap /etc/postfix/transport
postconf -e 'transport_maps = hash:/etc/postfix/transport, regexp:/etc/postfix/transport_regexp'
systemctl reload postfix
```

Make sure your local domains in `mydestination`/`virtual_mailbox_domains` are not captured by the transport map; local mail stays local.

**Recipient domain when forwarding inbound mail to the old MTA**

If the old MTA only accepts local domain `legacyonion` while federated nodes send to `bob@<your-onion>.onion`, set:

```json
"recipient_domain_map": {"legacyonion.onion": "legacyonion"},
"forward_recipient_domain": ""
```

or simply:

```json
"forward_recipient_domain": "legacyonion"
```

The adapter rewrites only the envelope recipient domain when forwarding to the old MTA; original message headers are preserved.

### 4. Check, announce and start

```bash
cd /opt/onionpost-adapter
python3 adapter.py --config adapter.json --check       # validate config/key and print discovery doc
python3 adapter.py --config adapter.json --show        # print discovery JSON only
python3 adapter.py --config adapter.json --announce    # announce to seed directory
python3 adapter.py --config adapter.json --sync-peers  # sync peers from seed directory
python3 adapter.py --config adapter.json --serve       # run HTTP + inbound/outbound SMTP + worker
```

With `--serve`, the background worker announces, syncs peers and refreshes them periodically; failed initial attempts retry quickly until success. See `onionpost-adapter.service.example` for systemd.

Local verification:

```bash
curl -s http://127.0.0.1:8180/.well-known/onionpost.json
curl -s http://127.0.0.1:8180/_health
```

Verification through Tor:

```bash
curl -s --socks5-hostname 127.0.0.1:9050 \
  http://<your-onion>/.well-known/onionpost.json
```

### 5. Leaving the federation

```bash
python3 adapter.py --config adapter.json --unannounce
```

Sends a signed removal request to the seed directory using the node key; then stop the adapter. For temporary downtime you can skip this; the seed directory prunes unreachable nodes after 30 days.

## Configuration reference

| Field | Default | Meaning |
|---|---|---|
| `domain` | required | Short mail domain suffix (e.g. `legacyonion`) |
| `name` | same as domain | Node display name |
| `onion` / `onion_file` | one required | Your v3 `.onion` address or a `hostname` file containing it |
| `key_file` | `fed/key.json` | Ed25519 node key file, auto-generated, mode 600 |
| `smtp_port` | `25` | Advertised SMTP port in discovery document |
| `policy` | `open` | `open` or `allowlist` (only peers in `peers.json` accepted) |
| `seed_nodes` | `[]` | Seed directory onion addresses |
| `announce` | `true` | Auto-announce to seed directory |
| `tor_socks_host` / `tor_socks_port` | `127.0.0.1:9050` | Local Tor SOCKS5 endpoint |
| `discovery_timeout` | `20` | Timeout seconds for discovery/seed requests |
| `discovery_map` | `{}` | Testing/special setup only: `{"onion": "127.0.0.1:port"}` overrides HTTP discovery address |
| `http_listen` | `127.0.0.1:8180` | Discovery HTTP listener |
| `inbound_listen` | `127.0.0.1:2526` | Federated inbound SMTP gateway (hidden service port 25 points here) |
| `outbound_listen` | `127.0.0.1:2527` | Outbound signing relay for the legacy MTA |
| `legacy_smtp_host` / `legacy_smtp_port` | `127.0.0.1:25` | Existing MTA local SMTP for forwarding verified inbound mail |
| `legacy_smtp_timeout` | `30` | Timeout seconds for legacy SMTP forwarding |
| `local_domains` | auto includes domain/onion | Inbound recipient domains only; prevents open relay |
| `recipient_domain_map` | `{}` | Rewrite envelope recipient domain when forwarding to legacy MTA |
| `forward_recipient_domain` | `""` | Force a single envelope recipient domain when forwarding (takes precedence over map) |
| `relays` | `{}` | Legacy onion relay mapping like `relays.json`: `{"domain": {"host": "xxx.onion", "port": 25}}` |
| `peers_file` | `peers.json` | Registered/synced peer list |
| `db_file` | `adapter.db` | Deduplication SQLite database (Message-ID idempotency) |
| `rate_per_hour` | `60` | Max inbound messages per origin per hour |
| `max_message_bytes` | `20971520` | Max message size |
| `pgp_proxy_url` | `""` | Optional: proxy `/fed/pgp-key/<user>` to legacy key endpoint, `{user}` placeholder |
| `announce_interval` / `sync_interval` / `refresh_interval` | `86400/600/600` | Re-announce, peer sync, peer refresh intervals in seconds |
| `worker_interval` | `20` | Worker loop interval in seconds |
| `outbound_user` / `outbound_pass` | `""` | Optional SMTP AUTH requirement for legacy MTA connecting to outbound relay |
| `log_file` | `""` | Optional append-only log file |

## CLI

```bash
python3 adapter.py --config adapter.json --serve
python3 adapter.py --config adapter.json --announce
python3 adapter.py --config adapter.json --unannounce
python3 adapter.py --config adapter.json --sync-peers
python3 adapter.py --config adapter.json --show
python3 adapter.py --config adapter.json --check
```

## Behavior and security notes

- The adapter binds `127.0.0.1` by default and is exposed only through Tor hidden service ports 80/25; do not expose it directly to the public Internet.
- Inbound gateway only accepts recipients in `local_domains` and requires a valid `X-OnionPost-Origin` / `X-OnionPost-Sig`, rejecting unsigned, forged or sender-domain-mismatched mail; supports `allowlist`, per-origin rate limit and `(recipient, Message-ID)` dedup.
- Outbound relay trusts the local legacy MTA by default; if you bind it beyond localhost, set `outbound_user`/`outbound_pass` or firewall it.
- Outbound sender domain must be your node `domain`, `domain.onion` or `.onion` address; otherwise federated recipients would reject the signature, and the adapter returns 550 with a reason.
- The adapter has no persistent outbound queue: delivery failures return 4xx/5xx to the legacy MTA, which retries with its own queue; federated recipients deduplicate by Message-ID.
- The legacy MTA remains responsible for local user auth, spam/virus filtering and mailbox quotas; the adapter only implements the federation protocol layer.
- Protect and back up `key_file`, `peers_file` and `adapter.db`; losing the node key breaks node identity and signatures and requires regenerating and re-announcing.

## Troubleshooting

- **`--check` says invalid onion**: make sure `onion` / `onion_file` is a 56-char v3 `.onion`, not a custom short name.
- **`--announce` times out**: verify local Tor SOCKS port (`tor_socks_port`) and that hidden service port 80 points to `http_listen`; test locally with `curl http://127.0.0.1:8180/.well-known/onionpost.json` and then through Tor.
- **Seed verification fails**: the seed fetches your `/.well-known/onionpost.json` over Tor; ensure port 80 is reachable through Tor and the discovery `onion` matches your real onion address.
- **Federated inbound mail not arriving**: ensure hidden service port 25 points to `inbound_listen` (the adapter), not directly to the old MTA; check adapter logs for rejection reasons (missing signature, sender domain mismatch, allowlist, rate limit).
- **Legacy MTA does not receive forwarded mail**: verify `legacy_smtp_host:legacy_smtp_port` is reachable and `local_domains` / `recipient_domain_map` let the legacy MTA accept the recipient domain.
- **Peer rejects our signature**: sender address domain must be `domain`, `domain.onion` or `.onion`; ensure the legacy MTA does not rewrite From/To/Subject/Date/Message-ID or the body after handing the message to the adapter (the adapter delivers directly to the peer after signing).
