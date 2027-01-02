#!/usr/bin/env python3
"""Generate or verify SHA-256 hashes for static assets.

Usage:
  tools/static_manifest.py                 # write static/manifest.sha256
  tools/static_manifest.py --verify        # verify files match manifest
  tools/static_manifest.py --sign KEYID    # also write manifest.sha256.asc via GPG
  tools/static_manifest.py --verify --gpg  # also verify detached GPG signature
"""
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DIR = os.path.join(ROOT, "static")
MANIFEST = "manifest.sha256"
SIGNATURE = "manifest.sha256.asc"


def hash_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def asset_names(directory):
    names = []
    for name in sorted(os.listdir(directory)):
        if name in (MANIFEST, SIGNATURE):
            continue
        full = os.path.join(directory, name)
        if os.path.isfile(full):
            names.append(name)
    return names


def write_manifest(directory):
    lines = []
    for name in asset_names(directory):
        lines.append("%s  %s" % (hash_file(os.path.join(directory, name)), name))
    path = os.path.join(directory, MANIFEST)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path, len(lines)


def verify_manifest(directory):
    path = os.path.join(directory, MANIFEST)
    if not os.path.isfile(path):
        print("manifest missing: %s" % path, file=sys.stderr)
        return False
    expected = {}
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if not line:
                continue
            parts = line.split("  ", 1)
            if len(parts) != 2 or len(parts[0]) != 64:
                print("malformed manifest line %d" % lineno, file=sys.stderr)
                return False
            expected[parts[1]] = parts[0]
    ok = True
    actual_names = asset_names(directory)
    for name in actual_names:
        if name not in expected:
            print("unlisted asset: %s" % name, file=sys.stderr)
            ok = False
            continue
        actual = hash_file(os.path.join(directory, name))
        if actual != expected[name]:
            print("hash mismatch: %s" % name, file=sys.stderr)
            ok = False
    for name in sorted(set(expected) - set(actual_names)):
        print("missing asset: %s" % name, file=sys.stderr)
        ok = False
    if ok:
        print("verified %d static assets" % len(actual_names))
    return ok


def sign_manifest(directory, keyid):
    manifest = os.path.join(directory, MANIFEST)
    sig = os.path.join(directory, SIGNATURE)
    subprocess.run(["gpg", "--batch", "--yes", "--armor", "--detach-sign",
                    "--local-user", keyid, "--output", sig, manifest], check=True)
    return sig


def verify_signature(directory):
    manifest = os.path.join(directory, MANIFEST)
    sig = os.path.join(directory, SIGNATURE)
    if not os.path.isfile(sig):
        print("signature missing: %s" % sig, file=sys.stderr)
        return False
    return subprocess.run(["gpg", "--batch", "--verify", sig, manifest]).returncode == 0


def main():
    ap = argparse.ArgumentParser(description="Generate or verify static asset manifest")
    ap.add_argument("--dir", default=DEFAULT_DIR, help="static directory")
    ap.add_argument("--verify", action="store_true", help="verify instead of writing")
    ap.add_argument("--sign", metavar="KEYID", help="GPG key id for detached signature")
    ap.add_argument("--gpg", action="store_true", help="verify detached GPG signature")
    args = ap.parse_args()
    directory = os.path.abspath(args.dir)
    if args.verify:
        ok = verify_manifest(directory)
        if args.gpg:
            ok = verify_signature(directory) and ok
        return 0 if ok else 1
    path, count = write_manifest(directory)
    print("wrote %s (%d files)" % (path, count))
    if args.sign:
        sig = sign_manifest(directory, args.sign)
        print("signed %s" % sig)
    return 0


if __name__ == "__main__":
    sys.exit(main())
