# -*- coding: utf-8 -*-

# ==================== 网址配置（统一置顶） ====================
NAME = "玉羞园"
DEFAULT_HOST = "https://www.yxy786.icu"
FALLBACK_HOST = "https://n-20261029.yxy786.icu"
# ==========================================================

import re
import json
import gzip
import zlib
import ssl
import time
import urllib.request
import urllib.parse
from urllib.parse import quote, unquote

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def getName(self): return ""
        def init(self, extend=""): pass
        def getCache(self, key): return None
        def setCache(self, key, value): return "fail"
        def delCache(self, key): return "fail"

CATS = [
    ("12", "肛交", "Anal-12"),
    ("13", "少女", "Teen-13"),
    ("14", "美臀", "Ass-14"),
    ("15", "口交", "Blowjob-15"),
    ("16", "拉丁裔", "Latina-16"),
    ("18", "射顏", "Cumshot-18"),
    ("19", "辣媽", "Milf-19"),
    ("20", "金髮", "Blonde-20"),
    ("22", "塗油", "Oiled-22"),
    ("23", "巨乳", "Big_Tits-23"),
    ("24", "巨臀", "Big_Ass-24"),
    ("25", "褐发", "Brunette-25"),
    ("26", "女同", "Lesbian-26"),
    ("27", "異族", "Interracial-27"),
    ("28", "絲襪", "Stockings-28"),
    ("30", "黑人", "Black_Woman-30"),
    ("31", "紅髮", "Redhead-31"),
    ("32", "亞洲的", "Asian_Woman-32"),
    ("33", "自慰", "Solo_and_Masturbation-33"),
    ("34", "巨屌", "Big_Cock-34"),
    ("38", "成熟", "Mature-38"),
    ("40", "中出", "Creampie-40"),
    ("51", "胖女", "bbw-51"),
    ("56", "喷出", "Squirting-56"),
    ("58", "摄像頭", "Cam_Porn-58"),
    ("62", "雙性戀", "Bi_Sexual-62"),
    ("65", "业余", "Amateur-65"),
    ("69", "羣交", "Gangbang-69"),
    ("81", "家庭乱搞", "Fucked_Up_Family-81"),
    ("83", "性感内衣", "Lingerie-83"),
    ("89", "印度的", "Indian-89"),
    ("159", "阿拉伯", "Arab-159"),
    ("165", "拳交", "Fisting-165"),
    ("167", "裂开", "Gapes-167"),
    ("229", "ASMR", "ASMR-229"),
    ("235", "调教", "Femdom-235"),
    ("237", "出轨背叛/火辣妻子", "Cuckold-237"),
    ("239", "AI（人工智能）", "AI-239")
]
CAT_MAP = dict((t, s) for t, _n, s in CATS)

SORTS = [("", "相关度"), ("uploaddate", "最新"), ("rating", "评分"),
         ("length", "时长"), ("views", "播放量")]
DATES = [("", "全部时间"), ("today", "最近3天"), ("week", "本周"),
         ("month", "本月"), ("3month", "近3月"), ("6month", "近半年")]
DURS = [("", "全部时长"), ("1-3min", "1-3分钟"), ("3-10min", "3-10分钟"),
        ("10-20min", "10-20分钟"), ("20min_more", "20分钟以上")]
QUALS = [("", "全部画质"), ("hd", "720P+"), ("1080P", "1080P+")]

FILTER_GROUPS = [
    {"key": "s", "name": "排序", "value": [{"n": n, "v": v} for v, n in SORTS]},
    {"key": "m", "name": "时间", "value": [{"n": n, "v": v} for v, n in DATES]},
    {"key": "d", "name": "时长", "value": [{"n": n, "v": v} for v, n in DURS]},
    {"key": "q", "name": "画质", "value": [{"n": n, "v": v} for v, n in QUALS]}
]

_ALLOWED = {
    "s": set(v for v, _n in SORTS if v),
    "m": set(v for v, _n in DATES if v),
    "d": set(v for v, _n in DURS if v),
    "q": set(v for v, _n in QUALS if v)
}
_FLT_ORDER = ("s", "m", "d", "q")

_CARD_HEAD = re.compile(r'<div\s+id="video_[^"]*"', re.I)
_CARD_A = re.compile(r'<a\s+href="(/video\.[^"]+)"', re.I)
_CARD_T1 = re.compile(r'<p\s+class="title">\s*<a[^>]*?title="([^"]*)"', re.I | re.S)
_CARD_T2 = re.compile(r'<p\s+class="title">\s*<a[^>]*?>([^<]*)', re.I | re.S)
_CARD_PIC = re.compile(r'data-src="([^"]+)"', re.I)
_CARD_PIC2 = re.compile(r'data-mzl="([^"]+)"', re.I)
_CARD_DUR = re.compile(r'<span\s+class="duration">\s*([^<]*?)\s*</span>', re.I)
_CARD_MARK = re.compile(r'<span\s+class="video-(?:hd|sd)-mark">\s*([^<]*?)\s*</span>', re.I)
_LAST_PAGE = re.compile(r'href="([^"]*)"\s+class="last-page"[^>]*>\s*(\d+)\s*<', re.I)

def format_remarks(brand=None, meta=""):
    brand = brand or NAME
    clean_meta = str(meta or "").strip()
    clean_meta = re.sub(r"[\r\n\t]+", " ", clean_meta).strip()
    if clean_meta:
        return "%s | %s" % (brand, clean_meta)
    return brand

def _clean(t):
    if not t:
        return ""
    t = re.sub(r"<[^>]+>", "", t)
    t = (t.replace("&amp;", "&").replace("&quot;", '"').replace("&#039;", "'")
         .replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">")
         .replace("&nbsp;", " "))
    return re.sub(r"\s+", " ", t).strip()

def _u8(u):
    if not u:
        return u
    try:
        u.encode("ascii")
        return u
    except Exception:
        p = urllib.parse.urlsplit(u)
        q = urllib.parse.quote(p.query, safe="=&%")
        return urllib.parse.urlunsplit((p.scheme, p.netloc,
                                        urllib.parse.quote(p.path, safe="/%"),
                                        q, p.fragment))

class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.siteName = NAME
        self.siteUrl = DEFAULT_HOST
        self._ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        self.options = {}
        # 为兼容部分站点异常证书，关闭证书校验（非恶意行为）
        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE

    def init(self, extend=""):
        if isinstance(extend, dict):
            self.options = extend
        elif isinstance(extend, str) and extend.strip():
            try:
                self.options = json.loads(extend)
            except Exception:
                self.options = {}
        s = str(self.options.get("site") or self.options.get("host") or "").strip()
        if s:
            if not s.startswith("http"):
                s = "https://" + s
            self.siteUrl = s.rstrip("/")
        return True

    def getName(self):
        return self.siteName

    def isVideoFormat(self, url):
        return any(k in (url or "").lower() for k in (".m3u8", ".mp4", ".flv", "format=.m3u8"))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        self.options = {}

    def _fetch(self, url, referer=None):
        if not url:
            return ""
        if url.startswith("//"):
            url = "https:" + url
        elif url.startswith("/"):
            url = self.siteUrl + url

        url = _u8(url)
        headers = {
            "User-Agent": self._ua,
            "Referer": referer if referer else (self.siteUrl + "/"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive"
        }

        for attempt in range(2):
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=6, context=self.ctx) as resp:
                    raw = resp.read()
                    enc = (resp.headers.get("Content-Encoding") or "").lower()
                    if raw.startswith(b"\x1f\x8b") or enc == "gzip":
                        raw = gzip.decompress(raw)
                    elif enc == "deflate":
                        try:
                            raw = zlib.decompress(raw)
                        except Exception:
                            raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    return raw.decode("utf-8", "ignore")
            except Exception:
                if attempt == 0:
                    time.sleep(0.3)
                    continue
                return ""
        return ""

    def homeContent(self, filter):
        classes = [{"type_id": t, "type_name": n} for t, n, _s in CATS]
        result = {"class": classes}
        if filter:
            result["filters"] = {c["type_id"]: FILTER_GROUPS for c in classes}
        return result

    def homeVideoContent(self):
        return {"list": []}

    def _items(self, html):
        out = []
        seen = set()
        if not html:
            return out
        pos = [m.start() for m in _CARD_HEAD.finditer(html)]
        for i, st in enumerate(pos):
            ed = pos[i + 1] if i + 1 < len(pos) else st + 3500
            seg = html[st:ed]
            m = _CARD_A.search(seg)
            if not m:
                continue
            href = m.group(1)
            if href in seen:
                continue
            seen.add(href)

            t = _CARD_T1.search(seg) or _CARD_T2.search(seg)
            title = _clean(t.group(1)) if t else ""
            title = re.sub(r"\s*\d+\s*min\s*$", "", title).strip()
            if not title:
                title = href.rsplit("/", 1)[-1].replace("_", " ")

            p = _CARD_PIC.search(seg) or _CARD_PIC2.search(seg)
            pic = p.group(1) if p else ""
            if pic and ("blank.gif" in pic or "lightbox" in pic):
                p2 = _CARD_PIC2.search(seg)
                pic = p2.group(1) if p2 else ""

            d = _CARD_DUR.search(seg)
            dur = _clean(d.group(1)) if d else ""
            q = _CARD_MARK.search(seg)
            mark = _clean(q.group(1)) if q else ""
            meta_txt = mark or dur or "HD"

            out.append({
                "vod_id": href,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": format_remarks(NAME, meta_txt),
                "style": {"type": "rect", "ratio": 1.78}
            })
        return out

    def _page_count(self, html, pg):
        if not html:
            return max(pg, 1)
        m = _LAST_PAGE.search(html)
        if m:
            try:
                return max(1, int(m.group(2)))
            except Exception:
                pass
        nums = []
        for mm in re.finditer(r'[?&]p=(\d+)', html):
            try:
                nums.append(int(mm.group(1)) + 1)
            except Exception:
                pass
        if nums:
            return max(max(nums), pg)
        return pg

    def _cat_url(self, tid, pg=1, fl=None):
        slug = CAT_MAP.get(str(tid))
        if not slug:
            slug = str(tid)
            if not re.search(r"-\d+$", slug):
                return ""
        parts = []
        fl = fl or {}
        for k in _FLT_ORDER:
            v = fl.get(k)
            if v:
                parts.append("%s:%s" % (k, v))
        path = "/c/"
        if parts:
            path += "/".join(parts) + "/"
        path += slug
        try:
            p = max(1, int(pg or 1))
        except Exception:
            p = 1
        if p > 1:
            path += "/%d" % (p - 1)
        return self.siteUrl + path

    def _flt(self, extend):
        out = {}
        if isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                extend = json.loads(extend)
            except Exception:
                extend = None
        if isinstance(extend, dict):
            for k in _FLT_ORDER:
                v = str(extend.get(k) or "").strip()
                if v and v in _ALLOWED[k]:
                    out[k] = v
        return out

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1

        fl = self._flt(extend)
        url = self._cat_url(tid, page, fl)
        if not url:
            return {"list": [], "page": page, "pagecount": 1, "limit": 27, "total": 0}

        html = self._fetch(url)
        if not html:
            alt_url = url.replace(self.siteUrl, FALLBACK_HOST)
            html = self._fetch(alt_url)

        items = self._items(html)
        if not items:
            return {"list": [], "page": page, "pagecount": 1, "limit": 27, "total": 0}

        pagecount = self._page_count(html, page)
        total_cnt = int(page * len(items) + 100) if pagecount > page else len(items)

        return {
            "list": items,
            "page": page,
            "pagecount": pagecount,
            "limit": len(items),
            "total": total_cnt
        }

    def _dur_min(self, s):
        if not s:
            return ""
        m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", str(s))
        if not m:
            return ""
        try:
            sec = int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)
        except Exception:
            return ""
        if sec <= 0:
            return ""
        return "%d分钟" % max(1, int(round(sec / 60.0)))

    def _ld(self, html):
        info = {}
        for m in re.finditer(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I):
            raw = m.group(1).strip()
            try:
                o = json.loads(raw)
            except Exception:
                continue
            if isinstance(o, list):
                for it in o:
                    if isinstance(it, dict) and it.get("name"):
                        o = it
                        break
            if isinstance(o, dict) and o.get("name"):
                info = o
                break
        return info

    def _extract_play_streams(self, html):
        streams = {}
        if not html:
            return streams

        m_hls = re.search(r"setVideoHLS\s*\(\s*['\"]([^'\"]+)['\"]", html)
        if m_hls:
            streams["hls"] = m_hls.group(1).replace("\\/", "/")

        m_mp4 = re.search(r"setVideoUrlHigh\s*\(\s*['\"]([^'\"]+)['\"]", html)
        if not m_mp4:
            m_mp4 = re.search(r"setVideoUrlLow\s*\(\s*['\"]([^'\"]+)['\"]", html)
        if m_mp4:
            streams["mp4"] = m_mp4.group(1).replace("\\/", "/")

        if "mp4" not in streams:
            m_ld = re.search(r'"contentUrl"\s*:\s*"([^"]+)"', html)
            if m_ld:
                streams["mp4"] = m_ld.group(1).replace("\\/", "/")

        if not streams:
            all_m3u8 = re.findall(r'["\'](https?://[^"\']+\.m3u8[^"\']*)["\']', html)
            if all_m3u8:
                streams["hls"] = all_m3u8[0].replace("\\/", "/")
            all_mp4 = re.findall(r'["\'](https?://[^"\']+\.mp4[^"\']*)["\']', html)
            if all_mp4:
                streams["mp4"] = all_mp4[0].replace("\\/", "/")

        return streams

    def _extract_desc(self, html, info):
        desc = _clean(info.get("description") or "")
        if desc:
            return desc
        for pat in (r'property="og:description"\s+content="([^"]*)"',
                    r'name="description"\s+content="([^"]*)"',
                    r'property="description"\s+content="([^"]*)"'):
            m = re.search(pat, html or "", re.I)
            if m:
                d = _clean(m.group(1))
                if d:
                    return d
        return ""

    def detailContent(self, ids):
        raw = str(ids[0] if isinstance(ids, (list, tuple)) and ids else ids or "").strip()
        if not raw:
            return {"list": []}

        target_url = raw if raw.startswith("http") else (self.siteUrl + "/" + raw.lstrip("/"))
        html = self._fetch(target_url)

        title = ""
        pic = ""
        desc = ""
        dur = ""

        if html:
            info = self._ld(html)
            title = _clean(info.get("name") or "")
            if not title:
                m_t = re.search(r'property="og:title"\s+content="([^"]*)"', html)
                title = _clean(m_t.group(1)) if m_t else ""

            desc = self._extract_desc(html, info)

            thu = info.get("thumbnailUrl")
            if isinstance(thu, (list, tuple)) and thu:
                pic = str(thu[0])
            elif isinstance(thu, str):
                pic = thu
            if not pic:
                m_p = re.search(r'property="og:image"\s+content="([^"]*)"', html)
                pic = m_p.group(1) if m_p else ""

            dur = self._dur_min(info.get("duration"))

        if not title:
            title = raw.rsplit("/", 1)[-1].replace("_", " ")

        streams = self._extract_play_streams(html)
        from_list = []
        url_list = []

        if streams.get("hls"):
            clean_stream_hls = streams["hls"].replace("$", "").replace("#", "")
            from_list.append("%s专线·极速HLS" % NAME)
            url_list.append("正片$%s@@@%s" % (clean_stream_hls, quote(target_url)))

        if streams.get("mp4"):
            clean_stream_mp4 = streams["mp4"].replace("$", "").replace("#", "")
            from_list.append("%s备用·超清MP4" % NAME)
            url_list.append("正片$%s@@@%s" % (clean_stream_mp4, quote(target_url)))

        if not from_list:
            from_list.append("%s专线" % NAME)
            url_list.append("正片$%s@@@%s" % (target_url, quote(target_url)))

        # 修复影视介绍 / 剧情 / 简介：优先使用站点真实描述，否则回退至基于标题的简介
        if desc:
            content_desc = desc
        else:
            content_desc = "《%s》影片介绍与剧情简介。" % title

        vod = {
            "vod_id": raw,
            "vod_name": title,
            "vod_pic": pic,
            "vod_bg": pic,
            "vod_background": pic,
            "vod_banner": pic,
            "vod_actor": "",
            "vod_director": "",
            "vod_remarks": format_remarks(NAME, dur if dur else "超清"),
            "vod_content": content_desc,
            "vod_play_from": "$$$".join(from_list),
            "vod_play_url": "$$$".join(url_list)
        }
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags):
        raw_val = str(id or "").strip()
        stream_url = raw_val
        page_ref = self.siteUrl + "/"

        if "@@@" in raw_val:
            parts = raw_val.split("@@@", 1)
            stream_url = parts[0].strip()
            page_ref = unquote(parts[1].strip())

        if not stream_url.startswith("http") or ("/video." in stream_url and ".m3u8" not in stream_url and ".mp4" not in stream_url):
            html = self._fetch(stream_url if stream_url.startswith("http") else (self.siteUrl + "/" + stream_url.lstrip("/")))
            streams = self._extract_play_streams(html)
            fresh = streams.get("hls") or streams.get("mp4")
            if fresh:
                stream_url = fresh

        if ".m3u8" in stream_url.lower() and ".m3u8" not in stream_url.lower().split("?")[0]:
            pass
        elif ".m3u8" not in stream_url.lower() and ".mp4" not in stream_url.lower():
            sep = "&" if "?" in stream_url else "?"
            stream_url = stream_url + sep + "format=.m3u8"

        headers = {
            "User-Agent": self._ua,
            "Referer": page_ref,
            "Origin": self.siteUrl
        }

        return {
            "parse": 0,
            "playUrl": "",
            "url": stream_url,
            "header": headers
        }

    def searchContent(self, key, quick, pg="1"):
        kw = str(key or "").strip()
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 27, "total": 0}

        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1

        url = "%s/?k=%s" % (self.siteUrl, quote(kw))
        if page > 1:
            url += "&p=%d" % (page - 1)

        html = self._fetch(url)
        items = self._items(html)
        pagecount = self._page_count(html, page)
        total_cnt = int(page * len(items) + 50) if items else 0

        return {
            "list": items,
            "page": page,
            "pagecount": pagecount,
            "limit": len(items) or 27,
            "total": total_cnt
        }

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self):
        return ""

    def localProxy(self, params):
        return [404, "text/plain; charset=utf-8", "Proxy not configured"]