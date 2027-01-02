# Onion Post security model

This document separates three properties that are often conflated: transport security, content confidentiality, and anonymity.

## 1. Transport security

- The web UI, SMTP/IMAP/POP3 and federation endpoints are reached through Tor onion services.
- Tor protects the network path between the client and the onion service. It does not protect the endpoint, the server, or the content after it reaches the node.
- Federation messages are signed with Ed25519 node keys to authenticate peer identity and reject forged announcements/mail. Signatures do not encrypt message contents.

## 2. Content confidentiality

- Onion Post is **not end-to-end encrypted by default**. Mail is stored in the node database and the node operator can read it.
- Use PGP for sensitive message content and verify public-key fingerprints out of band.
- Browser PGP is a convenience feature, not protection against a malicious node. The private key stays in browser localStorage, but the node serves the JavaScript; a compromised node, injected script or compromised browser can exfiltrate the key or plaintext. For high-risk use, use an external PGP client with local key storage.
- Admins can enable **PGP-only storage mode**. It rejects plaintext web sends, plaintext inbound SMTP, plaintext attachments, plaintext drafts, one-time notes and welcome messages, and blocks queued plaintext outbound mail; accepted messages must be `enc=1` with an inline ASCII-armored PGP body. External PGP clients can send inline-armored PGP over SMTP or paste the armored ciphertext into web compose. Subjects and mail metadata remain plaintext, PGP/MIME is not supported, and messages already stored before enabling the mode are not retroactively encrypted.
- The app sends a restrictive Content-Security-Policy (`script-src 'self'`, `style-src 'self'`, no inline scripts/styles, `object-src 'none'`, `base-uri 'none'`, `frame-ancestors 'none'`), `X-Content-Type-Options`, `Referrer-Policy` and `X-Frame-Options` headers, loads no third-party scripts and ships `static/manifest.sha256` for asset integrity checks (optional GPG detached signature via `tools/static_manifest.py --sign KEYID`). CSP is defense in depth, not a substitute for trusting the node or pinning/reproducible releases.
- Password hashes use memory-hard scrypt (`N=32768, r=8, p=1`, 32-byte output) with per-user salt. Legacy PBKDF2-HMAC-SHA256 hashes are still verified and are transparently upgraded on successful login.
- Recovery codes are 128-bit random values, hashed with salted scrypt, single-use, and password-reset attempts are rate-limited. Old-format recovery code hashes remain verifiable for existing accounts until the user regenerates codes.
- Backups are split into a **data** archive (mail database, attachments, application scripts) and a **keys/config** archive (hidden-service keys, federation key, session key, config, admin list, Tor/peer config). Each archive is encrypted directly to a separate age recipient while being written; no plaintext tar archive is left in the backup directory. Keep both age private keys offline, never on the node or in the repository. Export them with `tools/export-backup-keys.sh <offline-dir>`, verify `SHA256SUMS` on the offline medium, then remove local private keys with `--remove-local`. Legacy combined backups are removed from the local backup directory and from the private backup repository history.

## 3. Anonymity

- Tor does not make a user anonymous by itself. Writing style, timing, metadata, attachment EXIF, username reuse, PGP key reuse, login patterns and device compromise can all link back to a person.
- A public directory entry exposes node onion, domain, key ID and announce timing by design. Run a standalone/private node if you do not want to be listed.
- Do not reuse a password, username, PGP identity or backup account from another context.
- Treat the node operator, hosting provider and backup storage as trust boundaries. For high-risk use, separate devices and identities are required.

## Cryptography migration note

Federation signing uses Ed25519 through a vetted library (`libsodium`, PyNaCl or `cryptography`); the project no longer ships a custom pure-Python Ed25519 implementation.

On 2026-12-30, NIST/NSA/CISA and other US agencies published transition guidance deprecating P-256, Ed25519 and other short-curve cryptography for new keys/signatures after 2027-12-31. This is a migration deadline, not a public break of Ed25519. Tor v3 onion identity/blinding keys are Ed25519 at the Tor protocol layer, which Onion Post does not control. Application-level federation signatures can be versioned and moved to an approved or hybrid post-quantum scheme in a future federation protocol version; existing Ed25519 node keys remain compatible for now.

## Android / Termux baseline

Running on an old phone is a deployment option, not a high-security recommendation.

- Minimum: Android 10 or newer with a security patch level no older than 12 months. Recommended: Android 13+ or an actively patched ROM.
- Use a dedicated device with screen lock and full-disk encryption; no SIM, no Google services/cloud backup, no personal accounts, and no unrelated apps.
- Keep Termux and its packages updated; restrict background battery optimization only as needed for the node and Termux:Boot.
- A device without recent security patches should be treated as a test device only, not as a secure host. Tor does not compensate for an unsupported or compromised host.

## Backup restore

```bash
age -d -i /path/to/data.age.key backups/onionpost-data-latest.tar.gz.age > data.tar.gz
age -d -i /path/to/keys.age.key backups/onionpost-keys-latest.tar.gz.age > keys.tar.gz
mkdir restore && tar xzf data.tar.gz -C restore && tar xzf keys.tar.gz -C restore
tar czf onionpost-restore.tar.gz -C restore .
bash restore.sh onionpost-restore.tar.gz --force
```

Keep the age private keys offline. Losing them makes the backups unrecoverable; leaking them together with a backup exposes the node identity and mail data.

Export and verify an offline copy before deleting local private keys:

```bash
tools/export-backup-keys.sh /media/usb/onionpost-backup-keys
(cd /media/usb/onionpost-backup-keys && sha256sum -c SHA256SUMS)
# after confirming the offline copy and safely ejecting it:
tools/export-backup-keys.sh /media/usb/onionpost-backup-keys --remove-local
```
