# coding=utf-8
# ============================================================================
# 88影视(88ayyc) · 影视壳 / TVBox 本地 py 源  (type 3 / drpy py 模式)
# ----------------------------------------------------------------------------
# 安装三步:
#   1) 壳子的配置目录下建一个 py 文件夹(和 api.json 放同一层)
#   2) 本文件丢进去,确保文件名是 ayyc.py  →  <配置目录>/py/ayyc.py
#   3) api.json 里对应站点已经写好了,不用改:
#      {"key":"ayyc","name":"88影视","type":3,"api":"./py/ayyc.py",
#       "searchable":1,"quickSearch":1,"filterable":1,
#       "ext":"https://88ayyc35.6p.tattoo"}
#      换域名只改 ext 就行,脚本不用动。
#
# 实现说明:
#   · 目标站所有页面都是「双层 base64」包装,本脚本内部自动解开
#   · 标准采集口 /api.php/provide/vod/ 已被站方关闭,别往那填
#   · 列表走 /index.php/ajax/data?mid=1&tid=&page= (标准 vod JSON)
#   · 播放地址走播放页里的 player_aaaa 变量,m3u8 直链明文(encrypt=0)
#   · 分类列表只给元数据(秒回),点进去才拉 m3u8,顺带后台预热下一页
# ============================================================================

import base64
import gzip
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time
try:
    import urllib2 as _urlreq
    from urlparse import urlparse as _urlparse
    from urllib import quote as _quote
    _PY2 = True
except ImportError:
    import urllib.request as _urlreq
    from urllib.parse import urlparse as _urlparse, quote as _quote
    _PY2 = False

try:
    from concurrent.futures import ThreadPoolExecutor
except Exception:
    class ThreadPoolExecutor(object):
        """Jython 2.7 无 concurrent.futures, 这里用 threading 实现最小 map 语义"""

        def __init__(self, max_workers=4):
            self.max_workers = max(1, int(max_workers or 1))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def map(self, fn, items):
            items = list(items)
            out = [None] * len(items)
            lock = threading.Lock()
            sem = threading.Semaphore(self.max_workers)
            threads = []

            def worker(idx, x):
                try:
                    r = fn(x)
                except Exception:
                    r = None
                with lock:
                    out[idx] = r
                try:
                    sem.release()
                except Exception:
                    pass

            for i, x in enumerate(items):
                sem.acquire()
                t = threading.Thread(target=worker, args=(i, x))
                try:
                    t.setDaemon(True)
                except Exception:
                    pass
                t.start()
                threads.append(t)
            for t in threads:
                t.join()
            return out

try:
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
except Exception:
    try:
        from BaseHTTPServer import BaseHTTPRequestHandler, HTTPServer
        from SocketServer import ThreadingMixIn

        class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
            daemon_threads = True
    except Exception:
        BaseHTTPRequestHandler = ThreadingHTTPServer = None

sys.path.append('..')
try:
    from base.spider import Spider as _Base
except Exception:
    _Base = object

try:
    import requests as _rq
except Exception:
    _rq = None


# ---------------------------------------------------------------- 配置
DEFAULT_BASE = "https://88ayyc35.6p.tattoo"
SITE_NAME = u"88影视"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
TIMEOUT = 12
CACHE_TTL = 300

# 页面分类入口 -> 站点真实分类id（/vod/type 或 /art/type）
# 视频 /index.php/vod/detail/id/{id}.html  mid=1
# 小说/美图 /index.php/art/detail/id/{id}.html  mid=2；小说 type_pid=37，美图 type_pid=38
CAT_MAP = {
    u"精选": "2",
    u"乱伦": "9",
    u"暗网": "18",
    u"热门": "27",
    u"推荐": "67",
    u"小说": "37",
    u"美图": "38",
}
NOVEL_TIDS = set("37 39 53 54 55 56 57 58".split())
IMAGE_TIDS = set("38 43 59 60 61 62 63 64 65".split())

_ORDER = {
    "key": "order",
    "name": "排序",
    "value": [
        {"n": "最新", "v": "createdAt"},
        {"n": "最热", "v": "viewCount"},
    ],
}

CLASSES = [
    {"type_id": "精选", "type_name": "精选"},
    {"type_id": "乱伦", "type_name": "乱伦"},
    {"type_id": "暗网", "type_name": "暗网"},
    {"type_id": "热门", "type_name": "热门"},
    {"type_id": "推荐", "type_name": "推荐"},
    {"type_id": "小说", "type_name": "小说"},
    {"type_id": "美图", "type_name": "美图"},

# ---- 以下为平铺出来的所有细分子分类 ----
    # 精选系列
    {"type_id": "3", "type_name": "黑料吃瓜"},
    {"type_id": "4", "type_name": "厂牌原创"},
    {"type_id": "5", "type_name": "国产精选"},
    {"type_id": "6", "type_name": "明星换脸"},
    {"type_id": "7", "type_name": "AV解说"},
    {"type_id": "8", "type_name": "禁漫精选"},
    
    # 乱伦系列
    {"type_id": "10", "type_name": "父女"},
    {"type_id": "11", "type_name": "母子"},
    {"type_id": "12", "type_name": "兄妹"},
    {"type_id": "13", "type_name": "学生"},
    {"type_id": "14", "type_name": "嫂子"},
    {"type_id": "15", "type_name": "姐夫"},
    {"type_id": "16", "type_name": "师生"},
    {"type_id": "17", "type_name": "全家"},
    
    # 暗网系列
    {"type_id": "79", "type_name": "真实缅北"},
    {"type_id": "80", "type_name": "恶心恐怖"},
    {"type_id": "81", "type_name": "黄金圣水"},
    {"type_id": "82", "type_name": "校园霸凌"},
    {"type_id": "84", "type_name": "人兽乱交"},
    {"type_id": "83", "type_name": "战场实录"},
    {"type_id": "85", "type_name": "灵异视频"},
    {"type_id": "86", "type_name": "N号房"},
    
    # 热门系列
    {"type_id": "28", "type_name": "国产大片"},
    {"type_id": "87", "type_name": "日韩大片"},
    {"type_id": "31", "type_name": "欧美大片"},
    {"type_id": "32", "type_name": "网红直播"},
    {"type_id": "33", "type_name": "探花约炮"},
    {"type_id": "88", "type_name": "SM调教"},
    {"type_id": "34", "type_name": "三级伦理"},
    {"type_id": "35", "type_name": "萝莉开苞"},
    
    # 推荐系列
    {"type_id": "69", "type_name": "AI魔改"},
    {"type_id": "68", "type_name": "cosplay"},
    {"type_id": "70", "type_name": "av综艺"},
    {"type_id": "76", "type_name": "ts人妖"},
    {"type_id": "77", "type_name": "姿势玩法"},
    {"type_id": "78", "type_name": "同性恋"},
    {"type_id": "72", "type_name": "嫩妹下海"},
    {"type_id": "74", "type_name": "每日甄选"},
    
    # 小说系列
    {"type_id": "39", "type_name": "都市激情"},
    {"type_id": "58", "type_name": "连淫幻想"},
    {"type_id": "57", "type_name": "玄幻仙侠"},
    {"type_id": "56", "type_name": "恋情偷情"},
    {"type_id": "55", "type_name": "国风伦理"},
    {"type_id": "54", "type_name": "少妇偷情"},
    {"type_id": "53", "type_name": "校园情色"},
    {"type_id": "66", "type_name": "有声小说"},
    
    # 美图系列
    {"type_id": "63", "type_name": "一手原创"},
    {"type_id": "62", "type_name": "丝袜美腿"},
    {"type_id": "43", "type_name": "网友自拍"},
    {"type_id": "61", "type_name": "街拍偷拍"},
    {"type_id": "60", "type_name": "露出激情"},
    {"type_id": "59", "type_name": "唯美写真"},
    {"type_id": "64", "type_name": "欧美风情"},
    {"type_id": "65", "type_name": "卡通漫画"},
]

FILTERS = {
    "精选": [
        _ORDER,
        {"key": "videoTag", "name": "分类", "value": [
            {"n": "全部", "v": "精选"},
            {"n": "黑料吃瓜", "v": "3"},
            {"n": "厂牌原创", "v": "4"},
            {"n": "国产精选", "v": "5"},
            {"n": "明星换脸", "v": "6"},
            {"n": "AV解说", "v": "7"},
            {"n": "禁漫精选", "v": "8"},
        ]},
    ],
    "乱伦": [
        _ORDER,
        {"key": "videoTag", "name": "分类", "value": [
            {"n": "全部", "v": "乱伦"},
            {"n": "父女", "v": "10"},
            {"n": "母子", "v": "11"},
            {"n": "兄妹", "v": "12"},
            {"n": "学生", "v": "13"},
            {"n": "嫂子", "v": "14"},
            {"n": "姐夫", "v": "15"},
            {"n": "师生", "v": "16"},
        ]},
        {"key": "videoTag", "name": "分类", "value": [
            {"n": "全家", "v": "17"},
        ]},
    ],
    "暗网": [
        _ORDER,
        {"key": "videoTag", "name": "分类", "value": [
            {"n": "全部", "v": "暗网"},
            {"n": "真实缅北", "v": "79"},
            {"n": "恶心恐怖", "v": "80"},
            {"n": "黄金圣水", "v": "81"},
            {"n": "校园霸凌", "v": "82"},
            {"n": "人兽乱交", "v": "84"},
            {"n": "战场实录", "v": "83"},
            {"n": "灵异视频", "v": "85"},
        ]},
        {"key": "videoTag", "name": "分类", "value": [
            {"n": "N号房", "v": "86"},
        ]},
    ],
    "热门": [
        _ORDER,
        {"key": "videoTag", "name": "分类", "value": [
            {"n": "全部", "v": "热门"},
            {"n": "国产大片", "v": "28"},
            {"n": "日韩大片", "v": "87"},
            {"n": "欧美大片", "v": "31"},
            {"n": "网红直播", "v": "32"},
            {"n": "探花约炮", "v": "33"},
            {"n": "SM调教", "v": "88"},
            {"n": "三级伦理", "v": "34"},
        ]},
        {"key": "videoTag", "name": "分类", "value": [
            {"n": "萝莉开苞", "v": "35"},
        ]},
    ],
    "推荐": [
        _ORDER,
        {"key": "videoTag", "name": "分类", "value": [
            {"n": "全部", "v": "推荐"},
            {"n": "AI魔改", "v": "69"},
            {"n": "cosplay", "v": "68"},
            {"n": "av综艺", "v": "70"},
            {"n": "ts人妖", "v": "76"},
            {"n": "姿势玩法", "v": "77"},
            {"n": "同性恋", "v": "78"},
            {"n": "嫩妹下海", "v": "72"},
        ]},
        {"key": "videoTag", "name": "分类", "value": [
            {"n": "每日甄选", "v": "74"},
        ]},
    ],
    "小说": [
        _ORDER,
        {"key": "videoTag", "name": "分类", "value": [
            {"n": "全部", "v": "小说"},
            {"n": "都市激情", "v": "39"},
            {"n": "连淫幻想", "v": "58"},
            {"n": "玄幻仙侠", "v": "57"},
            {"n": "恋情偷情", "v": "56"},
            {"n": "国风伦理", "v": "55"},
            {"n": "少妇偷情", "v": "54"},
            {"n": "校园情色", "v": "53"},
        ]},
        {"key": "videoTag", "name": "分类", "value": [
            {"n": "有声小说", "v": "66"},
        ]},
    ],
    "美图": [
        _ORDER,
        {"key": "videoTag", "name": "分类", "value": [
            {"n": "全部", "v": "美图"},
            {"n": "一手原创", "v": "63"},
            {"n": "丝袜美腿", "v": "62"},
            {"n": "网友自拍", "v": "43"},
            {"n": "街拍偷拍", "v": "61"},
            {"n": "露出激情", "v": "60"},
            {"n": "唯美写真", "v": "59"},
            {"n": "欧美风情", "v": "64"},
        ]},
        {"key": "videoTag", "name": "分类", "value": [
            {"n": "卡通漫画", "v": "65"},
        ]},
    ],
}


# ---------------------------------------------------------------- 海报解密
# 站上海报挂在 aisearch.cdn.bcebos.com 的 .txt 里,内容是 base64(原图 XOR 密钥)。
# 密钥取自站点前端脚本,解密方式 = 逐字节和密钥循环异或,解出来就是原图。
# vod_pic_thumb / vod_pic_slide 那个域名(rgvgd.ebailx.com)已经解析不出来了,是死的,
# 所以海报只能走 vod_pic 解密这条路。壳子自己不会解密,本脚本起一个本地小服务
# (127.0.0.1)把解好的图直接吐给壳子。
IMG_KEY = "OzoTeoS7D>6Y^@z39JmD"
IMG_KEY_BYTES = [ord(c) for c in IMG_KEY]
PIC_PORTS = (9988, 9989, 9990, 9991, 18765, 18766, 18767)
# 封面 CDN 域名映射: tu.fhpicpic.com 源站已挂(521), 同一 path 在 mtu.sltutu2025.com 可直连
PIC_HOST_MAP = (("tu.fhpicpic.com", "mtu.sltutu2025.com"),)
# 源站无封面条目的兜底占位图(内置base64, 本地服务 /nopic 直出, 不依赖运行时字体)
NOPIC_B64 = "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"
NOPIC_MIME = "image/png"
PIC_CACHE_DIR = os.path.join(tempfile.gettempdir(), "ayyc_pic_cache")
PIC_MEM_MAX = 400          # 内存里最多缓存多少张
PIC_WARM_WORKERS = 2       # 后台预热海报的并发(Jython 下压低,避免连接被站点断)
PIC_INLINE_BYTES = 200 * 1024   # 单张封面内联上限(超限用占位图,避免列表 JSON 过大)
PIC_INLINE_MAX = 10             # 每页最多内联张数
PIC_DETAIL_BYTES = 800 * 1024   # 详情页单张上限(只有一张,放宽)


# ---------------------------------------------------------------- 底层工具
try:
    _TEXT = unicode
except NameError:
    _TEXT = str


def _txt(v):
    """统一成运行时文本类型: py2 返回 unicode, py3 返回 str; 避免 py2 的 str(unicode) 崩在中文上"""
    if v is None:
        return _TEXT("")
    if isinstance(v, _TEXT):
        return v
    if isinstance(v, bytes):
        for _c in ("utf-8", "gbk", "latin-1"):
            try:
                return v.decode(_c)
            except Exception:
                continue
        return _TEXT("")
    return _TEXT(v)


def _spawn(fn):
    """py2 的 Thread 不支持 daemon 关键字, 统一走 setDaemon 起后台线程"""
    t = threading.Thread(target=fn)
    try:
        t.setDaemon(True)
    except Exception:
        pass
    t.start()
    return t


def _ungzip(raw):
    try:
        return gzip.decompress(raw)
    except Exception:
        pass
    try:
        import zlib
        return zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw)
    except Exception:
        return raw


def _headers(base, referer=None):
    return {
        "User-Agent": UA,
        "Referer": referer or (base + "/"),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Connection": "close",
    }


def _http(url, base, referer=None):
    """抓一个 URL 返回文本,自动处理 gzip / 编码"""
    if _PY2 and isinstance(url, _TEXT):
        url = url.encode("utf-8")
    hdr = _headers(base, referer)
    if _rq is not None:
        r = _rq.get(url, headers=hdr, timeout=TIMEOUT)
        return r.content.decode("utf-8", "ignore")

    req = _urlreq.Request(url, headers=hdr)
    resp = _urlreq.urlopen(req, timeout=TIMEOUT)
    try:
        raw = resp.read()
        try:
            enc = (resp.headers.get("Content-Encoding") or "").lower()
        except Exception:
            enc = ""
    finally:
        try:
            resp.close()
        except Exception:
            pass
    if enc == "gzip" or raw[:2] == b"\x1f\x8b":
        raw = _ungzip(raw)
    for codec in ("utf-8", "gbk", "latin-1"):
        try:
            return raw.decode(codec)
        except Exception:
            continue
    return raw.decode("utf-8", "ignore")


def _b64(text):
    s = "".join(text.split())
    pad = (-len(s)) % 4
    try:
        return base64.b64decode(s + "=" * pad).decode("utf-8")
    except Exception:
        return None


def _unwrap(text):
    """目标站把真内容套了两层 base64: var str='<b64>' -> 再 b64 -> 真内容"""
    if not text:
        return text
    m = re.search(r"var\s+str\s*=\s*'([^']+)'", text)
    if not m:
        m = re.search(r'var\s+str\s*=\s*"([^"]+)"', text)
    if not m:
        return text
    cur = m.group(1)
    for _ in range(2):
        nxt = _b64(cur)
        if not nxt or not nxt.strip():
            break
        cur = nxt
    return cur


def _wbytes(data):
    """py2(Jython) 的 SocketIO.write 只吃 str; bytearray 反而触发 memory view 错误"""
    if _PY2 and isinstance(data, _TEXT):
        try:
            return data.encode("latin-1")
        except Exception:
            return data.encode("utf-8", "ignore")
    return data


def _write_blob(wfile, data):
    """Jython 下大 buffer 一次性写会报 memory view, 统一分块写"""
    data = _wbytes(data)
    n = len(data)
    step = 8192
    i = 0
    while i < n:
        wfile.write(data[i:i + step])
        i += step


def _pic_mime(b):
    if b[:4] == b"\x89PNG":
        return "image/png"
    if b[:3] == b"GIF":
        return "image/gif"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    return ""


def _pic_fix_host(url):
    """图片 URL 域名替换: 旧 CDN 挂掉时切到同 path 的可达镜像, 只换 origin 保留 path/query"""
    u = str(url or "")
    if not u.startswith("http"):
        return u
    for old, new in PIC_HOST_MAP:
        if old in u:
            u = u.replace(old, new, 1)
    return u


def _pic_cache_path(url):
    return os.path.join(PIC_CACHE_DIR,
                        hashlib.md5(url.encode("utf-8")).hexdigest())


def _decode_pic(raw):
    """拿到的一坨字节 → 原始图片字节。两种形态:
       ① 直接就是图片(有些 CDN 是明文图) ② base64(原图 XOR 密钥)"""
    if not raw or len(raw) < 64:
        return b"", ""
    mime = _pic_mime(raw)
    if mime:
        return raw, mime
    txt = raw.strip()
    try:
        bin_ = base64.b64decode(txt + b"=" * ((-len(txt)) % 4))
    except Exception:
        return b"", ""
    if not bin_:
        return b"", ""
    buf = bytearray()
    n = len(IMG_KEY_BYTES)
    for i, ch in enumerate(bin_):
        v = ch if isinstance(ch, int) else ord(ch)
        buf.append(v ^ IMG_KEY_BYTES[i % n])
    if _PY2:
        out = "".join([chr(b) for b in buf])
    else:
        out = bytes(buf)
    mime = _pic_mime(out)
    if not mime:
        return b"", ""
    return out, mime


def load_pic(url, timeout=TIMEOUT):
    """拿一张海报的原始图片字节,带磁盘缓存。返回 (bytes, mime)"""
    if not url or not url.startswith("http"):
        return b"", ""
    url = _pic_fix_host(url)
    cp = _pic_cache_path(url)
    try:
        if os.path.exists(cp) and os.path.getsize(cp) > 64:
            with open(cp, "rb") as f:
                b = f.read()
            mime = _pic_mime(b)
            if mime:
                return b, mime
    except Exception:
        pass
    b, mime = b"", ""
    for _ in range(2):
        try:
            req = _urlreq.Request(url, headers={
                "User-Agent": UA, "Referer": DEFAULT_BASE + "/"})
            r = _urlreq.urlopen(req, timeout=timeout)
            try:
                raw = r.read()
            finally:
                try:
                    r.close()
                except Exception:
                    pass
            b, mime = _decode_pic(raw)
            if b:
                break
        except Exception:
            time.sleep(0.3)
    if b:
        try:
            if not os.path.isdir(PIC_CACHE_DIR):
                try:
                    os.makedirs(PIC_CACHE_DIR)
                except Exception:
                    pass
            with open(cp, "wb") as f:
                f.write(b)
        except Exception:
            pass
    return b, mime


# ---- 本地图片小服务:壳子不会解密,这里解好直接喂给它 ----
_pic_state = {"port": 0, "mem": {}, "lock": threading.Lock(), "tried": False}


def _pic_b64(url):
    return base64.urlsafe_b64encode(url.encode("utf-8")).decode().rstrip("=")


def _pic_unb64(tag):
    """Jython 2.7 的 b64decode 只吃 str, 传 unicode 会报 character mapping 错"""
    t = _txt(tag or "")
    pad = "=" * ((-len(t)) % 4)
    if _PY2:
        raw = base64.urlsafe_b64decode(t.encode("utf-8") + pad)
    else:
        raw = base64.urlsafe_b64decode((t + pad).encode("utf-8"))
    try:
        return raw.decode("utf-8")
    except Exception:
        return raw


def _dec_table():
    if _PY2:
        return "".join([chr((i - 1) & 0xFF) for i in range(256)])
    return bytes([(i - 1) & 0xFF for i in range(256)])


DEC_TABLE = _dec_table()


def _bk_dec(data):
    """站点把 fMP4 每字节 -1 (embed 页 sw.js 里的 decryptData); 等长变换, Range 可透传"""
    try:
        return data.translate(DEC_TABLE)
    except Exception:
        if _PY2:
            return "".join([chr((ord(c) - 1) & 0xFF) for c in data])
        return bytes([(b - 1) & 0xFF for b in data])


def _bk_localize(body, port):
    """把 m3u8 的 EXT-X-MAP 与分片地址换到本机解密代理: 壳端播放器自己不会解这个混淆"""
    pre = "http://127.0.0.1:%d/s/" % port
    out = []
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("#EXT-X-MAP"):
            m = re.search(r'URI="([^"]+)"', s)
            if m and m.group(1).startswith("http"):
                s = s.replace(m.group(1), pre + _pic_b64(m.group(1)) + ".mp4")
            out.append(s)
        elif s and not s.startswith("#") and s.startswith("http"):
            out.append(pre + _pic_b64(s) + ".mp4")
        else:
            out.append(line)
    return "\n".join(out) + "\n"


if _PY2:
    try:
        from java.net import URL as _jURL
        import jarray as _jarray
    except Exception:
        _jURL = None
        _jarray = None
else:
    _jURL = None
    _jarray = None


def _bk_seg_java(url, rng):
    """Jython 2.7 的 urllib2 对长签名 URL 做 HTTPS sendall 会报 memory view, 改走 Java HTTP 栈"""
    if _jURL is None:
        return 0, "", "", ""
    try:
        conn = _jURL(url).openConnection()
        conn.setConnectTimeout(15000)
        conn.setReadTimeout(30000)
        conn.setRequestProperty("User-Agent", UA)
        conn.setRequestProperty("Referer", "https://chisha.ouuoou.cn/")
        conn.setRequestProperty("Accept", "*/*")
        conn.setRequestProperty("Range", rng or "bytes=0-4194303")
        code = conn.getResponseCode()
        cr = ""
        try:
            cr = conn.getHeaderField("Content-Range") or ""
        except Exception:
            cr = ""
        if code >= 400:
            return code, cr, "bytes", ""
        ins = conn.getInputStream()
    except Exception:
        return 0, "", "", ""
    buf = _jarray.zeros(65536, 'b')
    out = []
    while True:
        try:
            n = ins.read(buf, 0, 65536)
        except Exception:
            break
        if n <= 0:
            break
        try:
            chunk = buf.tostring()[:n]
        except Exception:
            chunk = "".join([chr(buf[i] & 0xFF) for i in range(n)])
        out.append(chunk)
    try:
        ins.close()
    except Exception:
        pass
    return code, cr, "bytes", "".join(out)


def _bk_seg_fetch(url, rng):
    """按客户端 Range 取远端密文分片, 返回 (code, content_range, accept_ranges, raw)"""
    hdr = {
        "User-Agent": UA,
        "Referer": "https://chisha.ouuoou.cn/",
        "Accept": "*/*",
        "Range": rng or "bytes=0-4194303",
    }
    if _rq is not None:
        try:
            r = _rq.get(url, headers=hdr, timeout=TIMEOUT)
        except Exception:
            return 0, "", "", b""
        cr = ""
        try:
            cr = r.headers.get("Content-Range") or ""
        except Exception:
            cr = ""
        try:
            data = r.content
        except Exception:
            data = b""
        return r.status_code, cr, "bytes", data
    return _bk_seg_java(url, rng)


def _pic_handler_factory():
    class _H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            try:
                path = _urlparse(self.path).path
                if path.rstrip(".png") == "/nopic":
                    try:
                        data = base64.b64decode(NOPIC_B64)
                    except Exception:
                        data = b""
                    if data:
                        self.send_response(200)
                        self.send_header("Content-Type", NOPIC_MIME)
                        self.send_header("Content-Length", str(len(data)))
                        self.send_header("Cache-Control", "public, max-age=604800")
                        self.send_header("Access-Control-Allow-Origin", "*")
                        self.end_headers()
                        _write_blob(self.wfile, data)
                        return
                    self.send_error(404)
                    return
                if path.startswith("/v/"):
                    # bkplayer 分类的 m3u8 文本转发: 壳端直接拉这个地址即可起播
                    tag = path[3:]
                    if "." in tag:
                        tag = tag.rsplit(".", 1)[0]
                    try:
                        body = _bk_m3u8(tag)
                    except Exception:
                        body = ""
                    if not body:
                        self.send_error(502)
                        return
                    try:
                        port = self.server.server_address[1]
                    except Exception:
                        port = pic_server_port()
                    if port:
                        body = _bk_localize(body, port)
                    try:
                        data = body.encode("utf-8")
                    except Exception:
                        data = body
                    self.send_response(200)
                    self.send_header("Content-Type", "application/vnd.apple.mpegurl")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.end_headers()
                    _write_blob(self.wfile, data)
                    return
                if path.startswith("/s/"):
                    # 分片解密代理: 壳端播放器只认明文 fMP4, 这里按 Range 取密文再逐字节 -1
                    tag = path[3:]
                    if "." in tag:
                        tag = tag.rsplit(".", 1)[0]
                    try:
                        url = _pic_unb64(tag)
                    except Exception:
                        self.send_error(404)
                        return
                    rng = ""
                    try:
                        rng = self.headers.get("Range") or ""
                    except Exception:
                        rng = ""
                    code, cr, _ar, raw = _bk_seg_fetch(url, rng)
                    if not raw:
                        self.send_error(502)
                        return
                    data = _bk_dec(raw)
                    if code not in (200, 206):
                        code = 206 if cr else 200
                    self.send_response(code)
                    self.send_header("Content-Type", "video/mp4")
                    if cr:
                        self.send_header("Content-Range", cr)
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.end_headers()
                    _write_blob(self.wfile, data)
                    return
                if not path.startswith("/p/"):
                    self.send_error(404)
                    return
                tag = path[3:]
                if "." in tag:
                    tag = tag.rsplit(".", 1)[0]
                url = _pic_unb64(tag)
                data, mime = b"", ""
                with _pic_state["lock"]:
                    mem = _pic_state["mem"].get(url)
                if mem:
                    data, mime = mem
                if not data:
                    data, mime = load_pic(url)
                    if data:
                        with _pic_state["lock"]:
                            if len(_pic_state["mem"]) < PIC_MEM_MAX:
                                _pic_state["mem"][url] = (data, mime)
                if not data:
                    # 源图抓不到(403/404/解密失败)时不跳原始死链, 直接吐内置占位图, 保证卡片不破图
                    try:
                        data = base64.b64decode(NOPIC_B64)
                        mime = NOPIC_MIME
                    except Exception:
                        self.send_error(404)
                        return
                self.send_response(200)
                self.send_header("Content-Type", mime or "image/jpeg")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "public, max-age=604800")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                _write_blob(self.wfile, data)
            except Exception:
                try:
                    self.send_error(500)
                except Exception:
                    pass

    return _H


def pic_server_port():
    """起本地图片服务,返回端口;起不来返回 0"""
    if _pic_state["port"]:
        return _pic_state["port"]
    with _pic_state["lock"]:
        if _pic_state["port"] or _pic_state["tried"]:
            return _pic_state["port"]
        _pic_state["tried"] = True
        if ThreadingHTTPServer is None:
            return 0
        for port in PIC_PORTS:
            try:
                srv = ThreadingHTTPServer(("127.0.0.1", port), _pic_handler_factory())
            except Exception:
                continue
            srv.daemon_threads = True
            try:
                _spawn(srv.serve_forever)
            except Exception:
                continue
            _pic_state["port"] = port
            return port
    return 0


# ---------------- bkplayer 取流 ----------------
# 站点 tid<=17 的分类 player_aaaa 直接给 m3u8; 从「国产大片」(tid=28) 起改用
# from=bkplayer, player_aaaa 的 url 是 32 位 hex id, 需要走第三方 embed 页换直链:
#   https://chisha.ouuoou.cn/play1a5w1/index.php?url=<id>
#     -> 页内 api.php?mpd=<hash> (须带该 embed 页做 Referer) -> HLS(fMP4) 文本
BK_DIR = "https://chisha.ouuoou.cn/play1a5w1"
BK_EMBED = BK_DIR + "/index.php?url=%s"
BK_TTL = 90
_bk_lock = threading.Lock()
_bk_cache = {}


def _bk_is_id(u):
    """32 位十六进制 -> bkplayer 的 id, 不是可播地址"""
    return bool(re.match(r"^[0-9a-f]{32}$", _txt(u or "").strip().lower()))


def _bk_embed(rid):
    return BK_EMBED % _txt(rid or "").strip()


def _bk_abs(body, ref):
    """把 m3u8 里的相对分片路径补成绝对地址(壳端以本机代理地址为基准, 相对路径会失效)"""
    root = re.match(r"^(https?://[^/]+)", ref)
    root = root.group(1) if root else ""
    d = ref.rsplit("/", 1)[0]
    out = []
    for line in body.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("http"):
            out.append(line)
        elif s.startswith("//"):
            out.append("https:" + s)
        elif s.startswith("/"):
            out.append(root + s)
        else:
            out.append(d + "/" + s)
    return "\n".join(out)


def _bk_api(rid, base):
    """embed 页 -> (api_url, embed_url)"""
    emb = _bk_embed(rid)
    html = _http(emb, base, referer=base + "/")
    m = re.search(r"api\.php\?mpd=([0-9a-fA-F]{16,})", html or "")
    if not m:
        raise Exception("no mpd")
    return "%s/api.php?mpd=%s" % (BK_DIR, m.group(1)), emb


def _bk_m3u8(tag, ttl=BK_TTL):
    """按 tag = b64(api|embed) 取 m3u8 文本, 短时缓存避免壳端多次拉"""
    now = time.time()
    with _bk_lock:
        hit = _bk_cache.get(tag)
        if hit and now - hit[0] < ttl:
            return hit[1]
    try:
        api, emb = _pic_unb64(tag).split("|", 1)
    except Exception:
        return ""
    body = ""
    try:
        body = _bk_abs(_http(api, emb, referer=emb), api)
    except Exception:
        body = ""
    if not body.strip():
        return ""
    with _bk_lock:
        if len(_bk_cache) > 64:
            _bk_cache.clear()
        _bk_cache[tag] = (now, body)
    return body


def _nopic_uri():
    """内置占位图直接内联成 data URI,不依赖本地端口"""
    return "data:%s;base64,%s" % (NOPIC_MIME or "image/png", NOPIC_B64)


def _nopic_url():
    return _nopic_uri()


def _pic_cached(url, limit=PIC_INLINE_BYTES):
    """只读磁盘缓存不发起网络;命中且不超限返回 (bytes, mime)"""
    try:
        cp = _pic_cache_path(_pic_fix_host(url))
        if not os.path.exists(cp):
            return b"", ""
        if os.path.getsize(cp) <= 64 or os.path.getsize(cp) > limit:
            return b"", ""
        with open(cp, "rb") as f:
            b = f.read()
        mime = _pic_mime(b)
        if mime:
            return b, mime
    except Exception:
        pass
    return b"", ""


def _pic_url(url):
    """封面优先走本地服务(壳端图片加载器能取 http), 服务起不来时才退回 data URI"""
    if not url or not url.startswith("http"):
        return ""
    port = pic_server_port()
    if port:
        return "http://127.0.0.1:%d/p/%s.jpg" % (port, _pic_b64(url))
    data, mime = _pic_cached(url)
    if not data:
        return _nopic_uri()
    try:
        return "data:%s;base64,%s" % (mime or "image/jpeg",
                                      base64.b64encode(data).decode("ascii"))
    except Exception:
        return _nopic_uri()


def _pic_uri_any(url, limit=PIC_DETAIL_BYTES):
    """详情页单张封面: 同样优先本地服务, 服务不可用时抓取后内联"""
    if not url or not url.startswith("http"):
        return ""
    port = pic_server_port()
    if port:
        return "http://127.0.0.1:%d/p/%s.jpg" % (port, _pic_b64(url))
    data, mime = load_pic(url, timeout=6)
    if not data or len(data) > limit:
        return _nopic_uri()
    try:
        return "data:%s;base64,%s" % (mime or "image/jpeg",
                                      base64.b64encode(data).decode("ascii"))
    except Exception:
        return _nopic_uri()


def _prefetch_pics(urls, budget=8.0):
    """列表返回前并发解密封面并落盘缓存,受总时间预算约束"""
    todo, seen = [], set()
    for u in urls:
        if not u or not u.startswith("http") or u in seen:
            continue
        seen.add(u)
        if _pic_cached(u):
            continue
        todo.append(u)
    if not todo:
        return
    deadline = time.time() + budget

    def work(u):
        if time.time() > deadline:
            return None
        try:
            return load_pic(u, timeout=4)
        except Exception:
            return None

    try:
        with ThreadPoolExecutor(max_workers=4) as ex:
            list(ex.map(work, todo[:PIC_INLINE_MAX + 6]))
    except Exception:
        pass


def warm_pics(urls):
    """后台把海报先解密缓存好,壳子拉的时候就是秒回"""
    todo = []
    with _pic_state["lock"]:
        for u in urls:
            if not u or not str(u).startswith("http") or u in _pic_state["mem"]:
                continue
            if "127.0.0.1" in u or "localhost" in u:
                continue
            if _pic_cached(u):
                continue
            if len(todo) < 12:
                todo.append(u)
    if not todo:
        return

    def run():
        try:
            with ThreadPoolExecutor(max_workers=PIC_WARM_WORKERS) as ex:
                list(ex.map(load_pic, todo))
        except Exception:
            pass

    try:
        _spawn(run)
    except Exception:
        pass


def _pick(v, *keys):
    for k in keys:
        val = v.get(k)
        if val not in (None, "", "0"):
            return val
    return ""


# ---------------------------------------------------------------- 主体
class Spider(_Base):

    def __init__(self, *args, **kwargs):
        try:
            super(Spider, self).__init__(*args, **kwargs)
        except Exception:
            pass
        self.base = DEFAULT_BASE
        self._cache = {}
        self._lock = threading.Lock()
        self._warming = set()

    # ---------------- 生命周期 ----------------
    def getName(self):
        return SITE_NAME

    def init(self, extend=""):
        ext = extend
        if isinstance(ext, dict):
            ext = ext.get("ext") or ext.get("base") or ext.get("url") or ""
        if isinstance(ext, (list, tuple)):
            ext = ext[0] if ext else ""
        ext = str(ext or "").strip().strip('"').strip("'")
        if ext.startswith("http"):
            self.base = ext.rstrip("/")
        else:
            self.base = DEFAULT_BASE
        try:
            pic_server_port()
        except Exception:
            pass

    def isVideoFormat(self, url):
        u = _txt(url or "")
        if u.startswith(("pics://", "novel://", "text://", "txt://")):
            return False
        return ".m3u8" in u or u.endswith(".mp4")

    def manualVideoCheck(self):
        return False

    def destroy(self):
        self._cache.clear()

    # ---------------- 缓存 ----------------
    def _cget(self, key):
        it = self._cache.get(key)
        if it and (time.time() - it[0]) <= CACHE_TTL:
            return it[1]
        return None

    def _cset(self, key, val):
        with self._lock:
            self._cache[key] = (time.time(), val)
            if len(self._cache) > 2000:
                for k in list(self._cache.keys())[:1000]:
                    self._cache.pop(k, None)

    # ---------------- 基础请求 ----------------
    def _get(self, url, referer=None):
        return _http(url, self.base, referer)

    def _json(self, url, referer=None):
        return json.loads(_unwrap(self._get(url, referer)))

    def _resolve_tid(self, tid, extend=None):
        tag = _txt((extend or {}).get("videoTag") or "").strip()
        if tag and tag not in CAT_MAP:
            return tag
        key = tag if tag in CAT_MAP else _txt(tid).strip()
        return CAT_MAP.get(key, key)

    def _mid_of(self, tid):
        t = _txt(tid)
        if t in CAT_MAP:
            t = CAT_MAP[t]
        if t in NOVEL_TIDS or t in IMAGE_TIDS:
            return 2
        return 1

    def _kind_of(self, tid, item=None):
        t = _txt(tid)
        if item:
            t = _txt(item.get("type_id") or t)
            pid = _txt(item.get("type_id_1") or "")
            if pid in NOVEL_TIDS or t in NOVEL_TIDS:
                return "novel"
            if pid in IMAGE_TIDS or t in IMAGE_TIDS:
                return "image"
            link = _txt(item.get("detail_link") or "")
            if "/art/" in link:
                return "image" if (pid in IMAGE_TIDS or t in IMAGE_TIDS) else "novel"
        if t in CAT_MAP:
            t = CAT_MAP[t]
        if t in NOVEL_TIDS:
            return "novel"
        if t in IMAGE_TIDS:
            return "image"
        return "video"

    def _page_result(self, vod_list, page, has_next):
        pagecount = page + 1 if has_next else page
        return {
            "list": vod_list,
            "page": page,
            "pagecount": pagecount,
            "limit": len(vod_list),
            "total": pagecount * max(len(vod_list), 1),
        }

    # ---------------- 列表 ----------------
    def _parse_list_html(self, html, page, kind_hint="vod"):
        """分类页/搜索页 HTML -> 简短条目; Jython 2.7 的 re.split 对零宽断言失效, 改用 finditer 定位切片"""
        briefs, seen = [], set()
        src = html or ""
        hits = list(re.finditer(
            r"""href=['"]/index\.php/(vod|art)/detail/id/(\d+)\.html""", src))
        for i, m in enumerate(hits):
            rid = m.group(2)
            if rid in seen:
                continue
            seen.add(rid)
            end = hits[i + 1].start() if i + 1 < len(hits) else len(src)
            c = src[m.start():min(end, m.start() + 2600)]
            t = re.search(r"""title=['"]([^'"]{1,160})['"]""", c)
            img = None
            for ip in (r"""data-original=['"](https?://[^'"]+)['"]""",
                       r"""data-src=['"](https?://[^'"]+)['"]""",
                       r"""data-lazy-src=['"](https?://[^'"]+)['"]""",
                       r"""<img[^>]+?src=['"](https?://[^'"]+)['"]"""):
                img = re.search(ip, c)
                if img and ".gif" not in img.group(1).lower():
                    break
                img = None
            kind = "video"
            if m.group(1) == "art":
                kind = "image" if kind_hint == "image" else "novel"
            briefs.append({
                "vod_id": rid,
                "vod_name": (t.group(1).strip() if t else rid),
                "vod_pic": (img.group(1) if img else ""),
                "_kind": kind,
            })
        return briefs

    def _list_page(self, tid, page, mid=None):
        mid = 1 if mid is None else mid
        ck = "lp:%s:%s:%s" % (mid, tid, page)
        c = self._cget(ck)
        if c:
            return c
        typ = "art" if str(mid) == "2" else "vod"
        url = "%s/index.php/%s/type/id/%s.html" % (self.base, typ, tid)
        if int(page) > 1:
            url = "%s/index.php/%s/type/id/%s/page/%d.html" % (self.base, typ, tid, int(page))
        html, briefs = "", []
        try:
            html = _unwrap(self._get(url))
            briefs = self._parse_list_html(html, page)
        except Exception:
            briefs = []
        pages = [int(x) for x in re.findall(
            r"/index\.php/(?:vod|art)/type/id/\d+/page/(\d+)\.html", html or "")]
        pagecount = max(pages) if pages else int(page)
        j = {"list": briefs, "page": int(page), "pagecount": pagecount,
             "total": pagecount * max(len(briefs), 1)}
        self._cset(ck, j)
        return j

    # ---------------- 搜索 ----------------
    def _search_page(self, wd, page):
        ck = "sb:%s:%s" % (wd, page)
        c = self._cget(ck)
        if c is not None:
            return c
        q = _quote(wd.encode("utf-8"))
        if int(page) <= 1:
            url = "%s/index.php/vod/search.html?wd=%s" % (self.base, q)
        else:
            url = "%s/index.php/vod/search/page/%d/wd/%s.html" % (self.base, int(page), q)
        html = ""
        try:
            html = _unwrap(self._get(url))
        except Exception:
            html = ""
        briefs = self._parse_list_html(html, page)
        if not briefs and html:
            try:
                j = json.loads(html)
                for it in j.get("list", []):
                    briefs.append({"vod_id": str(it.get("vod_id")),
                                   "vod_name": it.get("vod_name") or "",
                                   "vod_pic": it.get("vod_pic") or "",
                                   "_kind": "video"})
            except Exception:
                pass
        pages = [int(x) for x in re.findall(r"/vod/search/page/(\d+)/", html or "")]
        max_page = max(pages) if pages else int(page)
        if len(briefs) >= 12 and max_page <= int(page):
            max_page = int(page) + 1
        res = (briefs, max_page)
        self._cset(ck, res)
        return res

    # ---------------- 播放页 ----------------
    def _play(self, vid, sid=1, nid=1):
        """返回 (vod_data, m3u8, 该片所有 sid)"""
        ck = "pp:%s:%s:%s" % (vid, sid, nid)
        c = self._cget(ck)
        if c is not None:
            return c
        url = "%s/index.php/vod/play/id/%s/sid/%s/nid/%s.html" % (self.base, vid, sid, nid)
        ref = "%s/index.php/vod/detail/id/%s.html" % (self.base, vid)
        data, m3u8, sids = {}, "", []
        try:
            htm = _unwrap(self._get(url, referer=ref))
            i = htm.find("player_aaaa")
            if i >= 0:
                b = htm.find("{", i)
                if b >= 0:
                    obj, _ = json.JSONDecoder().raw_decode(htm[b:])
                    data = dict(obj.get("vod_data") or {})
                    u = (obj.get("url") or "").strip()
                    if u.startswith("//"):
                        u = "https:" + u
                    m3u8 = u
            for s in re.findall(r'/index\.php/vod/play/id/%s/sid/(\d+)/nid/' % vid, htm):
                if s not in sids:
                    sids.append(s)
        except Exception:
            pass
        res = (data, m3u8, sids or [str(sid)])
        self._cset(ck, res)
        return res

    def _m3u8(self, vid, sid):
        return self._play(vid, sid, 1)[1]

    def _type_name(self, v):
        t = v.get("type") if isinstance(v.get("type"), dict) else {}
        return str(t.get("type_name") or v.get("type_name") or "")

    def _brief(self, v, kind="video"):
        if kind == "video":
            raw_id = _txt(v.get("vod_id") or "")
            vod_id = "video_%s" % raw_id if raw_id else ""
            name = _txt(v.get("vod_name") or "")
            psrc = _pick(v, "vod_pic", "vod_pic_slide", "vod_pic_thumb")
            pic = _pic_url(psrc) or _nopic_uri()
            remarks = _txt(v.get("vod_remarks") or (v.get("vod_pubdate") or ""))
            content = _txt(v.get("vod_blurb") or v.get("vod_content") or "")
            if raw_id:
                self._cset("video:%s" % raw_id, v)
        else:
            raw_id = _txt(v.get("art_id") or v.get("vod_id") or "")
            vod_id = ("img_%s" if kind == "image" else "novel_%s") % raw_id
            name = _txt(v.get("art_name") or v.get("vod_name") or "")
            psrc = _pick(v, "art_pic", "vod_pic", "art_pic_thumb")
            pic = _pic_url(psrc) or _nopic_uri()
            remarks = _txt(v.get("art_remarks") or "")
            content = _txt(v.get("art_blurb") or "")
            if raw_id:
                self._cset("%s:%s" % (kind, raw_id), v)
        item = {
            "vod_id": vod_id,
            "vod_name": name,
            "vod_pic": pic,
            "_pic_src": psrc,
            "vod_remarks": remarks,
            "type_name": self._type_name(v),
            "vod_content": content,
            "vod_play_from": "",
            "vod_play_url": "",
        }
        if kind == "image":
            item["vod_tag"] = "image"
        elif kind == "novel":
            item["vod_tag"] = "text"
        return item

    def _inline_pics(self, items):
        """列表封面: 有本地服务时只下发服务 URL(壳按需加载, 列表不阻塞); 无服务才预热并内联"""
        pairs = []
        for it in items:
            pairs.append((it, it.pop("_pic_src", "")))
        port = pic_server_port()
        if port:
            for it, src in pairs:
                if src:
                    it["vod_pic"] = _pic_url(src)
                if not it.get("vod_pic"):
                    it["vod_pic"] = _nopic_uri()
            return
        srcs = [s for _it, s in pairs if s]
        if srcs:
            _prefetch_pics(srcs)
        for it, src in pairs:
            if src:
                it["vod_pic"] = _pic_url(src)
            if not it.get("vod_pic"):
                it["vod_pic"] = _nopic_uri()

    def homeContent(self, filter=False):
        return {"class": CLASSES, "filters": FILTERS}

    def homeVideoContent(self):
        return self.categoryContent("精选", "1", False, {})

    def categoryContent(self, tid, pg, filter=False, extend=None):
        page = 1
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        real_tid = self._resolve_tid(tid, extend)
        mid = self._mid_of(real_tid)
        kind = self._kind_of(real_tid)
        merge, start = 2, (page - 1) * 2 + 1
        items, seen, site_page, site_count, pics, vids = [], set(), start, 1, [], []
        for i in range(merge):
            site_page = start + i
            j = self._list_page(real_tid, site_page, mid)
            try:
                site_count = int(j.get("pagecount") or site_count)
            except Exception:
                pass
            for v in j.get("list", []) or []:
                row_kind = self._kind_of(real_tid, v)
                raw_id = str(v.get("vod_id") or v.get("art_id") or "")
                if not raw_id or raw_id in seen:
                    continue
                seen.add(raw_id)
                items.append(self._brief(v, row_kind))
                if row_kind == "video":
                    vids.append(raw_id)
                pics.append(_pick(v, "vod_pic", "vod_pic_thumb", "art_pic"))
        if kind == "video":
            self._warm(vids)
        self._inline_pics(items)
        if not pic_server_port():
            warm_pics(pics)
        has_next = (site_page < site_count) if site_count > 1 else len(items) >= 12
        return self._page_result(items, page, has_next)

    # ---------------- 搜索 ----------------
    def searchContent(self, key, quick=False, pg="1"):
        page = 1
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        merge, start = 2, (page - 1) * 2 + 1
        items, seen, site_page, max_page = [], set(), start, 1
        for i in range(merge):
            site_page = start + i
            briefs, sp_max = self._search_page(key, site_page)
            if sp_max > max_page:
                max_page = sp_max
            for b in briefs:
                vid = str(b.get("vod_id") or "")
                if not vid or vid in seen:
                    continue
                seen.add(vid)
                items.append(self._brief(b, b.get("_kind") or "video"))
        self._warm([str(it["vod_id"]).split("_", 1)[-1]
                    for it in items[:30] if str(it.get("vod_id", "")).startswith("video_")])
        self._inline_pics(items)
        has_next = site_page < max_page
        return self._page_result(items, page, has_next)

    def _split_id(self, raw):
        s = _txt(raw).split("$")[-1].strip()
        m = re.match(r"(video|img|novel)_(\d+)(?:_(\d+))?$", s)
        if m:
            kind = {"video": "video", "img": "image", "novel": "novel"}[m.group(1)]
            return kind, m.group(2), m.group(3) or "1"
        if s.isdigit():
            return "video", s, "1"
        return "video", s, "1"

    def _art_html(self, aid, page=1):
        url = "%s/index.php/art/detail/id/%s.html" % (self.base, aid)
        if int(page) > 1:
            url += "?page=%s" % page
        return _unwrap(self._get(url))

    def _detail_video(self, vid, data=None):
        data = dict(data or {})
        if not (data.get("vod_pic") or data.get("vod_pic_slide") or data.get("vod_pic_thumb") or "").startswith("http"):
            _c = self._cget("video:%s" % vid) or {}
            if _c:
                data = dict(_c)
        item = self._brief(data, "video") if data else {
            "vod_id": "video_%s" % vid,
            "vod_name": vid,
            "vod_pic": "",
            "vod_remarks": "",
            "vod_content": "",
        }
        item["vod_id"] = "video_%s" % vid
        _src = item.pop("_pic_src", "")
        item["vod_pic"] = _pic_uri_any(_src) if _src else ""
        if item.get("vod_pic") == _nopic_uri():
            item["vod_pic"] = ""
        if not item.get("vod_pic"):
            try:
                h = _unwrap(self._get(
                    "%s/index.php/vod/detail/id/%s.html" % (self.base, vid)))
                m = None
                for _tg in re.finditer(r'<img[^>]*>', h):
                    _s = _tg.group(0)
                    if "height:45px" in _s:
                        continue
                    _mm = re.search(
                        r'(?:data-original|data-src|src)="'
                        r'(https?://[^"]{10,200})"', _s)
                    if _mm:
                        m = _mm
                        break
                if m:
                    item["vod_pic"] = _pic_uri_any(m.group(1))
            except Exception:
                pass
        if not item.get("vod_pic"):
            try:
                d2, _, _ = self._play(vid, 1, 1)
                pic2 = _pick(d2, "vod_pic", "vod_pic_slide", "vod_pic_thumb")
                if pic2:
                    item["vod_pic"] = _pic_uri_any(pic2)
            except Exception:
                pass
        if not item.get("vod_pic"):
            item["vod_pic"] = _nopic_url()
        item["vod_play_from"] = SITE_NAME
        item["vod_play_url"] = u"正片$video_%s_1" % vid
        return {"list": [item]}

    def _detail_image(self, aid, rec=None):
        rec = rec or self._cget("image:%s" % aid) or {}
        item = self._brief(rec, "image") if rec else {
            "vod_id": "img_%s" % aid,
            "vod_name": aid,
            "vod_pic": "",
            "vod_remarks": "",
            "vod_content": "",
            "vod_tag": "image",
        }
        n = 1
        content = rec.get("art_content") or ""
        imgs = []
        for m in re.finditer(r'<img[^>]*?\ssrc="(https?://[^"]+)"', content):
            u = _pic_fix_host(m.group(1))
            if u not in imgs:
                imgs.append(u)
        if imgs:
            n = len(imgs)
        else:
            html = self._art_html(aid, 1)
            m = re.search(r"(\d+)\s*/\s*(\d+)", html)
            if m:
                n = max(1, int(m.group(2)))
            title = re.search(r'<a href="javascript:;"[^>]*>([^<]+)</a>', html)
            if title:
                item["vod_name"] = title.group(1).strip() or item["vod_name"]
        parts = [u"第%s章$img_%s_%s" % (i, aid, i) for i in range(1, n + 1)]
        _src = item.pop("_pic_src", "")
        if _src:
            item["vod_pic"] = _pic_uri_any(_src)
        if not item.get("vod_pic"):
            item["vod_pic"] = _nopic_url()
        item["vod_id"] = "img_%s" % aid
        item["vod_tag"] = "image"
        item["vod_play_from"] = u"漫画"
        item["vod_play_url"] = "#".join(parts)
        return {"list": [item]}

    def _detail_novel(self, aid, rec=None):
        rec = rec or self._cget("novel:%s" % aid) or {}
        item = self._brief(rec, "novel") if rec else {
            "vod_id": "novel_%s" % aid,
            "vod_name": aid,
            "vod_pic": "",
            "vod_remarks": "",
            "vod_content": "",
            "vod_tag": "text",
        }
        _src = item.pop("_pic_src", "")
        if _src:
            item["vod_pic"] = _pic_uri_any(_src)
        if not item.get("vod_pic"):
            item["vod_pic"] = _nopic_url()
        item["vod_id"] = "novel_%s" % aid
        item["vod_tag"] = "text"
        item["vod_play_from"] = u"小说"
        item["vod_play_url"] = u"正文$novel_%s_1" % aid
        return {"list": [item]}

    def detailContent(self, array):
        raw = ""
        try:
            raw = _txt(array[0]).strip()
        except Exception:
            raw = _txt(array).strip()
        kind, rid, _nid = self._split_id(raw)
        if kind == "image":
            return self._detail_image(rid)
        if kind == "novel":
            return self._detail_novel(rid)
        if rid.startswith("http"):
            return {"list": [{"vod_id": rid, "vod_name": rid,
                              "vod_play_from": SITE_NAME,
                              "vod_play_url": u"正片$%s" % rid}]}
        data, _, _ = self._play(rid, 1, 1)
        return self._detail_video(rid, data)

    def _play_video(self, payload):
        _kind, vid, sid = self._split_id(payload)
        url = _txt(self._m3u8(vid, sid) or "").strip()
        if not url:
            # 站点偶发限流/超时时取不到源, 稍等重试一次再判死
            try:
                time.sleep(0.8)
            except Exception:
                pass
            url = _txt(self._m3u8(vid, sid) or "").strip()
        if not url:
            # 仍取不到: 交给壳端 WebView 打开站点播放页, 好过下发空地址
            return {
                "parse": 1,
                "playUrl": "",
                "url": "%s/index.php/vod/play/id/%s/sid/%s/nid/1.html" % (self.base, vid, sid or "1"),
                "header": {"User-Agent": UA, "Referer": self.base + "/"},
            }
        if url.startswith("//"):
            url = "https:" + url
        if not url.startswith("http") and _bk_is_id(url):
            # from=bkplayer: 32 位 id -> embed 页 -> api.php?mpd -> m3u8
            try:
                api, emb = _bk_api(url, self.base)
                port = pic_server_port()
                body = _bk_m3u8(_pic_b64(api + "|" + emb))
                if port and body:
                    # 壳端只认 m3u8 直链 + UA, 文本由本机小服务转发(带 Referer 取)
                    return {
                        "parse": 0,
                        "playUrl": "",
                        "url": "http://127.0.0.1:%d/v/%s.m3u8" % (port, _pic_b64(api + "|" + emb)),
                        "header": {"User-Agent": UA},
                        "format": "application/x-mpegURL",
                    }
                # 站点分片是密文, 必须经本机解密代理; 起不了服务就只能交给壳端 WebView 播 embed 页
                raise Exception("no local seg proxy")
            except Exception:
                # 取不到流(源失效)时回退到 embed 页, 至少让壳端进播放器而不是死链
                return {
                    "parse": 1,
                    "playUrl": "",
                    "url": _bk_embed(url),
                    "header": {"User-Agent": UA, "Referer": self.base + "/"},
                }
        return {
            "parse": 0,
            "playUrl": "",
            "url": url,
            "header": {
                "User-Agent": UA,
                "Referer": self.base + "/",
            },
        }

    def _abs_https(self, u):
        u = _txt(u or "").strip()
        if u.startswith("//"):
            u = "https:" + u
        if u.startswith("http://"):
            u = "https://" + u[7:]
        return u if u.startswith("https://") else ""

    def _play_image(self, payload):
        _kind, aid, page = self._split_id(payload)
        page = int(page) if str(page).isdigit() else 1
        rec = self._cget("image:%s" % aid) or {}
        urls = []
        content = rec.get("art_content") or ""
        for m in re.finditer(r'<img[^>]*?\ssrc="(https?://[^"]+)"', content):
            u = _pic_fix_host(m.group(1))
            if u not in urls:
                urls.append(u)
        if urls:
            idx = max(0, page - 1)
            if idx < len(urls):
                urls = [urls[idx]]
        if not urls:
            html = self._art_html(aid, page)
            m = re.search(r'<div class="content"[^>]*>\s*<img src="([^"]+)"', html)
            if m:
                u = self._abs_https(_pic_fix_host(m.group(1)))
                if u:
                    urls.append(u)
        return {"parse": 0, "url": "pics://" + "&&".join(urls), "header": ""}

    def _play_novel(self, payload):
        _kind, aid, _nid = self._split_id(payload)
        rec = self._cget("novel:%s" % aid) or {}
        title = rec.get("art_name") or aid
        text = rec.get("art_content") or rec.get("art_blurb") or ""
        if "<" in text:
            text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
            text = re.sub(r"<[^>]+>", "", text)
        if not text.strip():
            html = self._art_html(aid, 1)
            m = re.search(r'<div id="articleContent">(.*?)</div>', html, re.S)
            title_m = re.search(r'<a href="javascript:;"[^>]*>([^<]+)</a>', html)
            if title_m:
                title = title_m.group(1).strip() or title
            text = m.group(1) if m else ""
            text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
            text = re.sub(r"<[^>]+>", "", text)
        return {
            "parse": 0,
            "url": "novel://" + json.dumps({"title": title, "content": text.strip()},
                                           ensure_ascii=False),
            "header": "",
        }

    def playerContent(self, flag, id, vipFlags=None):
        s = _txt(id or "").strip()
        if "$" in s:
            s = s.split("$")[-1].strip()
        if s.startswith(("pics://", "novel://")):
            return {"parse": 0, "url": s, "header": ""}
        if s.startswith("img_"):
            return self._play_image(s)
        if s.startswith("novel_"):
            return self._play_novel(s)
        if s.startswith("video_"):
            return self._play_video(s)
        if s.startswith("//"):
            s = "https:" + s
        if s.startswith("http"):
            return {
                "parse": 0,
                "playUrl": "",
                "url": s,
                "header": {
                    "User-Agent": UA,
                    "Referer": self.base + "/",
                },
            }
        return self._play_video("video_%s_1" % s)

    def localProxy(self, param):
        """hipy 壳会探测该接口; 封面走内置 127.0.0.1 服务, 这里不需要代理"""
        return []

    # ---------------- 后台预热 ----------------
    def _warm(self, vids):
        todo = []
        with self._lock:
            for v in vids:
                v = _txt(v or "")
                if not v or v in self._warming:
                    continue
                if self._cget("pp:%s:1:1" % v):
                    continue
                self._warming.add(v)
                todo.append(v)
        if not todo:
            return

        def run():
            try:
                with ThreadPoolExecutor(max_workers=2) as ex:
                    list(ex.map(lambda x: self._play(x, 1, 1), todo[:6]))
            except Exception:
                pass
            finally:
                with self._lock:
                    for v in todo:
                        self._warming.discard(v)

        try:
            _spawn(run)
        except Exception:
            pass
