# -*- coding: utf-8 -*-
# 51Hub (51hubvod.com) —— 原稿 51Hub_1_du1w.py 就地检修转 T4
# 改动点：py2/py3 双回退、homeContent 补 list、大图、详情补站内演员/类型/简介、
# 简介先 strip 标签再单次 unescape、播放直连优先、超时 12s、分页阈值按实测每页条数。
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
            return False

import re
import time
import json

try:
    from urllib.parse import quote, urljoin, urlparse, parse_qs
except Exception:
    from urllib import quote
    from urlparse import urljoin, urlparse, parse_qs

try:
    import urllib.request as _urlreq
except Exception:
    import urllib2 as _urlreq

try:
    import html as _html_mod
except Exception:
    _html_mod = None
try:
    from HTMLParser import HTMLParser as _HP
except Exception:
    try:
        from html.parser import HTMLParser as _HP
    except Exception:
        _HP = None

try:
    _STR = basestring
except Exception:
    _STR = str

_BIG = {"type": "rect", "ratio": 1.33}

# 常见繁体 -> 简体（仅单字映射，不动假名/英文/数字）
_TRAD2SIMP = {
    u"觀": u"观", u"體": u"体", u"讓": u"让", u"麼": u"么", u"還": u"还",
    u"邊": u"边", u"髮": u"发", u"鬆": u"松", u"對": u"对", u"說": u"说",
    u"話": u"话", u"個": u"个", u"時": u"时", u"間": u"间", u"長": u"长",
    u"開": u"开", u"關": u"关", u"歡": u"欢", u"樂": u"乐", u"愛": u"爱",
    u"學": u"学", u"會": u"会", u"國": u"国", u"語": u"语", u"無": u"无",
    u"碼": u"码", u"熱": u"热", u"門": u"门", u"來": u"来", u"過": u"过",
    u"這": u"这", u"樣": u"样", u"種": u"种", u"覺": u"觉", u"點": u"点",
    u"電": u"电", u"影": u"影", u"視": u"视", u"頻": u"频", u"專": u"专",
    u"業": u"业", u"內": u"内", u"容": u"容", u"發": u"发", u"現": u"现",
    u"義": u"义", u"親": u"亲", u"兒": u"儿", u"女": u"女", u"們": u"们",
    u"從": u"从", u"後": u"后", u"裡": u"里", u"麵": u"面", u"頭": u"头",
    u"體": u"体", u"驚": u"惊", u"豔": u"艳", u"夢": u"梦", u"龍": u"龙",
    u"鳳": u"凤", u"齣": u"出", u"劇": u"剧", u"導": u"导", u"演": u"演",
    u"員": u"员", u"價": u"价", u"買": u"买", u"賣": u"卖", u"車": u"车",
    u"馬": u"马", u"鳥": u"鸟", u"魚": u"鱼", u"黃": u"黄", u"紅": u"红",
    u"綠": u"绿", u"藍": u"蓝", u"黑": u"黑", u"白": u"白", u"東": u"东",
    u"南": u"南", u"西": u"西", u"北": u"北", u"萬": u"万", u"億": u"亿",
}


def _txt(x):
    if x is None:
        return u""
    if isinstance(x, bytes):
        try:
            return x.decode("utf-8", "ignore")
        except Exception:
            return u""
    if isinstance(x, _STR):
        return x
    try:
        return unicode(x)
    except Exception:
        try:
            return str(x)
        except Exception:
            return u""


def _to_simp(s):
    s = _txt(s)
    for k, v in _TRAD2SIMP.items():
        if k in s:
            s = s.replace(k, v)
    return s


def _unescape_once(s):
    s = _txt(s)
    if not s:
        return u""
    if _html_mod is not None:
        try:
            return _html_mod.unescape(s)
        except Exception:
            pass
    if _HP is not None:
        try:
            p = _HP()
            if hasattr(p, "unescape"):
                return p.unescape(s)
        except Exception:
            pass
    s = s.replace(u"&amp;", u"&").replace(u"&lt;", u"<").replace(u"&gt;", u">")
    s = s.replace(u"&quot;", u'"').replace(u"&#39;", u"'").replace(u"&nbsp;", u" ")
    return s


def _clean_text(s):
    # 顺序固定：先 strip 标签，再单次 unescape，再转简体、压空白。禁止二次解码。
    s = _txt(s)
    s = re.sub(r"<[^>]+>", u" ", s)
    s = _unescape_once(s)
    s = _to_simp(s)
    s = re.sub(r"\s+", u" ", s).strip()
    return s


def _tag(name):
    # 可点击小标签（演员/类型共用格式）
    name = _txt(name).strip()
    if not name:
        return u""
    safe = name.replace(u'"', u"")
    return u'[a=cr:{"name":"' + safe + u'"/}]' + safe + u"[/a]"


class Spider(BaseSpider):
    def getName(self):
        return "51Hub"

    def init(self, extend=""):
        self.host = "https://51hubvod.com"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": self.host + "/",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }

    def getDependence(self):
        return ""

    def _get(self, path, headers=None):
        url = path if path.startswith("http") else self.host + path
        hd = dict(self.headers)
        if headers:
            hd.update(headers)
        try:
            req = _urlreq.Request(url, headers=hd)
            resp = _urlreq.urlopen(req, timeout=12)
            try:
                raw = resp.read()
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
            if isinstance(raw, bytes):
                return raw.decode("utf-8", "ignore")
            return _txt(raw)
        except Exception:
            return ""

    def _classes(self):
        # 原稿 5 分类原样保留；文本抓取拿不到导航链接，未核实到的分类不编造。
        return [
            {"type_id": "japanese-av", "type_name": u"日本AV"},
            {"type_id": "domestic-media", "type_name": u"国产传媒"},
            {"type_id": "chinese-subtitles", "type_name": u"中文字幕"},
            {"type_id": "ribenwuma", "type_name": u"无码"},
            {"type_id": "AI", "type_name": "AI"},
        ]

    def homeContent(self, filter=None):
        classes = self._classes()
        lst = []
        try:
            cat = self.categoryContent(classes[0]["type_id"], "1")
            lst = cat.get("list") or []
        except Exception:
            lst = []
        return {"class": classes, "filters": {}, "list": lst}

    def homeVideoContent(self):
        try:
            return self.categoryContent(self._classes()[0]["type_id"], "1")
        except Exception:
            return {"page": 1, "pagecount": 1, "limit": 36, "total": 0, "list": []}

    def _pagecount(self, html, pg, videos):
        pg = int(pg)
        pages = re.findall(r'aria-label="Go to page (\d+)"', html or "")
        nums = [int(x) for x in pages if _txt(x).isdigit()]
        if nums:
            return max(nums)
        # 实测分类页每页 36 条：满页才推断有下一页，阈值 36 <= 实际每页条数
        if len(videos) >= 36:
            return pg + 1
        return pg

    def categoryContent(self, tid, pg, filter=None, extend=None):
        pg = _txt(pg or "1")
        tid = _txt(tid)
        try:
            pgn = int(pg)
        except Exception:
            pgn = 1
        if pgn <= 1:
            path = "/avt/" + tid + "/"
        else:
            path = "/avt/" + tid + "/page/" + _txt(pgn) + "/"
        html = self._get(path)
        if not html:
            return {"page": pgn, "pagecount": 1, "limit": 36, "total": 0, "list": []}
        videos = self._parse_list(html)
        pc = self._pagecount(html, pgn, videos)
        return {"page": pgn, "pagecount": pc, "limit": 36, "total": pc * 36, "list": videos}

    def _resolve_pic(self, src):
        src = _txt(src or "").strip()
        if not src or src.endswith(".svg") or "template/" in src or "favicon" in src:
            return ""
        if src.startswith("http"):
            return src
        if src.startswith("/"):
            return urljoin(self.host + "/", src.lstrip("/"))
        return ""

    def _parse_list(self, html):
        videos = []
        seen = set()
        covers = {}
        for m in re.finditer(r'href="/av/([^"/]+)"[\s\S]{0,1200}?(?:data-src|src)="([^"]+)"', html):
            pic = self._resolve_pic(m.group(2))
            if pic:
                covers.setdefault(m.group(1), pic)
        for m in re.finditer(r'(?:data-src|src)="([^"]+)"[^>]*alt="([^"]*)"[\s\S]{0,300}?href="/av/([^"/]+)"', html):
            pic = self._resolve_pic(m.group(1))
            if pic:
                covers.setdefault(m.group(3), pic)
        for m in re.finditer(r'href="/av/([^"/]+)"[^>]*aria-label="([^"]+)"', html):
            slug = m.group(1)
            if slug in seen:
                continue
            seen.add(slug)
            name = _clean_text(m.group(2))
            chunk = html[m.start():m.start() + 1500]
            videos.append(self._card(slug, name, covers.get(slug, ""), chunk))
        if not videos:
            for m in re.finditer(r'href="/av/([^"/]+)"', html):
                slug = m.group(1)
                if slug in seen:
                    continue
                seen.add(slug)
                chunk = html[max(0, m.start() - 100):m.start() + 800]
                am = re.search(r'alt="([^"]+)"', chunk)
                name = _clean_text(am.group(1)) if am else slug
                videos.append(self._card(slug, name, covers.get(slug, ""), chunk))
        for v in videos:
            if not v["vod_pic"] and v["vod_id"] in covers:
                v["vod_pic"] = covers[v["vod_id"]]
        return videos

    def _card(self, slug, name, pic, chunk):
        remarks = ""
        dm = re.search(r"(\d{1,2}:\d{2}(?::\d{2})?)", chunk or "")
        if dm:
            remarks = dm.group(1)
        else:
            for lang in (u"日语", u"国语", u"中文字幕", u"粤语"):
                if lang in _txt(chunk):
                    remarks = lang
                    break
        return {
            "vod_id": slug,
            "vod_name": name or slug,
            "vod_pic": pic or "",
            "vod_remarks": remarks,
            "style": dict(_BIG),
        }

    def _strip_promo(self, s):
        s = _txt(s).strip()
        # 只去站外推广前缀/整行推广，不动正文
        s = re.sub(r"(?i)^\s*(51hubvod\.com|51hub|www\.51hubvod\.com)[\s:：\-–—]*", u"", s)
        lines = []
        for ln in s.splitlines():
            if re.search(r"(?i)t\.me/|telegram|TG群|微信公众号|加微信|QQ群|关注公众号", ln) and len(ln) < 80:
                continue
            lines.append(ln)
        return u" ".join([x.strip() for x in lines if x.strip()])

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        if isinstance(ids, (list, tuple)):
            slug = _txt(ids[0])
        else:
            slug = _txt(ids)
        html = self._get("/av/" + quote(slug.encode("utf-8") if isinstance(slug, _STR) and not isinstance(slug, bytes) else slug))
        if not html:
            return {"list": []}
        name = ""
        m = re.search(r"<h1[^>]*>([^<]+)</h1>", html)
        if m:
            name = _clean_text(m.group(1))
        if not name:
            m = re.search(r"<title>([^<]+)</title>", html)
            if m:
                name = _clean_text(m.group(1)).split("|")[0].strip()
        if not name:
            name = slug
        pic = ""
        m = re.search(r'src="((?:https?://[^"]+)?/upload/vod/[^"]+)"', html)
        if m:
            pic = self._resolve_pic(m.group(1))
        if not pic:
            m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html)
            if m:
                pic = self._resolve_pic(m.group(1))
        if not pic:
            m = re.search(r'<img[^>]*?\ssrc="([^"]+)"', html)
            if m:
                pic = self._resolve_pic(m.group(1))
        # 简介：优先站内简介/剧情段落，其次 meta description；标签先 strip 再单次解码
        content = ""
        for pat in (
            r"剧情简介[：:：]?\s*</[^>]+>\s*([^<]{10,})",
            r"简介[：:：]?\s*</[^>]+>\s*([^<]{10,})",
            r'<div[^>]*class="[^"]*(?:desc|content|vod-content|synopsis)[^"]*"[^>]*>([\s\S]{10,2000}?)</div>',
            r'<meta[^>]+name="description"[^>]+content="([^"]+)"',
            r'<meta[^>]+content="([^"]+)"[^>]+name="description"',
        ):
            mm = re.search(pat, html, re.S)
            if mm:
                cand = _clean_text(mm.group(1))
                cand = self._strip_promo(cand)
                if cand and cand != name:
                    content = cand
                    break
        if not content:
            content = name
        # 演员 / 类型 / 导演：优先详情内嵌 vod_data（站内自带），
        # 注意：/avt/ 链接在详情页多为导航，绝不能当类型标签取。
        actors = []
        types = []
        director = ""
        def _json_str(raw):
            try:
                return _txt(json.loads('"' + raw + '"'))
            except Exception:
                return _unescape_once(raw)
        for field, dest in (("vod_actor", actors), ("vod_class", types)):
            fm = re.search(r'"' + field + r'"\s*:\s*"((?:[^"\\]|\\.)*)"', html)
            if fm:
                val = _clean_text(_json_str(fm.group(1)))
                for part in re.split(r"[,，、/ ]+", val):
                    part = part.strip()
                    if part and part not in dest:
                        dest.append(part)
        dm0 = re.search(r'"vod_director"\s*:\s*"((?:[^"\\]|\\.)*)"', html)
        if dm0:
            director = _clean_text(_json_str(dm0.group(1)))
        if not actors:
            for href, txt in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>([^<]{1,30})</a>', html):
                t = _clean_text(txt)
                h = href.lower()
                if ("actor" in h or "star" in h or "performer" in h) and t and t not in actors:
                    actors.append(t)
        # 导演 / 年份 / 地区：站内字段原样取，取不到留空不编造
        if not director:
            dm = re.search(r"导演[：:：]\s*([^<]{1,40}?)(?:<|，|,|$)", html)
            if dm:
                director = _clean_text(dm.group(1))
        year = ""
        ym = re.search(r"(?:年份|年代)[：:：]\s*(\d{4})", html)
        if ym:
            year = ym.group(1)
        area = ""
        am = re.search(r"地区[：:：]\s*([^<]{1,20}?)(?:<|，|,|$)", html)
        if am:
            area = _clean_text(am.group(1))
        actor_str = u" ".join([_tag(a) for a in actors])
        type_str = u" ".join([_tag(t) for t in types])
        vod = {
            "vod_id": slug,
            "vod_name": name,
            "vod_pic": pic,
            "vod_actor": actor_str,
            "vod_director": director,
            "vod_type": type_str,
            "vod_year": year,
            "vod_area": area,
            "vod_content": content,
            "vod_play_from": "线路1",
            "vod_play_url": u"正片$" + slug,
            "style": dict(_BIG),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1"):
        pg = _txt(pg or "1")
        try:
            pgn = int(pg)
        except Exception:
            pgn = 1
        k = _txt(key)
        try:
            q = quote(k.encode("utf-8"))
        except Exception:
            q = quote(k)
        if pgn <= 1:
            path = "/avsearch/?wd=" + q
        else:
            path = "/avsearch/page/" + _txt(pgn) + "/?wd=" + q
        html = self._get(path)
        videos = self._parse_list(html or "")
        pc = self._pagecount(html or "", pgn, videos)
        return {"list": videos, "page": pgn, "pagecount": pc, "limit": 36, "total": pc * 36}

    def _extract_player_url(self, html):
        m = re.search(r"player_aaaa\s*=\s*(\{.+?\})\s*</script>", html or "", re.S)
        if m:
            try:
                return _txt(json.loads(m.group(1)).get("url") or "").strip()
            except Exception:
                u = re.search(r'"url"\s*:\s*"([^"]+)"', m.group(1))
                if u:
                    return u.group(1).replace("\\/", "/")
        ms = re.findall(r'https?://[^\s"\']+\.m3u8[^\s"\']*', html or "")
        return ms[0] if ms else ""

    def _fetch_media(self, url):
        try:
            req = _urlreq.Request(url, headers={
                "User-Agent": self.headers["User-Agent"],
                "Referer": self.host + "/",
            })
            resp = _urlreq.urlopen(req, timeout=12)
            try:
                raw = resp.read()
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
            if isinstance(raw, bytes):
                return raw.decode("utf-8", "ignore")
            return _txt(raw)
        except Exception:
            return ""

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
                return line if line.startswith("http") else urljoin(url, line)
        return url

    def playerContent(self, flag, id, vipFlags=None):
        raw = _txt(id or "")
        header = {
            "User-Agent": self.headers["User-Agent"],
            "Referer": self.host + "/",
        }
        url = ""
        if raw.startswith("http"):
            url = self._resolve_m3u8(raw)
        else:
            html = self._get("/av/" + quote(raw.encode("utf-8")))
            url = self._extract_player_url(html)
            if url:
                url = self._resolve_m3u8(url)
        if url:
            # 直连优先
            return {"parse": 0, "jx": 0, "url": url, "header": header}
        # 直连失败才走 localProxy（经 getProxyUrl 拼 do=m3u8 代理链）
        try:
            base = self.getProxyUrl()
        except Exception:
            base = ""
        if base:
            proxy = base + ("&" if "?" in base else "?") + "url=" + quote(raw, safe="") + "&type=m3u8"
            return {"parse": 0, "jx": 0, "url": proxy, "header": header}
        return {"parse": 0, "jx": 0, "url": "", "header": header}

    def localProxy(self, param):
        try:
            url = ""
            if isinstance(param, dict):
                url = param.get("url") or ""
            elif isinstance(param, _STR):
                qs = parse_qs(urlparse(param).query) if "?" in param else {}
                if qs.get("url"):
                    url = qs["url"][0]
                else:
                    url = param
            if not url:
                return [404, "text/plain", ""]
            body = self._fetch_media(url)
            if not body:
                return [502, "text/plain", "fetch failed"]
            if "#EXT-X-STREAM-INF" in body and "#EXTINF" not in body:
                for line in body.splitlines():
                    line = line.strip()
                    if line and not line.startswith("#") and ".m3u8" in line:
                        sub = line if line.startswith("http") else urljoin(url, line)
                        body = self._fetch_media(sub)
                        url = sub
                        break
            cleaned = self._clean_m3u8(body or "", url)
            return [200, "application/vnd.apple.mpegurl", cleaned]
        except Exception as e:
            return [500, "text/plain", _txt(e)[:200]]

    def _clean_m3u8(self, content, base_url=""):
        if not content or "#EXTM3U" not in content:
            return content
        parsed = urlparse(base_url)
        base_origin = parsed.scheme + "://" + parsed.netloc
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
                        s = s.replace('URI="' + key_uri + '"', 'URI="' + base_origin + key_uri + '"')
                    elif not key_uri.startswith("http"):
                        s = s.replace('URI="' + key_uri + '"', 'URI="' + urljoin(base_dir, key_uri) + '"')
                out.append(s)
            elif s.startswith("#"):
                out.append(s)
            else:
                if s.startswith("http"):
                    out.append(s)
                elif s.startswith("/"):
                    out.append(base_origin + s)
                else:
                    out.append(urljoin(base_dir, s))
        return "\n".join(out)

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mkv)(\?|$)", url or "", re.I))

    def manualVideoCheck(self):
        return False
