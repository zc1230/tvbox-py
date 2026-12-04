# -*- coding: utf-8 -*-
# 91爱视频：a2d.91aimf.fun（入口域名，实测 302 跳转至 ns8.91aimf.fun 镜像，请求栈跟随重定向即可）

import re

try:
    import requests as _rq
except Exception:
    _rq = None

try:
    import html as _html_mod

    def _unescape(s):
        try:
            return _html_mod.unescape(s)
        except Exception:
            return s
except Exception:
    try:
        from HTMLParser import HTMLParser as _HP
        _hp = _HP()

        def _unescape(s):
            try:
                return _hp.unescape(s)
            except Exception:
                return s
    except Exception:
        def _unescape(s):
            return s

try:
    from urllib.parse import quote as _quote
except Exception:
    from urllib import quote as _quote

try:
    from urllib.request import Request as _Req, urlopen as _urlopen
    try:
        from http.client import IncompleteRead as _IncompleteRead
    except Exception:
        _IncompleteRead = None
except Exception:
    from urllib2 import Request as _Req, urlopen as _urlopen
    try:
        from httplib import IncompleteRead as _IncompleteRead
    except Exception:
        _IncompleteRead = None

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    class _BaseSpider(object):
        pass

try:
    _STR = basestring
    _UNI = unicode
except NameError:
    _STR = str
    _UNI = str

_BIG = {"type": "rect", "ratio": 1.33}


def _txt(s):
    if s is None:
        return ""
    if isinstance(s, _UNI):
        return s
    if isinstance(s, bytes):
        try:
            return s.decode("utf-8", "ignore")
        except Exception:
            return ""
    try:
        return _UNI(s)
    except Exception:
        try:
            return str(s)
        except Exception:
            return ""


def _blen(s):
    if isinstance(s, bytes):
        return len(s)
    return len(_txt(s).encode("utf-8"))


def _q(s):
    t = _txt(s)
    try:
        return _quote(t.encode("utf-8"))
    except Exception:
        return _quote(t)


def _gunzip(data):
    if not data:
        return data
    if data[:2] != b"\x1f\x8b" and data[:2] != "\x1f\x8b":
        return data
    try:
        import zlib
        d = zlib.decompressobj(31)
        out = d.decompress(data)
        try:
            out += d.flush()
        except Exception:
            pass
        if out:
            return out
    except Exception:
        pass
    try:
        import gzip
        try:
            from io import BytesIO
        except Exception:
            from StringIO import StringIO as BytesIO
        f = gzip.GzipFile(fileobj=BytesIO(data))
        return f.read()
    except Exception:
        return data


def _braced(text, start):
    # 字符串/转义感知的 {...} 平衡提取（嵌套 JSON 时平铺正则会在首个 } 收尾）
    i = text.find("{", start)
    if i < 0:
        return ""
    depth = 0
    instr = False
    esc = False
    k = i
    while k < len(text):
        c = text[k]
        if instr:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                instr = False
        else:
            if c == '"':
                instr = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return text[i:k + 1]
        k += 1
    return ""


class Spider(_BaseSpider):
    def __init__(self):
        self.site = "https://a2d.91aimf.fun"
        self.name = u"91爱视频"
        self.header = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 13; SM-S9080) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
            "Referer": self.site + "/",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        try:
            self.s = self.session = self.sess = _rq.Session() if _rq else None
        except Exception:
            self.s = self.session = self.sess = None
        self._cats = [
            ("1", u"国产自拍"), ("2", u"主播诱惑"), ("3", u"探花约炮"), ("4", u"偷拍偷窥"),
            ("5", u"网曝吃瓜"), ("6", u"抖阴短片"), ("7", u"传媒剧情"), ("8", u"日韩主播"),
            ("9", u"日韩无码"), ("10", u"中文字幕"), ("11", u"AV解说"), ("12", u"换脸明星"),
            ("13", u"强奸乱伦"), ("14", u"女优明星"), ("15", u"欧美激情"), ("16", u"重口激情"),
            ("17", u"三级伦理"), ("18", u"动漫"), ("20", u"SM调教"), ("21", u"女同性恋"),
            ("22", u"VR视角"),
        ]

    def getName(self):
        return self.name

    def getDependence(self):
        return ""

    def manualVideoCheck(self):
        return 0

    def isVideoFormat(self, url):
        if not url:
            return False
        u = _txt(url).lower().strip()
        base = u.split("?", 1)[0]
        return base.endswith((".m3u8", ".mp4", ".flv", ".mkv", ".ts", ".avi")) or "m3u8" in u

    def destroy(self):
        pass

    def action(self, action):
        return {}

    def init(self, extend=""):
        pass

    def localProxy(self, param):
        return [404, "text/plain", ""]

    def _get(self, url):
        h = dict(self.header)
        if self.s is not None:
            try:
                r = self.s.get(url, headers=h, timeout=12, allow_redirects=True)
                if r.status_code < 400:
                    return r.text
            except Exception:
                pass
        try:
            req = _Req(url, headers=h)
            resp = None
            try:
                resp = _urlopen(req, timeout=12)
                try:
                    raw = resp.read()
                except Exception as e:
                    raw = getattr(e, "partial", b"") or b""
                    if not raw:
                        return ""
            finally:
                if resp is not None:
                    try:
                        resp.close()
                    except Exception:
                        pass
            if raw[:2] == b"\x1f\x8b" or raw[:2] == "\x1f\x8b":
                raw = _gunzip(raw)
            if isinstance(raw, bytes):
                return raw.decode("utf-8", "ignore")
            return raw
        except Exception:
            return ""

    def _u(self, u):
        if not u:
            return u
        u = _txt(u).strip()
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("http"):
            return u
        if u.startswith("/"):
            return self.site + u
        return self.site + "/" + u.lstrip("/")

    def _items(self, html):
        out = []
        seen = set()
        for m in re.finditer(r'href="(/play/(\d+)-1-1\.html)"', html):
            vid = m.group(2)
            if vid in seen:
                continue
            seg = html[m.start():m.start() + 800]
            im = re.search(r'<img[^>]*?\ssrc="([^"]+)"[^>]*alt="([^"]*)"', seg)
            if not im:
                im = re.search(r'<img[^>]*?alt="([^"]*)"[^>]*\ssrc="([^"]+)"', seg)
                if im:
                    title, pic = im.group(1), im.group(2)
                else:
                    continue
            else:
                pic, title = im.group(1), im.group(2)
            if pic.startswith("data:"):
                continue
            rk = re.search(r'<p>([^<]{1,30})</p>', seg)
            seen.add(vid)
            out.append({
                "vod_id": vid,
                "vod_name": _unescape(title).strip() or vid,
                "vod_pic": self._u(pic),
                "vod_remarks": rk.group(1).strip() if rk else "",
                "style": dict(_BIG),
            })
        return out

    def homeContent(self, filter=None):
        cats = [{"type_id": t, "type_name": n} for t, n in self._cats]
        try:
            lst = self.homeVideoContent()["list"]
        except Exception:
            lst = []
        return {"class": cats, "filters": {}, "list": lst}

    def homeVideoContent(self):
        try:
            html = self._get(self.site + "/")
            return {"list": self._items(html)}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        tid = _txt(tid)
        if pg > 1:
            url = self.site + "/type/%s-%d.html" % (tid, pg)
        else:
            url = self.site + "/type/%s-.html" % tid
        html = self._get(url)
        pc = 1
        pages = []
        for m in re.finditer(r'/type/%s-(\d+)\.html' % tid, html):
            try:
                pages.append(int(m.group(1)))
            except Exception:
                pass
        if pages:
            pc = max(pages)
        return {"list": self._items(html), "page": pg, "pagecount": pc, "limit": 24, "total": 24 * pc}

    def detailContent(self, ids):
        import json
        vid = ids
        if isinstance(ids, dict):
            vid = ids.get("id") or ids.get("url") or ""
        elif isinstance(ids, (list, tuple)):
            vid = ids[0] if ids else ""
        vid = _txt(vid).strip()
        html = self._get(self.site + "/play/%s-1-1.html" % vid)
        name = ""
        nm = re.search(r'<h1[^>]*>([^<]+)</h1>', html)
        if nm:
            name = _unescape(nm.group(1)).strip()
        pic = ""
        pm = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html)
        if pm:
            pic = pm.group(1)
        play_url = ""
        vdata = {}
        pm2 = re.search(r'player_aaaa\s*=\s*(\{.*?\})</script>', html, re.S)
        blk = pm2.group(1) if pm2 else ""
        if blk:
            try:
                d = json.loads(blk)
                play_url = d.get("url", "") or ""
                vdata = d.get("vod_data", {}) or {}
            except Exception:
                blk = ""
        if not blk:
            blk = _braced(html, html.find("player_aaaa"))
            if blk:
                try:
                    d = json.loads(blk)
                    play_url = d.get("url", "") or ""
                    vdata = d.get("vod_data", {}) or {}
                except Exception:
                    pass
        if not play_url:
            mm = re.search(r'(https?://[^\s"\']+\.m3u8[^\s"\']*)', html)
            if mm:
                play_url = mm.group(1)
        if not name and isinstance(vdata, dict):
            name = _txt(vdata.get("vod_name", "")).strip()
        actor = ""
        director = ""
        vtype = ""
        if isinstance(vdata, dict):
            actor = _txt(vdata.get("vod_actor", "")).strip()
            director = _txt(vdata.get("vod_director", "")).strip()
            vtype = _txt(vdata.get("vod_class", "")).strip()
        actor_tags = ""
        if actor and actor not in (u"未知", u"无"):
            parts = []
            for a in re.split(u'[,、/;；]+', actor):
                a = a.strip()
                if a and a not in parts:
                    parts.append(a)
            if parts:
                actor_tags = " ".join('[a=cr:{"name":"%s"}/]%s[/a]' % (a, a) for a in parts)
        eps = []
        if play_url:
            eps.append(u"正片$%s" % play_url)
        return {"list": [{
            "vod_id": vid,
            "vod_name": name or vid,
            "vod_pic": self._u(pic),
            "vod_actor": actor_tags,
            "vod_director": director,
            "vod_type": vtype,
            "vod_play_from": u"91爱视频" if eps else "",
            "vod_play_url": "#".join(eps),
        }]}

    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        q = _q(key)
        if pg > 1:
            url = self.site + "/vodsearch/" + q + "----------%d---.html" % pg
        else:
            url = self.site + "/vodsearch/-------------.html?wd=" + q
        html = self._get(url)
        pc = 1
        pages = []
        for m in re.finditer(r'----------(\d+)---\.html', html):
            try:
                pages.append(int(m.group(1)))
            except Exception:
                pass
        if pages:
            pc = max(pages)
        return {"list": self._items(html), "page": pg, "pagecount": pc}

    def _norm_play_id(self, ids):
        if isinstance(ids, dict):
            for k in ("url", "playUrl", "play_url", "id"):
                if ids.get(k):
                    return _txt(ids[k]).strip()
            return ""
        if isinstance(ids, (list, tuple)):
            if not ids:
                return ""
            return self._norm_play_id(ids[0])
        s = _txt(ids).strip()
        if not s:
            return ""
        if s.lower().startswith(("http://", "https://")):
            return s
        if "$" in s:
            return s.split("$", 1)[1].strip()
        return s

    def playerContent(self, flag, ids, vipFlags=None):
        url = self._norm_play_id(ids)
        if not url:
            return {"parse": 1, "url": self.site + "/", "header": dict(self.header)}
        if url.startswith("/"):
            url = self._u(url)
        if self.isVideoFormat(url):
            return {"parse": 0, "url": url, "header": dict(self.header)}
        if url.lower().startswith(("http://", "https://")):
            return {"parse": 1, "url": url, "header": dict(self.header)}
        return {"parse": 1, "url": self.site + "/", "header": dict(self.header)}
