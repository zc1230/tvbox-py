# -*- coding: utf-8 -*-

import re
import json
import base64
import time
import threading
import urllib.request
import urllib.parse
from urllib.parse import quote, unquote
from collections import OrderedDict
import http.cookiejar
import gzip
import zlib
import ssl

# ==================== 站点与网址常量 ====================
WEBSITE_NAME = "小汤圆视频"
SITE_URL = "https://sssv001.icu"
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/128.0.0.0 Safari/537.36"
)

# ==================== 预编译正则（高频调用） ====================
_A_TAG_RE = re.compile(r'<a\b[^>]*>', re.I)
_HREF_ATTR_RE = re.compile(r'\bhref\s*=\s*["\']([^"\']+)["\']', re.I)
_TITLE_ATTR_RE = re.compile(r'\btitle\s*=\s*["\']([^"\']*)["\']', re.I)
_ALT_ATTR_RE = re.compile(r'\balt\s*=\s*["\']([^"\']*)["\']', re.I)
_IMG_TAG_RE = re.compile(r'<img\b[^>]*>', re.I)
_DUR_RE = re.compile(
    r'class=["\'][^"\']*(?:duration|time)[^"\']*["\'][^>]*>([\s\S]*?)</span>',
    re.I
)
_ID_RE = re.compile(r'/id/(\d+)')
_PLAY_HREF_RE = re.compile(r'/vod/play/id/\d+/sid/\d+/nid/\d+\.html')
_SID_RE = re.compile(r'/sid/(\d+)/')
_TITLE_TAG_RE = re.compile(r'<title>(.*?)</title>', re.I | re.S)
_TAG_STRIP_RE = re.compile(r'<[^>]+>')
_WS_RE = re.compile(r'\s+')


def format_remarks(meta=""):
    clean_meta = str(meta or "").strip()
    clean_meta = _WS_RE.sub(" ", clean_meta).strip()
    if clean_meta:
        return "%s | %s" % (WEBSITE_NAME, clean_meta)
    return WEBSITE_NAME


def clean_label(label):
    val = str(label or "").strip()
    val = re.sub(r"[\$\#\r\n\t]+", " ", val)
    return _WS_RE.sub(" ", val).strip()


class _LRUCache(object):
    """线程安全的 LRU 缓存，带 TTL。"""

    def __init__(self, ttl, max_size):
        self.ttl = ttl
        self.max_size = max_size
        self._store = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key):
        if self.ttl <= 0:
            return None
        now = time.time()
        with self._lock:
            item = self._store.get(key)
            if not item:
                return None
            ts, value = item
            if now - ts > self.ttl:
                self._store.pop(key, None)
                return None
            self._store.move_to_end(key)
            return value

    def set(self, key, value):
        if self.ttl <= 0:
            return
        with self._lock:
            if key in self._store:
                self._store.pop(key)
            self._store[key] = (time.time(), value)
            while len(self._store) > self.max_size:
                self._store.popitem(last=False)

    def clear(self):
        with self._lock:
            self._store.clear()


try:
    from base.spider import Spider as SpiderBase
except ImportError:
    class SpiderBase(object):
        def getCache(self, key):
            return None

        def setCache(self, key, value):
            return "fail"

        def delCache(self, key):
            return "fail"


class Spider(SpiderBase):
    def __init__(self):
        super(Spider, self).__init__()
        self.siteName = WEBSITE_NAME
        self.siteUrl = SITE_URL
        self._ua = DEFAULT_UA
        self.options = {}

        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE

        # 主线程 opener
        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj),
            urllib.request.HTTPSHandler(context=self.ctx)
        )

        # 预取线程独立 opener：与主线程完全解耦，避免锁竞争
        self._prefetch_cj = http.cookiejar.CookieJar()
        self._prefetch_opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self._prefetch_cj),
            urllib.request.HTTPSHandler(context=self.ctx)
        )

        # ==================== 性能参数 ====================
        self._fetch_timeout = 8
        self._play_timeout = 5
        self._play_retries = 1
        self._prefetch_timeout = 3
        self._prefetch_enabled = True
        self._prefetch_lines = True
        self._prefetch_lines_max = 3
        self._prefetch_max_inflight = 8
        self._warm_up_enabled = False

        # ==================== 四层 LRU 缓存 ====================
        self._cache = _LRUCache(ttl=180, max_size=96)          # HTML
        self._list_cache = _LRUCache(ttl=180, max_size=256)    # 列表卡片
        self._detail_cache = _LRUCache(ttl=300, max_size=256)  # 详情 vod
        self._play_cache = _LRUCache(ttl=1800, max_size=512)   # 播放直链

        # ==================== 预取状态 ====================
        self._prefetch_inflight = set()
        self._prefetch_lock = threading.Lock()

    def init(self, extend=""):
        if isinstance(extend, dict):
            self.options = extend
        elif extend:
            try:
                self.options = json.loads(extend)
            except Exception:
                self.options = {}
        if isinstance(self.options, dict):
            def _num(key, default, cast=float, minimum=None):
                try:
                    v = cast(self.options.get(key, default))
                    if minimum is not None and v < minimum:
                        return default
                    return v
                except Exception:
                    return default

            cache_ttl = _num("cache_ttl", 180, int, 0)
            self._cache.ttl = cache_ttl
            self._list_cache.ttl = cache_ttl
            self._detail_cache.ttl = _num("detail_cache_ttl", 300, int, 0)
            self._play_cache.ttl = _num("play_cache_ttl", 1800, int, 0)

            self._cache.max_size = _num("html_cache_max", 96, int, 1)
            self._list_cache.max_size = _num("list_cache_max", 256, int, 1)
            self._detail_cache.max_size = _num("detail_cache_max", 256, int, 1)
            self._play_cache.max_size = _num("play_cache_max", 512, int, 1)

            self._fetch_timeout = _num("fetch_timeout", self._fetch_timeout, float, 0.1)
            self._play_timeout = _num("play_timeout", self._play_timeout, float, 0.1)
            self._play_retries = _num("play_retries", self._play_retries, int, 1)
            self._prefetch_timeout = _num("prefetch_timeout", self._prefetch_timeout, float, 0.1)
            self._prefetch_max_inflight = _num(
                "prefetch_max_inflight", self._prefetch_max_inflight, int, 1
            )
            self._prefetch_enabled = bool(self.options.get("prefetch", True))
            self._prefetch_lines = bool(self.options.get("prefetch_lines", True))
            self._prefetch_lines_max = _num(
                "prefetch_lines_max", self._prefetch_lines_max, int, 0
            )
            self._warm_up_enabled = bool(self.options.get("warm_up", False))

        if self._warm_up_enabled:
            self._warm_up_async()
        return True

    def getName(self):
        return self.siteName

    def isVideoFormat(self, url):
        if not url:
            return False
        low = url.lower()
        if any(bad in low for bad in (
            "preview.mp4", "sample.mp4", "trailer.mp4", "native-ad", "stat.php"
        )):
            return False
        return any(k in low for k in (".m3u8", ".mp4", ".flv", ".ts", "format=.m3u8"))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        self.options = {}
        self._cache.clear()
        self._list_cache.clear()
        self._detail_cache.clear()
        self._play_cache.clear()
        with self._prefetch_lock:
            self._prefetch_inflight.clear()

    # ==================== URL 规范化 ====================
    def _abs_url(self, url):
        if not url:
            return ""
        u = str(url).strip()
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return self.siteUrl + u
        return u

    def _norm_url(self, url):
        """规范化 URL：统一 scheme/host 大小写、去 fragment、去尾斜杠。"""
        if not url:
            return ""
        u = self._abs_url(url)
        try:
            p = urllib.parse.urlsplit(u)
            scheme = (p.scheme or "https").lower()
            netloc = p.netloc.lower()
            path = p.path
            if len(path) > 1 and path.endswith("/"):
                path = path[:-1]
            return urllib.parse.urlunsplit((scheme, netloc, path, p.query, ""))
        except Exception:
            return u

    def _make_cache_key(self, url, data=None):
        key = self._norm_url(url)
        if data is not None:
            if isinstance(data, dict):
                try:
                    key += "|" + urllib.parse.urlencode(data, doseq=True)
                except Exception:
                    key += "|" + str(data)
            else:
                key += "|" + str(data)
        return key

    def _fix_pic(self, url):
        if not url:
            return ""
        u = str(url).strip().strip("\"'")
        if not u:
            return ""
        low = u.lower()
        if low.startswith("data:"):
            return ""
        if any(bad in low for bad in (
            "blank.gif", "loading.gif", "lazy.gif", "spacer.gif",
            "placeholder", "noimage", "nopic", "none.png", "transparent"
        )):
            return ""
        return self._abs_url(u)

    def _pick_img_from_tag(self, img_tag):
        if not img_tag:
            return ""
        for attr in (
            "data-original", "data-src", "data-echo",
            "data-lazy-src", "data-original-src", "data-url", "src"
        ):
            m = re.search(
                r'\b%s=["\']([^"\']+)["\']' % re.escape(attr),
                img_tag, re.I
            )
            if m:
                pic = self._fix_pic(m.group(1))
                if pic:
                    return pic
        return ""

    # ==================== 网络请求 ====================
    def _fetch(self, target_url, data=None, referer="",
               timeout=None, retries=2, use_prefetch_opener=False):
        if not target_url:
            return {"code": 0, "text": "", "err": "", "final_url": ""}

        target_url = self._abs_url(target_url)
        cache_key = self._make_cache_key(target_url, data)

        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        headers = {
            "User-Agent": self._ua,
            "Referer": referer if referer else (self.siteUrl + "/"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
                      "image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive"
        }

        req_data = None
        if data is not None:
            if isinstance(data, dict):
                req_data = urllib.parse.urlencode(data).encode("utf-8")
                headers["Content-Type"] = (
                    "application/x-www-form-urlencoded; charset=UTF-8"
                )
            elif isinstance(data, (bytes, str)):
                req_data = (
                    data.encode("utf-8") if isinstance(data, str) else data
                )

        use_timeout = timeout if timeout and timeout > 0 else self._fetch_timeout
        max_tries = max(1, int(retries))
        opener = self._prefetch_opener if use_prefetch_opener else self.opener

        result = None
        for attempt in range(max_tries):
            try:
                req = urllib.request.Request(
                    target_url, data=req_data, headers=headers
                )
                with opener.open(req, timeout=use_timeout) as resp:
                    raw = resp.read()
                    enc = getattr(resp, "headers", {}).get(
                        "Content-Encoding", ""
                    )
                    if raw.startswith(b"\x1f\x8b") or enc == "gzip":
                        raw = gzip.decompress(raw)
                    elif enc == "deflate":
                        try:
                            raw = zlib.decompress(raw)
                        except Exception:
                            raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    try:
                        text = raw.decode("utf-8")
                    except Exception:
                        text = raw.decode("latin1", errors="ignore")
                    result = {
                        "code": resp.getcode(),
                        "text": text,
                        "err": "",
                        "final_url": resp.geturl()
                    }
                    break
            except Exception as e:
                if attempt < max_tries - 1:
                    continue
                result = {
                    "code": -1,
                    "text": "",
                    "err": str(e),
                    "final_url": target_url
                }
                break

        if result is None:
            result = {
                "code": -1,
                "text": "",
                "err": "timeout",
                "final_url": target_url
            }

        if result.get("code") == 200:
            self._cache.set(cache_key, result)

        return result

    def _clean_m3u8_url(self, raw_str):
        if not raw_str:
            return ""
        s = str(raw_str).replace("\\u002F", "/").replace("\\/", "/").strip()
        s = s.strip("\"'")
        if not s:
            return ""
        if s.startswith("//"):
            s = "https:" + s
        if s.startswith("/"):
            s = self.siteUrl + s
        if s.startswith("http"):
            return s
        m = re.search(r'(https?://[^\s"\'<>]+)', s, re.I)
        if m:
            return m.group(1)
        return s

    def _decrypt_mac_url(self, raw):
        s = str(raw or "").strip().strip("\"'")
        if not s:
            return ""
        pad = "=" * (-len(s) % 4)
        decoded = ""
        try:
            decoded = base64.b64decode(s + pad).decode("utf-8", "ignore")
        except Exception:
            try:
                decoded = base64.b64decode(s + pad).decode("latin1", "ignore")
            except Exception:
                return s
        decoded = re.sub(
            r"%u([0-9a-fA-F]{4})",
            lambda m: chr(int(m.group(1), 16)),
            decoded
        )
        try:
            decoded = unquote(decoded)
        except Exception:
            pass
        return decoded

    # ==================== 预取调度 ====================
    def _claim_prefetch_batch(self, urls):
        """批量预留预取任务，受 inflight 上限约束。返回实际抢占的 URL 列表。"""
        claimed = []
        with self._prefetch_lock:
            remaining = self._prefetch_max_inflight - len(self._prefetch_inflight)
            if remaining <= 0:
                return claimed
            for u in urls:
                if remaining <= 0:
                    break
                if u in self._prefetch_inflight:
                    continue
                self._prefetch_inflight.add(u)
                claimed.append(u)
                remaining -= 1
        return claimed

    def _release_prefetch(self, url):
        with self._prefetch_lock:
            self._prefetch_inflight.discard(url)

    def _prefetch_list_async(self, url, referer=""):
        """后台预取列表页 HTML + 解析结果。"""
        if not self._prefetch_enabled or not url:
            return
        key = self._make_cache_key(url, None)
        if self._cache.get(key) is not None:
            return
        if self._list_cache.get(key) is not None:
            return
        claimed = self._claim_prefetch_batch([self._abs_url(url)])
        if not claimed:
            return
        t = threading.Thread(
            target=self._prefetch_list_worker,
            args=(claimed[0], referer)
        )
        t.daemon = True
        t.start()

    def _prefetch_list_worker(self, url, referer):
        try:
            res = self._fetch(
                url, referer=referer,
                timeout=self._prefetch_timeout, retries=1,
                use_prefetch_opener=True
            )
            if res.get("code") == 200:
                key = self._make_cache_key(url, None)
                cards = self._parse_waterfall(res.get("text", ""))
                self._list_cache.set(key, cards)
        except Exception:
            pass
        finally:
            self._release_prefetch(url)

    def _prefetch_lines_async(self, play_links, referer, skip_urls=None):
        """后台预取每条线路首集播放页，解析直链写入播放缓存。"""
        if not (self._prefetch_enabled and self._prefetch_lines):
            return
        if not play_links or self._prefetch_lines_max <= 0:
            return
        skip = skip_urls or set()

        sid_first = {}
        for p, _title in play_links:
            sid_m = _SID_RE.search(p)
            sid = sid_m.group(1) if sid_m else p
            if sid in sid_first:
                continue
            if p in skip:
                continue
            sid_first[sid] = p

        targets = []
        for _sid, p in sid_first.items():
            url = self._norm_url(p)
            if not url or self._play_cache.get(url):
                continue
            targets.append(url)
            if len(targets) >= self._prefetch_lines_max:
                break

        if not targets:
            return

        claimed = self._claim_prefetch_batch(targets)
        if not claimed:
            return

        t = threading.Thread(
            target=self._prefetch_lines_worker, args=(claimed, referer)
        )
        t.daemon = True
        t.start()

    def _prefetch_lines_worker(self, urls, referer):
        for url in urls:
            try:
                if self._play_cache.get(url):
                    continue
                res = self._fetch(
                    url, referer=referer,
                    timeout=self._prefetch_timeout, retries=1,
                    use_prefetch_opener=True
                )
                html = res.get("text", "")
                if not html:
                    continue
                stream, _next = self._extract_play_stream(html, url)
                if stream.startswith("http"):
                    self._play_cache.set(url, stream)
            except Exception:
                pass
            finally:
                self._release_prefetch(url)

    def _warm_up_async(self):
        t = threading.Thread(target=self._warm_up_worker)
        t.daemon = True
        t.start()

    def _warm_up_worker(self):
        try:
            self._prefetch_list_async(self.siteUrl + "/", self.siteUrl + "/")
            self._prefetch_list_async(
                "%s/index.php/vod/type/id/1/page/1.html" % self.siteUrl,
                self.siteUrl + "/"
            )
        except Exception:
            pass

    # ==================== 首页 / 分类 / 列表 ====================
    def homeContent(self, filter):
        classes = [
            {"type_id": "1", "type_name": "国产精品"},
            {"type_id": "2", "type_name": "日韩有码"},
            {"type_id": "3", "type_name": "欧美精品"},
            {"type_id": "4", "type_name": "动漫福利"},
            {"type_id": "10", "type_name": "吃瓜黑料"},
            {"type_id": "11", "type_name": "酒店探花"},
            {"type_id": "12", "type_name": "网红主播"},
            {"type_id": "13", "type_name": "网络传媒"},
            {"type_id": "19", "type_name": "伦理影片"},
            {"type_id": "20", "type_name": "自拍偷拍"},
            {"type_id": "21", "type_name": "反差母狗"},
            {"type_id": "8", "type_name": "中文字幕"},
            {"type_id": "9", "type_name": "高清无码"},
            {"type_id": "16", "type_name": "日韩精选"},
            {"type_id": "17", "type_name": "AV明星"},
            {"type_id": "18", "type_name": "AV解说"},
            {"type_id": "22", "type_name": "熟女少妇"},
            {"type_id": "23", "type_name": "乱伦列传"},
            {"type_id": "14", "type_name": "欧美经典"},
            {"type_id": "15", "type_name": "成人动漫"}
        ]
        return {"class": classes, "filters": {}}

    def homeVideoContent(self):
        cards = self._get_cards(self.siteUrl + "/")
        return {"list": cards}

    def _get_cards(self, url):
        key = self._make_cache_key(url, None)
        cached = self._list_cache.get(key)
        if cached is not None:
            return [dict(c) for c in cached]

        res = self._fetch(url)
        cards = self._parse_waterfall(res.get("text", ""))
        if res.get("code") == 200:
            self._list_cache.set(key, cards)
        return [dict(c) for c in cards]

    def _parse_waterfall(self, html):
        cards = []
        if not html:
            return cards

        seen = set()
        pos = 0
        html_len = len(html)

        while pos < html_len and len(cards) < 80:
            m = _A_TAG_RE.search(html, pos)
            if not m:
                break
            start_tag = m.group(0)
            tag_end = m.end()
            pos = tag_end

            hm = _HREF_ATTR_RE.search(start_tag)
            if not hm:
                continue
            href = hm.group(1)
            if "/vod/" not in href:
                continue
            if "/play/" not in href and "/detail/" not in href:
                continue

            close = html.find("</a>", tag_end)
            if close < 0:
                break
            if close - tag_end > 5000:
                pos = close + 4
                continue

            inner_html = html[tag_end:close]
            pos = close + 4

            id_m = _ID_RE.search(href)
            vid = id_m.group(1) if id_m else ""
            if not vid or vid in seen:
                continue
            seen.add(vid)

            tm = _TITLE_ATTR_RE.search(start_tag)
            raw_title = tm.group(1) if tm else ""
            if not raw_title:
                am = _ALT_ATTR_RE.search(inner_html)
                raw_title = am.group(1) if am else ""
            clean_title = clean_label(raw_title) or vid

            pic = ""
            im = _IMG_TAG_RE.search(inner_html)
            if im:
                pic = self._pick_img_from_tag(im.group(0))

            dur = ""
            dm = _DUR_RE.search(inner_html)
            if dm:
                dur = _TAG_STRIP_RE.sub('', dm.group(1)).strip()

            cards.append({
                "vod_id": href,
                "vod_name": clean_title,
                "vod_pic": pic,
                "vod_remarks": format_remarks(dur),
                "style": {"type": "rect", "ratio": 1.78}
            })
        return cards

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page_num = max(1, int(pg))
        except Exception:
            page_num = 1

        cat_id = str(tid).strip()
        cat_url = "%s/index.php/vod/type/id/%s/page/%s.html" % (
            self.siteUrl, cat_id, page_num
        )
        cards = self._get_cards(cat_url)

        has_more = len(cards) >= 12

        if has_more:
            next_url = "%s/index.php/vod/type/id/%s/page/%s.html" % (
                self.siteUrl, cat_id, page_num + 1
            )
            self._prefetch_list_async(next_url, referer=self.siteUrl + "/")

        page_count = int(page_num + 1) if has_more else int(page_num)
        total_items = (
            int(page_num * len(cards) + 100)
            if has_more else int(page_num * len(cards))
        )

        return {
            "list": cards,
            "page": int(page_num),
            "pagecount": page_count,
            "limit": 20,
            "total": total_items
        }

    # ==================== 详情 ====================
    def _extract_cover(self, html):
        for pat in (
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)',
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
        ):
            m = re.search(pat, html, re.I)
            if m:
                pic = self._fix_pic(m.group(1))
                if pic:
                    return pic

        for pat in (
            r'<img[^>]+class=["\'][^"\']*'
            r'(?:vod_pic|lazyload|poster|pic)[^"\']*["\'][^>]*>',
            r'<img[^>]+>',
        ):
            count = 0
            for m in re.finditer(pat, html, re.I):
                pic = self._pick_img_from_tag(m.group(0))
                if pic:
                    return pic
                count += 1
                if count >= 30:
                    break
        return ""

    def _extract_intro(self, html):
        for pat in (
            r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']*)',
            r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+name=["\']description["\']',
            r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\']([^"\']*)',
            r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+property=["\']og:description["\']',
        ):
            m = re.search(pat, html, re.I)
            if m:
                txt = m.group(1).replace('&nbsp;', ' ')
                txt = _WS_RE.sub(' ', txt).strip()
                if txt and len(txt) >= 8:
                    return txt

        candidates = []
        patterns = (
            r'<div[^>]+class=["\'][^"\']*'
            r'(?:vod_content|content|desc|introduction|detail-content|'
            r'video-info-content|play_desc)'
            r'[^"\']*["\'][^>]*>([\s\S]*?)</div>',
            r'<p[^>]+class=["\'][^"\']*'
            r'(?:desc|introduction|content)[^"\']*["\'][^>]*>([\s\S]*?)</p>',
        )
        for pat in patterns:
            for m in re.finditer(pat, html, re.I):
                txt = m.group(1)
                txt = _TAG_STRIP_RE.sub(' ', txt)
                txt = txt.replace('&nbsp;', ' ')
                txt = _WS_RE.sub(' ', txt).strip()
                if txt and txt not in candidates:
                    candidates.append(txt)

        for c in candidates:
            if len(c) >= 8:
                return c
        return candidates[0] if candidates else ""

    def _find_play_links(self, html):
        """线性扫描提取播放链接，避免大页面回溯。"""
        links = []
        if not html:
            return links
        seen_paths = set()
        pos = 0
        html_len = len(html)

        while pos < html_len and len(links) < 200:
            m = _A_TAG_RE.search(html, pos)
            if not m:
                break
            start_tag = m.group(0)
            tag_end = m.end()
            pos = tag_end

            hm = _HREF_ATTR_RE.search(start_tag)
            if not hm:
                continue
            href = hm.group(1)
            if "/vod/play/" not in href:
                continue
            if not _PLAY_HREF_RE.search(href):
                continue

            close = html.find("</a>", tag_end)
            if close < 0:
                break
            if close - tag_end > 5000:
                pos = close + 4
                continue

            inner_html = html[tag_end:close]
            pos = close + 4

            if href in seen_paths:
                continue
            seen_paths.add(href)

            tm = _TITLE_ATTR_RE.search(start_tag)
            if not tm:
                tm = _TITLE_ATTR_RE.search(inner_html)
            title = clean_label(tm.group(1)) if tm else ""
            links.append((href, title))
        return links

    def detailContent(self, ids):
        raw_id = ids[0] if isinstance(ids, (list, tuple)) else str(ids)
        target_path = str(raw_id).strip()
        detail_url = self._abs_url(target_path)

        detail_key = self._make_cache_key(detail_url, None)
        cached_vod = self._detail_cache.get(detail_key)
        if cached_vod is not None:
            return {"list": [dict(cached_vod)]}

        res = self._fetch(detail_url, referer=self.siteUrl + "/")
        html = res.get("text", "")

        t_m = _TITLE_TAG_RE.search(html)
        full_title = t_m.group(1).split("-")[0].strip() if t_m else "正片"
        clean_title = clean_label(full_title) or "正片"

        is_play_path = "/vod/play/" in target_path
        play_links = self._find_play_links(html)

        episodes = []
        used_paths = set()
        prefetched_urls = set()

        if is_play_path:
            episodes.append("正片$%s@@@%s" % (
                target_path, quote(clean_title)
            ))
            used_paths.add(target_path)
            try:
                pre_stream, _np = self._extract_play_stream(html, target_path)
                if pre_stream.startswith("http"):
                    self._play_cache.set(self._norm_url(detail_url), pre_stream)
                    prefetched_urls.add(detail_url)
            except Exception:
                pass

        idx = 1
        for p, title in play_links:
            if p in used_paths:
                continue
            used_paths.add(p)
            label = title or ("第%02d集" % idx)
            if len(label) > 20:
                label = label[:20]
            episodes.append("%02d·%s$%s@@@%s" % (
                idx, label, p, quote(title or label)
            ))
            idx += 1
            if idx > 29:
                break

        if not episodes:
            episodes.append("正片$%s@@@%s" % (
                target_path, quote(clean_title)
            ))

        intro = self._extract_intro(html)
        if not intro:
            intro = "暂无简介"

        pic = self._extract_cover(html)

        vod = {
            "vod_id": target_path,
            "vod_name": clean_title,
            "vod_pic": pic,
            "vod_actor": "",
            "vod_director": "",
            "vod_remarks": format_remarks("共%s集" % len(episodes)),
            "vod_content": intro,
            "vod_play_from": WEBSITE_NAME + "专线",
            "vod_play_url": "#".join(episodes)
        }
        self._detail_cache.set(detail_key, vod)

        if play_links:
            self._prefetch_lines_async(
                play_links, referer=self.siteUrl + "/",
                skip_urls=prefetched_urls
            )

        return {"list": [dict(vod)]}

    # ==================== 播放解析 ====================
    def _get_player_config(self, html):
        idx = html.find("player_aaaa")
        if idx < 0:
            return {}
        start = html.find("{", idx)
        if start < 0:
            return {}

        depth = 0
        end = -1
        limit = min(len(html), start + 200000)
        in_str = False
        esc = False
        for i in range(start, limit):
            c = html[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
                continue
            if c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break

        if end > 0:
            try:
                return json.loads(html[start:end])
            except Exception:
                pass

        segment = html[start:start + 4000] if end < 0 else html[start:end]
        cfg = {}
        for k in ("url", "encrypt", "from", "flag", "url_next"):
            km = re.search(
                r'"%s"\s*:\s*"?([^",}]*)"?' % k, segment
            )
            if km:
                cfg[k] = km.group(1)
        return cfg

    def _extract_play_stream(self, html, target_path=""):
        play_stream = ""
        cfg = self._get_player_config(html)
        if cfg:
            play_stream = str(cfg.get("url") or "").strip()
            try:
                enc = int(cfg.get("encrypt") or 0)
            except Exception:
                enc = 0
            if enc == 1 and play_stream:
                play_stream = self._decrypt_mac_url(play_stream)

        if not play_stream:
            m = re.search(
                r'[\'"](https?://[^\'"\s<>]+\.m3u8[^\'"\s<>]*)[\'"]',
                html, re.I
            )
            if m:
                play_stream = m.group(1).strip()

        play_stream = self._clean_m3u8_url(play_stream)

        next_path = ""
        if not play_stream.startswith("http"):
            next_play = re.search(
                r'href=["\']('
                r'[^"\']*?/vod/play/id/\d+/sid/\d+/nid/\d+\.html[^"\']*'
                r')["\']',
                html, re.I
            )
            if next_play and next_play.group(1) != target_path:
                next_path = next_play.group(1)

        return play_stream, next_path

    def _build_player_result(self, play_stream, desc_title=""):
        result = {
            "parse": 0,
            "playUrl": "",
            "url": play_stream,
            "header": {
                "User-Agent": self._ua,
                "Referer": self.siteUrl + "/",
                "Origin": self.siteUrl
            }
        }
        if desc_title:
            result["desc"] = desc_title
        return result

    def playerContent(self, flag, id, vipFlags, _depth=0):
        raw_val = str(id).strip()
        desc_title = ""
        if "@@@" in raw_val:
            target_path, raw_title = raw_val.split("@@@", 1)
            desc_title = unquote(raw_title)
        else:
            target_path = raw_val

        target_url = self._abs_url(target_path)
        play_key = self._norm_url(target_url)

        cached_play = self._play_cache.get(play_key)
        if cached_play:
            return self._build_player_result(cached_play, desc_title)

        res = self._fetch(
            target_url,
            referer=self.siteUrl + "/",
            timeout=self._play_timeout,
            retries=self._play_retries
        )
        html = res.get("text", "")

        play_stream, next_path = self._extract_play_stream(html, target_path)

        if play_stream.startswith("http"):
            self._play_cache.set(play_key, play_stream)
            return self._build_player_result(play_stream, desc_title)

        if next_path and _depth < 1:
            return self.playerContent(flag, next_path, vipFlags, _depth + 1)

        result = {
            "parse": 1,
            "playUrl": "",
            "url": target_url,
            "header": {
                "User-Agent": self._ua,
                "Referer": self.siteUrl + "/"
            }
        }
        if desc_title:
            result["desc"] = desc_title
        return result

    # ==================== 搜索 ====================
    def searchContent(self, key, quick, pg="1"):
        try:
            page_num = max(1, int(pg))
        except Exception:
            page_num = 1

        keyword = str(key or "").strip()
        search_url = "%s/index.php/vod/search/page/%s/wd/%s.html" % (
            self.siteUrl, page_num, quote(keyword)
        )
        cards = self._get_cards(search_url)

        has_more = len(cards) >= 12

        if has_more:
            next_url = "%s/index.php/vod/search/page/%s/wd/%s.html" % (
                self.siteUrl, page_num + 1, quote(keyword)
            )
            self._prefetch_list_async(next_url, referer=self.siteUrl + "/")

        page_count = int(page_num + 1) if has_more else int(page_num)
        total_items = (
            int(page_num * len(cards) + 100)
            if has_more else int(page_num * len(cards))
        )

        return {
            "list": cards,
            "page": int(page_num),
            "pagecount": page_count,
            "limit": 20,
            "total": total_items
        }

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self):
        return ""

    def localProxy(self, params):
        return [404, "text/plain; charset=utf-8", "Proxy not configured"]