# coding=utf-8
import re
import ssl
import json

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    class _BaseSpider(object):
        def __init__(self):
            pass

try:
    import urllib.parse as _urlparse
    import urllib.request as _urlreq
    _urlquote = _urlparse
    _IS_PY2 = False
except Exception:
    # py2: urljoin 在 urlparse, quote 在 urllib, urlopen 在 urllib2
    import urlparse as _urlparse
    import urllib as _urlquote
    import urllib2 as _urlreq
    _IS_PY2 = True

try:
    _UNICODE = unicode
except Exception:
    _UNICODE = str

SITE = "https://mbss3.xyz/"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36")
_BIG = {"type": "rect", "ratio": 1.33}

CLASSES = [
    {"type_id": "20", "type_name": u"在线一区"},
    {"type_id": "21", "type_name": u"国产色情"},
    {"type_id": "22", "type_name": u"主播直播"},
    {"type_id": "23", "type_name": u"亚洲精品"},
    {"type_id": "24", "type_name": u"中文字幕"},
    {"type_id": "25", "type_name": u"人妻熟女"},
    {"type_id": "26", "type_name": u"强奸乱伦"},
    {"type_id": "27", "type_name": u"欧美精品"},
    {"type_id": "28", "type_name": u"成人动漫"},
    {"type_id": "29", "type_name": u"在线二区"},
    {"type_id": "30", "type_name": u"自拍偷拍"},
    {"type_id": "31", "type_name": u"制服丝袜"},
    {"type_id": "32", "type_name": u"变态另类"},
    {"type_id": "33", "type_name": u"AI换脸"},
    {"type_id": "34", "type_name": u"三级伦理"},
    {"type_id": "35", "type_name": u"AV解说"},
    {"type_id": "36", "type_name": u"传媒探花"},
    {"type_id": "37", "type_name": u"美乳巨乳"},
]


def _txt(s):
    if s is None:
        return u""
    if isinstance(s, _UNICODE):
        return s
    try:
        return s.decode("utf-8", "ignore")
    except Exception:
        return u""


def _clean(s):
    s = re.sub(r"<[^>]+>", " ", _txt(s))
    s = s.replace(u"&nbsp;", u" ").replace(u"&quot;", u'"').replace(u"&#39;", u"'")
    s = s.replace(u"&lt;", u"<").replace(u"&gt;", u">").replace(u"&amp;", u"&")
    return re.sub(r"\s+", " ", s).strip()


def _q(s):
    s = _txt(s)
    if _IS_PY2:
        s = s.encode("utf-8")
    return _urlquote.quote(s)


def _abs(base, link):
    link = _txt(link).strip()
    if not link:
        return ""
    if link.startswith("http"):
        return link
    return _urlparse.urljoin(base, link)


def _open(req, timeout):
    try:
        ctx = ssl._create_unverified_context()
    except Exception:
        ctx = None
    if ctx is not None and not _IS_PY2:
        return _urlreq.urlopen(req, timeout=timeout, context=ctx)
    return _urlreq.urlopen(req, timeout=timeout)


class Spider(_BaseSpider):
    def getName(self):
        return u"美不胜收(免翻)"

    def init(self, extend=""):
        return ""

    def getCategory(self):
        return ""

    def getFilter(self):
        return {}

    def action(self, action):
        return ""

    def destroy(self):
        return ""

    def localProxy(self, param):
        return [404, "text/plain", ""]

    def isVideoFormat(self, url):
        text = _txt(url).lower()
        return bool(re.search(r"\.(?:m3u8|mp4|mkv|flv|avi|ts)(?:[?#]|$)", text))

    def _fetch(self, url):
        try:
            req = _urlreq.Request(url, headers={
                "User-Agent": UA,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                "Referer": SITE,
            })
            r = _open(req, 15)
            try:
                data = r.read()
            finally:
                try:
                    r.close()
                except Exception:
                    pass
            return data.decode("utf-8", "ignore")
        except Exception:
            return ""

    def homeContent(self, filter=None, *args):
        html = self._fetch(SITE)
        return {"class": CLASSES, "list": self._parse_cards(html),
                "page": 1, "pagecount": 1, "limit": 20, "total": 9999}

    def homeVideoContent(self, *args):
        html = self._fetch(SITE)
        return {"list": self._parse_cards(html),
                "page": 1, "pagecount": 1, "limit": 20, "total": 9999}

    def categoryContent(self, tid, pg, filter=None, extend=None, *args):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        url = SITE + "index.php/vod/type/id/%s/page/%d.html" % (tid, pg)
        videos = self._parse_cards(self._fetch(url))
        return {"list": videos, "page": pg, "pagecount": 999,
                "limit": len(videos), "total": 9999}

    def _parse_cards(self, html):
        videos = []
        seen = set()
        items = re.findall(r"<li.*?>(.*?)</li>", html or "", re.I | re.S)
        if not items:
            items = re.findall(r"(<a class=\"thumbnail\".*?</div>)", html or "", re.I | re.S)
        for item in items:
            href_match = re.search(r"<a class=\"thumbnail\" href=[\"']([^\"']+)[\"']", item, re.I)
            pic_match = re.search(r"data-original=[\"']([^\"']+)[\"']", item, re.I)
            if not href_match or not pic_match:
                continue
            vod_id = _abs(SITE, href_match.group(1))
            if not vod_id or vod_id in seen:
                continue
            seen.add(vod_id)
            title_match = re.search(r"<h5>\s*<a[^>]*>(.*?)</a>", item, re.I | re.S)
            vod_name = _clean(title_match.group(1)) if title_match else u"未知视频"
            remark_match = re.search(r"<p class=\"vodtitle\">(.*?)</p>", item, re.I | re.S)
            if remark_match:
                raw_remark = _clean(remark_match.group(1))
                date_match = re.search(r"\d{4}-(\d{2}-\d{2})", raw_remark)
                view_match = re.search(u"观看:\s*(\d+)", raw_remark)
                tags = []
                if date_match:
                    tags.append(date_match.group(1))
                if view_match:
                    try:
                        views = int(view_match.group(1))
                    except Exception:
                        views = 0
                    if views >= 10000:
                        tags.append(u"👁%sw" % (round(views / 10000.0, 1),))
                    else:
                        tags.append(u"👁%d" % views)
                vod_remarks = " ".join(tags) if tags else u"高清"
            else:
                vod_remarks = u"高清"
            videos.append({
                "vod_id": vod_id,
                "vod_name": vod_name,
                "vod_pic": _abs(SITE, pic_match.group(1)),
                "vod_remarks": vod_remarks,
                "style": dict(_BIG),
            })
        return videos

    def _play_links(self, html):
        # 详情播放区内的全部播放链接, 按 sid 分线
        lines = []
        seen_lines = {}
        area = html or ""
        m = re.search(r"<div class=\"detail-content\"[^>]*>(.*?)</div>\s*</div>", area, re.S)
        if m:
            area = m.group(1)
        for lm in re.finditer(r"<a[^>]*href=[\"'](/index\.php/vod/play/id/\d+/sid/\d+/nid/\d+\.html)[\"'][^>]*>", area):
            tag = lm.group(0)
            tm = re.search(r"title=[\"']([^\"']+)[\"']", tag)
            name = _clean(tm.group(1)) if tm else u"正片"
            sm = re.search(r"/sid/(\d+)/", lm.group(1))
            sid = sm.group(1) if sm else "1"
            url = _abs(SITE, lm.group(1))
            if sid not in seen_lines:
                seen_lines[sid] = []
                lines.append((sid, seen_lines[sid]))
            # 同一 sid 下同一集去重(详情页播放区常把同一链贴两遍)
            if (name, url) not in seen_lines[sid]:
                seen_lines[sid].append((name, url))
        return lines

    def detailContent(self, ids, *args):
        out = []
        target = ids[0] if isinstance(ids, (list, tuple)) and ids else _txt(ids)
        target = _abs(SITE, target)
        html = self._fetch(target) if target else ""
        title = u""
        pic = u""
        pm = re.search(r"<div[^>]*detail-poster[^>]*>.*?<img[^>]*src=[\"']([^\"']+)[\"'][^>]*alt=[\"']([^\"']*)[\"']", html or "", re.S)
        if pm:
            pic = _abs(SITE, pm.group(1))
            title = _clean(pm.group(2))
        if not title:
            tm = re.search(r"<title>(.*?)</title>", html or "", re.S)
            if tm:
                title = _clean(tm.group(1))
                title = re.sub(u"剧情介绍--.*$", u"", title)
                title = re.sub(u"--美不胜收.*$", u"", title)
                title = title.strip()
        vod_type = u""
        dm = re.search(r"<meta name=\"description\" content=\"([^\"]*)\"", html or "")
        if dm:
            desc = _clean(dm.group(1))
            for c in CLASSES:
                cn = c["type_name"].replace(u" ", u"")
                if desc.replace(u" ", u"").startswith(cn):
                    vod_type = c["type_name"]
                    break
        lines = self._play_links(html)
        parts = []
        for idx, (sid, eps) in enumerate(lines):
            ep_str = "#".join("%s$%s" % (n or u"正片", u) for n, u in eps)
            if len(lines) > 1:
                parts.append((u"在线播放%d" % (idx + 1), ep_str))
            else:
                parts.append((u"在线播放", ep_str))
        if not parts:
            parts = [(u"在线播放", u"正片$%s" % target)]
        out.append({
            "vod_id": target,
            "vod_name": title or u"未知视频",
            "vod_pic": pic,
            "vod_type": vod_type,
            "vod_play_from": "$$$".join(p[0] for p in parts),
            "vod_play_url": "$$$".join(p[1] for p in parts),
        })
        return {"list": out, "page": 1, "pagecount": 1,
                "limit": len(out), "total": len(out)}

    def _player_aaaa_url(self, play_html):
        # 非贪婪 + </script> 锚点: 平铺 JSON 在首个 } 处收尾, 嵌套 JSON
        # (如 vod_data) 时锚点会迫使匹配扩到外层 } 处, 贪婪则会越过
        # 本段吞掉后续 script(实测 334 字节正解被贪婪扩成 1336 字节致解析失败)
        mm = re.search(r"player_aaaa\s*=\s*(\{.*?\})\s*</script>", play_html or "", re.S)
        if not mm:
            mm = re.search(r"player_aaaa\s*=\s*(\{.*?\})", play_html or "")
        if not mm:
            return ""
        try:
            pd = json.loads(mm.group(1))
        except Exception:
            return ""
        url = _txt(pd.get("url") or "").strip()
        if not url:
            return ""
        return _abs(SITE, url)

    def playerContent(self, flag, id, vipFlags=None, *args):
        pid = _txt(id).strip()
        header = {"User-Agent": "Mozilla/5.0", "Referer": SITE}
        best_link = ""
        # id 本身已是播放页时直接解析, 不再当详情页找播放链
        if "/vod/play/" in pid:
            best_link = self._player_aaaa_url(self._fetch(pid))
            if not best_link:
                play_html = self._fetch(pid)
                m3u8_links = re.findall(r"(https?://[^\s'\"]+\.(?:m3u8|mp4))", play_html)
                if m3u8_links:
                    best_link = m3u8_links[0]
        else:
            detail_html = self._fetch(pid)
            play_match = re.search(r"href=[\"'](/index\.php/vod/play/[^\"]+)[\"']", detail_html)
            if play_match:
                play_url = _abs(SITE, play_match.group(1))
                play_html = self._fetch(play_url)
                best_link = self._player_aaaa_url(play_html)
                if not best_link:
                    m3u8_links = re.findall(r"(https?://[^\s'\"]+\.(?:m3u8|mp4))", play_html)
                    if m3u8_links:
                        best_link = m3u8_links[0]
        if not best_link:
            return {"parse": 1, "jx": 0, "url": pid, "header": header}
        return {"parse": 0, "jx": 0, "url": best_link, "header": header}

    def searchContent(self, key, quick=False, pg=1, *args):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        url = SITE + "index.php/vod/search.html?wd=%s" % _q(key)
        if pg > 1:
            url += "&page=%d" % pg
        videos = self._parse_cards(self._fetch(url))
        return {"list": videos, "page": pg, "pagecount": 999,
                "limit": len(videos), "total": 9999}
