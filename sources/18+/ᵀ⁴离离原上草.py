# -*- coding: utf-8 -*-
# 妻子的姐姐（qzdjj804.qzdjj2.my /jj）T4 检修版：全卡大图
# 原稿 91 行 MacCMS 站就地转 T4。实测：站活着（首页/分类/详情/搜索/播放页均 200），
# 每页 16 条；封面 sbzytpimg*.com 直链 200 真 JPEG（weserv 404、Photon 400），走直链；
# 播放页 player_aaaa 为嵌套 JSON，直链 m3u8，探活认 #EXTM3U 后 parse=0。
# 站内无图集帖（详情只有 1 张海报 + 推荐卡），不加画廊；站内无演员/导演/简介字段，留空不编造。
import json
import re
import time
import zlib

try:
    import threading
except Exception:
    threading = None

try:
    import ssl
except Exception:
    ssl = None

try:
    from urllib.request import Request, build_opener, ProxyHandler, HTTPError
    from urllib.parse import quote as _quote, urljoin as _urljoin
    from urllib.error import URLError
    import http.client as _httpclient
except Exception:
    from urllib2 import Request, build_opener, ProxyHandler, HTTPError, URLError
    from urllib import quote as _quote
    from urlparse import urljoin as _urljoin
    import httplib as _httpclient

try:
    from base.spider import BaseSpider
except Exception:
    try:
        from base.spider import Spider as BaseSpider
    except Exception:
        try:
            from t4.base.spider import Spider as BaseSpider
        except Exception:
            class BaseSpider(object):
                def init(self, extend=""):
                    pass

try:
    basestring
except NameError:
    basestring = str

try:
    unicode
except NameError:
    unicode = str

_BIG = {"type": "rect", "ratio": 1.33}

_HOST = u"https://qzdjj804.qzdjj2.my"
_PATH = u"/jj"
_UA = u"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
# 站慢：实测 TTFB 3.5~10.4s，墙钟预算按实测放宽到 15s，超时即返空不挂起。
_FETCH_BUDGET = 15
_HOME_CACHE_TTL = 60
_IMG_CACHE_TTL = 600

# 静态分类表（2026-11-22 导航现解析 36 项；原稿 33 项且 17 个名字已过期，全部按实站修正，
# 并补 21 童颜巨乳、84 萝莉少女；导航现解析失败时回落此表）。
_CATS = [
    (u"6", u"精品推荐"), (u"7", u"国产精品"), (u"8", u"主播秀色"),
    (u"9", u"日本有码"), (u"10", u"日本无码"), (u"11", u"中文字幕"),
    (u"21", u"童颜巨乳"), (u"22", u"性感人妻"), (u"23", u"强奸乱伦"),
    (u"24", u"欧美情色"), (u"25", u"三级伦理"), (u"26", u"卡通动漫"),
    (u"41", u"网红主播"), (u"42", u"国产传媒"), (u"43", u"探花系列"),
    (u"44", u"人妻熟女"), (u"45", u"日本无码"), (u"46", u"美乳巨乳"),
    (u"47", u"强制侵犯"), (u"48", u"制服诱惑"), (u"49", u"绝色佳人"),
    (u"50", u"风俗泡泡浴"), (u"51", u"家庭乱伦"), (u"52", u"AV解说"),
    (u"73", u"无码专区"), (u"74", u"麻豆传媒"), (u"75", u"制服诱惑"),
    (u"76", u"三级伦理"), (u"77", u"AI换脸"), (u"78", u"中文字幕"),
    (u"79", u"卡通动漫"), (u"80", u"欧美系列"), (u"81", u"美女主播"),
    (u"82", u"国产自拍"), (u"83", u"熟女人妻"), (u"84", u"萝莉少女"),
]


def _txt(s):
    if s is None:
        return u""
    if isinstance(s, unicode):
        return s
    if isinstance(s, bytes):
        try:
            return s.decode(u"utf-8")
        except Exception:
            try:
                return s.decode(u"gbk", u"ignore")
            except Exception:
                return s.decode(u"utf-8", u"ignore")
    try:
        return unicode(s)
    except Exception:
        return u""


def _clean(s):
    s = _txt(s)
    s = re.sub(u"<[^>]+>|&nbsp;|\\s+", u" ", s)
    return s.strip()


def _unq(u):
    try:
        return _quote(_txt(u).encode(u"utf-8"), "")
    except Exception:
        try:
            return _quote(_txt(u).encode(u"utf-8"))
        except Exception:
            return _quote(_txt(u))


def _gunzip(data):
    if not data:
        return data
    if data[:2] == b"\x1f\x8b":
        try:
            return zlib.decompressobj(31).decompress(data)
        except Exception:
            pass
        try:
            d = zlib.decompressobj(31)
            out = d.decompress(data)
            try:
                out += d.flush()
            except Exception:
                pass
            return out
        except Exception:
            return data
    return data


class Spider(BaseSpider):
    def getName(self):
        return u"妻子的姐姐"

    def init(self, extend=""):
        self.host = _HOST
        self.path = _PATH
        self.headers = {
            "User-Agent": _UA,
            "Referer": self.host + self.path + "/",
        }
        self._cache = {}
        self._fail = {}
        self._play_cache = {}
        self._home_cache = None
        self._home_ts = 0
        self._img_cache = {}

    def manualVideoCheck(self):
        return 0

    # ---------------- 取流：守护线程墙钟预算 + 验状态码 + 截断抢前缀 ----------------
    def _http_raw_bytes(self, url, headers=None, budget=_FETCH_BUDGET):
        hdrs = dict(self.headers)
        if headers:
            hdrs.update(headers)
        box = {}

        def _go():
            try:
                req = Request(url, headers=hdrs)
                try:
                    opener = build_opener(ProxyHandler({}))
                except Exception:
                    opener = build_opener()
                try:
                    resp = opener.open(req, timeout=12)
                except TypeError:
                    resp = opener.open(req)
                try:
                    code = resp.getcode()
                except Exception:
                    code = 200
                ctype = u""
                try:
                    ctype = _txt(resp.headers.get("Content-Type", ""))
                except Exception:
                    pass
                try:
                    data = resp.read()
                except Exception as e:
                    data = getattr(e, "partial", b"") or b""
                try:
                    resp.close()
                except Exception:
                    pass
                box["code"] = code
                box["ctype"] = ctype
                box["data"] = data
            except HTTPError as e:
                try:
                    data = e.read()
                except Exception:
                    data = getattr(e, "partial", b"") or b""
                box["code"] = getattr(e, "code", 0)
                box["ctype"] = u""
                box["data"] = data
            except Exception:
                box["code"] = 0
                box["ctype"] = u""
                box["data"] = b""

        if threading is None:
            _go()
        else:
            t = threading.Thread(target=_go)
            try:
                t.setDaemon(True)
            except Exception:
                pass
            try:
                t.start()
                t.join(budget)
            except Exception:
                pass
        if not box:
            return 0, u"", b""
        return box.get("code", 0), box.get("ctype", u""), box.get("data", b"")

    def _fetch(self, url, budget=_FETCH_BUDGET):
        url = _txt(url)
        now = time.time()
        if url in self._fail and now - self._fail[url] < 30:
            return u""
        if url in self._cache:
            ts, txt = self._cache[url]
            if now - ts < 300:
                return txt
        code, _ctype, data = self._http_raw_bytes(url, budget=budget)
        if code != 200 or not data:
            self._fail[url] = now
            return u""
        data = _gunzip(data)
        try:
            txt = data.decode(u"utf-8")
        except Exception:
            txt = data.decode(u"utf-8", u"ignore")
        self._cache[url] = (now, txt)
        return txt

    # ---------------- 小工具 ----------------
    def _fix(self, u):
        u = _txt(u).replace(u"amp;", u"")
        if not u:
            return u""
        if u.startswith(u"//"):
            return u"https:" + u
        if u.startswith(u"/"):
            return self.host + u
        return u

    def _pic(self, u):
        u = self._fix(u)
        u = u.replace(u":3519/", u"/")
        u = re.sub(r"^http://(15260503\.top/)", r"https://\1", u)
        return u

    def _safe(self, t):
        return not re.search(u"未成年|萝莉|少女|幼女|幼|童颜", _txt(t) or u"")

    def _tag(self, name):
        name = _clean(name)
        if not name:
            return u""
        return u'[a=cr:{"name":"%s"}/]%s[/a]' % (name, name)

    def _split_lines(self, items, name):
        # vod_play_url 单线约 2048B 截断：按 <=1900B 同名分段
        lines = []
        cur = []
        cur_len = 0
        for it in items:
            n = len(it.encode(u"utf-8")) + 1
            if cur and cur_len + n > 1900:
                lines.append((name, u"#".join(cur)))
                cur = []
                cur_len = 0
            cur.append(it)
            cur_len += n
        if cur:
            lines.append((name, u"#".join(cur)))
        return lines

    # ---------------- 分类 ----------------
    def _parse_cats(self, html):
        cats = []
        seen = set()
        for m in re.finditer(
                r"href=[\"']([^\"']*?/vodtype/(\d+)\.html)[\"'][^>]*>([^<]{1,20})<",
                html or u"", re.I):
            tid = m.group(2)
            name = _clean(m.group(3))
            if not tid or tid in seen or not name:
                continue
            if name in (u"首页", u"更多", u"全部"):
                continue
            seen.add(tid)
            cats.append({"type_id": tid, "type_name": name})
        if len(cats) >= 10:
            return cats
        return [{"type_id": t, "type_name": n} for t, n in _CATS]

    def _classes(self, html=None):
        if getattr(self, "_cats_cache", None):
            return self._cats_cache
        if not html:
            html = self._fetch(self.host + self.path + u"/vodtype/6.html", budget=8)
        cats = self._parse_cats(html) if html else []
        if not cats:
            cats = [{"type_id": t, "type_name": n} for t, n in _CATS]
        self._cats_cache = cats
        return cats

    # ---------------- 列表 ----------------
    def _parse_list(self, html):
        out = []
        seen = set()
        for li_m in re.finditer(r"<li(?:\s[^>]*)?>[\s\S]*?</li>", html or u"", re.I):
            li = li_m.group(0)
            m = re.search(r"href=[\"']([^\"']*/voddetail/(\d+)\.html)[\"']", li, re.I)
            if not m or m.group(2) in seen:
                continue
            title = re.search(r"title=[\"']([^\"']+)[\"']", li, re.I)
            img = re.search(r"<img[^>]*?\ssrc=[\"']([^\"']+)[\"']", li, re.I)
            alt = re.search(r"alt=[\"']([^\"']*)[\"']", li, re.I)
            name = _clean(title.group(1) if title else (alt.group(1) if alt else u""))
            if not name or name == u"妻子的姐姐" or not self._safe(name):
                continue
            p = re.search(r"<p[^>]*>([\s\S]*?)</p>", li, re.I)
            remark = _clean(p.group(1)) if p else u""
            seen.add(m.group(2))
            out.append({
                "vod_id": self._fix(m.group(1)),
                "vod_name": name,
                "vod_pic": self._pic(img.group(1) if img else u""),
                "vod_remarks": remark,
                "style": dict(_BIG),
            })
        return out

    def _pagecount(self, html, pg, n):
        m = re.search(u"当前\\s*\\d+\\s*/\\s*(\\d+)\\s*页", html or u"")
        if m:
            try:
                return int(m.group(1))
            except Exception:
                pass
        # 滑动窗口：满页则可能有下一页
        return pg + 1 if n >= 16 else pg

    def _home_list(self):
        now = time.time()
        if self._home_cache is not None and now - self._home_ts < _HOME_CACHE_TTL:
            return self._home_cache
        html = self._fetch(self.host + self.path + u"/", budget=_FETCH_BUDGET)
        lst = self._parse_list(html) if html else []
        if not lst:
            html = self._fetch(self.host + self.path + u"/vodtype/6.html", budget=_FETCH_BUDGET)
            lst = self._parse_list(html) if html else []
        self._home_cache = lst
        self._home_ts = now
        self._home_html = html
        return lst

    def homeContent(self, filter):
        lst = self._home_list()
        return {"class": self._classes(getattr(self, "_home_html", None)), "filters": {}, "list": lst}

    def homeVideoContent(self):
        return {"list": self._home_list()}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        tid = _txt(tid or u"6")
        if pg == 1:
            url = self.host + self.path + u"/vodtype/%s.html" % tid
        else:
            url = self.host + self.path + u"/vodtype/%s-%d.html" % (tid, pg)
        html = self._fetch(url, budget=_FETCH_BUDGET)
        lst = self._parse_list(html) if html else []
        pc = self._pagecount(html, pg, len(lst))
        return {
            "page": pg, "pagecount": pc, "limit": 16,
            "total": pc * 16, "list": lst,
        }

    # ---------------- 详情 ----------------
    def detailContent(self, ids):
        url = _txt(ids[0]) if ids else u""
        if not url:
            return {"list": []}
        html = self._fetch(self._fix(url), budget=_FETCH_BUDGET)
        if not html:
            return {"list": []}
        vod = {"vod_id": url}
        tm = re.search(r"<title>([\s\S]*?)</title>", html, re.I)
        name = _clean(tm.group(1)) if tm else u""
        name = re.sub(u"(视频介绍|在线观看)?--?妻子的姐姐$", u"", name).strip()
        vod["vod_name"] = name
        img = re.search(r"detail-poster[\s\S]{0,800}?<img[^>]*?\ssrc=[\"']([^\"']+)[\"']", html, re.I)
        if not img:
            img = re.search(r"<img[^>]*?\ssrc=[\"']([^\"']+)[\"']", html, re.I)
        vod["vod_pic"] = self._pic(img.group(1) if img else u"")
        tm2 = re.search(u"<label>类型：</label>([^<]{1,40})<", html)
        tname = _clean(tm2.group(1)) if tm2 else u""
        vod["type_name"] = tname
        ym = re.search(u"<label>更新：</label>(\\d{4})-\\d{2}-\\d{2}", html)
        if ym:
            vod["vod_year"] = ym.group(1)
        vod["vod_actor"] = u""
        vod["vod_director"] = u""
        vod["vod_content"] = u""
        vod["vod_area"] = u""
        # 站内无演员/导演/简介字段，留空不编造；类型有值时挂可点击标签
        tabs = []
        tab_m = re.search(r"id=[\"']detail-tab[\"'][\s\S]*?</ul>", html, re.I)
        if tab_m:
            for a in re.finditer(r"<a[^>]*>([^<]{1,20})</a>", tab_m.group(0), re.I):
                t = _clean(a.group(1))
                if t:
                    tabs.append(t)
        if not tabs:
            tabs = [u"播放"]
        play_from = []
        play_url = []
        uls = re.findall(r"<ul[^>]+detail-play-list[^>]*>([\s\S]*?)</ul>", html, re.I)
        for i, ul in enumerate(uls or []):
            eps = []
            for h, t in re.findall(r"<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>([\s\S]*?)</a>", ul, re.I):
                if u"vodplay" in h:
                    eps.append(u"%s$%s" % (_clean(t) or u"播放", self._fix(h)))
            if eps:
                nm = tabs[i] if i < len(tabs) else (u"线路%d" % (i + 1))
                for fn, fu in self._split_lines(eps, nm):
                    play_from.append(fn)
                    play_url.append(fu)
        vod["vod_play_from"] = u"$$$".join(play_from)
        vod["vod_play_url"] = u"$$$".join(play_url)
        return {"list": [vod]}

    # ---------------- 搜索 ----------------
    def searchContent(self, key, quick, pg="1"):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        key = _txt(key or u"")
        url = self.host + self.path + u"/vodsearch/" + _unq(key) + u"----------" + str(pg) + u"---.html"
        html = self._fetch(url, budget=_FETCH_BUDGET)
        lst = self._parse_list(html) if html else []
        if not lst:
            url2 = self.host + self.path + u"/index.php/vod/search.html?wd=" + _unq(key) + u"&page=" + str(pg)
            html = self._fetch(url2, budget=_FETCH_BUDGET)
            lst = self._parse_list(html) if html else []
        pc = self._pagecount(html, pg, len(lst))
        return {"page": pg, "pagecount": pc, "limit": 16, "total": pc * 16, "list": lst}

    # ---------------- 播放 ----------------
    def _parse_play(self, url):
        url = _txt(url)
        if url in self._play_cache:
            return self._play_cache[url]
        html = self._fetch(self._fix(url), budget=_FETCH_BUDGET)
        u = u""
        if html:
            m = re.search(r"player_(?:aaaa|data)\s*=\s*(\{)", html, re.I)
            if m:
                j = m.group(1)
                start = html.find(j, m.start())
                depth = 0
                k = start
                while k < len(html):
                    c = html[k]
                    if c == u"{":
                        depth += 1
                    elif c == u"}":
                        depth -= 1
                        if depth == 0:
                            break
                    k += 1
                try:
                    d = json.loads(html[start:k + 1])
                    u = _txt(d.get(u"url", u"")).replace(u"\\/", u"/")
                except Exception:
                    u = u""
            if not u:
                m2 = re.search(r"https?://[^'\"<>\\]+\.m3u8[^'\"<>\\]*", html, re.I)
                if m2:
                    u = m2.group(0).replace(u"\\/", u"/")
        if u:
            self._play_cache[url] = u
        return u

    def _media_ok(self, url):
        code, ctype, data = self._http_raw_bytes(
            url, headers={"Range": "bytes=0-2047"}, budget=8)
        if code in (200, 206) and data:
            head = data[:64]
            try:
                txt = head.decode(u"utf-8", u"ignore")
            except Exception:
                txt = u""
            if txt.startswith(u"#EXTM3U") or b"ftyp" in data[:16]:
                return True
            if u"mpegurl" in ctype or u"mp4" in ctype:
                return True
            return False
        return False

    def playerContent(self, flag, id, vipFlags):
        pid = _txt(id or u"")
        if not pid:
            return {"parse": 1, "url": self.host + self.path + u"/"}
        if pid in self._play_cache:
            u = self._play_cache[pid]
            if u and self._media_ok(u):
                return {"parse": 0, "url": u}
        u = self._parse_play(pid)
        if u and self._media_ok(u):
            return {"parse": 0, "url": u}
        if u:
            return {"parse": 1, "url": pid, "header": json.dumps(self.headers)}
        return {"parse": 1, "url": pid, "header": json.dumps(self.headers)}

    # ---------------- localProxy ----------------
    def _proxy_base(self):
        try:
            from com.github.catvod import Proxy as _JProxy
            u = _JProxy.getUrl(True)
            if u:
                return _txt(u)
        except:
            pass
        return u"http://127.0.0.1:9978/proxy"

    def localProxy(self, param):
        param = _txt(param or u"")
        do = u""
        url = u""
        m = re.search(r"(?:^|[?&])do=([^&]+)", param)
        if m:
            do = m.group(1)
        m = re.search(r"(?:^|[?&])url=([^&]+)", param)
        if m:
            try:
                from urllib.parse import unquote as _unquote
            except Exception:
                from urllib import unquote as _unquote
            url = _unquote(m.group(1))
        if not url:
            return 404, u"text/plain", b""
        if do == u"img":
            code, ctype, data = self._http_raw_bytes(url, budget=10)
            if code == 200 and data:
                return 200, ctype or u"image/jpeg", data
            return 404, u"text/plain", b""
        if do in (u"m3u8", u"ts", u"key"):
            code, ctype, data = self._http_raw_bytes(url, budget=15)
            if code not in (200, 206) or not data:
                return 404, u"text/plain", b""
            if do == u"m3u8":
                try:
                    txt = data.decode(u"utf-8", u"ignore")
                except Exception:
                    txt = u""
                if txt.startswith(u"#EXTM3U"):
                    base = self._proxy_base()
                    out = []
                    for line in txt.splitlines():
                        s = line.strip()
                        if not s or s.startswith(u"#"):
                            if s.startswith(u"#EXT-X-KEY"):
                                km = re.search(r'URI="([^"]+)"', s)
                                if km:
                                    ku = _urljoin(url, km.group(1))
                                    s = s.replace(km.group(1), base + u"?do=key&url=" + _unq(ku))
                            out.append(line)
                            continue
                        absu = _urljoin(url, s)
                        if absu.endswith(u".m3u8"):
                            out.append(base + u"?do=m3u8&url=" + _unq(absu) + u"&ext=.m3u8")
                        else:
                            out.append(base + u"?do=ts&url=" + _unq(absu) + u"&ext=.ts")
                    return 200, u"application/vnd.apple.mpegurl", u"\n".join(out).encode(u"utf-8")
                return 200, ctype or u"application/octet-stream", data
            return 200, ctype or u"application/octet-stream", data
        return 404, u"text/plain", b""
