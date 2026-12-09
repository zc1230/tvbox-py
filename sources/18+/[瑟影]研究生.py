#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TVBox / 影视仓 爬虫 - JXX影视 (1.j1041xxx.cc:8888)

站点特性:
  1. 封面图有两种形式:
       .dat -> base64 文本编码的 WebP
       .webp -> 二进制 WebP 直链
     目标壳子(默影视)不支持 WebP, 因此通过脚本自建本地 HTTP 图片服务
     将 WebP 转为 JPEG 后提供普通 http 图片链接, 任何壳子均可加载。
  2. 播放链在详情页/播放页 HTML 中直接暴露 m3u8 直链。
  3. 分类走 /type/{tid}/{pg}/, 搜索走 /search?wd={keyword}, 详情走 /play/{id}。
"""

import sys
import os
import json
import re
import time
import io
import html as _html
import threading
import urllib3
import base64
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote, unquote, urlparse, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.append("..")

try:
    from base.spider import Spider as _BaseSpider
except ImportError:
    import requests as _rq

    urllib3.disable_warnings()

    class _BaseSpider:
        _session = None

        def _get_session(self):
            if self._session is None:
                self._session = _rq.Session()
                self._session.verify = False
                try:
                    adapter = _rq.adapters.HTTPAdapter(
                        pool_connections=10,
                        pool_maxsize=20,
                        max_retries=0,
                        pool_block=False,
                    )
                    self._session.mount("http://", adapter)
                    self._session.mount("https://", adapter)
                except Exception:
                    pass
            return self._session

        def fetch(self, url, headers=None, **kw):
            timeout = kw.pop("timeout", 10)
            s = self._get_session()
            r = s.get(url, headers=headers, timeout=timeout, **kw)
            try:
                r.encoding = r.apparent_encoding or "utf-8"
            except Exception:
                pass
            return r


# WebP 解码: 优先 Pillow, 否则尝试 wand/ImageMagick
try:
    from PIL import Image

    _HAS_PIL = True
except Exception:
    _HAS_PIL = False

try:
    from wand.image import Image as WandImage

    _HAS_WAND = True
except Exception:
    _HAS_WAND = False


# ===================================================================
# 常量
# ===================================================================
HOST = os.environ.get("JXX_HOST", "https://1.j1114xxx.cc:8888")

_PUBLISH_PAGES = [
    "https://1.j939xxx.cc",
    "https://1.j937xxx.cc",
    "https://1.j938xxx.cc",
]
_HOST_LOCK = threading.Lock()
_last_host_probe = 0.0
_HOST_TTL = 600
UA = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
)

# 超时分级: 首页/分类/详情 8s, 搜索 6s, 探测 6s, 封面下载 8s
T_MAIN = 8
T_SEARCH = 6
T_PROBE = 6
T_COVER = 8

PIC_HOST = os.environ.get("JXX_PIC_HOST", "127.0.0.1")
PIC_PORT_BASE = int(os.environ.get("JXX_PIC_PORT", "18080"))
_pic_port = None
_pic_lock = threading.Lock()

# 封面内存缓存 (LRU), 避免同一封面重复下载 + WebP 转 JPEG
_COVER_CACHE = OrderedDict()
_COVER_CACHE_MAX = 200
_COVER_CACHE_LOCK = threading.Lock()

_CLASS_LIST = [
    {"type_id": "6", "type_name": "国产传媒"},
    {"type_id": "7", "type_name": "偷拍自拍"},
    {"type_id": "31", "type_name": "AI脱衣"},
    {"type_id": "29", "type_name": "成人游戏"},
    {"type_id": "35", "type_name": "绿帽偷情"},
    {"type_id": "36", "type_name": "JK萝莉"},
    {"type_id": "37", "type_name": "强奸迷奸"},
    {"type_id": "10", "type_name": "日韩无码"},
    {"type_id": "11", "type_name": "中文字幕"},
    {"type_id": "12", "type_name": "日韩杂类"},
    {"type_id": "19", "type_name": "欧美无码"},
    {"type_id": "20", "type_name": "黑白专区"},
    {"type_id": "23", "type_name": "少女动漫"},
    {"type_id": "30", "type_name": "网曝黑料"},
    {"type_id": "28", "type_name": "其他综艺"},
]


# ===================================================================
# 工具函数
# ===================================================================


def _abs(url):
    if not url:
        return ""
    url = url.strip()
    if url.startswith("//"):
        url = "https:" + url
    if url.startswith("/"):
        url = HOST + url
    return url


def _raw_fetch_text(url, timeout=T_PROBE):
    try:
        import requests as _r

        _r.packages.urllib3.disable_warnings()
        resp = _r.get(
            url,
            headers={"User-Agent": UA},
            timeout=timeout,
            verify=False,
        )
        try:
            resp.encoding = resp.apparent_encoding or "utf-8"
        except Exception:
            pass
        return _response_to_text(resp)
    except Exception:
        return ""


def _host_is_video_site(url):
    if not url:
        return False
    base = url.rstrip("/")
    try:
        page = _raw_fetch_text(base + "/", timeout=T_PROBE)
        return bool(re.search(r'href="/play/[0-9a-zA-Z]+"', page))
    except Exception:
        return False


def _resolve_host(force=False):
    """域名自愈, 只在失败时才主动探测, 冷启动不再预探测。"""
    global HOST, _last_host_probe
    now = time.time()
    with _HOST_LOCK:
        if not force and now - _last_host_probe < _HOST_TTL:
            return HOST
        _last_host_probe = now

        if _host_is_video_site(HOST):
            return HOST

        cands = []
        for pp in _PUBLISH_PAGES:
            try:
                page = _raw_fetch_text(pp.rstrip("/") + "/", timeout=T_PROBE)
                for m in re.finditer(r"gotoPath\('([^']+)'\)", page):
                    u = m.group(1).strip()
                    if u.startswith("http") and u not in cands:
                        cands.append(u)
            except Exception:
                continue

        for c in cands:
            if _host_is_video_site(c):
                HOST = c.rstrip("/")
                sp = _get_spider()
                if sp.header:
                    sp.header["Referer"] = HOST + "/"
                return HOST
        return HOST


def _response_to_text(r):
    if r is None:
        return ""
    if hasattr(r, "text"):
        try:
            return r.text
        except Exception:
            try:
                body = r.content
                if isinstance(body, bytes):
                    return body.decode("utf-8", "ignore")
                return str(body)
            except Exception:
                return ""
    if isinstance(r, bytes):
        return r.decode("utf-8", "ignore")
    return str(r)


# 标题选择器按优先级预编译, 避免每次调用重新编译
_TITLE_PATTERNS = [
    re.compile(r'<[^>]*class="[^"]*rank-title[^"]*"[^>]*>(.*?)</[^>]+>', re.S | re.I),
    re.compile(r'<[^>]*class="[^"]*video-title[^"]*"[^>]*>(.*?)</[^>]+>', re.S | re.I),
    re.compile(r'<[^>]*class="[^"]*title[^"]*"[^>]*>(.*?)</[^>]+>', re.S | re.I),
    re.compile(r"<h\d[^>]*>(.*?)</h\d>", re.S | re.I),
]
_IMG_PATTERNS = [
    re.compile(r'<img\b[^>]*data-original="([^"]+)"', re.I),
    re.compile(r'<img\b[^>]*data-src="([^"]+)"', re.I),
    re.compile(r'<img\b[^>]*src="([^"]+)"', re.I),
]
_MASK_RE = re.compile(
    r'<[^>]*class="[^"]*mask[^"]*"[^>]*>(.*?)</[^>]+>', re.S | re.I
)
_A_RE = re.compile(
    r'<a\b[^>]*href="(/play/[0-9a-zA-Z]+)"[^>]*>(.*?)</a>', re.S | re.I
)
_TAG_RE = re.compile(r"<[^>]+>")


def _parse_cards(html):
    """从 HTML 中解析视频卡片列表, 选择器预编译, 单次遍历分组。"""
    items = []
    seen = set()
    if not html:
        return items

    href_blocks = {}
    for m in _A_RE.finditer(html):
        href_blocks.setdefault(m.group(1), []).append(m.group(2))

    for href, inners in href_blocks.items():
        id_match = re.search(r"/play/([0-9a-zA-Z]+)", href)
        if not id_match:
            continue
        vod_id = id_match.group(1)
        if vod_id in seen:
            continue
        seen.add(vod_id)

        combined = "\n".join(inners)

        vod_name = ""
        for pat in _TITLE_PATTERNS:
            t = pat.search(combined)
            if t:
                vod_name = _html.unescape(_TAG_RE.sub("", t.group(1)).strip())
                if vod_name:
                    break
        if not vod_name:
            m_title = re.search(
                r'<a\b[^>]*href="' + re.escape(href) + r'"[^>]*title="([^"]+)"',
                html,
                re.I,
            )
            if m_title:
                vod_name = _html.unescape(m_title.group(1).strip())
        if not vod_name:
            continue

        vod_pic = ""
        for pat in _IMG_PATTERNS:
            img = pat.search(combined)
            if img:
                vod_pic = _cover_proxy(img.group(1))
                break

        vod_remarks = ""
        mask = _MASK_RE.search(combined)
        if mask:
            vod_remarks = _html.unescape(
                _TAG_RE.sub("", mask.group(1)).strip()
            )

        items.append(
            {
                "vod_id": vod_id,
                "vod_name": vod_name,
                "vod_pic": vod_pic,
                "vod_remarks": vod_remarks,
            }
        )

    return items


def _extract_pagecount(html):
    max_p = 1
    if not html:
        return max_p
    for m in re.finditer(r"/type/\d+/(\d+)/", html):
        p = int(m.group(1))
        if p > max_p:
            max_p = p
    return max_p


def _extract_search_pagecount(html):
    max_p = 1
    if not html:
        return max_p
    for m in re.finditer(r"/search/[^/\"']+/(\d+)/?", html):
        try:
            max_p = max(max_p, int(m.group(1)))
        except Exception:
            pass
    for m in re.finditer(r"[?&](?:page|p|pg)=(\d+)", html):
        try:
            max_p = max(max_p, int(m.group(1)))
        except Exception:
            pass
    return max_p


# ===================================================================
# 封面缓存
# ===================================================================


def _cover_cache_get(url):
    with _COVER_CACHE_LOCK:
        if url in _COVER_CACHE:
            _COVER_CACHE.move_to_end(url)
            return _COVER_CACHE[url]
    return None


def _cover_cache_set(url, val):
    with _COVER_CACHE_LOCK:
        _COVER_CACHE[url] = val
        _COVER_CACHE.move_to_end(url)
        while len(_COVER_CACHE) > _COVER_CACHE_MAX:
            _COVER_CACHE.popitem(last=False)


# ===================================================================
# WebP -> JPEG 转换
# ===================================================================


def _webp_to_jpeg(data):
    if _HAS_PIL:
        try:
            im = Image.open(io.BytesIO(data))
            if im.mode in ("RGBA", "P"):
                im = im.convert("RGB")
            out = io.BytesIO()
            im.save(out, format="JPEG", quality=85)
            return out.getvalue()
        except Exception:
            pass
    if _HAS_WAND:
        try:
            with WandImage(blob=data, format="webp") as im:
                im.format = "jpeg"
                return im.make_blob()
        except Exception:
            pass
    return None


# ===================================================================
# 自建 HTTP 图片服务 (WebP -> JPEG)
# ===================================================================


class _PicHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            q = urlparse(self.path)
            params = parse_qs(q.query)
            u = (params.get("u") or params.get("url") or [""])[0]
            if not u:
                self.send_response(400)
                self.end_headers()
                return
            target = unquote(u)
            sp = _get_spider()
            status, ctype, content = sp._fetch_cover(target)
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "public, max-age=3600")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(content)
        except Exception:
            try:
                self.send_response(500)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"err")
            except Exception:
                pass

    def log_message(self, format, *args):
        pass


def _ensure_pic_server():
    global _pic_port
    if _pic_port is not None:
        return _pic_port
    with _pic_lock:
        if _pic_port is not None:
            return _pic_port
        for port in range(PIC_PORT_BASE, PIC_PORT_BASE + 50):
            try:
                srv = ThreadingHTTPServer((PIC_HOST, port), _PicHandler)
                srv.daemon_threads = True
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                _pic_port = port
                return port
            except OSError:
                continue
    return None


def _cover_proxy(img_url):
    if not img_url:
        return ""
    img_url = _abs(img_url)
    if not img_url.endswith(".dat") and not img_url.endswith(".webp"):
        return img_url
    port = _ensure_pic_server()
    if port:
        return "http://%s:%d/pic?u=%s" % (PIC_HOST, port, quote(img_url, safe=""))
    return "http://127.0.0.1:9978/proxy?do=pic&url=" + quote(img_url, safe="")


def _parse_proxy_target(param):
    try:
        if isinstance(param, dict):
            for k in ("url", "pic", "img", "src"):
                v = param.get(k)
                if isinstance(v, str) and v:
                    if (
                        "127.0.0.1" in v
                        or "localhost" in v
                        or "proxy?" in v
                        or v.startswith("url=")
                    ):
                        return _parse_proxy_target(v)
                    return v
            return ""
        s = str(param).strip()
        if not s:
            return ""
        if s.startswith("http://127.0.0.1") or s.startswith("http://localhost"):
            s = s.split("?", 1)[1] if "?" in s else ""
        s = re.sub(r"^[/]?(?:proxy|pic|img|local)[/]?\??", "", s)
        if s.startswith("url=") or s.startswith("do="):
            m = re.search(r"(?:^|[?&;])url=([^&;]+)", s)
            if m:
                return unquote(m.group(1))
        if s.startswith("http"):
            return s
        return s
    except Exception:
        return ""


# ===================================================================
# Spider 主类
# ===================================================================


class Spider(_BaseSpider):
    def getName(self):
        return "JXX影视"

    def init(self, extend=""):
        self.extend = extend if isinstance(extend, str) else ""
        self.header = {
            "User-Agent": UA,
            "Referer": HOST + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Connection": "keep-alive",
        }
        try:
            import requests

            self._session = requests.Session()
            self._session.verify = False
            try:
                adapter = requests.adapters.HTTPAdapter(
                    pool_connections=10,
                    pool_maxsize=20,
                    max_retries=0,
                    pool_block=False,
                )
                self._session.mount("http://", adapter)
                self._session.mount("https://", adapter)
            except Exception:
                pass
            urllib3.disable_warnings()
        except Exception:
            self._session = None
        self._cache = {}

    def destroy(self):
        self._cache.clear()

    def close(self):
        self.destroy()

    def fetch(self, url, headers=None, **kw):
        timeout = kw.pop("timeout", T_MAIN)
        if self._session is None:
            import requests

            self._session = requests.Session()
            self._session.verify = False
            urllib3.disable_warnings()
        try:
            r = self._session.get(url, headers=headers, timeout=timeout, **kw)
            try:
                r.encoding = r.apparent_encoding or "utf-8"
            except Exception:
                r.encoding = "utf-8"
            return r
        except Exception:
            return None

    def _fetch_text(self, url, timeout=T_MAIN, headers=None):
        h = headers or self.header
        r = self.fetch(url, headers=h, timeout=timeout)
        return _response_to_text(r)

    def _cache_get(self, key, ttl=300):
        item = self._cache.get(key)
        if item and time.time() - item[0] < ttl:
            return item[1]
        return None

    def _cache_set(self, key, data):
        self._cache[key] = (time.time(), data)

    def _retry_with_resolve(self, path, timeout=T_MAIN, ck=None):
        """先直抓, 失败再 force 探测域名后重试一次。冷启动只 1 次请求。"""
        html = self._fetch_text(HOST + path, timeout=timeout)
        if html and _A_RE.search(html):
            return html
        _resolve_host(force=True)
        html = self._fetch_text(HOST + path, timeout=timeout)
        return html or ""

    # ---------------------------------------------------------
    # TVBox 标准接口
    # ---------------------------------------------------------
    def homeContent(self, filter):
        return {"class": list(_CLASS_LIST), "filters": {}}

    def homeVideoContent(self):
        ck = "home"
        hit = self._cache_get(ck, ttl=300)
        if hit is not None:
            return {"list": hit}
        html = self._retry_with_resolve("/", timeout=T_MAIN)
        cards = _parse_cards(html) if html else []
        self._cache_set(ck, cards)
        return {"list": cards}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = int(pg or 1)
            if page < 1:
                page = 1
            ck = "cat_%s_%s" % (tid, page)
            hit = self._cache_get(ck, ttl=300)
            if hit is not None:
                return hit

            path = (
                "/type/%s/%d/" % (tid, page)
                if page > 1
                else "/type/%s" % tid
            )
            html = self._retry_with_resolve(path, timeout=T_MAIN)
            cards = _parse_cards(html) if html else []
            pagecount = _extract_pagecount(html) if html else 1
            result = {
                "list": cards,
                "page": page,
                "pagecount": pagecount,
                "limit": len(cards) if cards else 10,
                "total": 0,
            }
            self._cache_set(ck, result)
            return result
        except Exception:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 10, "total": 0}

    def detailContent(self, ids):
        try:
            if isinstance(ids, str):
                ids = [ids]
            vid = str(ids[0]) if ids else ""
            if not vid:
                return {"list": []}

            ck = "detail_" + vid
            vod = self._cache_get(ck, ttl=600)
            if vod is not None:
                return {"list": [vod]}

            html = self._retry_with_resolve("/play/%s" % vid, timeout=T_MAIN)
            if not html:
                return {"list": []}

            vod_name = ""
            for pat in _TITLE_PATTERNS:
                t = pat.search(html)
                if t:
                    vod_name = _html.unescape(_TAG_RE.sub("", t.group(1)).strip())
                    if vod_name:
                        break
            if not vod_name:
                t2 = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
                if t2:
                    vod_name = _html.unescape(
                        re.sub(r"\s*-\s*JXX.*$", "", t2.group(1), flags=re.I).strip()
                    )

            vod_pic = ""
            for pat in (
                r'<[^>]*class="[^"]*pre-img[^"]*"[^>]*data-original="([^"]+)"',
                r'<[^>]*class="[^"]*pre-img[^"]*"[^>]*src="([^"]+)"',
            ):
                img = re.search(pat, html, re.I)
                if img:
                    vod_pic = _cover_proxy(img.group(1))
                    break

            vod_class = ""
            for m in re.finditer(
                r'<a\b[^>]*href="/type/\d+"[^>]*>(.*?)</a>', html, re.S | re.I
            ):
                txt = _html.unescape(_TAG_RE.sub("", m.group(1)).strip())
                if txt and not vod_class:
                    vod_class = txt

            vod_content = ""
            desc = re.search(
                r'<[^>]*class="[^"]*(?:desc|description|intro)[^"]*"[^>]*>(.*?)</[^>]+>',
                html,
                re.S | re.I,
            )
            if desc:
                vod_content = _html.unescape(_TAG_RE.sub("", desc.group(1)).strip())

            vod = {
                "vod_id": vid,
                "vod_name": vod_name or vid,
                "vod_pic": vod_pic,
                "type_name": vod_class,
                "vod_content": vod_content,
                "vod_play_from": "默认",
                "vod_play_url": "播放$%s" % vid,
            }
            self._cache_set(ck, vod)
            return {"list": [vod]}
        except Exception:
            return {"list": []}

    def _build_search_urls(self, key, page):
        """精简候选: 分页最多 2 个, 单页最多 2 个, 并发尝试。"""
        kw = quote(key.strip(), safe="")
        urls = []
        if page > 1:
            urls.append("{0}/search?wd={1}&page={2}".format(HOST, kw, page))
            urls.append("{0}/search?wd={1}&p={2}".format(HOST, kw, page))
        urls.append("{0}/search?wd={1}".format(HOST, kw))
        urls.append("{0}/search/{1}".format(HOST, kw))
        return urls

    def _try_search(self, url, headers):
        try:
            r = self.fetch(url, headers=headers, timeout=T_SEARCH)
            if r is None:
                return None, None
            if hasattr(r, "status_code") and r.status_code != 200:
                return None, None
            html = _response_to_text(r)
            if not html:
                return None, None
            cards = _parse_cards(html)
            if not cards:
                return None, None
            return cards, _extract_search_pagecount(html) or 1
        except Exception:
            return None, None

    def searchContent(self, key, quick, pg="1"):
        empty = {"list": [], "page": 1, "pagecount": 1, "limit": 10, "total": 0}
        if not key or not str(key).strip():
            return empty

        try:
            page = int(pg or 1)
            if page < 1:
                page = 1
        except Exception:
            page = 1

        key = str(key).strip()
        ck = "search_%s_%s" % (key, page)
        hit = self._cache_get(ck, ttl=180)
        if hit is not None:
            return hit

        headers = dict(self.header)
        headers["Referer"] = HOST + "/"
        headers["X-Requested-With"] = "XMLHttpRequest"
        headers["Accept"] = (
            "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        )

        urls = self._build_search_urls(key, page)
        cards, pagecount = [], 1

        # 并发尝试所有候选, 第一个命中即返回, 最坏 T_SEARCH 秒
        ex = ThreadPoolExecutor(max_workers=min(4, len(urls)))
        try:
            futs = [ex.submit(self._try_search, u, headers) for u in urls]
            for f in as_completed(futs):
                c, pc = f.result()
                if c:
                    cards = c
                    pagecount = pc or 1
                    for x in futs:
                        x.cancel()
                    break
        finally:
            ex.shutdown(wait=False)

        if not cards:
            # 全部失败, 可能是域名漂移, force 探测后单发重试
            _resolve_host(force=True)
            for u in self._build_search_urls(key, page):
                c, pc = self._try_search(u, headers)
                if c:
                    cards = c
                    pagecount = pc or 1
                    break

        if pagecount <= 1 and page > 1 and cards:
            pagecount = page

        result = {
            "list": cards,
            "page": page,
            "pagecount": max(1, pagecount),
            "limit": len(cards) if cards else 10,
            "total": 0,
        }
        self._cache_set(ck, result)
        return result

    def playerContent(self, flag, id, vipFlags):
        if not id:
            return {"parse": 0, "playUrl": "", "url": ""}

        ck = "play_%s" % str(id)
        hit = self._cache_get(ck, ttl=300)
        if hit is not None:
            return hit

        url = str(id)
        if "$" in url:
            url = url.split("$", 1)[1]
        if "#" in url:
            url = url.split("#")[0]

        if not url.startswith("http") and re.match(r"^[0-9a-zA-Z]+$", url):
            play_url = HOST + "/play/%s" % url
            html = self._fetch_text(play_url, timeout=T_MAIN)
            if not html or not _A_RE.search(html) and "m3u8" not in html:
                _resolve_host(force=True)
                html = self._fetch_text(HOST + "/play/%s" % url, timeout=T_MAIN)

            resolved = url
            if html:
                m3u8_match = re.search(
                    r'(https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*)', html
                )
                if m3u8_match:
                    resolved = m3u8_match.group(1)
                else:
                    player_match = re.search(
                        r'var\s+\w+\s*=\s*["\'](https?://[^"\']+\.m3u8[^"\']*)["\']',
                        html,
                    )
                    if player_match:
                        resolved = player_match.group(1)
                    else:
                        iframe_match = re.search(
                            r'<iframe[^>]*src="([^"]+)"', html, re.I
                        )
                        if iframe_match:
                            result = {
                                "parse": 1,
                                "playUrl": "",
                                "url": _abs(iframe_match.group(1)),
                                "header": {"User-Agent": UA, "Referer": HOST + "/"},
                            }
                            self._cache_set(ck, result)
                            return result
                        resolved = play_url
            url = resolved

        url = _abs(url)
        is_video = any(x in url.lower() for x in (".m3u8", ".mp4", ".ts", ".flv"))
        result = {
            "parse": 0 if is_video else 1,
            "playUrl": "",
            "url": url,
            "header": {"User-Agent": UA, "Referer": HOST + "/"},
        }
        self._cache_set(ck, result)
        return result

    def isVideoFormat(self, url):
        if not url:
            return False
        return any(x in url for x in (".m3u8", ".mp4", ".ts", ".flv"))

    def manualVideoCheck(self):
        return False

    # ---------------------------------------------------------
    # 封面获取与转换 (带内存 LRU 缓存)
    # ---------------------------------------------------------
    def _fetch_cover(self, target):
        try:
            target = unquote(target.strip())
            if not target.startswith("http"):
                target = HOST + target if target.startswith("/") else target

            cached = _cover_cache_get(target)
            if cached is not None:
                return cached

            r = self.fetch(target, headers=self.header, timeout=T_COVER)
            if r is None or (hasattr(r, "status_code") and r.status_code != 200):
                return 404, "text/plain", b""

            content = r.content
            ctype = r.headers.get("Content-Type", "") if hasattr(r, "headers") else ""
            result = None

            if target.endswith(".dat"):
                try:
                    text = content.decode("utf-8", "ignore").strip()
                    webp_data = base64.b64decode(text)
                    jpeg = _webp_to_jpeg(webp_data)
                    result = (
                        (200, "image/jpeg", jpeg)
                        if jpeg
                        else (200, "image/webp", webp_data)
                    )
                except Exception:
                    pass

            if result is None and target.endswith(".webp"):
                jpeg = _webp_to_jpeg(content)
                result = (
                    (200, "image/jpeg", jpeg)
                    if jpeg
                    else (200, "image/webp", content)
                )

            if result is None:
                result = (200, ctype or "image/png", content)

            _cover_cache_set(target, result)
            return result

        except Exception:
            return 404, "text/plain", b""

    def localProxy(self, param):
        try:
            target = _parse_proxy_target(param)
            if not target:
                return [404, "text/plain", b"", ""]
            status, ctype, content = self._fetch_cover(target)
            return [status, ctype, content, ""]
        except Exception:
            return [404, "text/plain", b"", ""]


# ===================================================================
# 函数式单例转发
# ===================================================================

_spider = None


def _get_spider():
    global _spider
    if _spider is None:
        _spider = Spider()
        _spider.init("")
    return _spider


def getName():
    return _get_spider().getName()


def init(extend=""):
    return _get_spider().init(extend)


def homeContent(filter):
    return _get_spider().homeContent(filter)


def homeVideoContent():
    return _get_spider().homeVideoContent()


def categoryContent(tid, pg, filter, extend):
    return _get_spider().categoryContent(tid, pg, filter, extend)


def detailContent(ids):
    return _get_spider().detailContent(ids)


def searchContent(key, quick, pg="1"):
    return _get_spider().searchContent(key, quick, pg)


def playerContent(flag, id, vipFlags):
    return _get_spider().playerContent(flag, id, vipFlags)


def localProxy(param):
    return _get_spider().localProxy(param)


def isVideoFormat(url):
    return _get_spider().isVideoFormat(url)


def manualVideoCheck():
    return _get_spider().manualVideoCheck()


def destroy():
    return _get_spider().destroy()


# ===================================================================
# CLI 自检 + 在线实测
# ===================================================================

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="TVBox Spider - JXX影视")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        tests, ok = [], [0, 0]

        def test(name, cond, detail=""):
            tests.append(
                "  [%s] %s%s"
                % ("PASS" if cond else "FAIL", name, (" - " + detail) if detail else "")
            )
            ok[0 if cond else 1] += 1

        s = Spider()
        s.init("")

        test("getName", s.getName() != "")
        hc = s.homeContent(True)
        test("homeContent class", "class" in hc and len(hc.get("class", [])) == 15)
        test("isVideoFormat m3u8", s.isVideoFormat("https://x.com/a.m3u8"))
        test("isVideoFormat mp4", s.isVideoFormat("https://x.com/a.mp4"))
        test("manualVideoCheck", not s.manualVideoCheck())
        test("localProxy bad", len(s.localProxy("")) == 4)
        test("pic server starts", _ensure_pic_server() is not None)
        test("func getName", getName() != "")
        test("func homeContent", "class" in homeContent(True))
        test("func detail empty", "list" in detailContent([]))
        test("func search empty", "list" in searchContent("test", False))

        # 缓存命中验证
        _cover_cache_set("http://x/y.jpg", (200, "image/jpeg", b"\xff\xd8\xff"))
        test("cover cache hit", _cover_cache_get("http://x/y.jpg") is not None)

        for t in tests:
            print(t)
        print("\nResult: %d/%d passed" % (ok[0], len(tests)))
        sys.exit(0 if ok[1] == 0 else 1)

    elif args.live:
        s = Spider()
        s.init("")
        import requests as _rq2

        print("=" * 60)
        print("TVBox Spider LIVE Test - JXX影视")
        print("=" * 60)

        t0 = time.time()
        hc = s.homeContent(True)
        print("\n[1] homeContent: %.3fs, classes=%d" % (
            time.time() - t0, len(hc.get("class", []))))

        t0 = time.time()
        hv = s.homeVideoContent()
        lst = hv.get("list", [])
        print("[2] homeVideoContent: %.3fs, count=%d" % (time.time() - t0, len(lst)))

        classes = hc.get("class", [])
        if classes:
            t0 = time.time()
            cat = s.categoryContent(classes[0]["type_id"], "1", False, "")
            print("[3] categoryContent: %.3fs, count=%d" % (
                time.time() - t0, len(cat.get("list", []))))

        test_vid = None
        for v in lst:
            if v.get("vod_id"):
                test_vid = v["vod_id"]
                break
        if test_vid:
            t0 = time.time()
            det = s.detailContent([test_vid])
            print("[4] detailContent: %.3fs" % (time.time() - t0))

            if det.get("list"):
                v = det["list"][0]
                first_line = v["vod_play_url"].split("$$$")[0]
                t0 = time.time()
                pc = s.playerContent("默认", first_line, [])
                print("[5] playerContent: %.3fs, url=%s" % (
                    time.time() - t0, pc["url"][:80]))

        t0 = time.time()
        sr = s.searchContent("国产", False, "1")
        print("[6] searchContent: %.3fs, count=%d" % (
            time.time() - t0, len(sr.get("list", []))))

        # 二次搜索走缓存, 应接近 0s
        t0 = time.time()
        s.searchContent("国产", False, "1")
        print("[7] searchContent (cached): %.3fs" % (time.time() - t0))

        print("\nDone.")
    else:
        parser.print_help()