# -*- coding: utf-8 -*-
"""
37cyx4.com 源 v14（FongMi / OK影视 / 影视仓 Python 源）

数据链（全部匿名直连，A 类公开站，无破解）：
  分类      -> portal.instruno.com/public2/json/category-list.json（动态过滤 tbname=movie）
  列表      -> portal.instruno.com/public2/json/category/<id>-<page>.json
  详情      -> portal.instruno.com/public2/json/video/<id>.json
  首页      -> portal.instruno.com/public2/json/category/1-1.json（带封面）
  排行榜    -> portal.instruno.com/public2/json/top/top.json（day/week/moon 各 20）
  搜索      -> 37cyx4.com/api/v2/search?keyword=<AES密文>&classid=0&page=N
  播放      -> MP4 直链优先，其次 HLS（m3u8 相对路径拼 CDN 池）
  封面      -> *.txt 内容是 data:image/jpeg;base64,...，走 localProxy type=pic 解码

加密（来源：portal.instruno.com/public2/assets/EAOH2Se4SxGFayzB.js 的 $crypto provider）：
  AES-256-CBC / PKCS7
  Key = 22946bc50fd63164b79df55070a85a92
  IV  = kaixin1234567890
  输入输出均 URL-safe base64（+→- /→_ 去尾=）

v14 改动（就地修复，原数据链/线路/CDN 原样保留）：
  - Jython 2.7 加载死根治：顶层 urllib.parse 改双回退；bytes.fromhex 改 binascii；
    纯 Python AES 全改 int 列表运算（py2 下 str 下标出字符、bytes([...]) 出字面量，
    原写法在盒端解密恒坏）；_clean 的 str(中文 unicode) 改 _txt()，否则中文标题
    在 py2 下报编码错、分类/详情整页被外层 except 吞成空。
  - BaseSpider 四级兜底（壳子实现优先、失败时 urllib 回退基类），补 manualVideoCheck()=0，
    删掉吞属性的 __getattr__（它会把缺失方法伪装成 lambda，掩盖真实缺口）。
  - getProxyUrl 的 Java 触点改裸 except（java.lang.Error 穿透 except Exception）。
  - urllib 回退分支去掉 with 语句（Jython 响应未必支持上下文管理器）。
  - homeVideoContent 补推荐列表（原只返空）；homeContent 补 filters 空 dict。
  - 详情标签改可点击小标签（站内 keyboard 字段，站内无演员/导演字段故不编造）。
  - 全卡大图（用户明确要求）：_BIG={"type":"rect","ratio":1.33} 单层定义。
  - 简介/标签清洗：先 strip 标签再单次 unescape，禁止双重解码。
  - 详情中文拼接字面量一律 u"" 前缀（py2 下字节串拼 unicode 会按 ascii 解码炸掉，
    整段被外层 except 吞成空列表，真 Jython 回放定位）。

v17 红线（沿用）：
  单请求 timeout=4（补图专用 _json_api_fast 为 timeout=2 不重试）；
  无线程 join；do=py 代理一律经 _sk() 带 &siteKey=；
  未写 proxies。
"""
import sys, json, base64, re, time, threading, binascii

try:
    from urllib.parse import quote, unquote
except ImportError:
    from urllib import quote, unquote

try:
    import urllib.request as _urlreq
except ImportError:
    import urllib2 as _urlreq

try:
    import requests
except Exception:
    requests = None

try:
    from Crypto.Cipher import AES as _AES
    from Crypto.Util.Padding import pad as _pad, unpad as _unpad
    _HAS_CRYPTO = True
except Exception:
    _HAS_CRYPTO = False


# ================= py2/py3 兼容助手 =================
_PY2 = sys.version_info[0] == 2
_STR = basestring if _PY2 else str


def _txt(s):
    """外部文本统一转文本串：py2 下返回 unicode，py3 下返回 str。
    绝不用裸 str() 转含中文的 unicode（py2 下抛 UnicodeEncodeError）。"""
    if s is None:
        return u"" if _PY2 else ""
    if _PY2:
        if isinstance(s, unicode):
            return s
        try:
            return s.decode("utf-8", "replace")
        except Exception:
            return unicode(s)
    if isinstance(s, bytes):
        return s.decode("utf-8", "replace")
    return str(s)


def _is_str(x):
    return isinstance(x, _STR)


def _hexbytes(h):
    """hex 串 -> int 列表；py2 下 bytes 没有 fromhex，走 binascii。"""
    try:
        raw = bytes.fromhex(h)
    except AttributeError:
        raw = binascii.unhexlify(h)
    return [b if isinstance(b, int) else ord(b) for b in raw]


def _to_ints(data):
    # 注意：py2 下 list(str) 出的是单字符、不是 int，必须逐项 ord；
    # py3 下迭代 bytes 直接出 int。统一逐项转换，两边都对。
    if isinstance(data, (list, tuple)):
        seq = data
    elif isinstance(data, bytes):
        seq = data
    else:
        seq = _txt(data).encode("utf-8")
    return [b if isinstance(b, int) else ord(b) for b in seq]


def _pack(ints):
    """int 列表 -> 字节串；py2/py3 通用（bytes(bytearray) 两边都出原始串）。"""
    return bytes(bytearray(ints))


def _last_byte(bs):
    if not bs:
        return 0
    b = bs[-1]
    return b if isinstance(b, int) else ord(b)


# ================= 纯 Python AES-256-CBC 兜底（壳内有 pycryptodome 时不使用） =================
# 全部按 int 列表运算：py2 下 str 下标出单字符、bytes([n]) 出字面量，原写法在盒端必坏。
_SBOX = _hexbytes(
    "637c777bf26b6fc53001672bfed7ab76ca82c97dfa5947f0add4a2af9ca472c0"
    "b7fd9326363ff7cc34a5e5f171d8311504c723c31896059a071280e2eb27b275"
    "09832c1a1b6e5aa0523bd6b329e32f8453d100ed20fcb15b6acbbe394a4c58cf"
    "d0efaafb434d338545f9027f503c9fa851a3408f929d38f5bcb6da2110fff3d2"
    "cd0c13ec5f974417c4a77e3d645d197360814fdc222a908846eeb814de5e0bdb"
    "e0323a0a4906245cc2d3ac629195e479e7c8376d8dd54ea96c56f4ea657aae08"
    "ba78252e1ca6b4c6e8dd741f4bbd8b8a703eb5664803f60e613557b986c11d9e"
    "e1f8981169d98e949b1e87e9ce5528df8ca1890dbfe6426841992d0fb054bb16")
_INV = [0] * 256
for _i, _b in enumerate(_SBOX):
    _INV[_b] = _i
_RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40]


def _xt(a):
    return ((a << 1) ^ 0x1b) & 0xff if a & 0x80 else (a << 1)


def _mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xt(a)
        b >>= 1
    return r


def _expand(key):
    key = _to_ints(key)
    nk, nr = 8, 14
    w = [key[4 * i:4 * i + 4] for i in range(nk)]
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[x] for x in t]
            t[0] ^= _RCON[i // nk - 1]
        elif i % nk == 4:
            t = [_SBOX[x] for x in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    return [sum(w[4 * r:4 * r + 4], []) for r in range(nr + 1)], nr


def _dec_block(blk, rk, nr):
    s = [blk[i] ^ rk[nr][i] for i in range(16)]
    for r in range(nr - 1, -1, -1):
        s = [s[0], s[13], s[10], s[7], s[4], s[1], s[14], s[11],
             s[8], s[5], s[2], s[15], s[12], s[9], s[6], s[3]]
        s = [_INV[x] for x in s]
        s = [s[i] ^ rk[r][i] for i in range(16)]
        if r:
            ns = [0] * 16
            for c in range(4):
                a = s[4 * c:4 * c + 4]
                ns[4 * c + 0] = _mul(a[0], 14) ^ _mul(a[1], 11) ^ _mul(a[2], 13) ^ _mul(a[3], 9)
                ns[4 * c + 1] = _mul(a[0], 9) ^ _mul(a[1], 14) ^ _mul(a[2], 11) ^ _mul(a[3], 13)
                ns[4 * c + 2] = _mul(a[0], 13) ^ _mul(a[1], 9) ^ _mul(a[2], 14) ^ _mul(a[3], 11)
                ns[4 * c + 3] = _mul(a[0], 11) ^ _mul(a[1], 13) ^ _mul(a[2], 9) ^ _mul(a[3], 14)
            s = ns
    return s


def _enc_block(blk, rk, nr):
    s = [blk[i] ^ rk[0][i] for i in range(16)]
    for r in range(1, nr + 1):
        s = [_SBOX[x] for x in s]
        s = [s[0], s[5], s[10], s[15], s[4], s[9], s[14], s[3],
             s[8], s[13], s[2], s[7], s[12], s[1], s[6], s[11]]
        if r != nr:
            ns = [0] * 16
            for c in range(4):
                a = s[4 * c:4 * c + 4]
                ns[4 * c + 0] = _mul(a[0], 2) ^ _mul(a[1], 3) ^ a[2] ^ a[3]
                ns[4 * c + 1] = a[0] ^ _mul(a[1], 2) ^ _mul(a[2], 3) ^ a[3]
                ns[4 * c + 2] = a[0] ^ a[1] ^ _mul(a[2], 2) ^ _mul(a[3], 3)
                ns[4 * c + 3] = _mul(a[0], 3) ^ a[1] ^ _mul(a[3], 2)
            s = ns
        s = [s[i] ^ rk[r][i] for i in range(16)]
    return s


def _py_cbc_dec(key, iv, data):
    rk, nr = _expand(key)
    data = _to_ints(data)
    prev = _to_ints(iv)
    out = []
    for i in range(0, len(data), 16):
        blk = data[i:i + 16]
        p = _dec_block(blk, rk, nr)
        out += [a ^ b for a, b in zip(p, prev)]
        prev = blk
    return _pack(out)


def _py_cbc_enc(key, iv, data):
    rk, nr = _expand(key)
    data = _to_ints(data)
    padn = 16 - (len(data) % 16)
    data = data + [padn] * padn
    prev = _to_ints(iv)
    out = []
    for i in range(0, len(data), 16):
        c = _enc_block([a ^ b for a, b in zip(data[i:i + 16], prev)], rk, nr)
        out += c
        prev = c
    return _pack(out)


# ================= 常量 =================
KEY = b"22946bc50fd63164b79df55070a85a92"
IV = b"kaixin1234567890"
SITE = "https://37cyx4.com"
JSON_BASE = "https://portal.instruno.com/public2/json"
UA = ("Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")

CDN_DEFAULT = ["https://m3u8.41cdn.com", "https://m3u8.44cdn.com", "https://m3u8.46cdn.com",
               "https://m3u8.47cdn.com", "https://m3u8.48cdn.com", "https://m3u8.34cdn.com"]
CDN_ACTOR = ["https://m3u8.73cdn.com", "https://m3u8.74cdn.com"]
CDN_SELF = ["https://publices.ttjkbx.com"]

# 本版全卡大图（用户明确要求）：_BIG 单层定义，卡片 style=dict(_BIG)，不包 style 键。
_BIG = {"type": "rect", "ratio": 1.33}

# category-list.json 拉取失败时的兜底（只放已实测有数据的 movie 分类）
DEFAULT_CLASS = [
    {"type_id": "1", "type_name": "国产"},
    {"type_id": "4", "type_name": "自拍视频"},
    {"type_id": "5", "type_name": "淫妻作乐"},
    {"type_id": "6", "type_name": "开放青年"},
    {"type_id": "8", "type_name": "网红主播"},
    {"type_id": "9", "type_name": "手机视频"},
    {"type_id": "28", "type_name": "女优"},
    {"type_id": "37", "type_name": "电影"},
    {"type_id": "38", "type_name": "经典三级"},
    {"type_id": "39", "type_name": "动漫卡通"},
    {"type_id": "40", "type_name": "无码中字"},
    {"type_id": "47", "type_name": "欧美系列"},
    {"type_id": "64", "type_name": "国产传媒"},
    {"type_id": "119", "type_name": "JVID专区"},
    {"type_id": "139", "type_name": "SWAG专区"},
    {"type_id": "157", "type_name": "AI 换脸"},
    {"type_id": "158", "type_name": "AI 黄剧"},
    {"type_id": "day", "type_name": "日排行榜"},
    {"type_id": "week", "type_name": "周排行榜"},
    {"type_id": "moon", "type_name": "月排行榜"},
]

# 已知返回 404 的分类（探活实测），必须排除
CAT_BLACKLIST = {"7"}


# ================= 加解密 =================
def _b64u_dec(s):
    s = _txt(s).replace("-", "+").replace("_", "/")
    s += "=" * ((-len(s)) % 4)
    return base64.b64decode(s)


def _b64u_enc(b):
    if isinstance(b, _STR):
        b = b.encode("utf-8")
    return base64.b64encode(b).decode("ascii").replace("+", "-").replace("/", "_").rstrip("=")


def aes_dec_text(s):
    raw = _b64u_dec(s)
    if _HAS_CRYPTO:
        pt = _AES.new(KEY, _AES.MODE_CBC, IV).decrypt(raw)
        try:
            pt = _unpad(pt, 16)
        except Exception:
            pass
        return pt.decode("utf-8", "replace")
    pt = _py_cbc_dec(KEY, IV, raw)
    p = _last_byte(pt)
    if 0 < p <= 16:
        pt = pt[:-p]
    return pt.decode("utf-8", "replace")


def aes_dec_json(s):
    return json.loads(aes_dec_text(s))


def aes_enc_b64u(text):
    data = _txt(text).encode("utf-8")
    if _HAS_CRYPTO:
        ct = _AES.new(KEY, _AES.MODE_CBC, IV).encrypt(_pad(data, 16))
    else:
        ct = _py_cbc_enc(KEY, IV, data)
    return _b64u_enc(ct)


# ================= 简介清洗：先 strip 标签，再单次 unescape（禁止双重解码） =================
_ENTITY_MAP = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'", "nbsp": " ",
               "ldquo": u"\u201c", "rdquo": u"\u201d", "lsquo": u"\u2018", "rsquo": u"\u2019",
               "mdash": u"\u2014", "ndash": u"\u2013", "hellip": u"\u2026",
               "laquo": u"\u00ab", "raquo": u"\u00bb", "copy": u"\u00a9", "reg": u"\u00ae",
               "trade": u"\u2122", "times": u"\u00d7", "divide": u"\u00f7", "deg": u"\u00b0"}
_ENTITY_RE = re.compile(u"&(#?[A-Za-z0-9]+);")
_TAG_RE = re.compile(u"<[^>]+>")


def _unescape_once(s):
    """单遍实体替换：&amp;lt; 只解一层成 &lt;，绝不二次解成 <。"""
    s = _TAG_RE.sub("", _txt(s))

    def _rep(m):
        e = m.group(1)
        if e[:1] == "#":
            try:
                num = e[1:]
                n = int(num[1:], 16) if num[:1] in ("x", "X") else int(num)
                return unichr(n) if _PY2 else chr(n)
            except Exception:
                return m.group(0)
        return _ENTITY_MAP.get(e, m.group(0))

    return _ENTITY_RE.sub(_rep, s)


# ================= BaseSpider 四级兜底 =================
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        from base.spider import BaseSpider as _Base
    except Exception:
        class _Base(object):
            """壳子 base 不可用时的 urllib 回退基类（仅保六接口不死机）。"""

            def __init__(self):
                self.extend = ""

            def init(self, extend=""):
                pass

            def getName(self):
                return ""

            def isVideoFormat(self, url):
                return False

            def manualVideoCheck(self):
                return 0

            def destroy(self):
                pass

            def localProxy(self, param):
                return [404, "text/plain", b""]

            def getCache(self, key):
                return getattr(self, "_mem_cache", {}).get(key)

            def setCache(self, key, value):
                if not hasattr(self, "_mem_cache"):
                    self._mem_cache = {}
                self._mem_cache[key] = value

            def getProxyUrl(self, local=True):
                return "http://127.0.0.1:9978/proxy"

            def fetch(self, url, params=None, headers=None, cookies=None,
                      timeout=15, verify=False, encoding="utf-8", **kwargs):
                import urllib
                full = url
                if params:
                    qs = "&".join("%s=%s" % (quote(str(k)), quote(str(v)))
                                   for k, v in params.items())
                    full = url + ("&" if "?" in url else "?") + qs
                req = _urlreq.Request(full, headers=headers or {})
                resp = _urlreq.urlopen(req, timeout=timeout)
                try:
                    body = resp.read()
                finally:
                    try:
                        resp.close()
                    except Exception:
                        pass
                if isinstance(body, bytes):
                    body = body.decode(encoding, "replace")

                class _Resp(object):
                    pass

                r = _Resp()
                r.text = body
                r.content = body.encode(encoding, "replace")
                r.status_code = 200
                r.headers = {}
                return r


# ================= Spider =================
class Spider(_Base):
    _TXT_RE = re.compile(r"(?i)\.txt(\?|$)")

    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.siteKey = ""
        self.session = None

    # ---------- 壳契约 ----------
    def getDependence(self):
        return ""

    def getName(self):
        return "37cyx4"

    def isVideoFormat(self, url):
        return True

    def isTextFormat(self, url):
        return False

    def manualVideoCheck(self):
        return 0

    def destroy(self):
        try:
            if self.session is not None:
                self.session.close()
        except Exception:
            pass

    # ---------- 初始化 ----------
    def init(self, extend=""):
        # 内核注入的 siteKey 优先（__dict__ 直查）
        self.siteKey = _txt(self.__dict__.get("siteKey") or "")
        if not self.siteKey and extend:
            try:
                e = extend if isinstance(extend, dict) else json.loads(extend)
                self.siteKey = _txt(e.get("siteKey") or e.get("site_id") or "")
            except Exception:
                self.siteKey = ""
        self._ensure_session()
        return None

    def _ensure_session(self):
        if requests is not None and self.session is None:
            try:
                self.session = requests.Session()
                self.session.headers.update({"User-Agent": UA, "Referer": SITE + "/"})
            except Exception:
                self.session = None

    def _sk(self):
        sk = _txt(self.__dict__.get("siteKey") or "")
        return ("&siteKey=" + quote(sk.encode("utf-8") if _PY2 else sk)) if sk else ""

    def getProxyUrl(self, local=True):
        try:
            from com.github.catvod import Proxy as JProxy
            return JProxy.getUrl(local)
        except:
            # 裸 except：java.lang.Error（如 NoClassDefFoundError）穿透 except Exception
            return "http://127.0.0.1:9978/proxy"

    # ---------- HTTP ----------
    def _get(self, url, timeout=4):
        """单次 timeout=4，失败重试 1 次：最坏 4+4=8s，不越 v17 的 10s GC 红线。"""
        self._ensure_session()
        last = None
        for _ in range(2):
            try:
                if requests is not None and self.session is not None:
                    r = self.session.get(url, timeout=timeout)
                    r.raise_for_status()
                    return r
                req = _urlreq.Request(url, headers={"User-Agent": UA, "Referer": SITE + "/"})
                return _urlreq.urlopen(req, timeout=timeout)
            except Exception as e:
                last = e
        raise last

    def _get_text(self, url):
        r = self._get(url)
        try:
            return r.text
        except Exception:
            body = r.read()
            if isinstance(body, bytes):
                return body.decode("utf-8", "replace")
            return body

    def _json_api(self, path):
        """取 json_url 下的静态数据并解密；进程内按 path 缓存，多线程安全"""
        cache = self.__dict__.setdefault("_cache", {})
        lock = self.__dict__.setdefault("_lock", threading.Lock())
        with lock:
            if path in cache:
                return cache[path]
        txt = self._get_text(JSON_BASE + path)
        d = json.loads(txt)
        if isinstance(d, dict) and "data" in d:
            d = aes_dec_json(d["data"])
        with lock:
            cache[path] = d
        return d

    def _json_api_fast(self, path):
        """补图专用：timeout=2、不重试，失败直接返回 {}"""
        txt = None
        try:
            if requests is not None and self.session is not None:
                r = self.session.get(JSON_BASE + path, timeout=2)
                r.raise_for_status()
                txt = r.text
            else:
                req = _urlreq.Request(JSON_BASE + path,
                                      headers={"User-Agent": UA, "Referer": SITE + "/"})
                f = _urlreq.urlopen(req, timeout=2)
                try:
                    body = f.read()
                finally:
                    try:
                        f.close()
                    except Exception:
                        pass
                txt = body.decode("utf-8", "replace") if isinstance(body, bytes) else body
        except Exception:
            return {}
        try:
            d = json.loads(txt)
            if isinstance(d, dict) and "data" in d:
                d = aes_dec_json(d["data"])
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    # ---------- 通用 ----------
    def _empty(self, page=1):
        return {"page": page, "pagecount": 1, "limit": 0, "total": 0,
                "list": [], "parse": 0, "jx": 0}

    def _to_int(self, v, d=1):
        try:
            return int(_txt(v).strip())
        except Exception:
            return d

    def _clean(self, s):
        """标题/名称清洗：_txt 防 py2 编码错；只去控制符与 $# 分隔符，不做实体解码
        （实体解码只由 _unescape_once 在简介/标签处单次做，避免双重解码）。"""
        s = _txt(s)
        s = re.sub(u"[\x00-\x1f\x7f]", "", s)
        s = re.sub(u"[$#]", " ", s)
        return re.sub(u"\\s+", " ", s).strip()

    def _tag(self, name):
        """可点击小标签（站内自带字段专用，不编造）。"""
        name = self._clean(name)
        if not name:
            return ""
        return '[a=cr:{"name":"%s"}/]%s[/a]' % (name, name)

    # ---------- 封面 ----------
    def _pic(self, url):
        """封面分流：
        - data: 原样返回
        - *.txt  -> 内容是 data:image/...;base64，必须走 do=py&type=pic 解码
        - 其它直链（.jpg/.png/.gif/.webp）-> 直接给 URL，壳直连加载，省一跳
        """
        u = _txt(url).strip()
        if not u:
            return ""
        if u.startswith("data:"):
            return u
        if not self._TXT_RE.search(u):
            return u
        tok = _b64u_enc(u.encode("utf-8"))
        return "%s?do=py&type=pic&url=%s%s" % (self.getProxyUrl(), tok, self._sk())

    def _pic_by_id(self, vid):
        """按 id 取封面：先查补图缓存，再查已缓存的分类页"""
        pc = self.__dict__.get("_pic_cache")
        if pc is None:
            pc = self.__dict__["_pic_cache"] = {}
        k = _txt(vid)
        if k in pc:
            return pc[k]
        cache = self.__dict__.get("_cache") or {}
        for path, data in cache.items():
            if not path.startswith("/category/"):
                continue
            if not isinstance(data, dict):
                continue
            for it in (data.get("data") or []):
                if _txt(it.get("id")) == k:
                    return _txt(it.get("titlepic") or "")
        return ""

    def _pick_pic(self, it):
        pic = _txt(it.get("titlepic") or "").strip()
        if pic:
            return pic
        return self._pic_by_id(it.get("id"))

    def _fill_pics(self, items, cap=20, budget=6.0):
        """补图：
        1) 先查分类页缓存 / 补图缓存，命中零请求
        2) 未命中的串行走 /video/<id>.json（timeout=2、最多 cap 条）
        3) 最多花 budget 秒，拿不到留空，不越 v17 的 10s GC 红线
        注：容器无 pycryptodome，纯 Python AES 解密一份约 1.9s；
            壳内有 pycryptodome，约 0.05s，实际能补满。
        """
        if not items:
            return items
        pending = []
        for it in items:
            if not isinstance(it, dict):
                continue
            if _txt(it.get("titlepic") or "").strip():
                continue
            vid = _txt(it.get("id") or "")
            if not vid:
                continue
            cached = self._pic_by_id(vid)
            if cached:
                it["titlepic"] = cached
            elif len(pending) < cap:
                pending.append((it, vid))
        if not pending:
            return items
        deadline = time.time() + budget
        for it, vid in pending:
            if time.time() > deadline:
                break
            try:
                d = self._json_api_fast("/video/%s.json" % vid) or {}
                tp = _txt(d.get("titlepic") or "").strip()
                if tp:
                    it["titlepic"] = tp
                    pc = self.__dict__.get("_pic_cache")
                    if pc is None:
                        pc = self.__dict__["_pic_cache"] = {}
                    pc[_txt(vid)] = tp
            except Exception:
                pass
        return items

    # ---------- vod ----------
    def _vod(self, it):
        vid = _txt(it.get("id") or "")
        if not vid:
            return None
        ts = self._to_int(it.get("newstime"), 0)
        year = time.strftime("%Y", time.localtime(ts)) if ts else ""
        catn = self._clean(it.get("classname") or "")
        return {
            "vod_id": vid,
            "vod_name": self._clean(it.get("title")),
            "vod_pic": self._pic(self._pick_pic(it)),
            "vod_year": year,
            "vod_area": catn,
            "vod_remarks": catn,
            "vod_tag": "",
            "style": dict(_BIG),
        }

    def _vods(self, arr):
        out = []
        seen = set()
        for it in (arr or []):
            v = self._vod(it)
            if v and v["vod_id"] not in seen:
                seen.add(v["vod_id"])
                out.append(v)
        return out

    # ---------- 分类（动态过滤：只留 tbname=movie，排除 404 黑名单） ----------
    def _cats(self):
        try:
            o = self._json_api("/category-list.json")
            if isinstance(o, dict):
                o = o.get("data") or o.get("list") or []
            out = []
            seen = set()

            def add(cid, nm):
                if not cid or not nm:
                    return
                cid = _txt(cid)
                if cid in seen or cid in CAT_BLACKLIST:
                    return
                seen.add(cid)
                out.append({"type_id": cid, "type_name": _txt(nm)})

            for top in (o or []):
                if not isinstance(top, dict):
                    continue
                if top.get("tbname") == "movie":
                    add(top.get("classid"), top.get("classname"))
                for it in (top.get("items") or []):
                    if not isinstance(it, dict):
                        continue
                    if it.get("tbname") != "movie":
                        continue
                    add(it.get("classid"), it.get("classname"))

            if out:
                try:
                    out.sort(key=lambda x: int(x["type_id"]))
                except Exception:
                    pass
                out.extend([
                    {"type_id": "day", "type_name": "日排行榜"},
                    {"type_id": "week", "type_name": "周排行榜"},
                    {"type_id": "moon", "type_name": "月排行榜"},
                ])
                return out
        except Exception:
            pass
        return [dict(x) for x in DEFAULT_CLASS]

    # ---------- 首页 ----------
    def _home_list(self):
        try:
            # top.json 条目不携带 titlepic（实测全空），首页改走分类接口保证有封面
            o = self._json_api("/category/1-1.json") or {}
            return self._vods(o.get("data") or [])[:20]
        except Exception:
            return []

    def homeContent(self, filter):
        try:
            cats = self._cats()
            lst = self._home_list()
            return {"class": cats, "filters": {}, "list": lst}
        except Exception:
            return {"class": [dict(x) for x in DEFAULT_CLASS], "filters": {}, "list": []}

    def homeVideoContent(self):
        try:
            return {"list": self._home_list()}
        except Exception:
            return {"list": []}

    # ---------- 分类内容 ----------
    def categoryContent(self, tid, pg, filter, extend):
        tid = _txt(tid or "")
        pg = self._to_int(pg, 1)
        if pg < 1:
            pg = 1
        try:
            if tid in ("day", "week", "moon"):
                # 用 /top/top.json：一次解密约 4s，内含 day/week/moon 各 20 条。
                # 不用 top-Day/Week/Moon.json —— Week 597 条、Moon 2465 条，
                # 纯 Python AES 全量解密 18~69s，越 v17 的 10s GC 红线。
                o = self._json_api("/top/top.json") or {}
                arr = o.get(tid) or []
                self._fill_pics(arr)
                lst = self._vods(arr)
                return {"list": lst, "page": 1, "pagecount": 1,
                        "limit": len(lst), "total": len(lst), "parse": 0, "jx": 0}

            o = self._json_api("/category/%s-%s.json" % (tid, pg)) or {}
            lst = self._vods(o.get("data") or [])
            last = self._to_int(o.get("last_page"), 1)
            total = self._to_int(o.get("total"), len(lst))
            per = self._to_int(o.get("per_page"), len(lst) or 1)
            return {"list": lst, "page": pg, "pagecount": max(last, 1),
                    "limit": per, "total": total, "parse": 0, "jx": 0}
        except Exception:
            return self._empty(pg)

    # ---------- 详情 ----------
    def detailContent(self, ids):
        try:
            if isinstance(ids, _STR):
                s = _txt(ids).strip()
                if s.startswith("["):
                    try:
                        id_list = [_txt(json.loads(s)[0])]
                    except Exception:
                        id_list = [s.split(",")[0].strip("[]\"' ")]
                else:
                    id_list = [s.split(",")[0].strip("\"' ")]
            elif isinstance(ids, (list, tuple)):
                id_list = [_txt(x).strip("\"' ") for x in ids]
            else:
                id_list = [_txt(ids).split(",")[0].strip("\"' ")]
            vid = id_list[0] if id_list else ""
            if not vid:
                return {"list": []}

            o = self._json_api("/video/%s.json" % vid)
            if not isinstance(o, dict):
                return {"list": []}

            crumb = ""
            try:
                bcs = o.get("breadcrumb") or []
                if bcs:
                    crumb = _txt(bcs[0].get("title") or "")
            except Exception:
                crumb = ""
            if crumb == "self":
                cdns = CDN_SELF
            elif crumb == "actor":
                cdns = CDN_ACTOR
            else:
                cdns = CDN_DEFAULT

            m3u8 = _txt(o.get("m3u8") or "")
            mp4 = _txt(o.get("mp4") or "")
            froms, urls = [], []
            # MP4 直链优先（放最前）
            if mp4:
                froms.append("MP4")
                urls.append(u"正片$" + mp4)
            if m3u8:
                if m3u8.startswith("http"):
                    cl = [m3u8]
                else:
                    cl = [c + m3u8 for c in cdns]
                froms.append("HLS")
                urls.append(u"正片$" + cl[0])
                if len(cl) > 1:
                    froms.append("HLS2")
                    urls.append(u"正片$" + cl[1])
            if not froms:
                froms = [u"线路"]
                urls = [u"暂无片源$http://"]

            ts = self._to_int(o.get("newstime"), 0)
            year = time.strftime("%Y", time.localtime(ts)) if ts else ""
            # 站内无演员/导演字段，不编造；分类与 keyboard 标签做可点击小标签
            catn = _unescape_once(o.get("category_name") or "")
            catn = self._clean(catn)
            tags = []
            for kw in re.split(u"[,，、]", _unescape_once(o.get("keyboard") or "")):
                t = self._tag(kw)
                if t:
                    tags.append(t)
            content_parts = []
            if catn:
                content_parts.append(u"分类：" + self._tag(catn))
            if tags:
                content_parts.append(u"标签：" + u" ".join(tags))

            vod = {
                "vod_id": vid,
                "vod_name": self._clean(o.get("title")),
                "vod_pic": self._pic(o.get("titlepic") or ""),
                "vod_year": year,
                "vod_area": catn,
                "vod_remarks": catn,
                "vod_content": "\n".join(content_parts),
                "vod_play_from": "$$$".join(froms),
                "vod_play_url": "$$$".join(urls),
            }
            return {"list": [vod]}
        except Exception:
            return {"list": []}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        try:
            key = _txt(key or "").strip()
            if not key:
                return {"list": [], "page": 1}
            page = self._to_int(pg, 1)
            enc = aes_enc_b64u(key)
            url = "%s/api/v2/search?keyword=%s&classid=0&page=%s" % (SITE, enc, page)
            txt = self._get_text(url)
            d = json.loads(txt)
            if not isinstance(d, dict) or d.get("status") != 1:
                return {"list": [], "page": page}
            o = aes_dec_json(d.get("data") or "")
            arr = (o or {}).get("data") or []
            self._fill_pics(arr)
            lst = self._vods(arr)
            # 搜索 payload 有 total/per_page 但无 last_page，按 total/per_page 推导
            # pagecount（实测：total=2413、per_page=50，应为 49 页），否则壳子无下一页
            total = self._to_int((o or {}).get("total"), len(lst))
            per = self._to_int((o or {}).get("per_page"), len(lst) or 0)
            if per > 0 and total > 0:
                pagecount = (total + per - 1) // per
            else:
                pagecount = self._to_int((o or {}).get("last_page"), 1)
            return {"list": lst, "page": page, "pagecount": pagecount,
                    "limit": per, "total": total}
        except Exception:
            return {"list": [], "page": 1}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        hdr = {"User-Agent": UA, "Referer": SITE + "/"}
        try:
            v = _txt(id or "").strip()
            seg = v.split("#")[0]
            cand = seg.rsplit("$", 1)[-1] if "$" in seg else seg
            if cand.startswith("http"):
                return {"parse": 0, "url": cand, "header": hdr}
        except Exception:
            pass
        return {"parse": 1, "url": SITE + "/", "header": hdr}

    # ---------- 本地代理（封面 data:image base64 解码） ----------
    def localProxy(self, param):
        try:
            typ = _txt((param or {}).get("type") or "")
            u = _txt((param or {}).get("url") or "")
            if u:
                try:
                    u = _b64u_dec(u).decode("utf-8", "replace")
                except Exception:
                    u = unquote(u)
            if typ == "pic" and u:
                r = self._get(u)
                try:
                    body = r.content
                except Exception:
                    body = r.read()
                txt = body.decode("utf-8", "replace").strip() if isinstance(body, bytes) else _txt(body).strip()
                m = re.match(r"data:image/([A-Za-z0-9+.-]+);base64,(.*)", txt, re.S)
                if m:
                    try:
                        raw = base64.b64decode(re.sub(r"\s+", "", m.group(2)))
                        mime = "image/" + ("jpeg" if m.group(1).lower() in ("jpg", "jpeg")
                                           else m.group(1).lower())
                        return [200, mime, raw]
                    except Exception:
                        pass
                ct = ""
                try:
                    ct = r.headers.get("Content-Type") or ""
                except Exception:
                    ct = ""
                return [200, ct or "image/jpeg", body if isinstance(body, bytes) else body.encode("utf-8")]
        except Exception:
            pass
        return [200, "image/jpeg", b""]


# ================= 自测 =================
if __name__ == "__main__":
    print("[OK] module load, Crypto =", _HAS_CRYPTO)
    sp = Spider()
    sp.init("")

    h = sp.homeContent(False)
    print("homeContent: class=%d list=%d" % (len(h.get("class") or []),
                                             len(h.get("list") or [])))
    names = [c["type_name"] for c in (h.get("class") or [])]
    print("  含图文?", "图文" in names, "| 含小说?", "小说" in names,
          "| 含自拍偷拍?", "自拍偷拍" in names)

    c = sp.categoryContent("4", 1, False, {})
    print("categoryContent(4,p1): list=%d pagecount=%s total=%s" % (
        len(c.get("list") or []), c.get("pagecount"), c.get("total")))

    if c.get("list"):
        vid = c["list"][0]["vod_id"]
        d = sp.detailContent([vid])
        vod = (d.get("list") or [{}])[0]
        print("detailContent:", vod.get("vod_name"), "| from=", vod.get("vod_play_from"))
        pu = vod.get("vod_play_url") or ""
        if pu:
            first = pu.split("$$$")[0].split("#")[0]
            pid = first.rsplit("$", 1)[-1]
            pc = sp.playerContent("MP4", pid, [])
            print("playerContent:", pc.get("parse"), str(pc.get("url"))[:110])

    s = sp.searchContent("自拍", False)
    print("searchContent: list=%d" % len(s.get("list") or []))
    print("_sk() =", sp._sk())
    print("[DONE]")
