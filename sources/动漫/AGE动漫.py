#!/usr/bin/python
# -*- coding: utf-8 -*-
import re
from urllib.parse import quote, urljoin
import requests
from base.spider import Spider

_HOST = "https://www.agedm.io"
_UA = "Mozilla/5.0 (Linux; Android 12; SM-G975F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"

_CLASS = [
    {"type_id": "all", "type_name": "全部动漫"},
    {"type_id": "搞笑", "type_name": "搞笑"},
    {"type_id": "热血", "type_name": "热血"},
    {"type_id": "运动", "type_name": "运动"},
    {"type_id": "励志", "type_name": "励志"},
    {"type_id": "2026", "type_name": "2026新番"},
    {"type_id": "2025", "type_name": "2025新番"},
]


class Spider(Spider):
    def getName(self):
        return "AGE动漫"

    def init(self, extend=""):
        self.name = "AGE动漫"
        self.host = _HOST
        self.headers = {"User-Agent": _UA, "Referer": self.host + "/"}
        self.session = requests.Session()
        self.session.headers.update(self.headers)

    def _get(self, path, referer=None):
        hdr = {"User-Agent": _UA}
        if referer:
            hdr["Referer"] = referer
        for attempt in range(2):
            try:
                r = self.session.get(urljoin(self.host + "/", path), headers=hdr, timeout=20)
                if r.status_code == 200:
                    r.encoding = "utf-8"
                    return r.text
            except Exception:
                pass
        return ""

    def _unescape(self, s):
        return str(s or "").replace("&amp;", "&").replace("&#x27;", "'").replace("&quot;", '"').strip()

    def _parse_cards(self, html):
        out = []
        # 兼容两种列表项：首页 video_item、目录页 cata_video_item
        starts = [m.start() for m in re.finditer(r'<div class="(?:card\s+)?(?:video_item|cata_video_item)(?:\s[^"]*)?">', html or "")]
        blocks = [html[s:(starts[i + 1] if i + 1 < len(starts) else len(html))] for i, s in enumerate(starts)]
        for blk in blocks:
            m = re.search(r'/detail/(\d+)', blk)
            if not m:
                continue
            vid = m.group(1)
            nm = re.search(r'<a[^>]*href="[^"]*detail/'+vid+r'"[^>]*title="([^"]*)"', blk)
            if not nm:
                nm = re.search(r'<a[^>]*href="[^"]*detail/'+vid+r'"[^>]*>([^<]*)</a>', blk)
            name = self._unescape(nm.group(1)) if nm else ""
            pic = re.search(r'data-original="([^"]+)"', blk) or re.search(r'<img[^>]+src="([^"]+)"', blk)
            cover = self._unescape(pic.group(1)) if pic else ""
            up = re.search(r'video_(?:item--info|play_status)[^>]*>([^<]*)<', blk)
            remark = self._unescape(up.group(1)) if up else ""
            out.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": cover,
                "type_name": "动漫",
                "vod_remarks": remark,
            })
        # 去重
        seen = set()
        uniq = []
        for x in out:
            if x["vod_id"] in seen:
                continue
            seen.add(x["vod_id"])
            uniq.append(x)
        return uniq

    def _catalog_path(self, tid, pg):
        tid = str(tid or "all").strip()
        pg = max(pg, 1)
        # 格式：/catalog/{category}-{year}-{area}-{tag}-{order}-{page}
        if tid.isdigit():
            return "/catalog/all-%s-all-all-all-time-%d" % (tid, pg)
        if tid == "all":
            return "/catalog/all-all-all-all-all-time-%d" % pg
        # 类型标签放第 4 段
        return "/catalog/all-all-all-%s-all-time-%d" % (quote(tid), pg)

    def homeContent(self, filter):
        classes = [{"type_id": c["type_id"], "type_name": c["type_name"]} for c in _CLASS]
        filters = {}
        if filter:
            filters["all"] = [
                {"key": "area", "name": "地区", "value": [{"v": "日本", "n": "日本"}, {"v": "中国", "n": "中国"}, {"v": "欧美", "n": "欧美"}]},
                {"key": "order", "name": "排序", "value": [{"v": "点击量", "n": "点击量"}]},
            ]
        return {"class": classes, "filters": filters, "list": self._parse_cards(self._get("/"))}

    def homeVideoContent(self):
        return {"list": self._parse_cards(self._get("/"))}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        pg = max(pg, 1)
        path = self._catalog_path(tid, pg)
        # 扩展筛选：area / order / tag / year
        if isinstance(extend, dict):
            area = str(extend.get("area") or "").strip()
            order = str(extend.get("order") or "").strip()
            tag = str(extend.get("tag") or "").strip()
            year = str(extend.get("year") or "").strip()
            if tag:
                path = "/catalog/all-all-all-%s-all-time-%d" % (quote(tag), pg)
            if year:
                path = "/catalog/all-%s-all-all-all-time-%d" % (quote(year), pg)
            if order:
                path = path.replace("-time-", "-%s-" % quote(order))
            if area:
                path = path + "-%s-all-all" % quote(area)
        html = self._get(path)
        items = self._parse_cards(html)
        pages = [int(x) for x in re.findall(r'/catalog/[^"]*?-(\d+)"', html)]
        pagecount = max(pages) if pages else (pg + (1 if items else 0))
        return {"page": pg, "pagecount": pagecount, "limit": len(items), "total": 0, "list": items}

    def detailContent(self, ids):
        out = []
        for vid in ids:
            vid = str(vid or "").strip()
            if not vid:
                continue
            html = self._get("/detail/" + vid)
            if not html:
                continue
            nm = re.search(r'<h2 class="video_detail_title">([^<]*)</h2>', html)
            name = self._unescape(nm.group(1)) if nm else ""
            pic = re.search(r'<div class="video_detail_cover">\s*<img[^>]*data-original="([^"]+)"', html)
            if not pic:
                pic = re.search(r'<meta property="og:image" content="([^"]*)"', html)
            cover = self._unescape(pic.group(1)) if pic else ""
            desc = re.search(r'<div class="video_detail_desc[^"]*">([^<]*)</div>', html)
            content = self._unescape(desc.group(1)) if desc else ""
            # 线路：tab-pane id=playlist-source-{code}，对应的选集 /play/{vid}/{line}/{ep}
            panes = re.findall(r'id="playlist-source-([^"]+)">(.*?)</ul>', html, re.S)
            froms, urls = [], []
            for code, pane in panes:
                # 线路显示名：从 nav 按钮区域取，去掉 VIP 等标签
                lb = re.search(r'data-bs-target="#playlist-source-%s"[^>]*>(.*?)</button>' % re.escape(code), html, re.S)
                label = ""
                if lb:
                    label = re.sub(r'<[^>]+>', ' ', lb.group(1))
                    label = self._unescape(re.sub(r'\s+', ' ', label)).strip()
                if not label:
                    label = code
                # 本线路集数：pane 内 /play/{vid}/{line}/{ep}
                eps = re.findall(r'href="/play/%s/(\d+)/(\d+)"[^>]*>([^<]*)</a>' % re.escape(vid), pane)
                if not eps:
                    continue
                epstr = "#".join("%s$%s|%s|%s" % (self._unescape(t), vid, line, ep) for line, ep, t in eps)
                froms.append(label)
                urls.append(epstr)
            if not froms:
                continue
            out.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": cover,
                "type_name": "动漫",
                "vod_content": content,
                "vod_remarks": "更新至%d集" % len(urls[0].split("#")),
                "vod_play_from": "$$$".join(froms),
                "vod_play_url": "$$$".join(urls),
            })
        return {"list": out}

    def searchContent(self, key, quick, pg="1"):
        key = str(key or "").strip()
        if not key:
            return {"page": 1, "pagecount": 0, "limit": 0, "total": 0, "list": []}
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        html = self._get("/search?q=" + quote(key))
        items = self._parse_cards(html)
        return {"page": pg, "pagecount": pg + (1 if items else 0), "limit": len(items), "total": len(items), "list": items}

    def _validate_media(self, url):
        try:
            if not url.lower().startswith(("http://", "https://")):
                return False
            r = self.session.get(url, headers={"User-Agent": _UA}, timeout=12, stream=True)
            try:
                head = next(r.iter_content(256), b"")
            finally:
                r.close()
            ctype = str(r.headers.get("Content-Type") or "").lower()
            return bool(r.ok) and (b"#EXTM3U" in head or "mpegurl" in ctype or "vnd.apple" in ctype)
        except Exception:
            return False

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "").strip()
        parts = raw.split("|")
        if len(parts) < 3:
            return {"parse": 0, "playUrl": "", "url": "", "header": self.headers}
        vid, line, ep = parts[0], parts[1], parts[2]
        play_path = "/play/%s/%s/%s" % (vid, line, ep)
        html = self._get(play_path, referer=self.host + "/detail/" + vid)
        m = re.search(r'id="iframeForVideo" src="([^"]+)"', html)
        if not m:
            return {"parse": 0, "playUrl": "", "url": "", "header": self.headers}
        iframe = self._unescape(m.group(1))
        if iframe.startswith("//"):
            iframe = "https:" + iframe
        body = self._get(iframe, referer=self.host + "/")
        vm = re.search(r"var Vurl\s*=\s*'([^']+)'", body)
        if vm:
            url = self._unescape(vm.group(1))
        else:
            # 备用：任意 m3u8/mp4 直链（取 group(0) 纯 URL）
            mu = re.search(r'https?://[^\s"\']+\.(?:m3u8|mp4)[^\s"\']*', body)
            url = self._unescape(mu.group(0)) if mu else ""
        if not url:
            return {"parse": 0, "playUrl": "", "url": "", "header": self.headers}
        self._validate_media(url)
        return {
            "parse": 0,
            "playUrl": "",
            "url": url,
            "header": {"User-Agent": _UA, "Referer": self.host + "/", "Origin": self.host},
        }

    def localProxy(self, param):
        return None
