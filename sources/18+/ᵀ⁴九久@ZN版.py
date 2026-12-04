#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""j9jck7_cn.py —— 九久视频站长片 PY 源（道长壳/hipy T4 契约）

入口: https://j9j.j9jck7.com:51666/video  (API 域可轮换, 见 _HOST_POOL)

协议(勿删):
  · API 全走 /api/v2 前缀, 固定 ?channel=vvsdltx
  · 响应体 {data: base64url, key: str} -> base64url解码 -> XOR(key) -> UTF8 JSON
  · 匿名登录: POST /api-user/v2/login/fingerprint {channel, fingerPrint=sha256(seed指纹串)}
    -> accessToken(JWT, TTL约1860s), 需 Bearer 的接口: play/url 与 cdn/sign
  · 播放: GET /api/v2/home/user/video/play/url?id= -> 解密得到
    {masterUrl/p480Url/p720Url}(相对路径) -> 拼入口域返回播放器(parse=0)
  · playlist 内 key URI 相对(/{idCode}_key?cdnId=) 且无需登录即可取 16B AES key
· 封面: thumb 是 .enc (AES-256-CBC, IV=密文前16字节, key 常量 _IMG_KEY) 加密封装,
     完整链 = cdn/sign 签名(POST, Bearer) -> {picUrl}{sign返回url} 下载 .enc -> 解密出 JPEG;
     vod_pic 默认输出 getProxyUrl() 原生图片代理入口
      (http://127.0.0.1:9978/proxy?do=py&url=<thumb>&type=img, FongMi 兼容壳标准,
      壳端转调 localProxy 取图; 勿用 proxy:// 前缀, 多数壳端不认),
     备选 _IMG_MODE="local" 时自起本地图片服务(127.0.0.1:18100+)

关键坑(勿删):
  · T4 环境无 requests -> 全部 urllib 自建; ssl 关闭校验
  · XOR key 用响应自带 key, 逐字节异或, base64url 需补 pad
  · 签名 URL(play/url 与 cdn/sign)有时效, 每次实时请求不缓存; 图片解密结果可缓存
  · 抓不到返回空结构, 不抛异常
  · vod_play_url 给 {idCode}_play 直链占位: 本站无直链接口, 一律走 play/url 解析
"""
from __future__ import annotations

import base64
import hashlib
import html as _html
import json
import random
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    from base.spider import BaseSpider
except ImportError:
    try:
        from t4.base.spider import BaseSpider
    except ImportError:
        BaseSpider = object

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
CHANNEL = "vvsdltx"
_HOST_POOL = [
    "https://j9j.j9jck7.com:51666",
]
_IMG_KEY = b"H0Z%7n#k$H8*M7xSE^N@8xXZPG*RZ&wY"
_IMG_SIGN = threading.Lock()
_IMG_CACHE = {}
_IMG_CACHE_TTL = 6 * 3600
# cdn/sign 批量签名 URL 缓存: 列表接口返回前一次性预热本页 thumb,
# localProxy 直接复用签名 URL 下载, 省去逐张签名的服务端排队(RTT), 规避壳端超时
_IMG_SIGNED = {}          # thumb -> (ts, rel)
_IMG_SIGNED_TTL = 900     # 签名 URL 时效约 10 分钟(路径含时间戳目录)
# CDN 图片域名池: cdn/image/index 返回的 picUrl 会在多个域名间轮换,
# 存在已失效(不可解析/不可连)的死域; 模块级缓存当前可用域名, 失败时刷新重探测
_IMG_HOSTS = []          # [(base_url不带结尾/, ts)]
_IMG_HOSTS_TTL = 1800    # 30 分钟
# 封面传输模式:
#   "proxy" = vod_pic 用 proxy://do=img&url=<thumb> 协议(FongMi Spider 兼容壳
#             WebHomeTV/影视仓/OK影视/PickTV/PeekPro 等统一识别的图片代理前缀,
#             壳端转调本源 localProxy 返回解码后图片字节, 不依赖本地 socket/明文 HTTP);
#   "local" = 自起 127.0.0.1 本地图源服务(端口 18100+, 需壳图片加载器可访问本机);
# 默认 proxy(壳内可达性最稳); 若所用壳不识别 proxy:// 图片协议, 改为 "local" 再试。
_IMG_MODE = "proxy"

# ---------- 纯 Python AES-256-CBC(无第三方依赖) ----------
_SBOX = (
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
0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16)
_INV_SBOX = (
0x52,0x09,0x6a,0xd5,0x30,0x36,0xa5,0x38,0xbf,0x40,0xa3,0x9e,0x81,0xf3,0xd7,0xfb,
0x7c,0xe3,0x39,0x82,0x9b,0x2f,0xff,0x87,0x34,0x8e,0x43,0x44,0xc4,0xde,0xe9,0xcb,
0x54,0x7b,0x94,0x32,0xa6,0xc2,0x23,0x3d,0xee,0x4c,0x95,0x0b,0x42,0xfa,0xc3,0x4e,
0x08,0x2e,0xa1,0x66,0x28,0xd9,0x24,0xb2,0x76,0x5b,0xa2,0x49,0x6d,0x8b,0xd1,0x25,
0x72,0xf8,0xf6,0x64,0x86,0x68,0x98,0x16,0xd4,0xa4,0x5c,0xcc,0x5d,0x65,0xb6,0x92,
0x6c,0x70,0x48,0x50,0xfd,0xed,0xb9,0xda,0x5e,0x15,0x46,0x57,0xa7,0x8d,0x9d,0x84,
0x90,0xd8,0xab,0x00,0x8c,0xbc,0xd3,0x0a,0xf7,0xe4,0x58,0x05,0xb8,0xb3,0x45,0x06,
0xd0,0x2c,0x1e,0x8f,0xca,0x3f,0x0f,0x02,0xc1,0xaf,0xbd,0x03,0x01,0x13,0x8a,0x6b,
0x3a,0x91,0x11,0x41,0x4f,0x67,0xdc,0xea,0x97,0xf2,0xcf,0xce,0xf0,0xb4,0xe6,0x73,
0x96,0xac,0x74,0x22,0xe7,0xad,0x35,0x85,0xe2,0xf9,0x37,0xe8,0x1c,0x75,0xdf,0x6e,
0x47,0xf1,0x1a,0x71,0x1d,0x29,0xc5,0x89,0x6f,0xb7,0x62,0x0e,0xaa,0x18,0xbe,0x1b,
0xfc,0x56,0x3e,0x4b,0xc6,0xd2,0x79,0x20,0x9a,0xdb,0xc0,0xfe,0x78,0xcd,0x5a,0xf4,
0x1f,0xdd,0xa8,0x33,0x88,0x07,0xc7,0x31,0xb1,0x12,0x10,0x59,0x27,0x80,0xec,0x5f,
0x60,0x51,0x7f,0xa9,0x19,0xb5,0x4a,0x0d,0x2d,0xe5,0x7a,0x9f,0x93,0xc9,0x9c,0xef,
0xa0,0xe0,0x3b,0x4d,0xae,0x2a,0xf5,0xb0,0xc8,0xeb,0xbb,0x3c,0x83,0x53,0x99,0x61,
0x17,0x2b,0x04,0x7e,0xba,0x77,0xd6,0x26,0xe1,0x69,0x14,0x63,0x55,0x21,0x0c,0x7d)
_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36, 0x6c, 0xd8, 0xab, 0x4d)

def _xtime(a):
    return (((a << 1) ^ 0x1b) & 0xff) if (a & 0x80) else ((a << 1) & 0xff)

def _gmul(a, b):
    r = 0
    for _ in range(8):
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r & 0xff

# InvMixColumns 各系数的 256 项查表, 加速纯 Python 解密兜底(壳端可能无 pycryptodome)
_M09 = [_gmul(x, 9) for x in range(256)]
_M11 = [_gmul(x, 11) for x in range(256)]
_M13 = [_gmul(x, 13) for x in range(256)]
_M14 = [_gmul(x, 14) for x in range(256)]

def _expand_key(key):
    nk = len(key) // 4
    nr = nk + 6
    w = [list(key[i*4:(i+1)*4]) for i in range(nk)]
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i-1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[b] for b in t]
            t[0] ^= _RCON[i // nk - 1]
        elif nk > 6 and i % nk == 4:
            t = [_SBOX[b] for b in t]
        w.append([w[i-nk][j] ^ t[j] for j in range(4)])
    return nr, [bytes(w[r*4+c][r2] for c in range(4) for r2 in range(4)) for r in range(nr + 1)]

def _inv_shift_rows(s):
    m = [[s[c*4+r] for c in range(4)] for r in range(4)]
    for r in (1, 2, 3):
        m[r] = m[r][-r:] + m[r][:-r]
    return bytes(m[r][c] for c in range(4) for r in range(4))

def _inv_mix_cols(s):
    a = list(s)
    r = [0] * 16
    for c in range(4):
        i = c * 4
        a0, a1, a2, a3 = a[i], a[i+1], a[i+2], a[i+3]
        r[i]   = _M14[a0] ^ _M11[a1] ^ _M13[a2] ^ _M09[a3]
        r[i+1] = _M09[a0] ^ _M14[a1] ^ _M11[a2] ^ _M13[a3]
        r[i+2] = _M13[a0] ^ _M09[a1] ^ _M14[a2] ^ _M11[a3]
        r[i+3] = _M11[a0] ^ _M13[a1] ^ _M09[a2] ^ _M14[a3]
    return bytes(r)

def _aes_block_dec(blk, rks, nr):
    s = bytes(b ^ k for b, k in zip(blk, rks[nr]))
    for rnd in range(nr - 1, 0, -1):
        s = bytes(_INV_SBOX[b] for b in _inv_shift_rows(s))
        s = bytes(b ^ k for b, k in zip(s, rks[rnd]))
        s = _inv_mix_cols(s)
    s = bytes(_INV_SBOX[b] for b in _inv_shift_rows(s))
    return bytes(b ^ k for b, k in zip(s, rks[0]))

def _aes_decrypt(data, key, iv):
    """AES-256-CBC 解密: 优先 pycryptodome(壳端运行时常见, 百倍提速),
    不可用则回退纯 Python 实现(已用查表加速)。未做 unpad, 由调用方 _pkcs7_unpad 截断。"""
    try:
        from Crypto.Cipher import AES as _AES
        return _AES.new(key, _AES.MODE_CBC, iv).decrypt(bytes(data))
    except Exception:
        pass
    return _aes_decrypt_py(data, key, iv)

def _aes_decrypt_py(data, key, iv):
    nr, rks = _expand_key(key)
    out = bytearray()
    prev = iv
    for i in range(0, len(data), 16):
        blk = data[i:i+16]
        if len(blk) < 16:
            break
        pt = _aes_block_dec(blk, rks, nr)
        out += bytes(b ^ p for b, p in zip(pt, prev))
        prev = blk
    return bytes(out)

def _pkcs7_unpad(b):
    if not b:
        return b
    n = b[-1]
    if 0 < n <= 16 and b[-n:] == bytes([n]) * n:
        return b[:-n]
    return b


class Spider(BaseSpider):
    """九久视频站 —— 道长壳/hipy T4 源"""

    source_name = "j9jck7"
    display_name = "九久视频"

    def __init__(self):
        self._host = _HOST_POOL[0]
        self._ctx = ssl.create_default_context()
        self._ctx.check_hostname = False
        self._ctx.verify_mode = ssl.CERT_NONE
        self._token = None
        self._token_exp = 0.0
        self._img_service = None
        self._img_run = False
        # 导航/分类缓存(类级共享)
        self._nav_cache = None
        self._nav_ts = 0.0
        self._cate_cache = None
        self._cate_ts = 0.0
        self._label_cache = None
        self._label_ts = 0.0

    # ---------- 基础 HTTP ----------
    def _req(self, url, method="GET", headers=None, body=None, timeout=20):
        h = {"User-Agent": UA, "Accept": "*/*"}
        if headers:
            h.update(headers)
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            h["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=self._ctx) as resp:
                return resp.status, resp.read()
        except Exception:
            return 0, b""

    def _api(self, path, params=None, need_token=False, method="GET", body=None):
        """访问 /api/v2 或 /api-user/v2 接口, 返回解密后的 dict(失败返回 {})"""
        url = self._host + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = None
        if need_token:
            tok = self._ensure_token()
            if not tok:
                return {}
            headers = {"Authorization": "Bearer " + tok}
        st, raw = self._req(url, method=method, headers=headers, body=body)
        if st == 0 or not raw:
            return {}
        try:
            j = json.loads(raw.decode("utf-8", errors="ignore"))
        except Exception:
            return {}
        if not isinstance(j, dict) or j.get("code") != 200:
            return {}
        data = j.get("data")
        key = j.get("key")
        if isinstance(data, str) and key:
            plain = self._xor(data, key)
            try:
                return json.loads(plain)
            except Exception:
                return {"_raw": plain}
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _xor(b64url, key):
        t = b64url.replace("-", "+").replace("_", "/")
        t += "=" * (-len(t) % 4)
        raw = base64.b64decode(t)
        kb = key.encode("utf-8")
        return bytes(b ^ kb[i % len(kb)] for i, b in enumerate(raw)).decode("utf-8", errors="ignore")

    # ---------- 匿名登录 ----------
    def _ensure_token(self):
        now = time.time()
        if self._token and now < self._token_exp:
            return self._token
        seed = "%032x" % random.getrandbits(128)
        fp_plain = "v1|%s|%s|zh-CN|Win32|8|0|Asia/Shanghai|1920x1080|24|1" % (seed, UA)
        fp = hashlib.sha256(fp_plain.encode("utf-8")).hexdigest()
        url = self._host + "/api-user/v2/login/fingerprint"
        st, raw = self._req(url, method="POST",
                            body={"channel": CHANNEL, "fingerPrint": fp})
        if st == 0 or not raw:
            return None
        try:
            j = json.loads(raw.decode("utf-8", errors="ignore"))
        except Exception:
            return None
        if not isinstance(j, dict) or j.get("code") != 200:
            return None
        data, key = j.get("data"), j.get("key")
        if not (isinstance(data, str) and key):
            return None
        try:
            plain = self._xor(data, key)
            obj = json.loads(plain)
        except Exception:
            return None
        tok = obj.get("accessToken")
        if not tok:
            return None
        ttl = obj.get("accessTokenTtl") or 1860
        self._token = tok
        self._token_exp = now + max(60, ttl - 60)
        return tok

    # ---------- 导航/分类 ----------
    def _nav(self):
        now = time.time()
        if self._nav_cache and now - self._nav_ts < 3600:
            return self._nav_cache
        d = self._api("/api/v2/home/public/nav/list", {"cate": "video_long"})
        lst = (d or {}).get("list") or []
        if lst:
            self._nav_cache = lst
            self._nav_ts = now
        return lst

    def _cate_list(self, kind):
        now = time.time()
        if kind == "cate" and self._cate_cache and now - self._cate_ts < 3600:
            return self._cate_cache
        if kind == "label" and self._label_cache and now - self._label_ts < 3600:
            return self._label_cache
        d = self._api("/api/v2/home/public/video/%s/list" % kind, {"type": "long"})
        lst = (d or {}).get("list") or []
        if kind == "cate" and lst:
            self._cate_cache = lst
            self._cate_ts = now
        elif kind == "label" and lst:
            self._label_cache = lst
            self._label_ts = now
        return lst

    # ---------- 列表卡 ----------
    def _card(self, item):
        vid = str(item.get("id", ""))
        pic = self._pic_url(item.get("thumb") or "")
        remarks = item.get("labelTitles") or ""
        if not remarks:
            remarks = item.get("classifyTitles") or ""
        if not remarks:
            t = item.get("point")
            remarks = ("%s分" % t) if t else ""
        return {
            "vod_id": vid,
            "vod_name": str(item.get("title") or "")[:60],
            "vod_pic": pic,
            "vod_remarks": str(remarks)[:20],
        }

    # ---------- 图片(签名->下载->AES解密) ----------
    def _pic_url(self, thumb):
        """把 .enc 封面转为壳可加载的图片 URL(按 _IMG_MODE 选择通道)"""
        if not thumb:
            return ""
        if _IMG_MODE == "proxy":
            # FongMi 兼容壳(影视仓/OK/WebHomeTV/PickTV/PeekPro)标准图片代理入口:
            # 壳端图片加载器识别 getProxyUrl() 地址, 回调本源 localProxy 取图;
            # 不要输出 proxy:// 或 localProxy:// 前缀(多数壳端不认, 封面全挂)
            return self.getProxyUrl() + "&url=" + urllib.parse.quote(thumb, safe="") + "&type=img"
        return "http://127.0.0.1:%d/pic?u=%s" % (self._img_port(), urllib.parse.quote(thumb, safe=""))

    def getProxyUrl(self):
        """壳端原生图片代理入口标准地址(TVBox/FongMi 生态固定 9978)"""
        return "http://127.0.0.1:9978/proxy?do=py"

    def _img_port(self):
        svc = self._ensure_img_service()
        return svc[1] if svc else 0

    def _ensure_img_service(self):
        if self._img_service:
            return self._img_service
        return self._start_img_service()

    def _start_img_service(self):
        candidates = list(range(18100, 18120))
        random.shuffle(candidates)
        for port in candidates:
            try:
                httpd = ThreadingHTTPServer(("127.0.0.1", port), _ImgHandler)
                httpd.daemon_threads = True
                th = threading.Thread(target=httpd.serve_forever, daemon=True)
                th.start()
                self._img_service = (httpd, port)
                self._img_run = True
                return self._img_service
            except Exception:
                continue
        return None

    def _warm_sign(self, thumbs):
        """列表接口返回前批量签名本页封面, 缓存签名 URL 供 localProxy 直取。
        一次 POST 可签数十个 paths(实测 0.15s/6 个), 远快于逐张签名。"""
        todo = []
        now = time.time()
        for t in thumbs or []:
            t = (t or "").strip()
            if not t.startswith("/"):
                continue
            hit = _IMG_CACHE.get(t)
            if hit and now - hit[0] < _IMG_CACHE_TTL:
                continue
            s = _IMG_SIGNED.get(t)
            if s and now - s[0] < _IMG_SIGNED_TTL:
                continue
            todo.append(t)
        if not todo:
            return
        try:
            tok = self._ensure_token()
            if not tok:
                return
            paths = ["/encryption-ts" + t for t in todo]
            for i in range(0, len(paths), 50):
                d = self._api("/api/v2/home/user/cdn/sign",
                              {"channel": CHANNEL}, need_token=True,
                              method="POST", body={"paths": paths[i:i + 50]})
                lst = (d or {}).get("list") or []
                now2 = time.time()
                # 服务端 list 带 path 字段, 优先按其精准回填, 避免顺序错位;
                # 无 path 字段时按返回顺序与请求顺序对齐(默认同序)
                by_path = {}
                for it in lst:
                    if isinstance(it, dict) and it.get("path") and it.get("url"):
                        by_path[str(it["path"])] = str(it["url"]).lstrip("/")
                if by_path:
                    for t in todo:
                        p = "/encryption-ts" + t
                        if p in by_path:
                            _IMG_SIGNED[t] = (now2, by_path[p])
                else:
                    for j, it in enumerate(lst[:len(paths[i:i + 50])]):
                        if isinstance(it, dict) and it.get("url"):
                            _IMG_SIGNED[todo[i + j]] = (now2, str(it["url"]).lstrip("/"))
        except Exception:
            pass

    def _img_fetch(self, thumb):
        """完整链路: cdn/sign 签名 -> 多CDN候选下载 .enc -> AES-256-CBC 解密为图片字节

        注意: 本方法会被壳端图片加载器并发调用(一屏多张封面),
        整条链路必须可并发——签名/下载/解密/缓存都不持长锁,
        签名尽量命中 _IMG_SIGNED 预热缓存, 避免服务端逐张排队导致壳端超时丢图。
        """
        now = time.time()
        hit = _IMG_CACHE.get(thumb)
        if hit and now - hit[0] < _IMG_CACHE_TTL:
            return hit[1], hit[2]
        if not thumb.startswith("/"):
            return None, None
        tok = self._ensure_token()
        if not tok:
            return None, None
        # 1) 命中预热签名 URL: 直接下载, 失败则视为过期并清除, 走实时签名
        signed = _IMG_SIGNED.get(thumb)
        if signed and now - signed[0] < _IMG_SIGNED_TTL:
            img = self._img_try_cdn(signed[1])
            if img:
                _IMG_CACHE[thumb] = (time.time(), "image/jpeg", img)
                return "image/jpeg", img
            _IMG_SIGNED.pop(thumb, None)
        # 2) 实时签名
        d = self._api("/api/v2/home/user/cdn/sign",
                      params={"channel": CHANNEL}, need_token=True,
                      method="POST",
                      body={"paths": ["/encryption-ts" + thumb]})
        lst = (d or {}).get("list") or []
        if not lst or not isinstance(lst[0], dict):
            return None, None
        rel = (lst[0].get("url") or "").lstrip("/")
        if not rel:
            return None, None
        img = self._img_try_cdn(rel)
        if not img:
            # 首轮失败多为 CDN 死域: 强制刷新域名池后重试一轮
            _IMG_HOSTS.clear()
            img = self._img_try_cdn(rel)
        if not img:
            return None, None
        _IMG_CACHE[thumb] = (time.time(), "image/jpeg", img)
        return "image/jpeg", img

    def _img_try_cdn(self, rel):
        """按可用 CDN 域名池依次下载并解密; 首个成功即返回图片字节"""
        for base in self._cdn_bases():
            st, raw = self._req(base + "/" + rel)
            if st == 0 or len(raw) < 32:
                continue
            iv = raw[:16]
            body = raw[16:]
            img = _pkcs7_unpad(_aes_decrypt(body, _IMG_KEY, iv))
            if not img or img[:3] != b"\xff\xd8\xff":
                continue
            return img
        return None

    def _cdn_bases(self):
        """可用的 CDN base URL 列表(模块级缓存): 从 cdn/image/index 拉取候选,
        按 DNS 可解析性过滤, 死域不入缓存; 探测失败时按原配置顺序兜底"""
        now = time.time()
        if _IMG_HOSTS and now - _IMG_HOSTS[0][1] < _IMG_HOSTS_TTL:
            return [b for b, _ in _IMG_HOSTS]
        cfg = self._api("/api/v2/home/public/cdn/image/index",
                        {"channel": CHANNEL})
        cands = []
        for it in ((cfg or {}).get("list") or []):
            if not isinstance(it, dict):
                continue
            for k in ("picUrl", "picVideoUrl"):
                u = it.get(k)
                if isinstance(u, str) and u.startswith("http"):
                    cands.append(u.rstrip("/"))
        uniq = []
        seen = set()
        for c in cands:
            if c not in seen:
                seen.add(c)
                uniq.append(c)
        alive = []
        for c in uniq:
            host = c.split("//")[-1].split("/")[0]
            try:
                socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
                alive.append(c)
            except Exception:
                continue
        if alive:
            _IMG_HOSTS[:] = [(b, now) for b in alive]
            return alive
        return uniq

    # ---------- 列表页通用 ----------
    def _video_list(self, params, pg):
        params = dict(params)
        params["videoType"] = "long"
        params["page"] = int(pg) if str(pg).isdigit() and int(pg) > 0 else 1
        params["limit"] = 20
        d = self._api("/api/v2/home/public/video/list", params)
        lst = (d or {}).get("list") or []
        total = (d or {}).get("total") or 0
        try:
            total = int(total)
        except Exception:
            total = 0
        cards = [self._card(x) for x in lst if isinstance(x, dict) and x.get("id")]
        # 返回前批量预热本页封面签名, 避免壳端逐张实时签名排队导致部分封面超时
        try:
            self._warm_sign([(x.get("thumb") or "").strip()
                             for x in lst if isinstance(x, dict)])
        except Exception:
            pass
        pagecount = max(1, (total + 19) // 20) if total else 1
        return {
            "list": cards,
            "total": total,
            "page": params["page"],
            "pagecount": pagecount,
            "limit": len(cards),
        }

    # ---------- T4 生命周期 ----------
    def getName(self):
        return self.display_name

    def init(self, extend=""):
        try:
            if _IMG_MODE != "proxy":
                self._start_img_service()
        except Exception:
            pass
        return True

    def isVideoFormat(self, url):
        low = (url or "").lower()
        return any(k in low for k in (".m3u8", ".mp4", ".flv", ".mkv", ".ts", ".mpd"))

    def manualVideoCheck(self):
        return 0

    def localProxy(self, param):
        """图片兜底: param 支持 dict / query 串 / proxy:// / getProxyUrl 完整 URL"""
        try:
            if isinstance(param, dict):
                url = str(param.get("url") or param.get("param") or "").strip()
                if not url:
                    return [404, "text/plain", "", ""]
            else:
                raw = str(param or "").strip()
                # 完整 getProxyUrl URL(http://127.0.0.1:9978/proxy?do=py&url=...&type=img) -> 剥到 query
                if raw.startswith("http://") or raw.startswith("https://"):
                    raw = raw.split("?", 1)[1] if "?" in raw else ""
                else:
                    for pfx in ("proxy://", "localProxy://"):
                        if raw.startswith(pfx):
                            raw = raw[len(pfx):]
                            break
                q = urllib.parse.parse_qs(raw)
                url = (q.get("url") or [""])[0].strip()
                if not url:
                    return [404, "text/plain", "", ""]
            mime, img = self._img_fetch(url)
            if not img:
                return [404, "text/plain", "", ""]
            return [200, mime, img, {}]
        except Exception:
            return [404, "text/plain", "", ""]

    # ---------- 六接口 ----------
    def homeContent(self, filterable=False):
        nav = self._nav()
        cls = []
        seen = set()
        for n in nav:
            if not isinstance(n, dict):
                continue
            nid = n.get("id")
            title = str(n.get("title") or "").strip()
            ntype = n.get("type")
            tid = n.get("tid") or 0
            if ntype == "home":
                continue
            if title in seen:
                continue
            seen.add(title)
            if ntype == "series":
                cls.append({"type_id": "series_%s" % nid, "type_name": title})
            elif ntype in ("cate", "label"):
                tid = n.get("tid") or nid
                cls.append({"type_id": "%s_%s" % (ntype, tid), "type_name": title})
            elif ntype == "hot":
                cls.append({"type_id": "hot", "type_name": title})
        cls = cls[:24]
        cls.append({"type_id": "cate_all", "type_name": "全部分类"})
        cls.append({"type_id": "rank_watch", "type_name": "排行·观看"})
        cls.append({"type_id": "rank_like", "type_name": "排行·点赞"})
        return {"class": cls}

    def homeVideoContent(self):
        return self._video_list({"type": "last"}, 1)

    def categoryContent(self, tid, pg, filterable=True, extend=""):
        tid = str(tid or "")
        pg = int(pg) if str(pg).isdigit() and int(pg) > 0 else 1
        # 全部分类：再加一层分组目录卡
        if tid == "cate_all":
            groups = [
                ("folder@cate_groups", "类型分类"),
                ("folder@label_groups", "标签分类"),
                ("folder@series_groups", "系列专区"),
                ("folder@rank_groups", "排行榜"),
            ]
            return {"list": [self._folder_card(vid, name) for vid, name in groups],
                    "total": 4, "page": 1, "pagecount": max(1, len(groups)), "limit": len(groups)}
        # 分组层 -> 具体分类/标签卡(分页)
        if tid == "folder@cate_groups":
            return self._cate_card_list("cate", pg)
        if tid == "folder@label_groups":
            return self._cate_card_list("label", pg)
        if tid == "folder@series_groups":
            return self._series_card_list(pg)
        if tid == "folder@rank_groups":
            cards = [
                self._folder_card("rank_watch", "排行·观看"),
                self._folder_card("rank_like", "排行·点赞"),
            ]
            return {"list": cards, "total": len(cards), "page": 1,
                    "pagecount": max(1, len(cards)), "limit": len(cards)}
        # folder@cate_xxx / folder@label_xxx -> 该分类的作品列表
        if tid.startswith("folder@"):
            inner = tid[len("folder@"):]
            kind, _, sid = inner.partition("_")
            if kind in ("cate", "label", "series") and sid:
                return self._video_list({"type": kind, "typeId": sid}, pg)
            return {"list": []}
        # 导航项 -> 具体列表
        if tid.startswith("cate_") or tid.startswith("label_") or tid.startswith("series_"):
            kind, _, sid = tid.partition("_")
            if not sid:
                return {"list": []}
            if kind == "cate":
                return self._video_list({"type": "cate", "typeId": sid}, pg)
            if kind == "label":
                return self._video_list({"type": "label", "typeId": sid}, pg)
            return self._video_list({"type": "series", "typeId": sid}, pg)
        if tid == "hot":
            return self._video_list({"type": "hot"}, pg)
        if tid == "rank_watch":
            return self._rank("watch", pg)
        if tid == "rank_like":
            return self._rank("like", pg)
        return self._video_list({"type": "last"}, pg)

    @staticmethod
    def _folder_card(vid, name):
        return {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": "",
            "vod_remarks": "",
            "vod_tag": "folder",
            "style": {"type": "rect", "ratio": 1.78},
        }

    def _cate_card_list(self, kind, pg):
        items = [c for c in self._cate_list(kind) if isinstance(c, dict) and c.get("id")]
        total = len(items)
        pagecount = max(1, (total + 19) // 20)
        pg = min(int(pg) if str(pg).isdigit() and int(pg) > 0 else 1, pagecount)
        chunk = items[(pg - 1) * 20: pg * 20]
        cards = [self._folder_card("folder@%s_%s" % (kind, c["id"]), str(c.get("title") or ""))
                 for c in chunk]
        return {"list": cards, "total": total, "page": pg,
                "pagecount": pagecount, "limit": len(cards)}

    def _series_card_list(self, pg):
        items = [n for n in self._nav()
                 if isinstance(n, dict) and n.get("type") == "series" and n.get("id")]
        total = len(items)
        pagecount = max(1, (total + 19) // 20)
        pg = min(int(pg) if str(pg).isdigit() and int(pg) > 0 else 1, pagecount)
        chunk = items[(pg - 1) * 20: pg * 20]
        cards = [self._folder_card("folder@series_%s" % n["id"], str(n.get("title") or ""))
                 for n in chunk]
        return {"list": cards, "total": total, "page": pg,
                "pagecount": pagecount, "limit": len(cards)}

    def _rank(self, rank, pg):
        params = {"rank": rank, "videoType": "long",
                  "page": int(pg) if str(pg).isdigit() and int(pg) > 0 else 1,
                  "limit": 20}
        d = self._api("/api/v2/home/public/video/rank/list", params)
        lst = (d or {}).get("list") or []
        total = (d or {}).get("total") or 0
        try:
            total = int(total)
        except Exception:
            total = 0
        cards = [self._card(x) for x in lst if isinstance(x, dict) and x.get("id")]
        # 排行榜同样预热本页封面签名
        try:
            self._warm_sign([(x.get("thumb") or "").strip()
                             for x in lst if isinstance(x, dict)])
        except Exception:
            pass
        pagecount = max(1, (total + 19) // 20) if total else 1
        return {"list": cards, "total": total, "page": params["page"],
                "pagecount": pagecount, "limit": len(cards)}

    def detailContent(self, ids):
        try:
            if isinstance(ids, dict):
                ids = ids.get("ids") or ids.get("id") or ""
            if isinstance(ids, (list, tuple)):
                ids = ids[0] if ids else ""
            vid = str(ids or "").strip()
            if not vid:
                return {"list": []}
            d = self._api("/api/v2/home/public/video/long/detail", {"id": vid})
            if not isinstance(d, dict) or not d.get("id"):
                return {"list": []}
            content = re.sub(r"<[^>]+>", "", str(d.get("content") or ""))
            content = _html.unescape(content).strip()[:500]
            actor = str(d.get("actor") or "")
            remarks = "; ".join(x for x in (
                str(d.get("labelTitles") or ""),
                ("%s分" % d.get("point")) if d.get("point") else "",
            ) if x)
            vod = {
                "vod_id": vid,
                "vod_name": str(d.get("title") or ""),
                "vod_pic": self._pic_url(d.get("thumb") or ""),
                "vod_content": content,
                "vod_actor": actor,
                "vod_remarks": remarks[:30],
                "vod_play_from": "九久",
                "vod_play_url": "九久$play_%s" % vid,
            }
            return {"list": [vod]}
        except Exception:
            return {"list": []}

    def searchContent(self, wd, quick=False, pg=1):
        try:
            pg = int(pg) if str(pg).isdigit() and int(pg) > 0 else 1
            d = self._api("/api/v2/home/public/video/search",
                          {"keyword": str(wd or ""), "page": pg, "limit": 20})
            lst = (d or {}).get("list") or []
            total = (d or {}).get("total") or 0
            try:
                total = int(total)
            except Exception:
                total = 0
            cards = [self._card(x) for x in lst if isinstance(x, dict) and x.get("id")]
            # 搜索结果同样预热本页封面签名
            try:
                self._warm_sign([(x.get("thumb") or "").strip()
                                 for x in lst if isinstance(x, dict)])
            except Exception:
                pass
            pagecount = max(1, (total + 19) // 20) if total else 1
            return {"list": cards, "total": total, "page": pg,
                    "pagecount": pagecount, "limit": len(cards)}
        except Exception:
            return {"list": []}

    def playerContent(self, flag, id, vipFlags):
        try:
            sid = str(id or "")
            if sid.startswith("play_"):
                sid = sid[5:]
            m = re.search(r"\d+", sid)
            if not m:
                return {"parse": 0, "jx": 0, "url": "", "header": {"User-Agent": UA}}
            vid = m.group(0)
            d = self._api("/api/v2/home/user/video/play/url",
                          {"id": vid, "channel": CHANNEL}, need_token=True)
            if not isinstance(d, dict):
                return {"parse": 0, "jx": 0, "url": "", "header": {"User-Agent": UA}}
            master = d.get("masterUrl") or d.get("p720Url") or ""
            if master.startswith("/"):
                master = self._host + master
            if not master or not self._validate_media(master):
                return {"parse": 0, "jx": 0, "url": "", "header": {"User-Agent": UA}}
            return {
                "parse": 0,
                "jx": 0,
                "url": master,
                "header": {"User-Agent": UA, "Referer": self._host + "/video"},
            }
        except Exception:
            return {"parse": 0, "jx": 0, "url": "", "header": {"User-Agent": UA}}

    @staticmethod
    def _validate_media(url) -> bool:
        # 真直链门禁: 仅 http(s) 媒体地址才允许 parse:0
        if not isinstance(url, str):
            return False
        low = url.strip().lower().split("?")[0].rstrip("/")
        if not low.startswith(("http://", "https://")):
            return False
        if low.endswith((".m3u8", ".mp4", ".flv", ".mkv", ".avi", ".ts", ".mpd")):
            return True
        # API 型 HLS 直链(无扩展名, 路径含 /m3u8/ 或 /hls/)
        return ("/m3u8/" in low) or ("/hls/" in low)


# 图片服务共享实例(避免每个图片请求重复登录/重复建网络会话)
_IMG_SPIDER = Spider()


class _ImgHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            parsed = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(parsed.query)
            thumb = (q.get("u") or [""])[0]
            mime, img = _IMG_SPIDER._img_fetch(thumb)
            if not img:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", mime or "image/jpeg")
            self.send_header("Content-Length", str(len(img)))
            self.send_header("Cache-Control", "max-age=21600")
            self.end_headers()
            self.wfile.write(img)
        except Exception:
            try:
                self.send_response(500)
                self.end_headers()
            except Exception:
                pass

    def log_message(self, *a):
        pass



