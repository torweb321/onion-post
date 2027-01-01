#!/usr/bin/env python3
"""纯标准库 Ed25519（RFC 8032）实现，供洋葱邮局联邦协议签名/验签使用。"""
import hashlib

_b = 256
_q = 2 ** 255 - 19
_l = 2 ** 252 + 27742317777372353535851937790883648493
_d = -121665 * pow(121666, _q - 2, _q) % _q
_I = pow(2, (_q - 1) // 4, _q)


def _H(m):
    return hashlib.sha512(m).digest()


def _inv(x):
    return pow(x, _q - 2, _q)


def _xrecover(y):
    xx = (y * y - 1) * _inv(_d * y * y + 1)
    x = pow(xx, (_q + 3) // 8, _q)
    if (x * x - xx) % _q != 0:
        x = (x * _I) % _q
    if x % 2 != 0:
        x = _q - x
    return x


_By = 4 * _inv(5) % _q
_Bx = _xrecover(_By)
_B = (_Bx % _q, _By % _q)


def _edwards(P, Q):
    x1, y1 = P
    x2, y2 = Q
    den1 = _inv(1 + _d * x1 * x2 * y1 * y2)
    den2 = _inv(1 - _d * x1 * x2 * y1 * y2)
    x3 = (x1 * y2 + x2 * y1) * den1 % _q
    y3 = (y1 * y2 + x1 * x2) * den2 % _q
    return (x3, y3)


def _scalarmult(P, e):
    Q = (0, 1)
    R = P
    while e > 0:
        if e & 1:
            Q = _edwards(Q, R)
        R = _edwards(R, R)
        e >>= 1
    return Q


def _encodepoint(P):
    x, y = P
    bits = y | ((x & 1) << 255)
    return bits.to_bytes(32, "little")


def _isoncurve(P):
    x, y = P
    return (-x * x + y * y - 1 - _d * x * x * y * y) % _q == 0


def _decodepoint(s):
    if len(s) != 32:
        raise ValueError("bad point length")
    y = int.from_bytes(s, "little") & ((1 << 255) - 1)
    if y >= _q:
        raise ValueError("bad point")
    x = _xrecover(y)
    if (x & 1) != (s[31] >> 7):
        x = _q - x
    P = (x, y)
    if not _isoncurve(P):
        raise ValueError("point not on curve")
    return P


def _clamp(h):
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a


def publickey(seed):
    if len(seed) != 32:
        raise ValueError("seed must be 32 bytes")
    h = _H(seed)
    a = _clamp(h)
    return _encodepoint(_scalarmult(_B, a))


def sign(seed, msg):
    if len(seed) != 32:
        raise ValueError("seed must be 32 bytes")
    h = _H(seed)
    a = _clamp(h)
    prefix = h[32:]
    A = _encodepoint(_scalarmult(_B, a))
    r = int.from_bytes(_H(prefix + msg), "little") % _l
    R = _scalarmult(_B, r)
    k = int.from_bytes(_H(_encodepoint(R) + A + msg), "little") % _l
    S = (r + k * a) % _l
    return _encodepoint(R) + S.to_bytes(32, "little")


def verify(pub, msg, sig):
    if len(pub) != 32 or len(sig) != 64:
        return False
    try:
        A = _decodepoint(pub)
        R = _decodepoint(sig[:32])
    except Exception:
        return False
    S = int.from_bytes(sig[32:], "little")
    if S >= _l:
        return False
    k = int.from_bytes(_H(sig[:32] + pub + msg), "little") % _l
    try:
        return _scalarmult(_B, S) == _edwards(R, _scalarmult(A, k))
    except Exception:
        return False
