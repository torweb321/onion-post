# Onion Post

English | [简体中文](README_zh.md) | [Main website](https://torweb321.github.io/onion-post/)

A self-hosted anonymous mail system running over Tor Hidden Services: pure Python standard library + SQLite, zero third-party Python dependencies, designed to run on any Linux or Unix system — old Android phones (Termux, no root), Linux PCs/servers and macOS; on Windows use WSL — with multi-node federation and automatic discovery through a seed directory.

## Website and mirrors

- **Main website (GitHub Pages)**: https://torweb321.github.io/onion-post/
- **Onion mirror (phone seed node)**: http://hjgpdipiedartwqgrzjnwluwieyrvdioaimvds7fdnigajjvw2xy4cid.onion/site/
- Also available from the PC node while it is online: http://lm4iefzms6bqr5kembc4s3yebick453m4eoo22k2qd4w2i7gu3edprqd.onion/site/
- **Onion root (user home page)**: on an onion node, unauthenticated visitors to `/` see a simple user-facing home page with prominent Create account/Log in buttons linking to `/register` and `/login`, plus a secondary link to the project site at `/site/`; the page is bilingual and renders without JavaScript. Logged-in users still go to `/inbox`.
- `/site/` keeps the full project website and self-hosting guide; any node running the current mail.py with the site/ directory serves the same static mirror at `/site/`; localhost or non-onion Host requests to `/` still redirect to the login page.
- The website ships static Chinese (`index.html`) and English (`index_en.html`) pages, so language switching and the node directory work with JavaScript disabled; mailbox UI icons use CSS/PNG instead of SVG.


## Community

- **SimpleX group**: https://smp16.simplex.im/g#DPrh7ZNFcFrrQBZekxwqxXH_W4CnbhbiYjUGq-BlU0g
- **SimpleX contact (maintainer)**: https://smp16.simplex.im/a#hTQZY7BG5mIpTasffZ0TkfVK2KRTBkzBuNviYTSfU3A
- **GitHub Issues**: https://github.com/torweb321/onion-post/issues

Install SimpleX Chat first; the group link joins the public group, and the contact link starts a private chat with the maintainer.

## Donations

Donations are optional and help cover node hosting, development and maintenance. They do not buy paid service or priority support. Only send to the addresses published in this repository and on the official website; verify the full address before sending.

- **Monero (XMR)**: `45u4uhsL1XA6TPJ1Pk5qTuhtCA1BiHz97N3GAp1aUiUifSSZhZHi9hSYCqbbwN4KA37EJJ4teopVrFhM5VfNi4GE4KTVTfe`
- **Bitcoin (BTC)**: `bc1qat4jdakkwxxlmqxjrf85ul7q6hmrjygju7357a`

## Features

- **Anonymous mailbox**: Tor v3 hidden service, no public IP, domain or port forwarding required
- **Web mail**: registration/login, password change, recovery codes, inbox, sent, drafts, archive, trash, search, stars, reply/forward
- **Attachments & quotas**: up to 10 MB per attachment (extension allowlist), per-user quotas; defaults: 200 MB/user, 20 MB per message
- **Standard mail protocols**: SMTP inbound, SMTP outbound, POP3, IMAP (INBOX/SENT/TRASH/ARCHIVE/DRAFTS) for Thunderbird and other clients
- **Delivery queue**: persistent SQLite queue, automatic retries on 4xx/network errors, DSN bounce on 5xx or retry exhaustion
- **OpenPGP end-to-end encryption**: generate/import keys in the browser (bundled OpenPGP.js), public keys discoverable across federated nodes, private keys stay in browser local storage
- **Federation Protocol v1 (OnionPost Federation)**: Ed25519 node signatures, discovery documents, anti-spoofing, idempotent deduplication, per-origin rate limiting, `open`/`allowlist` policies, compatible with legacy onion mail services (`relays.json`)
- **Seed directory & auto-discovery**: a seed node maintains a public node directory; new nodes announce themselves automatically and other nodes sync verified peers without manual peer configuration
- **One-click installer for old phones**: `install-termux.sh` generates hidden service keys and federation identity, configures Tor/ports/admin/autostart, and optionally joins the public directory automatically
- **Bilingual UI**: English/Chinese, auto-selected from browser language and switchable with a remembered preference
- **Registration welcome message**: self-registered users receive a bilingual Chinese/English local inbox message; admins can disable it in Settings
- **Backup & restore**: `backup.sh` / `restore.sh` package database, attachments, hidden service keys, federation keys and configuration
- **One-click uninstall**: `uninstall.sh` stops services, creates a safety backup, removes runtime config/keys/data/logs and Termux:Boot autostart, optionally sends a signed removal request to the seed directory, and keeps source, `.git` and backups intact
- **Adapter for existing onion mail services**: `tools/onionpost-adapter/` is a pure standard-library federation adapter that adds discovery, seed announce/sync, outbound signing and inbound verification/forwarding to an existing onion mail server without replacing its MTA
- **One-time notes/files**: `/oneshot` generates one-time links `/s/<token>`; user data export via `/export` (ZIP)

## One-click install (Linux / Unix command line)

Works on any Linux or Unix system with `bash`, `python3`, `tor` and `curl` — Termux on an old Android phone (no root), any Linux distribution, or macOS; on Windows use WSL. Each node must use a unique mail domain suffix (the installer generates a random default such as `onionpost1a2b`; the seed directory rejects a suffix already used by another node). Place this project in a folder and run:

```bash
bash install.sh          # same as: bash install-termux.sh
```

**Getting the project onto an Android phone first (important)**

The installer does not download the repository by itself; put the whole project directory on the phone first (do not copy only \`install.sh\`). Common options:

\`\`\`bash
# Option A: clone directly in Termux (recommended)
pkg install git
git clone https://github.com/torweb321/onion-post.git ~/onion-post
cd ~/onion-post
bash install.sh

# Option B: download the GitHub ZIP and unzip it
pkg install unzip
curl -L -o onion-post.zip https://github.com/torweb321/onion-post/archive/refs/heads/main.zip
unzip onion-post.zip
cd onion-post-main
bash install.sh
\`\`\`

You can also push files from a PC with ADB (\`adb push\` to \`/sdcard/\`, then copy them into \`~/onion-mail/\` from Termux). Installing directly in Termux does **not** require ADB, a USB cable or USB debugging. USB debugging, the ADB tool on a PC and a data cable are only needed for PC-assisted pushing/updating, or for LAN bridge mode (which also needs \`adb reverse tcp:9001 tcp:9001\`). If you download the ZIP in the phone browser, run \`termux-setup-storage\` in Termux first; the file is usually under \`~/storage/downloads/\`.

**Prerequisites & dependency handling**

- Base tools: `bash`, `python3`, `tor`, `curl`.
- On Termux the installer runs `pkg install` for `python tor curl termux-tools snowflake-client`.
- On Debian/Ubuntu it detects missing `python3`/`tor`/`curl` and asks to install them via `sudo apt-get`; other systems should install them first (for example macOS with Homebrew).
- **Snowflake mode** (default) requires `snowflake-client`. When it is missing, the installer automatically tries to install it (on Termux via `pkg`, on Debian/Ubuntu via `sudo apt-get install snowflake-client`); if apt is blocked by unrelated broken packages (detected with a non-root simulation) or the apt install fails, it skips apt and automatically falls back to `apt-get download snowflake-client` and extracts the binary to `~/.local/bin/snowflake-client` without root; only if all automatic methods fail does interactive mode ask whether to switch to LAN bridge mode, while non-interactive mode exits with manual installation instructions.
- **LAN bridge mode** requires a reachable Tor bridge (e.g. `tor-bridge` on `127.0.0.1:9001`); phones additionally need `adb reverse tcp:9001 tcp:9001`.
- Termux:Boot autostart is only configured on Termux; on Linux use systemd/cron to run `bash start.sh` at boot.

The script asks the following (every prompt has a default — press Enter to accept):

- **Mail short domain suffix** (default `onionpost`; addresses are `user@suffix`; **locked after installation and cannot be changed**)
- **Station display name** (default “洋葱驿站 / Onion Post”; leave empty to use the default)
- **Admin username and password** (creates the account and prints 8 recovery codes)
- Whether to customize ports (defaults: Web `8100`, SMTP `2525`, POP3 `1110`, IMAP `1143`, local Tor SOCKS `9050`; hidden service external Web `80`, SMTP `25`). Occupied ports are detected: interactively the installer asks again for a free port (for example suggests `9060` when system Tor already uses `9050`), non-interactively it exits with a clear error
- Tor access mode: `Snowflake direct` (default, no PC required; missing `snowflake-client` is detected and handled) or `LAN bridge`
- Federation policy: `open` (default) or `allowlist`
- Whether to automatically announce and join the public node directory (default yes; the first seed directory node is `hjgpdipiedartwqgrzjnwluwieyrvdioaimvds7fdnigajjvw2xy4cid.onion`)
- Whether to automatically sync other nodes from the directory (default yes)
- Whether to configure Termux:Boot autostart (install and open Termux:Boot once first)

When finished, the installer generates the `.onion` hidden service address, Ed25519 federation node key, `config.env`, `torrc`, start/watchdog scripts, starts the services, announces to the seed directory, and prints the onion address, admin recovery codes and common commands.

**Android background settings (important — keep the node alive)**

When running the node long-term in Termux on Android, allow Termux to run in the background; otherwise Android may kill `mail.py` and Tor when the screen is locked or the app is cleaned up, taking the node offline:

- Settings → Apps → Termux → Battery → allow background activity / unrestricted (disable battery optimization).
- Allow Termux autostart, related launch and background running; menu names vary by vendor (Xiaomi/Redmi, OPPO/OnePlus, vivo, Huawei, Samsung, etc.).
- Lock Termux in the recent-apps view so one-tap cleanup does not kill it.
- Turn off power saving, ultra power saving and deep sleep/standby modes that restrict background work or networking; keep the phone charging for long-term nodes.
- Allow background Wi-Fi/mobile data so Tor stays connected when the screen is off.
- `start.sh` runs `termux-wake-lock` automatically to keep the CPU awake; if the system still kills the process, recheck the permissions above.
- To recover automatically after a reboot, install and open Termux:Boot once; the installer can write `~/.termux/boot/onionpost.sh`.

**Immutable items**: the mail suffix (written to `fed/domain.lock` on first start; mismatched configuration refuses to start) and the `.onion` address (derived from the `hs/` hidden service keys; reinstall/upgrade never regenerates it). Re-running the installer detects an existing installation and only ensures services are running and refreshes the directory announcement — it never overwrites configuration or keys.

On a machine that also has this git repository with a GitHub remote and git credentials (for example your own PC), pass `--push-github` to run `sync-directory.sh --push` right after installation/announcement, updating the GitHub `nodes.json` mirror in one step. Ordinary nodes do not need GitHub credentials — they only announce to the seed directory.

When installing on a Linux PC that already runs a system Tor on `127.0.0.1:9050`, choose a different local SOCKS port (for example `--tor-socks-port 9060`) and use bridge mode, e.g.:

```bash
bash install-termux.sh --skip-deps --no-boot \
  --tor bridge --bridge-port 9001 --bridge-fp <bridge-fingerprint> \
  --tor-socks-port 9060 --port 8300 --smtp-port 2700 --pop3-port 1210 --imap-port 1510
```

The installer checks that the chosen local Web/SMTP/POP3/IMAP/SOCKS ports are free before writing configuration; in interactive mode an occupied port triggers a re-prompt (the Tor SOCKS default changes from `9050` to `9060` when `9050` is already in use).

Non-interactive options are supported (see `bash install-termux.sh --help`):

```bash
bash install-termux.sh -y --skip-deps --no-boot \
  --domain onionpost --name "My Onion Post" --admin admin --admin-password 'your-password' \
  --tor snowflake --policy open --seed hjgpdipiedartwqgrzjnwluwieyrvdioaimvds7fdnigajjvw2xy4cid.onion
```

## Manual setup (Linux / Unix node)

Requires `python3` (3.9+), `tor`, `curl`; no third-party Python packages.

```bash
# 1) Create configuration (or let install-termux.sh generate it)
mkdir -p hs fed tor-data attachments oneshots
cat > config.env <<'EOF'
MAIL_DOMAIN=onionpost
MAIL_NAME=Onion Post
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

# 2) Write torrc (example below) and start Tor to generate the hidden service address
tor -f torrc &

# 3) Start mail service and watchdog
bash start.sh
curl -s http://127.0.0.1:8100/_health
cat hs/hostname
```

Example Snowflake `torrc` (replace paths with the actual directory and `snowflake-client` path on Termux):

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

LAN bridge mode (Tor bridge on a PC, phone connects via `adb reverse tcp:9001 tcp:9001`):

```
UseBridges 1
Bridge 127.0.0.1:9001 <bridge fingerprint, optional>
```

## Configuration

`mail.py` automatically loads `config.env` from its own directory (existing environment variables take precedence):

| Variable | Default | Description |
|---|---|---|
| `MAIL_DOMAIN` | `onionpost` | Mail short domain suffix; locked in `fed/domain.lock` on first start; mismatched values refuse to start |
| `MAIL_NAME` | empty (洋葱驿站 / Onion Post) | Station display name used in header, title and discovery document |
| `MAIL_PORT` | `8100` | Local Web port (listens on `127.0.0.1` only) |
| `MAIL_SMTP_PORT` | `2525` | Local SMTP port |
| `MAIL_POP3_PORT` | `1110` | Local POP3 port |
| `MAIL_IMAP_PORT` | `1143` | Local IMAP port |
| `FED_SMTP_PORT` | `25` | SMTP port advertised in discovery document (hidden service mapped port) |
| `FED_DIRECTORY` | `0` | Set to `1` to make this node a seed directory node, enabling `/federation/announce` and `/federation/nodes` |
| `FED_SEED_NODES` | empty | Comma-separated onion addresses of seed directory nodes |
| `FED_ANNOUNCE` | `1` when seeds are configured | Automatically announce to seed directory |
| `FED_AUTO_PEERS` | `0` | Automatically sync nodes from seed directory into `peers.json` |
| `FED_ANNOUNCE_INTERVAL` | `86400` | Re-announce interval (seconds) |
| `FED_SEED_SYNC_INTERVAL` | same as `FED_REFRESH_INTERVAL` | Directory sync interval (seconds) |
| `FED_RATE_PER_HOUR` | `60` | Inbound message limit per origin node per hour |
| `TOR_SOCKS_HOST` / `TOR_SOCKS_PORT` | `127.0.0.1` / `9050` | Local Tor SOCKS5 address |
| `BRIDGE_PORT` | `9001` | Bridge port used by `netmode.sh` in LAN bridge mode |

Federation policy is stored separately in `fed/policy.json`: `{"policy": "open"}` or `{"policy": "allowlist"}`.

## Federation Protocol v1

Onion Post nodes federate over Tor using SMTP plus a lightweight signing and discovery layer. Full specification: **[docs/FEDERATION.md](docs/FEDERATION.md)** (English) · [简体中文](docs/FEDERATION_zh.md).

- **Transport**: SMTP over Tor hidden service port 25; no open relay; outbound via local Tor SOCKS5.
- **Node identity**: each node generates an Ed25519 key (`fed/key.json`), with `key_id = sha256(pub)[:16]`.
- **Discovery document**: `GET /.well-known/onionpost.json` publishes `domain`, `name`, `onion`, `smtp_port`, `key_id`, `fed_key`, `policy` (`open` / `allowlist`).
- **Signed mail**: outbound mail carries `X-OnionPost-Origin` and `X-OnionPost-Sig: v1; key=<key_id>; bh=<body sha256>; sig=<base64 Ed25519>`; the signed canonical text is prefixed with `onionpost-fed-v1` and includes origin/from/to/subject/date/message-id/body-sha256. `X-OnionPost-Enc: 1` marks OpenPGP-encrypted bodies.
- **Inbound checks**: signature and from-domain verification, `allowlist` policy, per-origin hourly rate limit, `(recipient, Message-ID)` idempotent deduplication, DSN bounce after permanent failure.
- **PGP key lookup**: `GET /fed/pgp-key/<user>` lets peers fetch a user's OpenPGP public key over Tor; private keys never leave the browser.
- **Seed directory**: `POST /federation/announce` + `GET /federation/nodes`; nodes auto-announce and auto-sync verified peers; directory is mirrored to [`nodes.json`](nodes.json).
- **Direct onion addressing**: sending to `user@<peer-onion>.onion` works even if the peer is not in `peers.json`; the local node fetches and validates the peer discovery document over Tor and delivers to its declared SMTP port.

### Connecting an existing onion mail service

If you already run another onion mail service (Postfix/Dovecot, Exim or a custom SMTP server) and do not want to replace it, deploy the pure standard-library adapter in `tools/onionpost-adapter/`: it provides the discovery document, seed announce/sync, an outbound signing relay and an inbound verification/forwarding gateway, while your MTA keeps handling mailboxes, auth and IMAP/POP3. See [tools/onionpost-adapter/README.md](tools/onionpost-adapter/README.md) for deployment steps and a Postfix example.

### Seed directory endpoints

- Each node generates an Ed25519 federation key at `fed/key.json` and serves its discovery document at `/.well-known/onionpost.json`.
- Local address: `user@suffix`; cross-node address: `user@<peer-onion>.onion` (the discovery document `domain` is the short suffix).
- First public seed directory node: `hjgpdipiedartwqgrzjnwluwieyrvdioaimvds7fdnigajjvw2xy4cid.onion`
  - Announce: `POST /federation/announce` (the seed fetches and verifies the node's discovery document)
  - Signed self-removal: `POST /federation/announce` with `action: "remove"` and an Ed25519 signature over the node identity; `uninstall.sh` calls this before deleting keys so the node is delisted immediately
  - Directory query: `GET /federation/nodes` (aliases: `/federation/nodes.json`, `/.well-known/onionpost-nodes.json`)
- CLI: `python3 mail.py --announce` announces immediately; `python3 mail.py --sync-peers` syncs directory nodes immediately; `python3 mail.py --unannounce` sends the signed removal request immediately.

## Node directory mirror (`nodes.json` / GitHub)

The repository root contains `nodes.json`, a public mirror of the seed directory (public node metadata only — no users, messages or private keys):

```bash
# Fetch the seed directory through local Tor and update nodes.json
bash sync-directory.sh

# Commit and push if nodes.json changed
bash sync-directory.sh --push

# Custom seed or SOCKS
SEED_ONION=<seed-onion> TOR_SOCKS_PORT=9050 bash sync-directory.sh --out nodes.json
```

To make new nodes appear on GitHub automatically, run `sync-directory.sh --push` periodically from cron or a scheduled task on a machine with Tor and git credentials, for example:

```cron
*/10 * * * * cd "$HOME/onion-mail" && flock -n /tmp/onionpost-sync.lock bash sync-directory.sh --push >> "$HOME/onion-mail/sync-directory.log" 2>&1
```

The script skips rewriting/committing `nodes.json` when the node list has not changed (ignoring timestamps), so scheduled runs do not create empty commits. New nodes announced to the seed directory are picked up automatically on the next run.

## Backup and restore

```bash
bash backup.sh ~/onion-backups        # writes split age-encrypted data and keys archives (no plaintext tar)
bash restore.sh <decrypted-combined.tar.gz> --force  # backs up current data first and briefly stops services
```

`watchdog.sh` runs `backup.sh` once per day and keeps the latest 10 data/key archives. Backups are split into two age-encrypted archives: `onionpost-data-*.tar.gz.age` (database, attachments, scripts) and `onionpost-keys-*.tar.gz.age` (hidden-service keys, federation key, session key, config, admin list). Encryption happens while writing, so no plaintext tar archive is left in `~/onion-backups/`; `backup-recipient.txt` and `backup-keys-recipient.txt` hold the two public keys. On Termux the latest encrypted files are also published to `/sdcard/onion-backups/`; `tools/backup-sync.sh` on a computer pulls them over ADB and pushes only encrypted files to a private backup repository. Keep both `age` private keys offline, never in the repository or node directory; export them to an offline USB drive or password manager with `tools/export-backup-keys.sh <offline-dir>` (verify `SHA256SUMS`, then remove local private keys with `--remove-local`). Legacy combined backups are removed from the local backup directory and from the private backup repository history. Restore:

```bash
age -d -i <data.age.key> backups/onionpost-data-latest.tar.gz.age > data.tar.gz
age -d -i <keys.age.key> backups/onionpost-keys-latest.tar.gz.age > keys.tar.gz
mkdir restore && tar xzf data.tar.gz -C restore && tar xzf keys.tar.gz -C restore
tar czf onionpost-restore.tar.gz -C restore .
bash restore.sh onionpost-restore.tar.gz --force
```

See [docs/SECURITY.md](docs/SECURITY.md) for the full threat model, password/recovery-code hashing, Ed25519 migration plan and Android/Termux security baseline.

**Always back up `hs/` (determines the `.onion` address) and `fed/key.json` (federation identity) offline** — they cannot be recovered if lost.

## Uninstall

```bash
bash uninstall.sh                 # interactive confirmation; backs up first, then removes runtime files
bash uninstall.sh --yes           # non-interactive
bash uninstall.sh --dry-run       # show what would be stopped/removed without changing anything
```

By default the script:

1. creates a safety backup in `~/onion-backups/` (unless `--no-backup` / `--purge-backups`);
2. if the node joined the public directory (non-seed), sends a signed removal request (`python3 mail.py --unannounce`) to the seed directory before deleting keys, so it is delisted immediately; otherwise the seed auto-prunes it after 30 days;
3. stops `watchdog`, `netmode`, `mail.py`, `tor` and any leftover `snowflake-client` (pid files are verified against process cmdline/cwd, so stale pids of unrelated processes are never killed);
4. removes runtime config/keys/data/logs: `config.env`, `torrc*`, `admin.txt`, `peers.json`, `hs/`, `fed/`, `session.key`, `mail.db*`, `attachments/`, `oneshots/`, `tor-data/`, `*.log`, `*.pid` and network state files;
5. removes `~/.termux/boot/onionpost.sh` if it points to this install (use `--keep-boot` to keep it).

Source code, `docs/`, `.git/`, `nodes.json`, `sync-directory.sh` and existing backups are never deleted. Useful flags: `--keep-data` (keep `mail.db*`, `attachments/`, `oneshots/`; delete config/keys), `--keep-keys` (keep keys, config and mail data; only stop services and clean logs/cache), `--purge-backups` (also delete `~/onion-backups/onionpost-*.tar.gz`), `--remove-cron` (remove user crontab lines referencing this directory's `start.sh`), `--no-unannounce`, `--help`. If this node is the seed directory node, update the GitHub `nodes.json` mirror manually after uninstalling.

## Daily commands

```bash
cd ~/onion-mail
bash start.sh                      # start Tor + mail.py + watchdog
python3 admin_cli.py users         # list users
python3 admin_cli.py quota <user> 500MB
python3 admin_cli.py queue         # delivery queue
python3 admin_cli.py retry all     # retry failed deliveries
bash backup.sh ~/onion-backups
curl -s http://127.0.0.1:8100/_health
```

## Web admin panel

Administrators can open \`/admin\` (sidebar "Admin"). It has five tabs:

- **Overview**: user/message/attachment/draft/one-time/storage statistics, database and disk usage, mail.py / Tor / watchdog process state, Tor bootstrap percentage, network mode, and the open/closed registration toggle.
- **Users**: search by username or display name; create users (a blank password generates one shown once, along with recovery codes); change quotas; disable/enable (disabling bumps the session version and blocks web login, POP3/IMAP and SMTP); reset passwords (blank generates a temporary one); regenerate recovery codes; make/remove admins; delete users (also removes their messages, attachments, drafts, one-time items and PGP key; the current admin cannot delete or disable themselves).
- **Delivery queue**: inspect pending/failed messages (sender, recipient, attempts, next retry, last error); retry one or all; delete one queued message or all failed messages (attachments are removed too).
- **Federation**: view node identity and policy; switch between open and allowlist federation; announce to the seed directory now; sync seed peers; register/remove peers. Seed directory nodes can also view and remove directory registrations.
- **Logs**: tail the last 200 lines of \`mail.log\`, \`tor.log\`, \`snowflake-client.log\`, \`watchdog.log\`, \`netmode.log\`, \`autopurge.log\`, \`admin_audit.log\`, and \`sync-directory.log\` (admin-only, safely truncated).

Every admin action checks the admin session and CSRF, and appends an entry to \`admin_audit.log\` (mode 600, rotated by watchdog). The registration toggle is stored in the \`settings\` table and survives restarts.

## Telegram admin alerts

Set these in `config.env` (mode 600; never commit it):

```bash
TELEGRAM_BOT_TOKEN=...        # from @BotFather
TELEGRAM_CHAT_ID=...          # private chat or group ID; comma-separate multiple IDs
TELEGRAM_PROXY=               # empty for direct access, or socks5h://127.0.0.1:9050 on Termux/Tor
TELEGRAM_ALERTS=1             # set 0 to disable
```

`notify.py` sends alerts for new user registration, permanent outbound delivery failures, admin logins, repeated login failures/lockouts, admin actions recorded in `admin_audit.log`, health-check restarts, daily backup failures, and backup-sync failures. Test with `python3 notify.py "Test alert" "message"`; `--cooldown <seconds>` suppresses repeated events (used for health and backup failures). Tokens are never written to logs or the repository.

## Thunderbird setup

- Proxy: SOCKS `127.0.0.1:9050`, SOCKS v5, remote DNS enabled
- IMAP: `<your onion address>` port `143` (or custom IMAP port), no encryption, normal password, username `user`
- SMTP: `<your onion address>` port `25` (hidden service external SMTP port), no encryption, normal password, username `user`
- Onion address is in `hs/hostname`

## Repository layout

```
.
├── mail.py              # Main app: webmail + SMTP inbound/outbound queue + federation + seed directory
├── notify.py            # Telegram admin alerts (stdlib only, direct or SOCKS5)
├── mailproto.py         # Minimal POP3 / IMAP implementation
├── fedcrypto.py         # Ed25519 backend (libsodium / PyNaCl / cryptography)
├── admin_cli.py         # Admin CLI (quotas, queue, retry, autopurge)
├── static/              # Frontend CSS/JS and bundled OpenPGP.js
├── docs/FEDERATION.md   # Federation Protocol v1 specification (English)
├── docs/FEDERATION_zh.md# Federation Protocol v1 specification (中文)
├── install.sh           # Generic one-click installer entry (Termux / Linux / macOS)
├── install-termux.sh    # One-click installer implementation
├── uninstall.sh         # One-click uninstall (stop services, backup, clean runtime, optional seed delisting)
├── sync-directory.sh    # Sync seed directory to nodes.json (optional --push)
├── tools/onionpost-adapter/ # Pure-stdlib federation adapter for existing onion mail services
├── nodes.json           # Public mirror of the node directory
├── start.sh             # Start Tor / mail.py / watchdog
├── watchdog.sh          # Health checks, auto-restart, log rotation
├── netmode.sh           # Automatic Snowflake / LAN bridge switching
├── backup.sh / restore.sh
├── tools/backup-sync.sh # Pull encrypted phone backups over ADB and push to private backup repo
├── tools/export-backup-keys.sh # Export age backup keys to offline media
├── tools/static_manifest.py # Generate/verify static/manifest.sha256 (optional GPG signing)
├── relays.json          # Legacy onion mail domain mappings
└── config.env           # Runtime config (not committed; generated by installer)
```

Runtime files generated at install time (all git-ignored): `mail.db`, `session.key`, `hs/`, `fed/`, `tor-data/`, `attachments/`, `oneshots/`, `peers.json`, `admin.txt`, `config.env`, `*.log`, `*.pid`.

## Security and privacy notes

- All mail and key material stays on the local machine; the hidden service exposes only Web (80), SMTP (25), POP3 (110), IMAP (143), and the services listen on `127.0.0.1`.
- PGP private keys live only in the user's browser `localStorage`; they are never uploaded or transferred across nodes. Servers store only public keys.
- Admins can enable **PGP-only storage mode** to reject plaintext web/SMTP/queued mail, attachments, drafts and one-time notes; only inline ASCII-armored PGP bodies are stored. External PGP clients can send via SMTP or paste armored ciphertext into web compose (subjects/metadata stay plaintext; PGP/MIME is not supported).
- Pages use a strict Content-Security-Policy (`script-src 'self'`, `style-src 'self'`, no inline scripts/styles) and ship `static/manifest.sha256` for asset integrity checks.
- Inbound federation mail requires a valid signature (unsigned mail from known peers is rejected), with idempotent deduplication and per-origin rate limiting; `allowlist` mode only accepts registered peers.
- The public node directory contains only public node metadata; nodes can opt out (`--no-announce` or `FED_ANNOUNCE=0`).
- This project is not a general-purpose MTA and does not implement DMARC/SPF/DKIM; outbound mail to legacy public mail services may be rejected by their policies.
- Never commit `config.env`, `hs/`, `fed/key.json`, `mail.db`, `session.key`, `admin.txt` or other sensitive files (already covered by `.gitignore`).

## License

Project code is licensed under [MIT](LICENSE). The bundled `static/openpgp.min.js` (OpenPGP.js v5.11.0) is licensed under LGPL-3.0; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
