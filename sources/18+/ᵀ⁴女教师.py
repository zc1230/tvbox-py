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

import re, time, json, zlib
try:
    import http.cookiejar as _cookiejar
    import urllib.request as _urlreq
    import urllib.error as _urlerr
    from urllib.parse import quote as _quote, unquote as _unquote
    from urllib.parse import urljoin as _urljoin, urlparse as _urlparse
    from http.client import IncompleteRead as _IncompleteRead
    _IS_PY2 = False
except Exception:
    import cookielib as _cookiejar
    import urllib2 as _urlreq
    import urllib2 as _urlerr
    import urllib as _urlquote_mod
    import urlparse as _urlparse_mod
    from httplib import IncompleteRead as _IncompleteRead
    _IS_PY2 = True
    _quote = _urlquote_mod.quote
    _unquote = _urlquote_mod.unquote
    _urljoin = _urlparse_mod.urljoin
    _urlparse = _urlparse_mod.urlparse

try:
    _STR = basestring
except NameError:
    _STR = str

_BIG = {"type": "rect", "ratio": 1.33}


def _bi(c):
    return c if isinstance(c, int) else ord(c)


def _txt(v):
    if v is None:
        return ""
    if isinstance(v, bytes):
        try:
            return v.decode("utf-8")
        except Exception:
            return v.decode("utf-8", "ignore")
    return v


def _blen(v):
    if isinstance(v, bytes):
        return len(v)
    try:
        return len(v.encode("utf-8"))
    except Exception:
        return len(v)


def _q(v, safe="/"):
    # py2：unicode 中文先转 utf-8 字节再 quote；py3：quote 原生处理 str
    if _IS_PY2 and isinstance(v, unicode):
        v = v.encode("utf-8")
    return _quote(v, safe=safe)


def _unq(v):
    if _IS_PY2 and isinstance(v, unicode):
        return _unquote(v.encode("utf-8")).decode("utf-8", "ignore")
    return _unquote(v)


def _hget(h, name, default=""):
    try:
        v = h.get(name, default)
        if v is not None:
            return v
    except Exception:
        pass
    try:
        return h.getheader(name) or default
    except Exception:
        return default


def _gunzip(raw):
    # py2 没有 gzip.decompress，一律 GzipFile 垫片；截断流再用 decompressobj 抢前缀
    try:
        import gzip as _gz
        from io import BytesIO as _BIO
        return _gz.GzipFile(fileobj=_BIO(raw)).read()
    except Exception:
        pass
    try:
        return zlib.decompressobj(31).decompress(raw)
    except Exception:
        return raw

# 仅跳过明确未成年向分类；教师/妈妈等成人题材保留
SKIP_TYPE_IDS = {"83", "40"}  # 萝莉少女、清纯学生
SKIP_NAME_KEYS = (u"萝莉", u"幼女", u"小学生", u"儿童", u"未成年", u"幼幼", u"初中", u"小孩")

class Spider(BaseSpider):
    def getName(self):
        return "教师妈妈"

    def init(self, extend=""):
        self.host = "https://jsmm_jr_3h_f9_dl_b6_z7_tg_xm.jsmm125.top"
        self.base = "/welcome"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": self.host + self.base + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept-Encoding": "gzip, deflate",
        }
        self._cj = _cookiejar.CookieJar()
        ctx = None
        try:
            import ssl
            ctx = ssl._create_unverified_context()
        except Exception:
            ctx = None
        handlers = [_urlreq.HTTPCookieProcessor(self._cj)]
        try:
            if ctx is not None:
                handlers.append(_urlreq.HTTPSHandler(context=ctx))
            else:
                handlers.append(_urlreq.HTTPSHandler())
        except TypeError:
            handlers.append(_urlreq.HTTPSHandler())
        self._opener = _urlreq.build_opener(*handlers)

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
            elif isinstance(data, _STR):
                body = data.encode("utf-8")
            else:
                body = json.dumps(data).encode("utf-8")
        for _ in range(retry + 1):
            try:
                req = _urlreq.Request(url, data=body, headers=hdrs)
                if method and method.upper() not in ("GET", "POST"):
                    try:
                        req.get_method = lambda m=method: m
                    except Exception:
                        pass
                resp = self._opener.open(req, timeout=12)
                try:
                    enc = (_hget(resp.headers, "Content-Encoding", "") or "").lower()
                    partial = False
                    try:
                        raw = resp.read()
                    except _IncompleteRead as e:
                        # 流中途断了：已读部分照常解码带回，不交白卷
                        raw = getattr(e, "partial", b"") or b""
                        partial = True
                    if enc == "gzip" or (len(raw) >= 2 and _bi(raw[0]) == 0x1F and _bi(raw[1]) == 0x8B):
                        try:
                            raw = _gunzip(raw)
                        except Exception:
                            pass
                    elif enc == "deflate":
                        try:
                            raw = zlib.decompress(raw)
                        except Exception:
                            try:
                                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                            except Exception:
                                pass
                    text = raw.decode("utf-8", "ignore")
                    if text or not partial:
                        return text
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
            import html as H
            return H.unescape(s)
        except Exception:
            pass
        try:
            from HTMLParser import HTMLParser as _HP
            return _HP().unescape(s)
        except Exception:
            pass
        return (s.replace("&nbsp;", " ").replace("&quot;", '"')
                 .replace("&#39;", "'").replace("&apos;", "'")
                 .replace("&lt;", "<").replace("&gt;", ">")
                 .replace("&amp;", "&"))

    def _bad_name(self, name):
        return any(k in (name or "") for k in SKIP_NAME_KEYS)

    def homeContent(self, filter=None):
        classes = [
            {"type_id": "67", "type_name": "国产视频"},
            {"type_id": "68", "type_name": "中文字幕"},
            {"type_id": "69", "type_name": "国产传媒"},
            {"type_id": "70", "type_name": "日本有码"},
            {"type_id": "71", "type_name": "日本无码"},
            {"type_id": "72", "type_name": "强奸乱伦"},
            {"type_id": "73", "type_name": "制服诱惑"},
            {"type_id": "74", "type_name": "国产主播"},
            {"type_id": "75", "type_name": "激情动漫"},
            {"type_id": "76", "type_name": "明星换脸"},
            {"type_id": "77", "type_name": "抖阴视频"},
            {"type_id": "78", "type_name": "女优明星"},
            {"type_id": "79", "type_name": "网曝黑料"},
            {"type_id": "80", "type_name": "伦理三级"},
            {"type_id": "81", "type_name": "AV解说"},
            {"type_id": "82", "type_name": "SM调教"},
            {"type_id": "84", "type_name": "极品媚黑"},
            {"type_id": "85", "type_name": "女同性恋"},
            {"type_id": "86", "type_name": "网红头条"},
            {"type_id": "87", "type_name": "人妖系列"},
            {"type_id": "88", "type_name": "韩国主播"},
            {"type_id": "89", "type_name": "VR视角"},
            {"type_id": "90", "type_name": "欧美无码"},
            {"type_id": "33", "type_name": "精品推荐"},
            {"type_id": "34", "type_name": "国产主播2"},
            {"type_id": "35", "type_name": "国产乱伦"},
            {"type_id": "36", "type_name": "自拍偷拍"},
            {"type_id": "38", "type_name": "网曝事件"},
            {"type_id": "39", "type_name": "传媒探花"},
            {"type_id": "41", "type_name": "AV解说2"},
            {"type_id": "42", "type_name": "中文字幕2"},
            {"type_id": "43", "type_name": "制服诱惑2"},
            {"type_id": "44", "type_name": "淫妻作乐"},
            {"type_id": "45", "type_name": "港台辣妹"},
            {"type_id": "46", "type_name": "足浴撩妹"},
            {"type_id": "47", "type_name": "反差母狗"},
            {"type_id": "48", "type_name": "AI换脸"},
            {"type_id": "49", "type_name": "VR视角2"},
            {"type_id": "50", "type_name": "重口性癖"},
            {"type_id": "52", "type_name": "无码流出"},
            {"type_id": "53", "type_name": "丝袜美腿"},
            {"type_id": "54", "type_name": "多人群交"},
            {"type_id": "55", "type_name": "凌辱快感"},
            {"type_id": "56", "type_name": "角色剧情"},
            {"type_id": "57", "type_name": "强奸乱伦2"},
            {"type_id": "58", "type_name": "韩国三级"},
            {"type_id": "59", "type_name": "欧美激情"},
            {"type_id": "60", "type_name": "人妻熟女"},
            {"type_id": "61", "type_name": "主奴调教"},
            {"type_id": "62", "type_name": "动漫卡通"},
            {"type_id": "63", "type_name": "变性伪娘"},
            {"type_id": "64", "type_name": "女同性恋2"},
            {"type_id": "65", "type_name": "野外露出"},
        ]
        result = {"class": classes, "filters": {}}
        try:
            hv = self.homeVideoContent()
            result["list"] = hv.get("list", [])
        except Exception:
            result["list"] = []
        return result

    def homeVideoContent(self):
        return self.categoryContent("67", "1")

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
        pages = re.findall("/vod/type/id/" + re.escape(tid) + r"/page/(\d+)\.html", html or "")
        nums = [int(x) for x in pages if str(x).isdigit() and int(x) < 5000]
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
        # 列表直链到 play
        for m in re.finditer(r'href="([^"]*?/vod/play/id/(\d+)/sid/\d+/nid/\d+\.html)"', html):
            vid = m.group(2)
            if vid in seen:
                continue
            seen.add(vid)
            before = html[max(0, m.start() - 200):m.start()]
            after = html[m.end():m.end() + 500]
            chunk = before + after
            name = ""
            tm = re.search(r'href="[^"]*?/vod/play/id/' + re.escape(vid) + r'/sid/\d+/nid/\d+\.html"[^>]*>([^<]+)</a>', after)
            if tm:
                name = self._unescape(tm.group(1)).strip()
            if not name:
                tm = re.search(r'>([^<]{4,100})</a>', after)
                if tm:
                    name = self._unescape(tm.group(1)).strip()
            if not name:
                for pat in [r'title="([^"]+)"', r'alt="([^"]+)"']:
                    tm = re.search(pat, chunk)
                    if tm:
                        name = self._unescape(tm.group(1)).strip()
                        break
            if self._bad_name(name):
                continue
            pic = ""
            pm = re.search(r'(?:data-original|data-src|src)="(https?://[^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"', after, re.I)
            if not pm:
                pm = re.search(r'(?:data-original|data-src|src)="(https?://[^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"', chunk, re.I)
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
        # 优先 play 页拿标题；也可走 detail 若存在
        html = self._get("%s/index.php/vod/play/id/%s/sid/1/nid/1.html" % (self.base, vid))
        if not html:
            html = self._get("%s/index.php/vod/detail/id/%s.html" % (self.base, vid))
        if not html:
            return {"list": []}
        name = ""
        m = re.search(r"<title>([^<]+)</title>", html)
        if m:
            t = self._unescape(m.group(1))
            t = re.sub(u"^正在线播放", "", t)
            t = re.sub(u"_?\\+*\\s*教师妈妈.*$", "", t)
            t = re.sub(u"\\s*第\\d+集.*$", "", t)
            name = t.strip(" -_")
        if self._bad_name(name):
            return {"list": []}
        pic = ""
        m = re.search(r'(?:data-original|data-src|src)="(https?://[^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"', html, re.I)
        if m:
            pic = m.group(1)
        seen = set()
        plays = []
        for sid, nid in re.findall(
                "/vod/play/id/" + re.escape(vid) + r"/sid/(\d+)/nid/(\d+)\.html", html):
            if (sid, nid) not in seen:
                seen.add((sid, nid))
                plays.append((sid, nid))
        if not plays:
            plays = [("1", "1")]
        # 演员/导演/类型取 play 页 player_aaaa 的 vod_data（站内自带，空则留空不编造）
        actor = ""
        director = ""
        vclass = ""
        mm = re.search(r"player_aaaa\s*=\s*(\{.+?\})\s*;?\s*</script>", html, re.S)
        if mm:
            try:
                dd = json.loads(mm.group(1))
                vd = dd.get("vod_data") or {}
                actor = _txt(vd.get("vod_actor") or "")
                director = _txt(vd.get("vod_director") or "")
                vclass = _txt(vd.get("vod_class") or "")
            except Exception:
                pass
        if actor:
            actor = " ".join(u'[a=cr:{"name":"%s"}/]%s[/a]' % (a, a)
                             for a in re.split(u"[,、/ ]+", actor) if a)
        content = name
        if vclass:
            content = name + u"\n类型：" + vclass if name else vclass
        parts = []
        for i, (sid, nid) in enumerate(plays, 1):
            label = u"第%d集" % i if len(plays) > 1 else u"正片"
            parts.append("%s$%s/%s/%s" % (label, vid, sid, nid))
        # 播放串按线 ≤1900B（utf-8 字节）分段，同名重复
        lines_from = []
        lines_url = []
        cur = []
        cur_len = 0
        for p in parts:
            b = _blen(p) + (1 if cur else 0)
            if cur and cur_len + b > 1900:
                lines_from.append(u"线路1")
                lines_url.append("#".join(cur))
                cur = []
                cur_len = 0
            cur.append(p)
            cur_len += _blen(p) + 1
        if cur:
            lines_from.append(u"线路1")
            lines_url.append("#".join(cur))
        return {
            "list": [{
                "vod_id": vid,
                "vod_name": name or vid,
                "vod_pic": pic,
                "vod_actor": actor,
                "vod_director": director,
                "vod_content": content,
                "vod_play_from": "$$$".join(lines_from),
                "vod_play_url": "$$$".join(lines_url),
            }]
        }

    def searchContent(self, key, quick=False, pg="1"):
        pg = str(pg or "1")
        q = _q(key, safe="")
        if pg == "1":
            path = "%s/index.php/vod/search/wd/%s.html" % (self.base, q)
        else:
            path = "%s/index.php/vod/search/wd/%s/page/%s.html" % (self.base, q, pg)
        html = self._get(path)
        videos = self._parse_list(html or "")
        pages = re.findall(r"/page/(\d+)\.html", html or "")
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
        if not raw:
            return {"parse": 1, "jx": 0, "url": self.host + self.base + "/", "header": header}
        parts = raw.strip("/").split("/")
        if len(parts) >= 3:
            vid, sid, nid = parts[0], parts[1], parts[2]
        elif len(parts) == 1:
            vid, sid, nid = parts[0], "1", "1"
        else:
            return {"parse": 1, "jx": 0, "url": self.host + self.base + "/", "header": header}
        path = "%s/index.php/vod/play/id/%s/sid/%s/nid/%s.html" % (self.base, vid, sid, nid)
        header["Referer"] = self.host + path
        html = self._get(path)
        play_url = ""
        m = re.search(r"player_aaaa\s*=\s*(\{.+?\})\s*;?\s*</script>", html or "", re.S)
        if m:
            try:
                d = json.loads(m.group(1))
                play_url = self._decode_player_url(d.get("url"), d.get("encrypt"))
            except Exception:
                pass
        if not play_url:
            ms = re.findall(r'https?://[^\s"\']+\.m3u8[^\s"\']*', html or "")
            play_url = ms[0] if ms else ""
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
            return [500, "text/plain", str(e)[:200].encode("utf-8")]

    def _clean_m3u8(self, content, base_url=""):
        if not content or "#EXTM3U" not in content:
            return content
        parsed = _urlparse(base_url)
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
                        s = s.replace('URI="%s"' % uri, 'URI="%s"' % (_urljoin(base_dir, uri)))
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
