# -*- coding: utf-8 -*-
import gzip
import json
import re
import sys
import threading
import time
import zlib

try:
    from urllib.parse import quote as _quote_py
    from urllib.parse import quote_plus as _quote_plus_py
    from urllib.parse import urljoin as _urljoin
    from urllib.request import Request as _Request
    from urllib.request import urlopen as _urlopen
    from urllib.error import HTTPError as _HTTPError
except ImportError:
    from urllib import quote as _quote_py
    from urllib import quote_plus as _quote_plus_py
    from urlparse import urljoin as _urljoin
    from urllib2 import Request as _Request
    from urllib2 import urlopen as _urlopen
    from urllib2 import HTTPError as _HTTPError

try:
    import html as _html_mod
except ImportError:
    _html_mod = None

try:
    from io import BytesIO as _BytesIO
except ImportError:
    from StringIO import StringIO as _BytesIO

try:
    from urllib.parse import unquote as _unquote
except ImportError:
    from urllib import unquote as _unquote

if sys.version_info[0] >= 3:
    _STR = str
else:
    _STR = basestring

try:
    from base.spider import Spider
except Exception:
    class Spider(object):
        def getName(self):
            return u""
        def init(self, extend=""):
            return True
        def getCache(self, key):
            return None
        def setCache(self, key, value):
            return "fail"
        def delCache(self, key):
            return "fail"
        def getProxyUrl(self):
            return ""
        def log(self, msg):
            pass


HOST = "https://www.xvideos67.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/107.0.0.0 Safari/537.36"
TIMEOUT = 12
CAT_NAMES = {
    "/c/AI-239": u"AI", "/c/Amateur-65": u"业余", "/c/Anal-12": u"肛交",
    "/c/Arab-159": u"阿拉伯", "/c/Asian_Woman-32": u"亚洲", "/c/ASMR-229": u"ASMR",
    "/c/Ass-14": u"臀部", "/c/bbw-51": u"丰满", "/c/Bi_Sexual-62": u"双性",
    "/c/Big_Ass-24": u"大臀", "/c/Big_Cock-34": u"大屌", "/c/Big_Tits-23": u"大胸",
    "/c/Black_Woman-30": u"黑人", "/c/Blonde-20": u"金发", "/c/Blowjob-15": u"口交",
    "/c/Brunette-25": u"深发", "/c/Cam_Porn-58": u"摄像头", "/c/Creampie-40": u"内射",
    "/c/Cuckold-237": u"绿帽", "/c/Cumshot-18": u"颜射", "/c/Femdom-235": u"女主",
    "/c/Fisting-165": u"拳交", "/c/Fucked_Up_Family-81": u"家庭",
    "/c/Gangbang-69": u"轮奸", "/c/Gapes-167": u"扩张", "/c/Indian-89": u"印度",
    "/c/Interracial-27": u"跨种族", "/c/Latina-16": u"拉丁", "/c/Lesbian-26": u"女同",
    "/c/Lingerie-83": u"内衣", "/c/Mature-38": u"熟女", "/c/Milf-19": u"辣妈",
    "/c/Oiled-22": u"油亮", "/c/Redhead-31": u"红发",
    "/c/Solo_and_Masturbation-33": u"独自", "/c/Squirting-56": u"潮吹",
    "/c/Stockings-28": u"丝袜", "/c/Teen-13": u"青年",
}
STATIC_CATS = [{"type_id": k, "type_name": v} for k, v in [
    ("/c/AI-239", u"AI"), ("/c/Amateur-65", u"业余"), ("/c/Anal-12", u"肛交"),
    ("/c/Arab-159", u"阿拉伯"), ("/c/Asian_Woman-32", u"亚洲"), ("/c/ASMR-229", u"ASMR"),
    ("/c/Ass-14", u"臀部"), ("/c/bbw-51", u"丰满"), ("/c/Bi_Sexual-62", u"双性"),
    ("/c/Big_Ass-24", u"大臀"), ("/c/Big_Cock-34", u"大屌"), ("/c/Big_Tits-23", u"大胸"),
    ("/c/Black_Woman-30", u"黑人"), ("/c/Blonde-20", u"金发"), ("/c/Blowjob-15", u"口交"),
    ("/c/Brunette-25", u"深发"), ("/c/Cam_Porn-58", u"摄像头"), ("/c/Creampie-40", u"内射"),
    ("/c/Cuckold-237", u"绿帽"), ("/c/Cumshot-18", u"颜射"), ("/c/Femdom-235", u"女主"),
    ("/c/Fisting-165", u"拳交"), ("/c/Fucked_Up_Family-81", u"家庭"),
    ("/c/Gangbang-69", u"轮奸"), ("/c/Gapes-167", u"扩张"), ("/c/Indian-89", u"印度"),
    ("/c/Interracial-27", u"跨种族"), ("/c/Latina-16", u"拉丁"), ("/c/Lesbian-26", u"女同"),
    ("/c/Lingerie-83", u"内衣"), ("/c/Mature-38", u"熟女"), ("/c/Milf-19", u"辣妈"),
    ("/c/Oiled-22", u"油亮"), ("/c/Redhead-31", u"红发"),
    ("/c/Solo_and_Masturbation-33", u"独自"), ("/c/Squirting-56", u"潮吹"),
    ("/c/Stockings-28", u"丝袜"), ("/c/Teen-13", u"青年"),
]]
EXTRA_CATS = [
    {"type_id": "k:jav", "type_name": u"日本"},
    {"type_id": "k:wife", "type_name": u"人妻"},
    {"type_id": "k:chinese", "type_name": u"国产"},
    {"type_id": "k:retro", "type_name": u"复古"},
]
_CARD_RE = re.compile(
    u'<div class="thumb"><a href="(/video\\.[^"]+)"[^>]*>'
    u'<img[^>]*?\\sdata-src="([^"]+)"[^>]*>'
    u'.*?<p class="title"><a[^>]*?title="([^"]*)"[^>]*>'
    u'(.*?)<span class="duration">([^<]*)</span>',
    re.S)
_NAV_RE = re.compile(u'href="(/c/[^"]+)"[^>]*>([^<]{1,40})<')
_TAG_RE = re.compile(u'<a href="/tags/([^"]+)"[^>]*>([^<]{1,40})</a>')
_UPLOADER_RE = re.compile(u'<span class="name">([^<]{1,60})</span>')
_LD_RE = re.compile(u'<script type="application/ld\\+json">(.*?)</script>', re.S)
_HLS_RE = re.compile(u"setVideoHLS\\('([^']+)'")
_HIGHS_RE = re.compile(u"setVideoUrlHigh\\('([^']+)'")


def _txt(v):
    if v is None:
        return u""
    if isinstance(v, (list, tuple, dict)):
        return u""
    if isinstance(v, _STR):
        if sys.version_info[0] < 3:
            try:
                return unicode(v)
            except Exception:
                try:
                    return v.decode("utf-8", "ignore")
                except Exception:
                    return u""
        return v
    if isinstance(v, bytes):
        try:
            return v.decode("utf-8")
        except Exception:
            return v.decode("utf-8", "ignore")
    try:
        return unicode(v)
    except Exception:
        return str(v)


def _tolist(v):
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        out = []
        for x in v:
            if isinstance(x, bytes):
                out.append(x.decode("utf-8", "ignore"))
            else:
                out.append(_txt(x))
        return out
    return [_txt(v)]


def _quote(s):
    b = _txt(s).encode("utf-8")
    return _quote_py(b, safe=b"")


def _quote_plus(s):
    b = _txt(s).encode("utf-8")
    return _quote_plus_py(b)


def _html_unescape(s):
    s = _txt(s)
    if not s:
        return s
    if _html_mod is not None:
        try:
            return _html_mod.unescape(s)
        except Exception:
            pass
    try:
        from HTMLParser import HTMLParser as _HP
        return _HP().unescape(s)
    except Exception:
        pass
    try:
        import htmlentitydefs as _defs
        def _rep(m):
            name = m.group(1)
            if name in _defs.name2codepoint:
                try:
                    return unichr(_defs.name2codepoint[name])
                except Exception:
                    return m.group(0)
            return m.group(0)
        s = re.sub(u"&([a-zA-Z]+);", _rep, s)
    except Exception:
        pass
    s = s.replace(u"&amp;", u"&").replace(u"&lt;", u"<").replace(u"&gt;", u">")
    s = s.replace(u"&quot;", u'"').replace(u"&#39;", u"'").replace(u"&#x27;", u"'")
    return s


def _strip_tags(s):
    s = re.sub(u"(?is)<(script|style)[^>]*>.*?</\\1>", u" ", _txt(s))
    s = re.sub(u"(?s)<[^>]+>", u" ", s)
    return re.sub(u"\\s+", u" ", _html_unescape(s)).strip()


def _gunzip(raw):
    if not raw or raw[:2] != b"\x1f\x8b":
        return raw
    try:
        return zlib.decompressobj(31).decompress(raw)
    except Exception:
        pass
    try:
        return gzip.GzipFile(fileobj=_BytesIO(raw)).read()
    except Exception:
        return raw


def _dec(raw):
    if isinstance(raw, _STR):
        return raw
    for enc in ("utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", "ignore")


def _fetch(url, timeout=TIMEOUT, tries=2):
    last = (u"", 0)
    for _ in range(max(1, tries)):
        box = {}
        def _run():
            try:
                req = _Request(url)
                req.add_header("User-Agent", UA)
                req.add_header("Referer", HOST + "/")
                req.add_header("Accept-Encoding", "gzip")
                resp = _urlopen(req, timeout=timeout)
                try:
                    raw = resp.read()
                except Exception as e:
                    raw = getattr(e, "partial", b"") or b""
                code = getattr(resp, "code", 200)
                try:
                    resp.close()
                except Exception:
                    pass
                box["raw"] = raw
                box["code"] = code
            except _HTTPError as e:
                try:
                    raw = e.read()
                except Exception:
                    raw = b""
                box["raw"] = raw
                box["code"] = getattr(e, "code", 0)
            except Exception as e:
                raw = getattr(e, "partial", None)
                if raw:
                    box["raw"] = raw
                    box["code"] = 200
                else:
                    box["raw"] = b""
                    box["code"] = 0
        th = threading.Thread(target=_run)
        try:
            th.setDaemon(True)
        except Exception:
            pass
        th.start()
        th.join(timeout + 2)
        if th.is_alive():
            last = (u"", 0)
            continue
        raw = box.get("raw", b"")
        code = box.get("code", 0)
        if code == 200 and raw:
            return _dec(_gunzip(raw)), code
        if code and code != 200:
            return _dec(_gunzip(raw)), code
        last = (_dec(_gunzip(raw)), code)
        time.sleep(0.5)
    return last


def _probe(url, timeout=8):
    box = {}
    def _run():
        try:
            req = _Request(url)
            req.add_header("User-Agent", UA)
            req.add_header("Referer", HOST + "/")
            req.add_header("Range", "bytes=0-2047")
            resp = _urlopen(req, timeout=timeout)
            try:
                raw = resp.read()
            except Exception as e:
                raw = getattr(e, "partial", b"") or b""
            box["raw"] = raw
            box["code"] = getattr(resp, "code", 200)
            try:
                resp.close()
            except Exception:
                pass
        except _HTTPError as e:
            try:
                raw = e.read()
            except Exception:
                raw = b""
            box["raw"] = raw
            box["code"] = getattr(e, "code", 0)
        except Exception:
            box["raw"] = b""
            box["code"] = 0
    th = threading.Thread(target=_run)
    try:
        th.setDaemon(True)
    except Exception:
        pass
    th.start()
    th.join(timeout + 2)
    if th.is_alive():
        return b"", 0
    return box.get("raw", b""), box.get("code", 0)


def _tag_link(name):
    name = _txt(name).strip()
    if not name:
        return u""
    return u'[a=cr:{"name":"' + name.replace(u'"', u"") + u'"/}]' + name + u"[/a]"


def _dur_text(pt):
    m = re.match(u"PT(?:(\\d+)H)?(?:(\\d+)M)?(?:(\\d+)S)?", _txt(pt))
    if not m:
        return u""
    h = int(m.group(1) or 0)
    mi = int(m.group(2) or 0)
    se = int(m.group(3) or 0)
    if h:
        return u"%d时%d分" % (h, mi)
    if mi:
        return u"%d分%d秒" % (mi, se)
    return u"%d秒" % se


def _parse_cards(html):
    cards = []
    seen = set()
    for m in _CARD_RE.finditer(html):
        href = m.group(1)
        if href in seen:
            continue
        seen.add(href)
        pic = _html_unescape(m.group(2))
        title = _html_unescape(m.group(3)).strip()
        if not title:
            title = _strip_tags(m.group(4))
        dur = _txt(m.group(5)).strip()
        cards.append({
            "vod_id": href,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": dur,
        })
    return cards


def _parse_pagecount(html, pat):
    nums = [int(x) for x in re.findall(pat, html.replace(u"&amp;", u"&"))]
    return max(nums) if nums else 0


def _parse_cats(html):
    cats = []
    seen = set()
    for m in _NAV_RE.finditer(html):
        tid = m.group(1)
        if tid in seen:
            continue
        seen.add(tid)
        name = CAT_NAMES.get(tid)
        if name is None:
            name = _html_unescape(m.group(2)).strip()
        cats.append({"type_id": tid, "type_name": name})
    return cats


def _proxy_base():
    try:
        from com.github.catvod import Proxy as _Proxy
        u = _Proxy.getUrl(True)
        if u:
            return _txt(u)
    except BaseException:
        pass
    try:
        import base.spider as _bs
        fn = getattr(_bs, "getProxyUrl", None)
        if callable(fn):
            u = fn()
            if u:
                return _txt(u)
    except BaseException:
        pass
    return "http://127.0.0.1:9978/proxy"


def _norm_proxy_base(u):
    u = _txt(u).strip().rstrip("/")
    if "/proxy" in u:
        u = u.split("/proxy")[0] + "/proxy"
    elif u:
        u = u + "/proxy"
    if not u:
        u = "http://127.0.0.1:9978/proxy"
    return u


def _img_url(u):
    return _txt(u)


def _proxy_img_url(u):
    base = _norm_proxy_base(_proxy_base())
    return base + "?do=img&url=" + _quote(u)


def _detail_url(vid):
    vid = _txt(vid).strip()
    if vid.startswith("http"):
        return vid
    if not vid.startswith("/"):
        vid = "/" + vid
    return HOST + vid


def _parse_detail(html):
    ld = {}
    m = _LD_RE.search(html)
    if m:
        try:
            ld = json.loads(_html_unescape(m.group(1)))
        except Exception:
            ld = {}
    hls = ""
    mh = _HLS_RE.search(html)
    if mh:
        hls = mh.group(1)
    mp4 = ld.get("contentUrl", "")
    if isinstance(mp4, (list, tuple)):
        mp4 = mp4[0] if mp4 else ""
    mp4 = _txt(mp4)
    if not mp4:
        mh2 = _HIGHS_RE.search(html)
        if mh2:
            mp4 = mh2.group(1)
    tags = []
    seen = set()
    for tm in _TAG_RE.finditer(html):
        nm = _html_unescape(tm.group(2)).strip()
        if nm and nm not in seen:
            seen.add(nm)
            tags.append(nm)
        if len(tags) >= 12:
            break
    up = ""
    um = _UPLOADER_RE.search(html)
    if um:
        up = _html_unescape(um.group(1)).strip()
    return ld, hls, mp4, tags, up


class Spider(Spider):
    def getName(self):
        return u"xvideos67"

    def init(self, extend=""):
        return True

    def isVideoFormat(self, url):
        return True

    def manualVideoCheck(self):
        return 0

    def homeContent(self, filter):
        html, code = _fetch(HOST + "/", tries=1)
        cats = _parse_cats(html) if html else []
        if len(cats) < 10:
            cats = [dict(c) for c in STATIC_CATS]
        cats = cats + [dict(c) for c in EXTRA_CATS]
        cards = _parse_cards(html) if html else []
        pc = _parse_pagecount(html, u'href="/new/(\\d+)"') if html else 0
        if pc <= 0:
            pc = 1
        return {
            "class": cats,
            "filters": {},
            "list": cards,
            "page": 1,
            "pagecount": pc,
            "limit": len(cards),
            "total": pc * len(cards) if cards else 0,
        }

    def homeVideoContent(self):
        html, code = _fetch(HOST + "/", tries=1)
        cards = _parse_cards(html) if html else []
        pc = _parse_pagecount(html, u'href="/new/(\\d+)"') if html else 0
        if pc <= 0:
            pc = 1
        return {
            "list": cards,
            "page": 1,
            "pagecount": pc,
            "limit": len(cards),
            "total": pc * len(cards) if cards else 0,
        }

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        tid = _txt(tid)
        if tid.startswith("k:"):
            kw = tid[2:]
            url = HOST + "/?k=" + _quote_plus(kw) + "&quality=hd&p=" + str(pg)
            pc_pat = u'[?&]p=(\\d+)'
        elif tid.startswith("/c/"):
            if pg <= 1:
                url = HOST + tid
            else:
                url = HOST + tid + "/" + str(pg - 1)
            slug = re.escape(tid)
            pc_pat = u'href="' + slug + u'/(\\d+)"'
        else:
            url = HOST + "/"
            pc_pat = u'href="/new/(\\d+)"'
        html, code = _fetch(url)
        cards = _parse_cards(html) if html else []
        pc = _parse_pagecount(html, pc_pat) if html else 0
        if pc <= 0:
            pc = pg + 1 if cards else pg
        return {
            "page": pg,
            "pagecount": pc,
            "limit": len(cards),
            "total": pc * len(cards) if cards else 0,
            "list": cards,
        }

    def detailContent(self, ids):
        vods = []
        for vid in _tolist(ids):
            url = _detail_url(vid)
            html, code = _fetch(url)
            if not html:
                vods.append({"vod_id": vid, "vod_name": u"", "vod_pic": u"",
                             "vod_play_from": u"", "vod_play_url": u""})
                continue
            ld, hls, mp4, tags, up = _parse_detail(html)
            name = _txt(ld.get("name", "")).strip()
            if not name:
                mm = re.search(u"<title>(.*?)</title>", html, re.S)
                if mm:
                    name = _strip_tags(mm.group(1)).replace(u" - XVIDEOS.COM", u"")
            pic = ld.get("thumbnailUrl", "")
            if isinstance(pic, (list, tuple)):
                pic = pic[0] if pic else ""
            pic = _txt(pic)
            if not pic:
                mm = re.search(u'og:image" content="([^"]+)"', html)
                if mm:
                    pic = mm.group(1)
            dur = _dur_text(ld.get("duration", ""))
            desc = _strip_tags(ld.get("description", ""))
            parts = []
            if up:
                parts.append(_tag_link(up))
            for t in tags:
                parts.append(_tag_link(t))
            content = u" ".join(parts)
            if desc:
                content = (content + u"\n" + desc) if content else desc
            lines = []
            urls = []
            if hls:
                lines.append(u"HLS")
                urls.append(u"HLS$" + vid)
            if mp4:
                lines.append(u"MP4")
                urls.append(u"MP4$" + vid)
            vods.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": pic,
                "vod_actor": _tag_link(up) if up else u"",
                "vod_director": u"",
                "vod_content": content,
                "vod_remarks": dur,
                "vod_play_from": u"$$$".join(lines),
                "vod_play_url": u"#".join(urls),
            })
        return {"list": vods}

    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg <= 1 and _txt(quick).isdigit():
            try:
                pg = int(quick)
            except Exception:
                pg = 1
        if pg < 1:
            pg = 1
        key = _txt(key)
        url = HOST + "/?k=" + _quote_plus(key) + "&p=" + str(pg)
        html, code = _fetch(url)
        cards = _parse_cards(html) if html else []
        pc = _parse_pagecount(html, u'[?&]p=(\\d+)') if html else 0
        if pc <= 0:
            pc = pg + 1 if cards else pg
        return {
            "page": pg,
            "pagecount": pc,
            "limit": len(cards),
            "total": pc * len(cards) if cards else 0,
            "list": cards,
        }

    def playerContent(self, flag, id, vipFlags):
        vid = _txt(id).strip()
        flag = _txt(flag).strip()
        url = _detail_url(vid)
        html, code = _fetch(url)
        ld, hls, mp4, tags, up = _parse_detail(html) if html else ({}, "", "", [], "")
        header = {"User-Agent": UA, "Referer": HOST + "/"}
        order = []
        if flag == "MP4":
            order = [("MP4", mp4), ("HLS", hls)]
        else:
            order = [("HLS", hls), ("MP4", mp4)]
        for _name, u in order:
            if not u:
                continue
            raw, pcode = _probe(u)
            if _name == "HLS":
                if raw[:7] == b"#EXTM3U":
                    return {"parse": 0, "url": u, "header": header}
            else:
                if pcode in (200, 206) and raw:
                    return {"parse": 0, "url": u, "header": header}
        return {"parse": 1, "url": url, "header": header}

    def localProxy(self, param):
        try:
            q = {}
            for part in _txt(param).lstrip("?").split("&"):
                if "=" in part:
                    k, v = part.split("=", 1)
                    q[k] = v
            do = q.get("do", "img")
            raw_url = q.get("url", "")
            try:
                target = _unquote(raw_url)
            except Exception:
                target = raw_url
            if not target.startswith("http"):
                return 404, "text/plain", b"bad url"
            req = _Request(target)
            req.add_header("User-Agent", UA)
            req.add_header("Referer", HOST + "/")
            resp = _urlopen(req, timeout=TIMEOUT)
            try:
                body = resp.read()
            except Exception as e:
                body = getattr(e, "partial", b"") or b""
            code = getattr(resp, "code", 200)
            try:
                resp.close()
            except Exception:
                pass
            if do == "m3u8":
                text = _dec(_gunzip(body)) if body[:2] == b"\x1f\x8b" else _dec(body)
                if "#EXTM3U" not in text[:200]:
                    return 200, "application/vnd.apple.mpegurl", text.encode("utf-8")
                lines = []
                for ln in text.splitlines():
                    s = ln.strip()
                    if s and not s.startswith("#"):
                        s = _urljoin(target, s)
                    lines.append(s)
                return 200, "application/vnd.apple.mpegurl", "\n".join(lines).encode("utf-8")
            if do == "img":
                if body[:3] == b"\xff\xd8\xff":
                    return 200, "image/jpeg", body
                if body[:8] == b"\x89PNG\r\n\x1a\n":
                    return 200, "image/png", body
                if body[:4] == b"GIF8":
                    return 200, "image/gif", body
                if body[:4] == b"RIFF" and body[8:12] == b"WEBP":
                    return 200, "image/webp", body
                return 200, "image/jpeg", body
            return code, "application/octet-stream", body
        except _HTTPError as e:
            return getattr(e, "code", 404), "text/plain", b"http error"
        except Exception:
            return 500, "text/plain", b"proxy error"

    def destroy(self):
        return True

    def liveContent(self):
        return {"list": []}

    def action(self, param):
        return {}
