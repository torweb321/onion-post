#!/usr/bin/env python3
"""Ed25519 联邦签名/验签：使用成熟库（libsodium / PyNaCl / cryptography），不再内置纯 Python 实现。"""
import ctypes
import ctypes.util
import os

_BACKEND = None


def _make_nacl():
    from nacl.signing import SigningKey, VerifyKey

    def publickey(seed):
        if len(seed) != 32:
            raise ValueError("seed must be 32 bytes")
        return bytes(SigningKey(seed).verify_key)

    def sign(seed, msg):
        if len(seed) != 32:
            raise ValueError("seed must be 32 bytes")
        return bytes(SigningKey(seed).sign(msg).signature)

    def verify(pub, msg, sig):
        if len(pub) != 32 or len(sig) != 64:
            return False
        try:
            VerifyKey(pub).verify(msg, sig)
            return True
        except Exception:
            return False

    return publickey, sign, verify


def _make_cryptography():
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
        Ed25519PublicKey,
    )

    def publickey(seed):
        if len(seed) != 32:
            raise ValueError("seed must be 32 bytes")
        return Ed25519PrivateKey.from_private_bytes(seed).public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)

    def sign(seed, msg):
        if len(seed) != 32:
            raise ValueError("seed must be 32 bytes")
        return Ed25519PrivateKey.from_private_bytes(seed).sign(msg)

    def verify(pub, msg, sig):
        if len(pub) != 32 or len(sig) != 64:
            return False
        try:
            Ed25519PublicKey.from_public_bytes(pub).verify(sig, msg)
            return True
        except (InvalidSignature, ValueError):
            return False

    return publickey, sign, verify


def _make_libsodium():
    candidates = []
    found = ctypes.util.find_library("sodium")
    if found:
        candidates.append(found)
    prefix = os.environ.get("PREFIX")
    if prefix:
        candidates.append(os.path.join(prefix, "lib", "libsodium.so"))
    candidates += ["libsodium.so.23", "libsodium.so", "libsodium.dylib"]
    lib = None
    last_err = None
    for name in candidates:
        try:
            lib = ctypes.CDLL(name)
            break
        except OSError as exc:
            last_err = exc
    if lib is None:
        raise OSError(f"libsodium not found: {last_err}")

    lib.sodium_init.restype = ctypes.c_int
    if lib.sodium_init() < 0:
        raise RuntimeError("libsodium init failed")
    lib.crypto_sign_seed_keypair.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    lib.crypto_sign_seed_keypair.restype = ctypes.c_int
    lib.crypto_sign_detached.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulonglong),
        ctypes.c_void_p, ctypes.c_ulonglong, ctypes.c_void_p]
    lib.crypto_sign_detached.restype = ctypes.c_int
    lib.crypto_sign_verify_detached.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulonglong, ctypes.c_void_p]
    lib.crypto_sign_verify_detached.restype = ctypes.c_int

    def _keypair(seed):
        if len(seed) != 32:
            raise ValueError("seed must be 32 bytes")
        pk = ctypes.create_string_buffer(32)
        sk = ctypes.create_string_buffer(64)
        seed_buf = ctypes.create_string_buffer(seed)
        if lib.crypto_sign_seed_keypair(pk, sk, seed_buf) != 0:
            raise RuntimeError("libsodium keypair failed")
        return pk.raw[:32], sk

    def publickey(seed):
        pk, _sk = _keypair(seed)
        return pk

    def sign(seed, msg):
        _pk, sk = _keypair(seed)
        sig = ctypes.create_string_buffer(64)
        siglen = ctypes.c_ulonglong(0)
        msg_buf = ctypes.create_string_buffer(msg) if msg else ctypes.c_char_p(b"")
        rc = lib.crypto_sign_detached(sig, ctypes.byref(siglen), msg_buf,
                                      len(msg), sk)
        if rc != 0 or siglen.value != 64:
            raise RuntimeError("libsodium sign failed")
        return sig.raw[:64]

    def verify(pub, msg, sig):
        if len(pub) != 32 or len(sig) != 64:
            return False
        try:
            pub_buf = ctypes.create_string_buffer(pub)
            sig_buf = ctypes.create_string_buffer(sig)
            msg_buf = ctypes.create_string_buffer(msg) if msg else ctypes.c_char_p(b"")
            return lib.crypto_sign_verify_detached(sig_buf, msg_buf, len(msg), pub_buf) == 0
        except Exception:
            return False

    return publickey, sign, verify


def _init():
    global _BACKEND
    if _BACKEND is not None:
        return _BACKEND
    errors = []
    for name, factory in (("PyNaCl", _make_nacl),
                          ("cryptography", _make_cryptography),
                          ("libsodium", _make_libsodium)):
        try:
            _BACKEND = factory()
            return _BACKEND
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    raise RuntimeError(
        "Ed25519 backend unavailable; install libsodium, PyNaCl or cryptography "
        f"({'; '.join(errors)})")


def publickey(seed):
    return _init()[0](seed)


def sign(seed, msg):
    return _init()[1](seed, msg)


def verify(pub, msg, sig):
    return _init()[2](pub, msg, sig)
