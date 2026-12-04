# -*- coding: utf-8 -*-
"""
护士AV (T4)
站点: https://vip.hushiav9.cc/a  (MacCMS)
检修: f-string 全改 % 格式化(Jython2.7 编译致命) / urllib 双回退 /
      with urlopen 改 try-finally / homeContent 补 list /
      分类文件夹化(7 资源组 -> 子分类) / 全卡横版大图
"""
import re
import time
import json

# ---------------- 兼容层 ----------------
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def getName(self):
            return ""
        def init(self, extend=""):
            pass
        def homeContent(self, filter=None):
            return {}
        def homeVideoContent(self):
            return {}
        def categoryContent(self, tid, pg, filter=None, extend=None):
            return {}
        def detailContent(self, ids):
            return {}
        def searchContent(self, key, quick=False, pg="1"):
            return {}
        def playerContent(self, flag, id, vipFlags=None):
            return {}
        def localProxy(self, param):
            return [404, "text/plain", ""]
        def getDependence(self):
            return ""
        def isVideoFormat(self, url):
            return False
        def manualVideoCheck(self):
            return 0

try:
    import urllib.request as _ureq
    import urllib.error as _uerr
except ImportError:
    import urllib2 as _ureq
    import urllib2 as _uerr

try:
    from urllib.parse import quote as _quote, urljoin as _urljoin, urlparse as _urlparse
except ImportError:
    from urllib import quote as _quote
    from urlparse import urljoin as _urljoin, urlparse as _urlparse

try:
    _unicode = unicode
except NameError:
    _unicode = str

try:
    import html as _html_mod
    _HAS_HTML = True
except ImportError:
    _html_mod = None
    _HAS_HTML = False

# ---------------- 常量 ----------------
HOST = "https://vip.hushiav9.cc"
PREFIX = "/a"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
HEADERS = {
    "User-Agent": UA,
    "Referer": HOST + PREFIX + "/",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Accept-Encoding": "identity",
}
TIMEOUT = 12
PAGE_SIZE = 12

# 横版大图(单层, 不包 style 键)
_BIG = {"type": "rect", "ratio": 1.33}

# 7 资源组 -> 子分类(站内导航实测)
_GROUPS = [
    ("386", "黄瓜资源", [("387", "国产自拍"), ("388", "日本无码"),
                        ("389", "主播系列"), ("390", "AI短剧"), ("391", "欧美")]),
    ("244", "55资源", [("266", "AV解说"), ("254", "国产自拍"), ("255", "熟女人妻"),
                      ("256", "萝莉少女"), ("257", "百合剧情"), ("258", "美乳巨乳"),
                      ("259", "强歼乱伦"), ("260", "抖音视频"), ("261", "韩国主播"),
                      ("262", "网红头条"), ("263", "网曝黑料"), ("264", "欧美无码")]),
    ("358", "番茄资源", [("369", "高清有码"), ("368", "动漫精选"), ("367", "学生妹"),
                        ("366", "中文字幕"), ("365", "高清无码"), ("364", "黑料网曝"),
                        ("363", "主播网红"), ("362", "乱伦系列"), ("361", "国产精品"),
                        ("360", "偷拍自拍"), ("359", "欧美精品")]),
    ("119", "不卡资源", [("120", "国产视频"), ("121", "中文字幕"), ("122", "国产传媒"),
                        ("123", "日本有码"), ("124", "日本无码"), ("125", "欧美无码"),
                        ("126", "强干乱伦"), ("127", "制服诱惑"), ("128", "国产主播"),
                        ("129", "激情动漫"), ("130", "明星换脸"), ("131", "抖阴视频")]),
    ("286", "兔儿资源", [("304", "精品推荐"), ("305", "主播秀色"), ("306", "日本有码"),
                        ("307", "日本无码"), ("308", "中文字幕"), ("309", "童颜巨乳"),
                        ("310", "性感人妻"), ("311", "强歼乱伦"), ("312", "欧美情色"),
                        ("313", "三级伦理"), ("314", "卡通动漫"), ("315", "丝袜OL")]),
    ("370", "森林资源", [("371", "精品推荐"), ("372", "国产情色"), ("373", "亚洲无码"),
                        ("374", "亚洲有码"), ("375", "中文字幕"), ("376", "强*乱伦"),
                        ("377", "欧美精品"), ("378", "萝莉少女"), ("379", "日本精品"),
                        ("380", "Cosplay"), ("381", "野外露出"), ("382", "网红流出")]),
    ("329", "库库资源", [("330", "日本有码"), ("331", "无码中文"), ("332", "有码中文"),
                        ("333", "日本无码"), ("334", "国产视频"), ("335", "欧美高清"),
                        ("336", "动漫剧情")]),
]
_GROUP_MAP = dict([(g[0], g[2]) for g in _GROUPS])


def _s(v):
    if v is None:
        return ""
    if isinstance(v, _unicode):
        return v
    try:
        return str(v)
    except Exception:
        return ""


def _quote_u(s):
    s = _s(s)
    if isinstance(s, _unicode):
        try:
            s = s.encode("utf-8")
        except Exception:
            pass
    return _quote(s)


def _clean(s):
    s = _s(s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _unescape(s):
    s = _s(s)
    if not s:
        return ""
    if _HAS_HTML:
        try:
            return _html_mod.unescape(s)
        except Exception:
            pass
    try:
        from HTMLParser import HTMLParser
        return HTMLParser().unescape(s)
    except Exception:
        return s


def _abs_url(u):
    u = _s(u).strip()
    if not u:
        return ""
    if u.startswith("http"):
        return u
    if u.startswith("//"):
        return "https:" + u
    if u.startswith("/"):
        return HOST + u
    return HOST + PREFIX + "/" + u


def _fetch(url, headers=None, timeout=TIMEOUT):
    req = _ureq.Request(url, headers=headers or HEADERS)
    resp = None
    try:
        resp = _ureq.urlopen(req, timeout=timeout)
        body = resp.read()
        try:
            return body.decode("utf-8", "ignore")
        except Exception:
            return body.decode("gbk", "ignore")
    except Exception:
        return ""
    finally:
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass


def _fetch_bytes(url, headers=None, timeout=TIMEOUT):
    req = _ureq.Request(url, headers=headers or HEADERS)
    resp = None
    try:
        resp = _ureq.urlopen(req, timeout=timeout)
        return resp.read()
    except Exception:
        return b""
    finally:
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass


class Spider(BaseSpider):
    def getName(self):
        return "护士AV"

    def init(self, extend=""):
        pass

    def getDependence(self):
        return ""

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mkv)(\?|$)", _s(url), re.I))

    def manualVideoCheck(self):
        return 0

    # ---------------- 内部 ----------------
    def _get(self, path, retry=1):
        url = path if path.startswith("http") else HOST + PREFIX + path
        for i in range(retry + 1):
            body = _fetch(url)
            if body and "404 Not Found" not in body[:200]:
                return body
            if i < retry:
                time.sleep(0.3)
        return ""

    def _parse_list(self, html):
        videos = []
        if not html:
            return videos
        for m in re.finditer(
            r'href="%s/index\.php/vod/detail/id/(\d+)[^"]*"[\s\S]{0,600}?data-original="([^"]*)"[\s\S]{0,200}?alt="([^"]*)"'
            % re.escape(PREFIX),
            html,
        ):
            vid, pic, name = m.group(1), m.group(2), _unescape(m.group(3)).strip()
            if len(name) < 2:
                continue
            if any(k in name for k in ("萝莉", "幼女")):
                continue
            videos.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": _abs_url(pic),
                "vod_remarks": "",
                "style": dict(_BIG),
            })
        if not videos:
            for m in re.finditer(
                r'href="%s/index\.php/vod/detail/id/(\d+)[^"]*"' % re.escape(PREFIX),
                html,
            ):
                vid = m.group(1)
                chunk = html[m.start():m.start() + 800]
                pic = ""
                pm = re.search(r'data-original="([^"]+)"', chunk)
                if pm:
                    pic = pm.group(1)
                name = ""
                nm = re.search(r'class="vod-name"[^>]*>([\s\S]*?)</div>', chunk)
                if nm:
                    name = _unescape(re.sub(r"<[^>]+>", "", nm.group(1))).strip()
                if not name:
                    continue
                if len(name) < 2:
                    continue
                if any(k in name for k in ("萝莉", "幼女")):
                    continue
                videos.append({
                    "vod_id": vid,
                    "vod_name": name,
                    "vod_pic": _abs_url(pic),
                    "vod_remarks": "",
                    "style": dict(_BIG),
                })
        seen = set()
        uniq = []
        for v in videos:
            if v["vod_id"] in seen:
                continue
            seen.add(v["vod_id"])
            uniq.append(v)
        return uniq

    # ---------------- 首页 ----------------
    def homeContent(self, filter=None):
        classes = [
            {"type_id": "group@" + gid, "type_name": gname}
            for gid, gname, _subs in _GROUPS
        ]
        vods = []
        try:
            html = self._get("/index.php/vod/type/id/387.html")
            vods = self._parse_list(html)[:24]
        except Exception:
            vods = []
        return {"class": classes, "filters": {}, "list": vods}

    def homeVideoContent(self):
        try:
            html = self._get("/index.php/vod/type/id/387.html")
            return {"list": self._parse_list(html)[:24]}
        except Exception:
            return {"list": []}

    # ---------------- 分类 ----------------
    def _folder_cards(self, gid):
        cards = []
        for cid, cname in _GROUP_MAP.get(gid, []):
            cards.append({
                "vod_id": "cat@" + cid,
                "vod_name": cname,
                "vod_pic": "",
                "vod_remarks": "",
                "vod_tag": "folder",
                "style": dict(_BIG),
            })
        return cards

    def _video_list(self, cid, pg):
        pg = max(1, int(pg or 1))
        if pg == 1:
            path = "/index.php/vod/type/id/%s.html" % cid
        else:
            path = "/index.php/vod/type/id/%s/page/%s.html" % (cid, pg)
        html = self._get(path)
        videos = self._parse_list(html)
        pagecount = pg
        if html:
            m = re.search(r"当前\s*\d+\s*/\s*(\d+)\s*页", html)
            if m:
                try:
                    pagecount = max(pg, int(m.group(1)))
                except Exception:
                    pagecount = pg
            elif len(videos) >= PAGE_SIZE:
                pagecount = pg + 1
        return {
            "list": videos,
            "page": pg,
            "pagecount": pagecount,
            "limit": PAGE_SIZE,
            "total": pagecount * PAGE_SIZE,
        }

    def categoryContent(self, tid, pg, filter=None, extend=None):
        tid = _s(tid)
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        try:
            # 资源组 -> 子分类文件夹
            if tid.startswith("group@"):
                gid = tid.split("@", 1)[1]
                cards = self._folder_cards(gid)
                return {
                    "list": cards, "page": 1, "pagecount": 1,
                    "limit": len(cards) or 1, "total": len(cards),
                }
            # 子分类 -> 视频列表
            if tid.startswith("cat@"):
                return self._video_list(tid.split("@", 1)[1], pg)
            # 兼容纯数字 tid
            if tid.isdigit():
                return self._video_list(tid, pg)
            return {"list": [], "page": pg, "pagecount": pg,
                    "limit": PAGE_SIZE, "total": 0}
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg,
                    "limit": PAGE_SIZE, "total": 0}

    # ---------------- 详情 ----------------
    def _tag_links(self, tags):
        links = []
        for tg in tags:
            try:
                target = json.dumps({"name": tg}, ensure_ascii=False)
            except Exception:
                target = '{"name":"%s"}' % tg.replace('"', "")
            links.append('[a=cr:%s/]%s[/a]' % (target, tg))
        return " ".join(links)

    def detailContent(self, ids):
        try:
            if not ids:
                return {"list": []}
            vod_id = _s(ids[0] if isinstance(ids, (list, tuple)) else ids)
            html = self._get("/index.php/vod/detail/id/%s.html" % vod_id)
            if not html:
                return {"list": []}
            name = ""
            m = re.search(r"<h1[^>]*>([^<]+)</h1>", html)
            if m:
                name = _unescape(m.group(1)).strip()
            if not name:
                m = re.search(r"<title>([^<]+)</title>", html)
                if m:
                    name = _unescape(m.group(1))
                    name = re.sub(r"^《|》.*$", "", name)
                    name = name.split("在线")[0].split(" - ")[0].strip()
            pic = ""
            m = re.search(r'data-original="(https?://[^"]+)"', html)
            if m:
                pic = m.group(1)
            else:
                m = re.search(r'data-original="([^"]+)"', html)
                if m:
                    pic = _abs_url(m.group(1))
            # 标签: tag-pill, 去掉 emoji 前缀与播放量
            tags = []
            for p in re.findall(r'<span class="tag-pill">([^<]*)</span>', html):
                t = re.sub(r"^[^\u4e00-\u9fa5a-zA-Z0-9]+", "", _clean(p))
                if not t or "播放量" in t:
                    continue
                if t not in tags:
                    tags.append(t)
            content = self._tag_links(tags) if tags else (name or "")
            remark = ""
            mv = re.search(r"播放量：(\d+)", html)
            if mv:
                remark = "播放%s" % mv.group(1)
            return {
                "list": [{
                    "vod_id": vod_id,
                    "vod_name": name or ("视频" + vod_id),
                    "vod_pic": pic,
                    "vod_content": content,
                    "vod_remarks": remark,
                    "vod_play_from": "线路1",
                    "vod_play_url": "正片$" + vod_id,
                    "style": dict(_BIG),
                }]
            }
        except Exception:
            return {"list": []}

    # ---------------- 搜索 ----------------
    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        try:
            q = _quote_u(key)
            if pg == 1:
                path = "/index.php/vod/search.html?wd=" + q
            else:
                path = "/index.php/vod/search/page/%s/wd/%s.html" % (pg, q)
            videos = self._parse_list(self._get(path))
        except Exception:
            videos = []
        return {
            "list": videos, "page": pg, "pagecount": pg + 1 if len(videos) >= PAGE_SIZE else pg,
            "limit": PAGE_SIZE, "total": len(videos),
        }

    # ---------------- 播放 ----------------
    def _extract_player_url(self, html):
        m = re.search(r"player_aaaa\s*=\s*(\{.+?\})\s*</script>", html or "", re.S)
        if not m:
            return ""
        try:
            return (_s(json.loads(m.group(1)).get("url")) or "").strip()
        except Exception:
            u = re.search(r'"url"\s*:\s*"([^"]+)"', m.group(1))
            if u:
                return u.group(1).replace("\\/", "/")
        return ""

    def _fetch_media(self, url):
        return _fetch(url, headers={"User-Agent": UA, "Referer": HOST + "/"})

    def _resolve_m3u8(self, url):
        if not url or ".m3u8" not in url:
            return url
        body = self._fetch_media(url)
        if not body:
            return url
        if "#EXTINF" in body and "#EXT-X-STREAM-INF" not in body:
            return url
        for line in body.splitlines():
            line = line.strip()
            if line and not line.startswith("#") and ".m3u8" in line:
                return line if line.startswith("http") else _urljoin(url, line)
        return url

    def playerContent(self, flag, id, vipFlags=None):
        header = {"User-Agent": UA, "Referer": HOST + "/"}
        url = ""
        try:
            raw = _s(id)
            if raw.startswith("http"):
                url = self._resolve_m3u8(raw)
            elif raw:
                html = self._get("/index.php/vod/play/id/%s/sid/1/nid/1.html" % raw)
                url = self._extract_player_url(html)
                if url:
                    url = self._resolve_m3u8(url)
        except Exception:
            url = ""
        if not isinstance(url, str):
            url = _s(url)
        if not url:
            return {"parse": 0, "jx": 0, "url": "", "header": header}
        try:
            if ".m3u8" in url and hasattr(self, "getProxyUrl") and self.getProxyUrl():
                base = self.getProxyUrl()
                proxy = base + ("&" if "?" in base else "?") + "url=" + _quote_u(url) + "&type=m3u8"
                return {"parse": 0, "jx": 0, "url": proxy, "header": header}
        except Exception:
            pass
        return {"parse": 0, "jx": 0, "url": url, "header": header}

    def localProxy(self, param):
        try:
            if isinstance(param, dict):
                url = _s(param.get("url") or "")
            else:
                url = _s(param or "").lstrip("?")
                m = re.search(r"(?:^|&)url=([^&]*)", url)
                if m:
                    try:
                        from urllib.parse import unquote as _unq
                    except ImportError:
                        from urllib import unquote as _unq
                    url = _unq(m.group(1))
            if not url:
                return [404, "text/plain", ""]
            body = self._fetch_media(url)
            if not body:
                return [502, "text/plain", "fetch failed"]
            if "#EXT-X-STREAM-INF" in body and "#EXTINF" not in body:
                for line in body.splitlines():
                    line = line.strip()
                    if line and not line.startswith("#") and ".m3u8" in line:
                        sub = line if line.startswith("http") else _urljoin(url, line)
                        nb = self._fetch_media(sub)
                        if nb:
                            body = nb
                            url = sub
                        break
            cleaned = self._clean_m3u8(body, url)
            return [200, "application/vnd.apple.mpegurl", cleaned]
        except Exception as e:
            return [500, "text/plain", _s(e)[:200]]

    def _clean_m3u8(self, content, base_url=""):
        if not content or "#EXTM3U" not in content:
            return content
        try:
            parsed = _urlparse(base_url)
            base_origin = "%s://%s" % (parsed.scheme, parsed.netloc)
        except Exception:
            base_origin = ""
        base_dir = base_url.rsplit("/", 1)[0] + "/"
        out = []
        for line in content.splitlines():
            s = line.strip()
            if not s:
                continue
            if s.startswith("#EXT-X-KEY"):
                mk = re.search(r'URI="([^"]+)"', s)
                if mk:
                    key_uri = mk.group(1)
                    if key_uri.startswith("/"):
                        s = s.replace('URI="%s"' % key_uri, 'URI="%s"' % (base_origin + key_uri))
                    elif not key_uri.startswith("http"):
                        s = s.replace('URI="%s"' % key_uri, 'URI="%s"' % _urljoin(base_dir, key_uri))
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
