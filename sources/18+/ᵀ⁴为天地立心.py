# coding=utf-8
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider:
        def getName(self): return ""
        def init(self, extend=""): pass
        def homeContent(self, filter=None): return {}
        def homeVideoContent(self): return {}
        def categoryContent(self, tid, pg, filter=None, extend=None): return {}
        def detailContent(self, ids): return {}
        def searchContent(self, key, quick=False, pg="1"): return {}
        def playerContent(self, flag, id, vipFlags=None): return {}
        def localProxy(self, param): return [404, "text/plain", ""]
        def getDependence(self): return ""
        def isVideoFormat(self, url): return False
        def manualVideoCheck(self): return False

import re, time, json, gzip, zlib
try:
    import urllib.request as _urlreq
    import urllib.error as _urlerr
    import urllib.parse as _urlparse
    import http.cookiejar as _cookiejar
    from urllib.parse import quote as _quote, unquote as _unquote, urljoin as _urljoin
    _IS_PY2 = False
except Exception:
    import urllib2 as _urlreq
    import urllib2 as _urlerr
    import urlparse as _urlparse
    import urllib as _urlquote_mod
    import cookielib as _cookiejar
    from urllib import quote as _quote, unquote as _unquote
    from urlparse import urljoin as _urljoin
    _IS_PY2 = True

try:
    _TEXT = basestring
except NameError:
    _TEXT = str

_BIG = {"type": "rect", "ratio": 1.33}


def _txt(s):
    if s is None:
        return ""
    if isinstance(s, bytes):
        try:
            return s.decode("utf-8")
        except Exception:
            return s.decode("utf-8", "ignore")
    try:
        return unicode(s)
    except NameError:
        return str(s)
    except Exception:
        return ""


def _blen(s):
    if isinstance(s, bytes):
        return len(s)
    try:
        return len(s.encode("utf-8"))
    except Exception:
        return len(s)


def _bi(c):
    return c if isinstance(c, int) else ord(c)


def _q(v, safe="/"):
    if _IS_PY2 and isinstance(v, unicode):
        v = v.encode("utf-8")
    return _quote(v, safe=safe)


def _unq(v):
    return _unquote(v)


def _hget(headers, name, default=""):
    try:
        v = headers.get(name)
        if v is not None:
            return v
    except Exception:
        pass
    try:
        v = headers.getheader(name)
        if v is not None:
            return v
    except Exception:
        pass
    return default


def _gunzip(raw):
    try:
        import gzip as _gz
        if hasattr(_gz, "decompress"):
            return _gz.decompress(raw)
        from io import BytesIO as _BIO
        return _gz.GzipFile(fileobj=_BIO(raw)).read()
    except Exception:
        pass
    try:
        return zlib.decompressobj(31).decompress(raw)
    except Exception:
        return raw

SKIP_TYPE_IDS = {"378", "256"}  # 萝莉少女
SKIP_NAME_KEYS = (u"萝莉", u"幼女", u"小学生", u"儿童", u"未成年", u"幼幼", u"初中", u"小孩", u"女童")

class Spider(BaseSpider):
    def getName(self):
        return "双面龟"

    def init(self, extend=""):
        self.host = "https://dy.smg21.cc"
        self.base = "/rukou"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": self.host + self.base + "/",
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept-Encoding": "gzip, deflate",
        }
        self._cj = _cookiejar.CookieJar()
        self._opener = _urlreq.build_opener(
            _urlreq.HTTPCookieProcessor(self._cj), _urlreq.ProxyHandler({}))

    def getDependence(self):
        return ""

    def _req(self, path, method="GET", data=None, headers=None, retry=2):
        url = path if path.startswith("http") else self.host + path
        hdrs = dict(self.headers)
        if headers:
            hdrs.update(headers)
        body = None
        if data is not None:
            if isinstance(data, (bytes, bytearray)):
                body = bytes(data)
            elif isinstance(data, _TEXT):
                try:
                    body = data.encode("utf-8")
                except Exception:
                    body = data
            else:
                body = json.dumps(data).encode("utf-8")
        for _ in range(retry + 1):
            try:
                if _IS_PY2:
                    req = _urlreq.Request(url, data=body, headers=hdrs)
                    if method and method != "GET":
                        req.get_method = lambda: method
                else:
                    req = _urlreq.Request(url, data=body, headers=hdrs, method=method)
                resp = self._opener.open(req, timeout=12)
                try:
                    raw = resp.read()
                    enc = (_hget(resp.headers, "Content-Encoding") or "").lower()
                    if enc == "gzip" or (len(raw) >= 2 and raw[:2] == b"\x1f\x8b"):
                        raw = _gunzip(raw)
                    elif enc == "deflate":
                        try:
                            raw = zlib.decompress(raw)
                        except Exception:
                            try:
                                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                            except Exception:
                                pass
                    return raw.decode("utf-8", "ignore")
                finally:
                    try:
                        resp.close()
                    except Exception:
                        pass
            except Exception:
                time.sleep(0.25)
        return ""

    def _get(self, path):
        return self._req(path)

    def _unescape(self, s):
        s = s or ""
        try:
            import html as _H
            return _H.unescape(s)
        except Exception:
            pass
        try:
            from HTMLParser import HTMLParser as _HP
            return _HP().unescape(s)
        except Exception:
            return s

    def _bad_name(self, name):
        return any(k in _txt(name or "") for k in SKIP_NAME_KEYS)

    def homeContent(self, filter=None):
        classes = [
            {"type_id": "120", "type_name": "国产视频"},
            {"type_id": "121", "type_name": "中文字幕"},
            {"type_id": "122", "type_name": "国产传媒"},
            {"type_id": "123", "type_name": "日本有码"},
            {"type_id": "124", "type_name": "日本无码"},
            {"type_id": "125", "type_name": "欧美无码"},
            {"type_id": "126", "type_name": "强干乱伦"},
            {"type_id": "127", "type_name": "制服诱惑"},
            {"type_id": "128", "type_name": "国产主播"},
            {"type_id": "129", "type_name": "激情动漫"},
            {"type_id": "130", "type_name": "明星换脸"},
            {"type_id": "131", "type_name": "抖阴视频"},
            {"type_id": "133", "type_name": "网曝黑料"},
            {"type_id": "254", "type_name": "国产自拍"},
            {"type_id": "255", "type_name": "熟女人妻"},
            {"type_id": "258", "type_name": "美乳巨乳"},
            {"type_id": "266", "type_name": "AV解说"},
            {"type_id": "367", "type_name": "学生妹"},
            {"type_id": "364", "type_name": "黑料网曝"},
            {"type_id": "363", "type_name": "主播网红"},
            {"type_id": "365", "type_name": "高清无码"},
            {"type_id": "366", "type_name": "中文字幕2"},
            {"type_id": "369", "type_name": "高清有码"},
            {"type_id": "391", "type_name": "AI短剧"},
            {"type_id": "119", "type_name": "斯卡资源"},
        ]
        result = {"class": classes, "filters": {}}
        try:
            hv = self.homeVideoContent()
            result["list"] = hv.get("list", [])
        except Exception:
            result["list"] = []
        return result

    def homeVideoContent(self):
        return self.categoryContent("120", "1")

    def categoryContent(self, tid, pg, filter=None, extend=None):
        pg = str(pg or "1")
        tid = str(tid)
        if tid in SKIP_TYPE_IDS:
            return {"page": int(pg), "pagecount": 1, "limit": 0, "total": 0, "list": []}
        if pg == "1":
            path = "%s/index.php/vod/type/id/%s.html" % (self.base, tid)
        else:
            path = "%s/index.php/vod/type/id/%s/page/%s.html" % (self.base, tid, pg)
        html = self._get(path)
        videos = self._parse_list(html or "")
        pages = [m.group(1) for m in re.finditer(
            "/vod/type/id/" + re.escape(tid) + r"/page/(\d+)\.html", html or "")]
        nums = [int(x) for x in pages if str(x).isdigit() and int(x) < 20000]
        pagecount = max(nums) if nums else (int(pg) + 1 if len(videos) >= 12 else int(pg))
        return {
            "page": int(pg),
            "pagecount": pagecount,
            "limit": 24,
            "total": pagecount * 24,
            "list": videos,
        }

    def _parse_list(self, html):
        videos = []
        seen = set()
        for m in re.finditer(r'href="([^"]*?/vod/detail/id/(\d+)\.html)"', html):
            vid = m.group(2)
            if vid in seen:
                continue
            seen.add(vid)
            after = html[m.end():m.end() + 800]
            before = html[max(0, m.start() - 300):m.start()]
            chunk = before + after
            name = ""
            # 列表标题常在后面的 vod-txt a
            tm = re.search(r'vod-txt[\s\S]{0,80}?>([^<]{4,120})</a>', after)
            if tm:
                name = self._unescape(tm.group(1)).strip()
            if not name:
                tm = re.search(r'>([^<]{6,100})</a>', after)
                if tm:
                    name = self._unescape(tm.group(1)).strip()
            if not name:
                for pat in [r'alt="([^"]+)"', r'title="([^"]+)"']:
                    tm = re.search(pat, chunk)
                    if tm and len(tm.group(1)) > 2:
                        name = self._unescape(tm.group(1)).strip()
                        break
            if self._bad_name(name):
                continue
            pic = ""
            pm = re.search(r'data-original="(https?://[^"]+)"', chunk)
            if pm:
                pic = pm.group(1)
            videos.append({
                "vod_id": vid,
                "vod_name": name or vid,
                "vod_pic": pic,
                "vod_remarks": "",
                "style": dict(_BIG),
            })
        return videos

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids)
        html = self._get("%s/index.php/vod/detail/id/%s.html" % (self.base, vid))
        if not html:
            return {"list": []}
        name = ""
        m = re.search(r"<title>([^<]+)</title>", html)
        if m:
            t = self._unescape(m.group(1))
            t = re.sub(u"[-_].*双面龟.*$", u"", t)
            t = re.sub(u"^正在观看[：:]", u"", t)
            name = t.strip(" -_")
        if self._bad_name(name):
            return {"list": []}
        pic = ""
        m = re.search(r'data-original="(https?://[^"]+)"', html)
        if m:
            pic = m.group(1)
        _seen = set()
        plays = []
        for _m in re.finditer(
                '/vod/play/id/' + re.escape(vid) + r'/sid/(\d+)/nid/(\d+)\.html', html):
            _pair = (_m.group(1), _m.group(2))
            if _pair not in _seen:
                _seen.add(_pair)
                plays.append(_pair)
        if not plays:
            plays = [("1", "1")]
        parts = ["%s$%s/%s/%s" % (
            (u"第" + str(i) + u"集") if len(plays) > 1 else u"正片",
            vid, sid, nid) for i, (sid, nid) in enumerate(plays, 1)]
        # 播放串按线每线 <=1900B（utf-8 字节）分段、同名重复
        _lines = []
        _cur = []
        _cur_len = 0
        for _p in parts:
            _pl = _blen(_p) + (1 if _cur else 0)
            if _cur and _cur_len + _pl > 1900:
                _lines.append("#".join(_cur))
                _cur = [_p]
                _cur_len = _blen(_p)
            else:
                _cur.append(_p)
                _cur_len += _pl
        if _cur:
            _lines.append("#".join(_cur))
        content = name
        _sm = re.search(u'<span class="detail-sketch">([^<]+)</span>', html)
        if _sm:
            content = self._unescape(_sm.group(1)).strip()
        return {
            "list": [{
                "vod_id": vid,
                "vod_name": name or vid,
                "vod_pic": pic,
                "vod_actor": "",
                "vod_director": "",
                "vod_content": content,
                "vod_play_from": "$$$".join([u"线路1"] * len(_lines)),
                "vod_play_url": "$$$".join(_lines),
            }]
        }

    def searchContent(self, key, quick=False, pg="1"):
        if self._bad_name(key):
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}
        pg = str(pg or "1")
        q = _q(key, safe="")
        if pg == "1":
            path = "%s/index.php/vod/search/wd/%s.html" % (self.base, q)
        else:
            path = "%s/index.php/vod/search/wd/%s/page/%s.html" % (self.base, q, pg)
        html = self._get(path)
        videos = self._parse_list(html or "")
        pages = [m.group(1) for m in re.finditer(r"/page/(\d+)\.html", html or "")]
        nums = [int(x) for x in pages if str(x).isdigit() and int(x) < 500]
        pagecount = max(nums) if nums else 1
        return {
            "list": videos,
            "page": int(pg),
            "pagecount": pagecount,
            "limit": 24,
            "total": pagecount * 24,
        }

    def _decode_player_url(self, url_field, encrypt):
        u = (url_field or "").strip()
        if not u:
            return ""
        try:
            enc = int(encrypt or 0)
        except Exception:
            enc = 0
        if enc == 1:
            u = _unq(u)
        elif enc == 2:
            try:
                import base64
                u = base64.b64decode(u).decode("utf-8", "ignore")
            except Exception:
                pass
        return u

    def playerContent(self, flag, id, vipFlags=None):
        raw = (id or "").strip()
        header = {
            "User-Agent": self.headers["User-Agent"],
            "Referer": self.host + self.base + "/",
        }
        if raw.startswith("http"):
            return {"parse": 0, "jx": 0, "url": raw, "header": header}
        parts = raw.strip("/").split("/")
        if len(parts) >= 3:
            vid, sid, nid = parts[0], parts[1], parts[2]
        else:
            vid, sid, nid = parts[0], "1", "1"
        path = "%s/index.php/vod/play/id/%s/sid/%s/nid/%s.html" % (
            self.base, vid, sid, nid)
        header["Referer"] = self.host + path
        html = self._get(path)
        play_url = ""
        m = re.search(r"player_aaaa\s*=\s*(\{.+?\})\s*</script>", html or "", re.S)
        if m:
            try:
                d = json.loads(m.group(1))
                play_url = self._decode_player_url(d.get("url"), d.get("encrypt"))
            except Exception:
                pass
        if not play_url:
            ms = [m.group(0) for m in re.finditer(r'https?://[^\s"\']+\.m3u8[^\s"\']*', html or "")]
            play_url = ms[0] if ms else ""
        if play_url and not play_url.startswith("http"):
            play_url = _urljoin(self.host + path, play_url)
        if not play_url:
            return {"parse": 1, "jx": 0, "url": self.host + path, "header": header}
        return {"parse": 0, "jx": 0, "url": play_url, "header": header}

    def localProxy(self, param):
        try:
            url = param.get("url") if isinstance(param, dict) else str(param or "")
            if not url:
                return [404, "text/plain", b""]
            text = self._req(url, headers={"Referer": self.host + "/", "Accept": "*/*"})
            if not text:
                return [502, "text/plain", b"fetch failed"]
            if "#EXT-X-STREAM-INF" in text and "#EXTINF" not in text:
                for line in text.splitlines():
                    line = line.strip()
                    if line and not line.startswith("#") and (".m3u8" in line or line.startswith("/")):
                        sub = line if line.startswith("http") else _urljoin(url, line)
                        text = self._req(sub, headers={"Referer": self.host + "/"})
                        url = sub
                        break
            cleaned = self._clean_m3u8(text or "", url)
            return [200, "application/vnd.apple.mpegurl", cleaned.encode("utf-8")]
        except Exception as e:
            return [500, "text/plain", _txt(e)[:200].encode("utf-8")]

    def _clean_m3u8(self, content, base_url=""):
        if not content or "#EXTM3U" not in content:
            return content
        parsed = _urlparse.urlparse(base_url)
        base_origin = "%s://%s" % (parsed.scheme, parsed.netloc)
        base_dir = base_url.rsplit("/", 1)[0] + "/"
        out = []
        for line in content.splitlines():
            s = line.strip()
            if not s:
                continue
            if s.startswith("#EXT-X-KEY") or s.startswith("#EXT-X-MAP"):
                mk = re.search(r'URI="([^"]+)"', s)
                if mk:
                    uri = mk.group(1)
                    if uri.startswith("/"):
                        s = s.replace('URI="%s"' % uri, 'URI="%s"' % (base_origin + uri))
                    elif not uri.startswith("http"):
                        s = s.replace('URI="%s"' % uri, 'URI="%s"' % _urljoin(base_dir, uri))
                out.append(s)
            elif s.startswith("#"):
                out.append(s)
            else:
                if s.startswith("http"):
                    out.append(s)
                elif s.startswith("/"):
                    out.append(base_origin + s)
                else:
                    out.append(_urljoin(base_dir, s))
        return "\n".join(out)

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))

    def manualVideoCheck(self):
        return False
