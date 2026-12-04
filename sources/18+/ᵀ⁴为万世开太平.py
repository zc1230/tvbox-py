# -*- coding: utf-8 -*-
# 原创乱伦 - https://cu8qt2.yclla.top
# API + AES-CBC 密文接口；站方设 JS 门禁 /_guard/auto.js（guard/guardret cookie），
# 本脚本用纯 Python 复现门禁计算（MD5 + AES-CBC），无需 JS 引擎。
import base64
import hashlib
import json
import os
import re
import sys
import time

try:
    from urllib.parse import quote as _py3_quote
    from urllib.parse import unquote as _py3_unquote
    from urllib.parse import urljoin as _py3_urljoin
    from urllib.request import Request as _py3_Request
    from urllib.request import urlopen as _py3_urlopen
    from urllib.request import ProxyHandler as _py3_ProxyHandler
    from urllib.request import HTTPSHandler as _py3_HTTPSHandler
    from urllib.request import build_opener as _py3_build_opener
    from urllib.error import HTTPError as _py3_HTTPError
    from urllib.error import URLError as _py3_URLError
    from http.client import IncompleteRead as _py3_IncompleteRead
    _PY3 = True
except Exception:
    _PY3 = False

if not _PY3:
    try:
        from urllib import quote as _py2_quote
        from urllib import unquote as _py2_unquote
    except Exception:
        _py2_quote = None
        _py2_unquote = None
    try:
        from urlparse import urljoin as _py2_urljoin
    except Exception:
        _py2_urljoin = None
    try:
        from urllib2 import Request as _py2_Request
        from urllib2 import urlopen as _py2_urlopen
        from urllib2 import HTTPError as _py2_HTTPError
        from urllib2 import URLError as _py2_URLError
    except Exception:
        _py2_Request = None
        _py2_urlopen = None
        _py2_HTTPError = None
        _py2_URLError = None
    try:
        from httplib import IncompleteRead as _py2_IncompleteRead
    except Exception:
        _py2_IncompleteRead = None

try:
    import ssl as _ssl
except Exception:
    _ssl = None

try:
    import zlib as _zlib
except Exception:
    _zlib = None

BaseSpider = None
try:
    from base.spider import BaseSpider
except Exception:
    BaseSpider = None
if BaseSpider is None:
    try:
        from base.spider import Spider as BaseSpider
    except Exception:
        BaseSpider = None
if BaseSpider is None:
    try:
        from t4.base.spider import Spider as BaseSpider
    except Exception:
        BaseSpider = None
if BaseSpider is None:
    try:
        import base.spider as _base_spider
        BaseSpider = getattr(_base_spider, "BaseSpider", None) or getattr(_base_spider, "Spider", None)
    except Exception:
        BaseSpider = None
if BaseSpider is None:
    class BaseSpider(object):
        pass

try:
    _UNI = unicode
except Exception:
    _UNI = str

try:
    _BYTES = bytes
except Exception:
    _BYTES = str

_BIG = {"type": "rect", "ratio": 1.33}

_PROXY_FALLBACK = u"http://127.0.0.1:9978/proxy"
_HLS_CACHE = {}


def _deurl(v):
    t = _txt(v).strip()
    if t.startswith(u"http") and u"://" in t:
        return t
    u = _unq(t)
    if u.startswith(u"http"):
        return u
    return t

CLASSES_CACHE = [
    {"type_id": "2510", "type_name": u"日韩精品"},
    {"type_id": "2509", "type_name": u"日韩无码"},
    {"type_id": "2508", "type_name": u"女优明星"},
    {"type_id": "2507", "type_name": u"日韩超清"},
    {"type_id": "2506", "type_name": u"异族风情"},
    {"type_id": "2505", "type_name": u"国产超清"},
    {"type_id": "2504", "type_name": u"国产自拍"},
    {"type_id": "2503", "type_name": u"主播诱惑"},
    {"type_id": "2502", "type_name": u"探花约炮"},
    {"type_id": "2501", "type_name": u"偷拍偷窥"},
    {"type_id": "2500", "type_name": u"网曝吃瓜"},
    {"type_id": "2499", "type_name": u"抖阴短片"},
    {"type_id": "2498", "type_name": u"传媒剧情"},
    {"type_id": "2497", "type_name": u"自拍偷拍"},
    {"type_id": "2496", "type_name": u"国内换脸"},
    {"type_id": "2495", "type_name": u"吃瓜黑料"},
    {"type_id": "2494", "type_name": u"直播裸聊"},
    {"type_id": "2493", "type_name": u"反差母狗"},
    {"type_id": "2492", "type_name": u"野战车震"},
    {"type_id": "2491", "type_name": u"野外露出"},
    {"type_id": "2490", "type_name": u"原创乱伦"},
    {"type_id": "2489", "type_name": u"粉穴学妹"},
    {"type_id": "2488", "type_name": u"撸管必看"},
    {"type_id": "2487", "type_name": u"偷情少妇"},
    {"type_id": "2486", "type_name": u"乱伦毁三观"},
    {"type_id": "2485", "type_name": u"国产精品"},
    {"type_id": "2484", "type_name": u"华语AV"},
    {"type_id": "2483", "type_name": u"黑料吃瓜"},
    {"type_id": "2482", "type_name": u"国产裸聊"},
    {"type_id": "2481", "type_name": u"国产盗摄"},
    {"type_id": "2480", "type_name": u"强奸迷奸"},
    {"type_id": "2479", "type_name": u"网曝黑料"},
    {"type_id": "2478", "type_name": u"国产厂牌"},
    {"type_id": "2477", "type_name": u"丝袜制服"},
    {"type_id": "2476", "type_name": u"主播网红"},
    {"type_id": "2475", "type_name": u"群交多P"},
    {"type_id": "2474", "type_name": u"学生萝莉"},
    {"type_id": "2473", "type_name": u"口交自慰"},
    {"type_id": "2472", "type_name": u"国产三级"},
    {"type_id": "2471", "type_name": u"精品推荐"},
    {"type_id": "2470", "type_name": u"国产色情"},
    {"type_id": "2469", "type_name": u"网曝门"},
    {"type_id": "2468", "type_name": u"SM调教"},
    {"type_id": "2467", "type_name": u"中文字幕"},
    {"type_id": "2466", "type_name": u"麻豆视频"},
    {"type_id": "2465", "type_name": u"91制片厂"},
    {"type_id": "2464", "type_name": u"天美传媒"},
    {"type_id": "2463", "type_name": u"蜜桃传媒"},
    {"type_id": "2462", "type_name": u"皇家华人"},
    {"type_id": "2461", "type_name": u"星空传媒"},
    {"type_id": "2460", "type_name": u"焦点影业"},
    {"type_id": "2459", "type_name": u"海角社区"},
    {"type_id": "2458", "type_name": u"成人头条"},
    {"type_id": "2457", "type_name": u"乌鸦传媒"},
    {"type_id": "2456", "type_name": u"兔子先生"},
    {"type_id": "2455", "type_name": u"杏吧原创"},
    {"type_id": "2454", "type_name": u"玩偶姐姐"},
    {"type_id": "2453", "type_name": u"MINI传媒"},
    {"type_id": "2452", "type_name": u"大象传媒"},
    {"type_id": "2451", "type_name": u"开心鬼传媒"},
    {"type_id": "2450", "type_name": u"萝莉社"},
    {"type_id": "2449", "type_name": u"性视界"},
    {"type_id": "2448", "type_name": u"psycho"},
    {"type_id": "2447", "type_name": u"糖心vlog"}
]

_CAT_BY_NAME = {}
for _c in CLASSES_CACHE:
    _CAT_BY_NAME[_c["type_name"]] = _c["type_id"]

_FILTERS = {}
for _c in CLASSES_CACHE:
    _FILTERS[_c["type_id"]] = [{
        "key": "order",
        "name": u"排序",
        "value": [
            {"n": u"最新", "v": ""},
            {"n": u"最热", "v": "hits"}
        ]
    }]

_AD_TITLE_KEYS = [u"澳门", u"博彩", u"注册送", u"加微", u"客服", u"下载APP"]


def _txt(s):
    if s is None:
        return u""
    if isinstance(s, _UNI):
        return s
    if isinstance(s, bytearray):
        try:
            return bytes(s).decode("utf-8", "ignore")
        except Exception:
            return u""
    if isinstance(s, _BYTES):
        try:
            return s.decode("utf-8", "ignore")
        except Exception:
            return u""
    try:
        return _UNI(s)
    except Exception:
        return u""


def _b(s):
    t = _txt(s)
    try:
        return t.encode("utf-8")
    except Exception:
        return b""


def _ints(b):
    if isinstance(b, bytearray):
        return list(b)
    if isinstance(b, (list, tuple)):
        out = []
        for x in b:
            if isinstance(x, int):
                out.append(x & 0xff)
            else:
                try:
                    out.append(ord(x))
                except Exception:
                    pass
        return out
    if isinstance(b, _BYTES):
        if _PY3:
            return list(b)
        return [ord(c) for c in b]
    if isinstance(b, _UNI):
        return [ord(c) for c in b.encode("utf-8")]
    try:
        return [ord(c) for c in b]
    except Exception:
        return []


def _blist(lst):
    return bytes(bytearray(lst))


def _q(s):
    t = _txt(s)
    if _PY3:
        return _py3_quote(t, safe="")
    if _py2_quote is None:
        return t
    # py2 下 safe 必须是字节串（含非 ASCII 时 safe=unicode 会抛 UnicodeDecodeError）
    return _py2_quote(t.encode("utf-8"), safe=b"")


def _unq(s):
    t = _txt(s)
    if _PY3:
        return _py3_unquote(t)
    if _py2_unquote is None:
        return t
    try:
        return _py2_unquote(t.encode("utf-8")).decode("utf-8", "ignore")
    except Exception:
        return t


def _enc_seg(seg):
    # 百分号编码一段 path/query 片段，已合法的 %XX 原样保留不二次编码
    t = _txt(seg)
    if not t:
        return ""
    parts = re.split(u"(%[0-9A-Fa-f]{2})", t)
    out = []
    for p in parts:
        if not p:
            continue
        if re.match(u"^%[0-9A-Fa-f]{2}$", p):
            out.append(p)
        else:
            out.append(_q(p))
    return "".join(out)


def _norm_url(url):
    # 取流 URL 的 path+query 做百分号编码（手工 find 切分，不用 ([^#]*)? 正则）
    t = _txt(url).strip()
    if not t:
        return ""
    frag = ""
    i = t.find(u"#")
    if i >= 0:
        frag = t[i:]
        t = t[:i]
    q = ""
    j = t.find(u"?")
    if j >= 0:
        q = t[j + 1:]
        t = t[:j]
    scheme = ""
    rest = t
    k = t.find(u"://")
    if k >= 0:
        scheme = t[:k + 3]
        rest = t[k + 3:]
    host = rest
    path = ""
    m = rest.find(u"/")
    if m >= 0:
        host = rest[:m]
        path = rest[m:]
    if path:
        segs = path.split(u"/")
        path = u"/".join([_enc_seg(s) for s in segs])
    if q:
        pairs = []
        for pair in q.split(u"&"):
            if u"=" in pair:
                kk, vv = pair.split(u"=", 1)
                pairs.append(_enc_seg(kk) + u"=" + _enc_seg(vv))
            else:
                pairs.append(_enc_seg(pair))
        q = u"&".join(pairs)
    out = scheme + host + path
    if q:
        out += u"?" + q
    if frag:
        out += frag
    return out


def _urljoin(base, rel):
    try:
        if _PY3:
            return _py3_urljoin(base, rel)
        if _py2_urljoin is not None:
            return _py2_urljoin(base, rel)
    except Exception:
        pass
    if not rel:
        return base
    if rel.startswith(u"http://") or rel.startswith(u"https://"):
        return rel
    if rel.startswith(u"//"):
        i = base.find(u"://")
        if i >= 0:
            return base[:i + 1] + rel
        return u"https:" + rel
    if rel.startswith(u"/"):
        m = re.match(u"^(https?://[^/]+)", base)
        if m:
            return m.group(1) + rel
        return rel
    i = base.rfind(u"/")
    if i >= 0:
        return base[:i + 1] + rel
    return base + u"/" + rel


def _gunzip(data):
    if not data:
        return data
    try:
        import gzip as _gzip
        from io import BytesIO as _BytesIO
        try:
            return _gzip.GzipFile(fileobj=_BytesIO(data)).read()
        except Exception:
            pass
    except Exception:
        pass
    # 截断 gzip 流抢前缀（decompressobj 没有 .eof 属性，不碰它）
    if _zlib is not None:
        try:
            d = _zlib.decompressobj(31)
            out = d.decompress(data)
            try:
                out += d.flush()
            except Exception:
                pass
            if out:
                return out
        except Exception:
            pass
    return data


def _partial_of(e):
    try:
        p = getattr(e, "partial", None)
        if p:
            return p
    except Exception:
        pass
    seen = set()
    cur = e
    while cur is not None:
        if id(cur) in seen:
            break
        seen.add(id(cur))
        try:
            p = getattr(cur, "partial", None)
            if p:
                return p
        except Exception:
            pass
        nxt = getattr(cur, "__cause__", None) or getattr(cur, "__context__", None)
        cur = nxt
    return b""


def _headers_dict(info):
    d = {}
    try:
        items = info.items()
    except Exception:
        items = []
    for k, v in items:
        try:
            d.setdefault(_txt(k).lower(), []).append(_txt(v))
        except Exception:
            pass
    return d


_AES_SBOX = (
    0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
    0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
    0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
    0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
    0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
    0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
    0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
    0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
    0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
    0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
    0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
    0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
    0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
    0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
    0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
    0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16
)
_AES_INV_SBOX = [0] * 256
for _i, _v in enumerate(_AES_SBOX):
    _AES_INV_SBOX[_v] = _i
_AES_INV_SBOX = tuple(_AES_INV_SBOX)
_AES_RCON = (0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x80,0x1b,0x36)


def _aes_xtime(a):
    return (((a << 1) ^ 0x1b) & 0xff) if (a & 0x80) else ((a << 1) & 0xff)


def _aes_gmul(a, b):
    p = 0
    while b:
        if b & 1:
            p ^= a
        a = _aes_xtime(a)
        b >>= 1
    return p


_AES_M09 = tuple(_aes_gmul(i, 0x09) for i in range(256))
_AES_M0B = tuple(_aes_gmul(i, 0x0b) for i in range(256))
_AES_M0D = tuple(_aes_gmul(i, 0x0d) for i in range(256))
_AES_M0E = tuple(_aes_gmul(i, 0x0e) for i in range(256))


def _aes_expand_key(key):
    ek = _ints(key)
    for i in range(10):
        t = ek[-4:]
        t = t[1:] + t[:1]
        t = [_AES_SBOX[b] for b in t]
        t[0] ^= _AES_RCON[i]
        for _j in range(4):
            t = [t[k] ^ ek[-16 + k] for k in range(4)]
            ek += t
    return [ek[i:i + 16] for i in range(0, 176, 16)]


def _aes_decrypt_block(blk, rk):
    s = _ints(blk)
    s = [a ^ b for a, b in zip(s, rk[10])]
    for r in range(9, 0, -1):
        s = [s[0],s[13],s[10],s[7],s[4],s[1],s[14],s[11],s[8],s[5],s[2],s[15],s[12],s[9],s[6],s[3]]
        s = [_AES_INV_SBOX[b] for b in s]
        s = [a ^ b for a, b in zip(s, rk[r])]
        o = [0] * 16
        for c in range(4):
            a0, a1, a2, a3 = s[c * 4], s[c * 4 + 1], s[c * 4 + 2], s[c * 4 + 3]
            o[c * 4]   = _AES_M0E[a0] ^ _AES_M0B[a1] ^ _AES_M0D[a2] ^ _AES_M09[a3]
            o[c * 4 + 1] = _AES_M09[a0] ^ _AES_M0E[a1] ^ _AES_M0B[a2] ^ _AES_M0D[a3]
            o[c * 4 + 2] = _AES_M0D[a0] ^ _AES_M09[a1] ^ _AES_M0E[a2] ^ _AES_M0B[a3]
            o[c * 4 + 3] = _AES_M0B[a0] ^ _AES_M0D[a1] ^ _AES_M09[a2] ^ _AES_M0E[a3]
        s = o
    s = [s[0],s[13],s[10],s[7],s[4],s[1],s[14],s[11],s[8],s[5],s[2],s[15],s[12],s[9],s[6],s[3]]
    s = [_AES_INV_SBOX[b] for b in s]
    return [a ^ b for a, b in zip(s, rk[0])]


def _aes_encrypt_block(blk, rk):
    s = _ints(blk)
    s = [a ^ b for a, b in zip(s, rk[0])]
    for r in range(1, 10):
        s = [_AES_SBOX[b] for b in s]
        s = [s[0],s[5],s[10],s[15],s[4],s[9],s[14],s[3],s[8],s[13],s[2],s[7],s[12],s[1],s[6],s[11]]
        o = [0] * 16
        for c in range(4):
            a0, a1, a2, a3 = s[c * 4], s[c * 4 + 1], s[c * 4 + 2], s[c * 4 + 3]
            o[c * 4]   = _aes_gmul(a0, 2) ^ _aes_gmul(a1, 3) ^ a2 ^ a3
            o[c * 4 + 1] = a0 ^ _aes_gmul(a1, 2) ^ _aes_gmul(a2, 3) ^ a3
            o[c * 4 + 2] = a0 ^ a1 ^ _aes_gmul(a2, 2) ^ _aes_gmul(a3, 3)
            o[c * 4 + 3] = _aes_gmul(a0, 3) ^ a1 ^ a2 ^ _aes_gmul(a3, 2)
        s = o
        s = [a ^ b for a, b in zip(s, rk[r])]
    s = [_AES_SBOX[b] for b in s]
    s = [s[0],s[5],s[10],s[15],s[4],s[9],s[14],s[3],s[8],s[13],s[2],s[7],s[12],s[1],s[6],s[11]]
    return [a ^ b for a, b in zip(s, rk[10])]


def _aes_cbc_encrypt(key, iv, data):
    rk = _aes_expand_key(key)
    raw = _ints(data)
    pad = 16 - (len(raw) % 16)
    raw = raw + [pad] * pad
    out = bytearray()
    prev = _ints(iv)
    for i in range(0, len(raw), 16):
        blk = [a ^ b for a, b in zip(raw[i:i + 16], prev)]
        enc = _aes_encrypt_block(blk, rk)
        out += bytearray(enc)
        prev = enc
    return bytes(out)


class FastAesCbc(object):
    def __init__(self, key, iv):
        self.rk = _aes_expand_key(key)
        self.iv = _ints(iv)

    def decrypt(self, data):
        raw = _ints(data)
        out = bytearray()
        prev = self.iv
        for i in range(0, len(raw) - 15, 16):
            blk = _aes_decrypt_block(raw[i:i + 16], self.rk)
            for a, b in zip(blk, prev):
                out.append(a ^ b)
            prev = raw[i:i + 16]
        if not out:
            return b""
        pad = out[-1]
        if 1 <= pad <= 16 and len(out) >= pad:
            ok = True
            for x in out[len(out) - pad:]:
                if x != pad:
                    ok = False
                    break
            if ok:
                del out[len(out) - pad:]
        return bytes(out)

class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.base_url = "https://cu8qt2.yclla.top"
        self.host = "cu8qt2.yclla.top"
        self.key = b"a9yX32LpQvUt7wBc"
        self.iv = b"N7cPk2Bv38hWqFzM"
        self.cipher_engine = FastAesCbc(self.key, self.iv)
        self._cookies = {}
        self._ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        self.ext = {}
        self.http_proxy = u""
        self._proxy_tried = False
        self._dbg_n = 0

    def init(self, extend=""):
        t = _txt(extend).strip()
        if t:
            if t.startswith(u"{"):
                try:
                    obj = json.loads(t)
                    if isinstance(obj, dict):
                        self.ext = obj
                except Exception:
                    self.ext = {}
            else:
                m = re.search(u"proxy=([^&? ]+)", t)
                if m:
                    self.ext = {"proxy": m.group(1)}
        p = u""
        if isinstance(self.ext, dict):
            p = _txt(self.ext.get("proxy", u"")).strip()
        if p:
            if not p.startswith(u"http"):
                p = u"http://" + p
            self.http_proxy = p
        self._dbg(u"init extend=%s proxy=%s" % (t[:160], self.http_proxy))

    def getName(self):
        return u"原创乱伦"

    def getDependence(self):
        return ""

    def isVideoFormat(self, url):
        t = _txt(url)
        return u".m3u8" in t or t.endswith(u".mp4") or t.endswith(u".flv")

    def manualVideoCheck(self):
        return False

    # ---------------- 取流层 ----------------

    def _store_cookies(self, headers):
        try:
            for raw in headers.get("set-cookie", []):
                part = _txt(raw).split(u";", 1)[0].strip()
                if u"=" in part:
                    k, v = part.split(u"=", 1)
                    k = k.strip()
                    v = v.strip()
                    if k:
                        self._cookies[k] = v
        except Exception:
            pass

    def _cookie_header(self, url):
        try:
            if self.host not in _txt(url):
                return ""
            if not self._cookies:
                return ""
            return u"; ".join([k + u"=" + v for k, v in self._cookies.items()])
        except Exception:
            return ""

    def _solve_guard(self):
        # 复现 /_guard/auto.js：guard 前 8 字符 MD5 作 key/iv；
        # guard[12:] 是 base64 的 AES-CBC 密文，解出整数 +10 后再 AES-CBC 加密成 guardret
        try:
            guard = _txt(self._cookies.get("guard", ""))
            if len(guard) < 13:
                return False
            key = hashlib.md5(_b(guard[:8])).digest()
            ct = base64.b64decode(_b(guard[12:]))
            pt = FastAesCbc(key, key).decrypt(ct)
            num = int(_txt(pt).strip()) + 10
            enc = _aes_cbc_encrypt(key, key, _b(str(num)))
            ret = base64.b64encode(enc).decode("ascii")
            self._cookies["guardret"] = ret
            return True
        except Exception:
            return False

    def _is_guard_page(self, body):
        try:
            if not body:
                return False
            if isinstance(body, _UNI):
                body = body.encode("utf-8", "ignore")
            return len(body) < 500 and b"_guard/auto.js" in body
        except Exception:
            return False

    def _dbg(self, msg):
        # 壳端看不到日志：设备端只留最小调试记录，写失败静默
        try:
            if self._dbg_n >= 300:
                return
            self._dbg_n += 1
            f = open("/sdcard/debug_yclla.txt", "a")
            try:
                f.write(_txt(msg) + "\n")
            finally:
                f.close()
        except Exception:
            pass

    def _urlopen(self, req, timeout=12):
        if not _PY3:
            if _py2_urlopen is not None:
                return _py2_urlopen(req, timeout=timeout)
            raise Exception("no urlopen")
        handlers = []
        if _ssl is not None:
            try:
                handlers.append(_py3_HTTPSHandler(context=_ssl._create_unverified_context()))
            except Exception:
                pass
        if self.http_proxy:
            try:
                handlers.append(_py3_ProxyHandler({"http": self.http_proxy, "https": self.http_proxy}))
            except Exception:
                pass
        if handlers:
            return _py3_build_opener(*handlers).open(req, timeout=timeout)
        return _py3_urlopen(req, timeout=timeout)

    def _probe_proxy(self):
        # shell 端 Python 不继承系统 VPN：直连失败时探测本机常见代理端口与环境变量，只认实测可用的
        self._proxy_tried = True
        if not _PY3:
            return False
        for port in (u"7890", u"7891", u"1080", u"10809"):
            t = u"http://127.0.0.1:" + port
            try:
                h = _py3_ProxyHandler({"http": t, "https": t})
                req = _py3_Request(u"http://www.gstatic.com/generate_204", headers={"User-Agent": self._ua})
                if int(_py3_build_opener(h).open(req, timeout=1).getcode()) in (200, 204):
                    self.http_proxy = t
                    self._dbg(u"probe proxy ok: " + t)
                    return True
            except Exception:
                continue
        for k in (u"HTTPS_PROXY", u"https_proxy", u"HTTP_PROXY", u"http_proxy", u"ALL_PROXY", u"all_proxy", u"PROXY", u"proxy"):
            v = _txt(os.environ.get(k, u"")).strip()
            if v:
                if not v.startswith(u"http"):
                    v = u"http://" + v
                self.http_proxy = v
                self._dbg(u"env proxy: " + v)
                return True
        self._dbg(u"probe proxy none")
        return False

    def _fetch(self, url, timeout=12):
        url = _norm_url(url)
        last = {"status": 0, "body": b"", "headers": {}, "error": ""}
        for _attempt in range(6):
            headers = {
                "User-Agent": self._ua,
                "Referer": self.base_url + u"/",
                "Accept": "application/json, text/plain, */*",
                "X-Requested-With": "XMLHttpRequest",
                "Connection": "close"
            }
            ck = self._cookie_header(url)
            if ck:
                headers["Cookie"] = ck
            req = None
            try:
                if _PY3:
                    req = _py3_Request(url, headers=headers)
                elif _py2_Request is not None:
                    req = _py2_Request(url, headers=headers)
                else:
                    return last
            except Exception as e:
                last["error"] = _txt(e)
                return last
            resp = None
            try:
                try:
                    resp = self._urlopen(req, timeout=timeout)
                except Exception as e:
                    # HTTPError 带状态码与 body；IncompleteRead 用 partial 兜底
                    code = 0
                    try:
                        code = int(getattr(e, "code", 0) or 0)
                    except Exception:
                        code = 0
                    raw = _partial_of(e)
                    if code:
                        try:
                            if not raw:
                                raw = e.read()
                        except Exception:
                            pass
                        hdrs = {}
                        try:
                            hdrs = _headers_dict(e.headers)
                        except Exception:
                            hdrs = {}
                        self._store_cookies(hdrs)
                        body = raw if isinstance(raw, _BYTES) else _b(raw)
                        if self._is_guard_page(body):
                            if self._solve_guard():
                                continue
                            return {"status": code, "body": body, "headers": hdrs, "error": ""}
                        if code >= 400 and not self.http_proxy and not self._proxy_tried and self._probe_proxy():
                            continue
                        return {"status": code, "body": body, "headers": hdrs, "error": ""}
                    last = {"status": 0, "body": raw if isinstance(raw, _BYTES) else b"", "headers": {}, "error": _txt(e)}
                    if not self.http_proxy and not self._proxy_tried and self._probe_proxy():
                        continue
                    if _attempt < 1:
                        continue
                    self._dbg(u"fetch fail %s %s" % (_txt(url)[:90], _txt(last["error"])[:60]))
                    return last
                try:
                    code = int(resp.getcode())
                except Exception:
                    code = 200
                hdrs = {}
                try:
                    hdrs = _headers_dict(resp.info())
                except Exception:
                    hdrs = {}
                self._store_cookies(hdrs)
                try:
                    raw = resp.read()
                except Exception as e:
                    raw = _partial_of(e)
                if not isinstance(raw, _BYTES):
                    raw = _b(raw)
                enc = u""
                try:
                    for v in hdrs.get("content-encoding", []):
                        enc = _txt(v).lower()
                except Exception:
                    enc = u""
                if enc == u"gzip" or (len(raw) >= 2 and raw[0] == 0x1f and raw[1] == 0x8b):
                    raw = _gunzip(raw)
                last = {"status": code, "body": raw, "headers": hdrs, "error": ""}
                if self._is_guard_page(raw):
                    if self._solve_guard():
                        continue
                    return last
                if code == 403 and b"location.href" in raw:
                    continue
                return last
            finally:
                try:
                    if resp is not None:
                        resp.close()
                except Exception:
                    pass
        return last

    # ---------------- API ----------------

    def _decrypt_cipher(self, cipher_b64):
        try:
            raw_cipher = base64.b64decode(_b(cipher_b64))
            decrypted = self.cipher_engine.decrypt(raw_cipher)
            return json.loads(_txt(decrypted))
        except Exception:
            return {}

    def _api(self, path):
        r = self._fetch(self.base_url + path, timeout=12)
        if r["status"] != 200 or not r["body"]:
            return {}
        try:
            js = json.loads(_txt(r["body"]))
        except Exception:
            return {}
        if not isinstance(js, dict):
            return {}
        cipher_str = js.get("cipher", "")
        if cipher_str:
            return self._decrypt_cipher(cipher_str)
        return js

    def _pic(self, raw):
        t = _txt(raw).strip()
        if not t or not t.startswith(u"http"):
            return ""
        rest = t
        i = t.find(u"://")
        if i >= 0:
            rest = t[i + 3:]
        return u"https://images.weserv.nl/?url=" + rest

    def _card(self, item):
        if not isinstance(item, dict):
            return None
        vid = _txt(item.get("id", u"")).strip()
        if not vid:
            return None
        title = _txt(item.get("title", u"")).strip()
        if not title:
            return None
        for k in _AD_TITLE_KEYS:
            if k in title:
                return None
        pic = self._pic(item.get("cover_url", u""))
        if not pic:
            return None
        remarks = u""
        try:
            hits = int(item.get("hits", 0) or 0)
        except Exception:
            hits = 0
        try:
            likes = int(item.get("likes", 0) or 0)
        except Exception:
            likes = 0
        if hits >= 10000:
            remarks = u"%.1f万播放" % (hits / 10000.0)
        elif hits:
            remarks = u"%s播放" % hits
        elif likes:
            remarks = u"👍 %s" % likes
        return {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": remarks,
            "style": dict(_BIG)
        }

    def _cards(self, raw_list):
        cards = []
        try:
            for item in raw_list or []:
                c = self._card(item)
                if c is not None:
                    cards.append(c)
        except Exception:
            pass
        return cards

    def _videos(self, tid, pg, order):
        tid = _txt(tid or u"2510").strip() or u"2510"
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        path = u"/api/videos?category_id=" + _q(tid) + u"&page=" + str(pg) + u"&limit=20"
        if order:
            path += u"&order=" + _q(order)
        obj = self._api(path)
        data = {}
        try:
            if isinstance(obj, dict):
                data = obj.get("data", {}) or {}
        except Exception:
            data = {}
        raw_list = []
        total = 0
        pagecount = 1
        try:
            raw_list = data.get("list", []) or []
            total = int(data.get("total", 0) or 0)
            pagecount = int(data.get("pages", 1) or 1)
        except Exception:
            pass
        if pagecount < 1:
            pagecount = 1
        return self._cards(raw_list), pagecount, total

    def _norm_tid(self, tid):
        t = _txt(tid).strip()
        if not t:
            return u"2510"
        if t.isdigit():
            return t
        m = re.search(u"category_id=(\\d+)", t)
        if m:
            return m.group(1)
        name = _CAT_BY_NAME.get(t)
        if name:
            return name
        m = re.search(u"(\\d+)\\s*$", t)
        if m:
            return m.group(1)
        return t

    def _order_of(self, filter, extend):
        for src in (filter, extend):
            try:
                if isinstance(src, dict):
                    v = _txt(src.get("order", u"")).strip()
                    if v == u"hits":
                        return u"hits"
            except Exception:
                pass
        return u""

    def _category_page(self, tid, pg, filter, extend):
        tid = self._norm_tid(tid)
        order = self._order_of(filter, extend)
        cards, pagecount, total = self._videos(tid, pg, order)
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        return {
            "page": pg,
            "pagecount": pagecount,
            "limit": 20,
            "total": total,
            "list": cards
        }

    # ---------------- 六接口 ----------------

    def homeContent(self, filter):
        cards, _pc, _total = self._videos(u"2490", 1, u"")
        return {
            "class": CLASSES_CACHE,
            "filters": _FILTERS,
            "list": cards
        }

    def homeVideoContent(self, pg=1):
        return self._category_page(u"2490", pg, {}, {})

    def categoryContent(self, tid, pg, filter, extend):
        return self._category_page(tid, pg, filter, extend)

    def _parse_play_url(self, play_url):
        eps = []
        t = _txt(play_url)
        if not t:
            return eps
        for part in t.split(u"#"):
            part = part.strip()
            if not part:
                continue
            part = part.replace(u"\\/", u"/").replace(u"\\u002F", u"/")
            label = u""
            url = part
            if u"$" in part:
                label, url = part.rsplit(u"$", 1)
                label = label.rsplit(u"/", 1)[-1].strip()
            m = re.search(u"https?://[^\\s\"'\\$<>]+\\.m3u8[^\\s\"'\\$<>]*", url)
            if not m:
                continue
            clean = m.group(0).replace(u"\\u002F", u"/").replace(u"\\/", u"/")
            if not label:
                label = u"第%d集" % (len(eps) + 1)
            eps.append((label, clean))
        return eps

    def detailContent(self, ids):
        vid = u""
        try:
            if isinstance(ids, (list, tuple)):
                if ids:
                    vid = self._norm_vid(ids[0])
            else:
                vid = self._norm_vid(ids)
        except Exception:
            vid = u""
        vod_detail = {
            "vod_id": vid,
            "vod_name": u"",
            "vod_pic": u"",
            "vod_director": u"",
            "vod_actor": u"",
            "vod_play_from": u"",
            "vod_play_url": u"",
            "vod_content": u""
        }
        if not vid:
            return {"list": [vod_detail]}
        obj = self._api(u"/api/movie?id=" + _q(vid))
        try:
            data = obj.get("data", {}) or {}
            info = data.get("info", {}) or {}
        except Exception:
            info = {}
        if isinstance(info, dict) and info:
            title = _txt(info.get("title", u"")).strip()
            if title:
                vod_detail["vod_name"] = title
            cover = info.get("cover_url", u"")
            if cover:
                vod_detail["vod_pic"] = self._pic(cover)
            cat = _txt(info.get("category", u"")).strip()
            if cat:
                vod_detail["vod_content"] = u'[a=cr:{"name":"%s"}/]%s[/a]' % (cat, cat)
            eps = self._parse_play_url(info.get("play_url", u""))
            if eps:
                vod_detail["vod_play_from"] = (_txt(info.get("play_from", u"")).strip() or u"m3u8") + u"$$$" + u"代理"
                vod_detail["vod_play_url"] = u"#".join([label + u"$" + url for label, url in eps]) + u"$$$" + u"#".join([label + u"$" + self._proxy_q(u"m3u8", url) for label, url in eps])
        if not vod_detail["vod_name"]:
            vod_detail["vod_name"] = vid
        return {"list": [vod_detail]}

    def _norm_vid(self, v):
        if isinstance(v, dict):
            for k in (u"vod_id", u"id", u"url", u"play_url"):
                try:
                    if v.get(k):
                        return self._norm_vid(v[k])
                except Exception:
                    pass
            return u""
        if isinstance(v, (list, tuple)):
            if not v:
                return u""
            return self._norm_vid(v[0])
        t = _txt(v).strip()
        if u"$" in t:
            t = t.rsplit(u"$", 1)[-1].strip()
        if u"#" in t:
            t = t.split(u"#", 1)[0].strip()
        return t

    def _norm_play_id(self, id):
        if isinstance(id, dict):
            for k in (u"url", u"play_url", u"vod_id", u"id"):
                try:
                    if id.get(k):
                        return self._norm_play_id(id[k])
                except Exception:
                    pass
            return u""
        if isinstance(id, (list, tuple)):
            if not id:
                return u""
            return self._norm_play_id(id[0])
        t = _txt(id).strip()
        if u"$" in t:
            t = t.rsplit(u"$", 1)[-1].strip()
        if u"#" in t:
            t = t.split(u"#", 1)[0].strip()
        return t

    def _proxy_url(self):
        u = u""
        try:
            fn = getattr(self, "getProxyUrl", None)
            if fn is not None:
                u = _txt(fn()).strip()
        except Exception:
            u = u""
        i = u.lower().find(u"?do=py")
        if i >= 0:
            u = u[:i]
        u = u.rstrip(u"/").rstrip(u"?&")
        if not u:
            u = _PROXY_FALLBACK
        return u

    def _proxy_q(self, do, url):
        # 末尾补扩展名提示，避免播放器按 URL 末尾的 .jpg 把代理分片当成图片
        base = self._proxy_url()
        sep = u"&" if u"?" in base else u"?"
        if do == u"m3u8":
            tail = u"&n=list.m3u8"
        elif do == u"key":
            tail = u"&n=key.bin"
        else:
            tail = u"&n=seg.ts"
        return base + sep + u"do=" + do + u"&url=" + _q(url) + tail

    def _pick_variant(self, url):
        # 主清单：取绝对子清单，优先 720p → 480p → 1080p → 360p（相对子清单部分播放器无法解析）
        r = self._fetch(url, timeout=8)
        if r["status"] != 200 or not r["body"]:
            return u""
        lines = _txt(r["body"]).splitlines()
        cands = []
        for i, line in enumerate(lines):
            s = line.strip()
            if not s.startswith(u"#EXT-X-STREAM-INF"):
                continue
            v = u""
            for j in range(i + 1, len(lines)):
                t = lines[j].strip()
                if t and not t.startswith(u"#"):
                    v = t
                    break
            if not v:
                continue
            h = 0
            m = re.search(u"RESOLUTION=[0-9]+x([0-9]+)", s)
            if m:
                try:
                    h = int(m.group(1))
                except Exception:
                    h = 0
            bw = 0
            m = re.search(u"BANDWIDTH=([0-9]+)", s)
            if m:
                try:
                    bw = int(m.group(1))
                except Exception:
                    bw = 0
            cands.append((_urljoin(url, v), h, bw))
        if not cands:
            return u""
        order = {720: 0, 480: 1, 1080: 2, 360: 3}
        cands.sort(key=lambda c: (order.get(c[1], 9), -c[2]))
        return cands[0][0]

    def _hls_pick(self, url):
        # 主清单取绝对子清单（相对子清单部分播放器无法解析），取不到时原样返回直连
        now = time.time()
        hit = _HLS_CACHE.get(url)
        if hit and now - hit[1] < 300:
            return hit[0]
        picked = url
        r = self._fetch(url, timeout=8)
        text = _txt(r["body"]) if r["status"] == 200 else u""
        if u"#EXTM3U" in text and u"#EXT-X-STREAM-INF" in text:
            sub = self._pick_variant(url)
            if sub:
                picked = sub
        if text:
            _HLS_CACHE[url] = (picked, now)
        return picked

    def _headers(self):
        return {
            "User-Agent": self._ua,
            "Referer": self.base_url + u"/",
            "Origin": self.base_url
        }

    def playerContent(self, flag, id, vipFlags=None):
        play_id = self._norm_play_id(id)
        play_id = play_id.replace(u"\\/", u"/").replace(u"\\u002F", u"/")
        if u"do=m3u8&url=" in play_id:
            return {"parse": 0, "playUrl": "", "url": play_id, "header": self._headers()}
        m = None
        if play_id:
            m = re.search(u"https?://[^\\s\"'\\$<>]+\\.m3u8[^\\s\"'\\$<>]*", play_id)
        if not m:
            raw = play_id.strip()
            low = raw.lower()
            if raw.startswith(u"http") and (u".mp4" in low or u".flv" in low or u".ts" in low or u".mkv" in low):
                return {"parse": 0, "playUrl": "", "url": raw, "header": self._headers()}
            return {"parse": 1, "playUrl": "", "url": self.base_url + u"/", "header": self._headers()}
        clean = m.group(0).replace(u"\\u002F", u"/").replace(u"\\/", u"/")
        url = self._hls_pick(clean)
        self._dbg(u"player url=%s" % _txt(url)[:160])
        return {
            "parse": 0,
            "playUrl": "",
            "url": url,
            "header": self._headers()
        }

    def searchContent(self, key, quick, pg="1"):
        kw = _txt(key).strip()
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 20, "total": 0}
        path = u"/api/videos?kw=" + _q(kw) + u"&page=" + str(pg) + u"&limit=20"
        obj = self._api(path)
        data = {}
        try:
            if isinstance(obj, dict):
                data = obj.get("data", {}) or {}
        except Exception:
            data = {}
        raw_list = []
        total = 0
        pagecount = 1
        try:
            raw_list = data.get("list", []) or []
            total = int(data.get("total", 0) or 0)
            pagecount = int(data.get("pages", 1) or 1)
        except Exception:
            pass
        if pagecount < 1:
            pagecount = 1
        return {
            "list": self._cards(raw_list),
            "page": pg,
            "pagecount": pagecount,
            "limit": 20,
            "total": total
        }

    # ---------------- localProxy：m3u8 去广告 ----------------

    def _rewrite_playlist(self, text, page_url):
        # 去掉 METHOD=NONE 广告块；相对地址补成绝对地址；分片与 AES-128 密钥 URI 改写为代理地址，
        # 否则伪装成 .jpg 的分片会被播放器按图片拒绝导致播放不了
        lines = _txt(text).splitlines()
        out = []
        skip = False
        for line in lines:
            s = line.strip()
            if s.startswith(u"#EXT-X-KEY"):
                if u"METHOD=NONE" in s:
                    skip = True
                    continue
                skip = False
                m = re.search(u'URI="([^"]+)"', s)
                if m:
                    uri = m.group(1)
                    if not uri.startswith(u"http"):
                        uri = _urljoin(page_url, uri)
                    s = s.replace(m.group(1), self._proxy_q(u"key", uri))
                out.append(s)
                continue
            if skip:
                continue
            if s and not s.startswith(u"#"):
                t = s if s.startswith(u"http") else _urljoin(page_url, s)
                if u".m3u8" in t.lower():
                    out.append(self._proxy_q(u"m3u8", t))
                else:
                    out.append(self._proxy_q(u"seg", t))
                continue
            out.append(line)
        return u"\n".join(out) + u"\n"

    def _parse_q(self, params):
        # 兼容壳端四种传参：dict / JSON 字符串 / 完整 URL / 纯查询串（含双层 ? 与 URL 内带 & 的签名）
        q = {}
        if isinstance(params, dict):
            for k, v in params.items():
                q[_txt(k).strip()] = v
            return q
        t = _txt(params).strip()
        if t.startswith(u"{"):
            obj = {}
            try:
                obj = json.loads(t)
            except Exception:
                obj = {}
            if isinstance(obj, dict):
                for k, v in obj.items():
                    q[_txt(k).strip()] = v
                return q
        i = t.rfind(u"do=")
        if i > 0:
            t = t[i:]
        if t.startswith(u"?"):
            t = t[1:]
        for pair in t.split(u"&"):
            if u"=" in pair:
                kk, vv = pair.split(u"=", 1)
                q[_unq(kk).strip()] = vv
        return q

    def localProxy(self, params):
        try:
            q = self._parse_q(params)
            do = _txt(q.get("do", u"")).strip()
            if do not in (u"m3u8", u"seg", u"key"):
                m = re.search(u"do=([A-Za-z0-9_]+)", _txt(params))
                if m:
                    do = m.group(1)
            target = _deurl(q.get("url", u""))
            if not target.startswith(u"http"):
                target = _deurl(_unq(target))
            if not target.startswith(u"http"):
                return [404, "text/plain", b"", {}]
            r = self._fetch(target, timeout=12)
            body = r["body"] if isinstance(r["body"], _BYTES) else _b(r["body"])
            if r["status"] != 200 or not body:
                self._dbg(u"lp %s fail %s %s" % (do, r["status"], _txt(target)[:90]))
                return [404, "text/plain", b"", {}]
            if do == u"seg":
                return [200, "video/mp2t", body, {}]
            if do == u"key":
                return [200, "application/octet-stream", body, {}]
            text = _txt(body)
            if u"#EXTM3U" not in text:
                return [404, "text/plain", b"", {}]
            return [200, "application/vnd.apple.mpegurl", _b(self._rewrite_playlist(text, target)), {}]
        except Exception:
            pass
        return [404, "text/plain", b"", {}]

    proxy = localProxy

    def action(self, action):
        return ""

    def liveContent(self):
        return ""

    def destroy(self):
        pass
