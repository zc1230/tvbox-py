# coding=utf-8
try:
    from base.spider import Spider as BaseSpider
except:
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

import re, time, sys as _sys
try:
    from urllib.parse import quote, urljoin, urlparse
    from urllib.request import Request, urlopen
except ImportError:
    from urllib import quote
    from urlparse import urljoin, urlparse
    from urllib2 import Request, urlopen

try:
    _STR = basestring
except NameError:
    _STR = str


def _txt(s):
    if s is None:
        return ""
    if isinstance(s, bytes):
        try:
            return s.decode("utf-8")
        except Exception:
            return s.decode("utf-8", "ignore")
    if isinstance(s, _STR):
        try:
            if isinstance(s, unicode):
                return s
        except NameError:
            return s
        return s
    try:
        return unicode(s)
    except Exception:
        try:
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


def _q(s):
    t = _txt(s)
    try:
        return quote(t.encode("utf-8"))
    except Exception:
        return quote(t)


def _html_unescape(s):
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


def _json_str(s):
    if not s:
        return ""
    if "\\" not in s:
        return s
    try:
        import json as _json
        return _json.loads('"' + s + '"')
    except Exception:
        pass
    try:
        def _rep(m):
            try:
                return unichr(int(m.group(1), 16))
            except NameError:
                return chr(int(m.group(1), 16))
        return re.sub(r"\\u([0-9a-fA-F]{4})", _rep, s)
    except Exception:
        return s


def _norm_play_id(pid):
    if pid is None:
        return ""
    if isinstance(pid, dict):
        for _k in ("url", "id", "playUrl", "play_url"):
            if pid.get(_k):
                return _norm_play_id(pid.get(_k))
        return ""
    if isinstance(pid, (list, tuple)):
        if not pid:
            return ""
        return _norm_play_id(pid[0])
    s = _txt(pid).strip()
    if not s:
        return ""
    if s.startswith("http"):
        return s
    if "$" in s:
        return s.split("$", 1)[1]
    return s


_BIG = {"type": "rect", "ratio": 1.33}


try:
    _PY2 = (_sys.version_info[0] == 2)
except Exception:
    _PY2 = False


def _enc(v):
    u"""盒端 Jython 2.7 的 urllib2 不接受 unicode 的 URL 与请求头值，
    这里统一归一为字节串；py3 侧保持 str 不变。"""
    if v is None or isinstance(v, str):
        return v
    if _PY2:
        try:
            if isinstance(v, unicode):
                try:
                    return v.encode("utf-8")
                except Exception:
                    return v
        except NameError:
            pass
        try:
            return unicode(v).encode("utf-8")
        except Exception:
            pass
    try:
        return str(v)
    except Exception:
        return v


def _as_bytes(s):
    if isinstance(s, bytes):
        return s
    try:
        return s.encode("utf-8")
    except Exception:
        return b""


def _hdrs(h):
    if not h:
        return h
    try:
        return dict((_enc(k), _enc(v)) for k, v in h.items())
    except Exception:
        return h


class Spider(BaseSpider):
    def getName(self):
        return u"熟女与老头"

    def init(self, extend=""):
        self.host = "https://www.mzdmm1.top"
        self.prefix = "/go"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": self.host + self.prefix + "/",
            "Accept-Language": "zh-CN,zh;q=0.9"
        }
        self.skip_tids = {"83"}

    def getDependence(self):
        return ""

    def _get(self, url, retry=2):
        for i in range(retry + 1):
            try:
                req = Request(_enc(url), headers=_hdrs(self.headers))
                resp = urlopen(req, timeout=12)
                try:
                    return resp.read().decode("utf-8", errors="ignore")
                finally:
                    try:
                        resp.close()
                    except Exception:
                        pass
            except Exception as e:
                partial = getattr(e, "partial", "")
                if partial:
                    try:
                        return partial.decode("utf-8", errors="ignore")
                    except Exception:
                        pass
                if i == retry:
                    return ""
                time.sleep(0.4)
        return ""

    def homeContent(self, filter=None):
        classes = [
            {"type_id": "33", "type_name": u"精品推荐"},
            {"type_id": "67", "type_name": u"国产视频"},
            {"type_id": "68", "type_name": u"中文字幕"},
            {"type_id": "69", "type_name": u"国产传媒"},
            {"type_id": "70", "type_name": u"日本有码"},
            {"type_id": "71", "type_name": u"日本无码"},
            {"type_id": "72", "type_name": u"强奸乱伦"},
            {"type_id": "73", "type_name": u"制服诱惑"},
            {"type_id": "74", "type_name": u"国产主播"},
            {"type_id": "75", "type_name": u"激情动漫"},
            {"type_id": "76", "type_name": u"明星换脸"},
            {"type_id": "77", "type_name": u"抖阴视频"},
            {"type_id": "78", "type_name": u"女优明星"},
            {"type_id": "79", "type_name": u"网曝黑料"},
            {"type_id": "80", "type_name": u"伦理三级"},
            {"type_id": "81", "type_name": u"AV解说"},
            {"type_id": "82", "type_name": u"SM调教"},
            {"type_id": "84", "type_name": u"极品媚黑"},
            {"type_id": "85", "type_name": u"女同性恋"},
            {"type_id": "86", "type_name": u"网红头条"},
            {"type_id": "34", "type_name": u"国产主播"},
            {"type_id": "35", "type_name": u"国产乱伦"},
            {"type_id": "36", "type_name": u"自拍偷拍"},
            {"type_id": "38", "type_name": u"网曝事件"},
            {"type_id": "39", "type_name": u"传媒探花"},
            {"type_id": "42", "type_name": u"中文字幕"},
            {"type_id": "43", "type_name": u"制服诱惑"},
            {"type_id": "44", "type_name": u"淫妻作乐"},
            {"type_id": "45", "type_name": u"港台辣妹"},
            {"type_id": "46", "type_name": u"足浴撩妹"},
            {"type_id": "47", "type_name": u"反差母狗"},
            {"type_id": "48", "type_name": u"AI换脸"},
            {"type_id": "49", "type_name": u"VR视角"},
            {"type_id": "50", "type_name": u"重口性癖"},
            {"type_id": "52", "type_name": u"无码流出"},
            {"type_id": "53", "type_name": u"丝袜美腿"},
            {"type_id": "54", "type_name": u"多人群交"},
            {"type_id": "55", "type_name": u"凌辱快感"},
            {"type_id": "56", "type_name": u"角色剧情"},
            {"type_id": "58", "type_name": u"韩国三级"},
            {"type_id": "59", "type_name": u"欧美激情"},
            {"type_id": "60", "type_name": u"人妻熟女"},
            {"type_id": "61", "type_name": u"主奴调教"},
            {"type_id": "62", "type_name": u"动漫卡通"},
            {"type_id": "63", "type_name": u"变性伪娘"},
            {"type_id": "65", "type_name": u"野外露出"},
        ]
        lst = []
        try:
            lst = self.categoryContent(classes[0]["type_id"], "1").get("list", [])
        except Exception:
            lst = []
        return {"class": classes, "filters": {}, "list": lst}

    def homeVideoContent(self):
        return {"list": self.categoryContent("67", "1").get("list", [])}

    def categoryContent(self, tid, pg, filter=None, extend=None):
        if str(tid) in self.skip_tids:
            return {"page": int(pg or 1), "pagecount": 1, "limit": 0, "total": 0, "list": []}
        pg = str(pg or "1")
        if pg == "1":
            url = "%s%s/index.php/vod/type/id/%s.html" % (self.host, self.prefix, tid)
        else:
            url = "%s%s/index.php/vod/type/id/%s/page/%s.html" % (self.host, self.prefix, tid, pg)
        html = self._get(url)
        if not html:
            return {"page": int(pg), "pagecount": 1, "limit": 0, "total": 0, "list": []}
        videos = self._parse_list(html)
        pagecount = 1
        if ("/page/%s.html" % (int(pg) + 1)) in html:
            pagecount = int(pg) + 1
        for _pm in re.finditer(r"/page/(\d+)\.html", html):
            try:
                _pn = int(_pm.group(1))
                if _pn > pagecount:
                    pagecount = _pn
            except Exception:
                pass
        return {"page": int(pg), "pagecount": pagecount, "limit": 24, "total": pagecount * 24, "list": videos}

    def _parse_list(self, html):
        videos = []
        pattern = r'<div class="video-play[^"]*">\s*<a href="(/go/index\.php/vod/play/id/(\d+)/[^"]*)"[^>]*title="([^"]*)"[^>]*>\s*<img[^>]+src="([^"]+)"'
        for m in re.finditer(pattern, html, re.S):
            href, vid, name, pic = m.groups()
            name = self._unescape(name).strip()
            if not name or len(name) < 2:
                continue
            videos.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": self._abs_pic(pic),
                "vod_remarks": "",
                "style": dict(_BIG)
            })
        if not videos:
            for m in re.finditer(r'href="(/go/index\.php/vod/play/id/(\d+)/[^"]*)"[^>]*title="([^"]*)"', html):
                href, vid, name = m.groups()
                name = self._unescape(name).strip()
                if name and len(name) >= 2:
                    videos.append({"vod_id": vid, "vod_name": name, "vod_pic": "", "vod_remarks": "", "style": dict(_BIG)})
        seen = set()
        uniq = []
        for v in videos:
            if v["vod_id"] not in seen:
                seen.add(v["vod_id"])
                uniq.append(v)
        return uniq

    def _unescape(self, s):
        return _html_unescape(s)

    def _abs_pic(self, pic):
        if not pic:
            return ""
        if pic.startswith("http"):
            return pic
        if pic.startswith("//"):
            return "https:" + pic
        return urljoin(self.host, pic)

    def _resolve_m3u8(self, url):
        u"""主列表含相对路径时，解析出真正的媒体 m3u8 绝对地址"""
        if not url or ".m3u8" not in url:
            return url
        body = self._get(url)
        if not body:
            return url
        # 已是媒体列表
        if "#EXTINF" in body and "#EXT-X-STREAM-INF" not in body:
            return url
        # 主列表：取第一条子列表并转绝对
        for line in body.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if ".m3u8" in line:
                if line.startswith("http"):
                    return line
                return urljoin(url, line)
        return url

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        vod_id = str(ids[0] if isinstance(ids, (list, tuple)) else ids)
        url = "%s%s/index.php/vod/play/id/%s/sid/1/nid/1.html" % (self.host, self.prefix, vod_id)
        html = self._get(url)
        if not html:
            return {"list": []}
        name = ""
        play_url = ""
        m_url = re.search(r'"url"\s*:\s*"(https?:\\/\\/[^"]+\.m3u8[^"]*)"', html)
        if m_url:
            play_url = m_url.group(1).replace("\\/", "/")
        if not play_url:
            m3 = re.search(r'(https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*)', html)
            if m3:
                play_url = m3.group(1)
        m_name = re.search(r'"vod_name"\s*:\s*"((?:\\.|[^"\\])*)"', html)
        if m_name:
            name = _json_str(m_name.group(1))
            if not name:
                name = self._unescape(m_name.group(1))
        if not name:
            m2 = re.search(r"<title>([^<]+)</title>", html)
            if m2:
                name = self._unescape(m2.group(1)).split("_")[0].replace(u"正在线播放", "").strip()
        pic = ""
        m4 = re.search(r'<img[^>]+src="(https?://[^"]+)"', html)
        if m4:
            pic = m4.group(1)
        if play_url:
            play_url = self._resolve_m3u8(play_url)
        if not play_url:
            play_url = url
        return {
            "list": [{
                "vod_id": vod_id,
                "vod_name": name or (u"视频%s" % vod_id),
                "vod_pic": pic,
                "vod_content": name,
                "vod_play_from": u"线路1",
                "vod_play_url": u"正片$%s" % play_url
            }]
        }

    def searchContent(self, key, quick=False, pg="1"):
        pg = str(pg or "1")
        if pg == "1":
            url = "%s%s/index.php/vod/search.html?wd=%s" % (self.host, self.prefix, _q(key))
        else:
            url = "%s%s/index.php/vod/search/page/%s/wd/%s.html" % (self.host, self.prefix, pg, _q(key))
        html = self._get(url)
        if not html:
            return {"list": [], "page": int(pg), "pagecount": 1, "limit": 0, "total": 0}
        videos = self._parse_list(html)
        pagecount = 1
        for _pm in re.finditer(r"/vod/search/page/(\d+)/wd/", html):
            try:
                _pn = int(_pm.group(1))
                if _pn > pagecount:
                    pagecount = _pn
            except Exception:
                pass
        return {"list": videos, "page": int(pg), "pagecount": pagecount, "limit": 24, "total": pagecount * 24}

    def playerContent(self, flag, id, vipFlags=None):
        url = _norm_play_id(id)
        header = {
            "User-Agent": self.headers["User-Agent"],
            "Referer": self.host + self.prefix + "/",
            "Origin": self.host
        }
        if not url:
            return {"parse": 1, "jx": 0, "url": self.host + self.prefix + "/"}
        if url.startswith("/"):
            url = urljoin(self.host, url)
        if not url.startswith("http"):
            play_page = "%s%s/index.php/vod/play/id/%s/sid/1/nid/1.html" % (self.host, self.prefix, url)
            html = self._get(play_page)
            m_url = re.search(r'"url"\s*:\s*"(https?:\\/\\/[^"]+\.m3u8[^"]*)"', html or "")
            if m_url:
                url = m_url.group(1).replace("\\/", "/")
            if not url.startswith("http"):
                m3 = re.search(r'(https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*)', html or "")
                if m3:
                    url = m3.group(1)
                else:
                    return {"parse": 1, "jx": 0, "url": play_page}
        if ".m3u8" in url:
            url = self._resolve_m3u8(url)
            proxy = self._proxy_m3u8_url(url)
            return {"parse": 0, "jx": 0, "url": proxy, "header": header}
        if self.isVideoFormat(url):
            return {"parse": 0, "jx": 0, "url": url, "header": header}
        return {"parse": 1, "jx": 0, "url": url}

    def _proxy_m3u8_url(self, url):
        try:
            if hasattr(self, "getProxyUrl"):
                base = self.getProxyUrl()
                if not base:
                    return url
                if "?" in base:
                    return base + "&url=" + _q(url) + "&type=m3u8"
                return base + "?url=" + _q(url) + "&type=m3u8"
        except Exception:
            pass
        return url

    def localProxy(self, param):
        try:
            if isinstance(param, dict):
                url = param.get("url") or param.get("u") or ""
            else:
                url = str(param) if param else ""
            url = _txt(url)
            if not url:
                return [404, "text/plain", _as_bytes("")]
            hdrs = _hdrs(dict(self.headers))
            req = Request(_enc(url), headers=hdrs)
            resp = urlopen(req, timeout=12)
            try:
                content = _txt(resp.read())
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
            # 若仍是主列表，再解析一次
            if "#EXT-X-STREAM-INF" in content and "#EXTINF" not in content:
                for line in content.splitlines():
                    line = line.strip()
                    if line and not line.startswith("#") and ".m3u8" in line:
                        sub = line if line.startswith("http") else urljoin(url, line)
                        req2 = Request(_enc(sub), headers=hdrs)
                        resp2 = urlopen(req2, timeout=12)
                        try:
                            content = _txt(resp2.read())
                        finally:
                            try:
                                resp2.close()
                            except Exception:
                                pass
                        url = sub
                        break
            cleaned = self._clean_m3u8(content, url)
            return [200, "application/vnd.apple.mpegurl", _as_bytes(cleaned)]
        except Exception as e:
            return [500, "text/plain", _as_bytes(_txt(e)[:200])]

    def _clean_m3u8(self, content, base_url=""):
        if not content or "#EXTM3U" not in content:
            return content
        parsed = urlparse(base_url)
        base_origin = "%s://%s" % (parsed.scheme, parsed.netloc)
        lines = [l.strip() for l in content.splitlines()]
        # 找到第一个真正的 AES-128 KEY（非 METHOD=NONE）位置，前面全是贴片
        real_start = 0
        for i, line in enumerate(lines):
            if line.startswith("#EXT-X-KEY") and "AES-128" in line and "METHOD=NONE" not in line:
                real_start = i
                break
        # 保留头部标签 + 从 real_start 开始的内容
        header = []
        for line in lines:
            if line.startswith("#EXTM3U") or line.startswith("#EXT-X-VERSION") or \
               line.startswith("#EXT-X-TARGETDURATION") or line.startswith("#EXT-X-PLAYLIST-TYPE") or \
               line.startswith("#EXT-X-MEDIA-SEQUENCE"):
                header.append(line)
            elif line.startswith("#EXTINF") or line.startswith("#EXT-X-KEY") or \
                 line.startswith("#EXT-X-DISCONTINUITY") or (line and not line.startswith("#")):
                break
        body_lines = lines[real_start:] if real_start > 0 else lines
        out = list(header)
        if "#EXT-X-MEDIA-SEQUENCE" not in "\n".join(out):
            out.append("#EXT-X-MEDIA-SEQUENCE:0")
        i = 0
        while i < len(body_lines):
            line = body_lines[i]
            if line.startswith("#EXT-X-KEY"):
                if "METHOD=NONE" in line:
                    i += 1
                    continue
                m = re.search(r'URI="([^"]+)"', line)
                if m:
                    key_uri = m.group(1)
                    if key_uri.startswith("/"):
                        line = line.replace('URI="%s"' % key_uri, 'URI="%s"' % (base_origin + key_uri))
                    elif not key_uri.startswith("http"):
                        line = line.replace('URI="%s"' % key_uri, 'URI="%s"' % urljoin(base_url, key_uri))
                out.append(line)
                i += 1
                continue
            if line.startswith("#EXTINF:"):
                next_line = body_lines[i + 1] if i + 1 < len(body_lines) else ""
                # 跳过仍是贴片目录的段
                if next_line and ("/20261008/" in next_line or "/7Lzh4PuW/" in next_line):
                    i += 2
                    continue
                out.append(line)
                if next_line:
                    if next_line.startswith("/") and not next_line.startswith("//"):
                        next_line = base_origin + next_line
                    out.append(next_line)
                    i += 2
                    continue
            elif line.startswith("#EXT-X-DISCONTINUITY"):
                # 跳过贴片后的 discontinuity（已切到正片）
                i += 1
                continue
            elif line.startswith("#EXT-X-ENDLIST"):
                out.append(line)
                i += 1
            else:
                if line and not line.startswith("#"):
                    if line.startswith("/") and not line.startswith("//"):
                        line = base_origin + line
                    if "/20261008/" not in line and "/7Lzh4PuW/" not in line:
                        out.append(line)
                elif line.startswith("#"):
                    out.append(line)
                i += 1
        return "\n".join(out)

    def _is_ad_segment(self, url, duration):
        if not url:
            return False
        low = url.lower()
        if any(k in low for k in ["ad", "gg", "adv", "preroll", "ads", "banner"]):
            return True
        if duration > 0 and duration <= 1.5:
            return True
        return False

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mkv)(\?|$)", url or "", re.I))

    def manualVideoCheck(self):
        return 0
