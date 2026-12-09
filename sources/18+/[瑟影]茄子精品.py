# -*- coding: utf-8 -*-
# 茄子精品 Spider (播放线路速度修复版)
# 站点: https://oxh.qzjp4.beer/qzjp/

import re
import json
import base64
import time
import urllib.parse
import urllib.request
import html as html_lib

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    class BaseSpider:
        def init(self, extend=""): pass
        def homeContent(self, filter): return {}
        def categoryContent(self, tid, pg, filter, extend): return {}
        def detailContent(self, ids): return {}
        def searchContent(self, key, quick, pg="1"): return {}
        def playerContent(self, flag, id, vipFlags): return {}
        def localProxy(self, param): return [404, "text/plain", ""]
        def isVideoFormat(self, url): return False
        def manualVideoCheck(self): return False
        def getName(self): return ""


class Spider(BaseSpider):

    def init(self, extend=""):
        self.siteUrl = "https://oxh.qzjp4.beer"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
            "Referer": self.siteUrl + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Encoding": "identity",
        }
        self._detail_cache = {}

    # ==================== 工具 ====================

    def _http(self, url, timeout=12):
        req = urllib.request.Request(url, headers=self.headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
        try:
            return raw.decode("utf-8", errors="ignore")
        except Exception:
            return raw.decode("gbk", errors="ignore")

    def _decode_url(self, url, enc):
        url = (url or "").strip()
        if not url:
            return ""
        enc = str(enc or "0")
        try:
            if enc == "1":  # base64
                pad = "=" * ((4 - len(url) % 4) % 4)
                return base64.b64decode(url + pad).decode("utf-8", "ignore")
            if enc == "2":  # urlencode
                return urllib.parse.unquote(url)
        except Exception:
            pass
        return url

    def _extract_player(self, html):
        """提取所有播放线路，返回 [(name, url), ...]"""
        sources, seen = [], set()

        # 1) MacCMS 常见 player_aaaa / player_data JSON
        for key in ("player_aaaa", "player_data"):
            for m in re.finditer(rf'{key}\s*=\s*(\{{.*?\}})', html, re.S):
                try:
                    data = json.loads(m.group(1))
                except Exception:
                    continue
                u = data.get("url") or data.get("video") or data.get("video_url") or ""
                u = self._decode_url(u, data.get("encrypt"))
                if not u.startswith("http") or u in seen:
                    continue
                seen.add(u)
                name = str(data.get("from") or data.get("server") or f"线路{len(sources)+1}")
                sources.append((name, u))

        # 2) 兜底：裸 m3u8
        if not sources:
            for m in re.finditer(r'(https?:\\?/\\?/[^\s"\'<>\\]+\.m3u8[^\s"\'<>]*)', html):
                u = m.group(1).replace("\\/", "/")
                if u in seen:
                    continue
                seen.add(u)
                sources.append((f"线路{len(sources)+1}", u))

        return sources

    def _build_play(self, sources):
        """组装 TVBox 标准的 vod_play_from / vod_play_url（修复关键点）"""
        if not sources:
            return "高清", ""
        froms, urls = [], []
        for i, (name, u) in enumerate(sources):
            froms.append(name if name else f"线路{i+1}")
            urls.append(f"正片${u}")   # ★ 必须是 '名称$地址' 格式
        return "$$$".join(froms), "$$$".join(urls)

    # ==================== 首页 / 分类 ====================

    def homeContent(self, filter):
        return {
            "class": [
                {"type_name": "美女写真", "type_id": "20"},
                {"type_name": "国产精品", "type_id": "21"},
                {"type_name": "无码专区", "type_id": "22"},
                {"type_name": "中文字幕", "type_id": "23"},
                {"type_name": "强奸乱伦", "type_id": "24"},
                {"type_name": "人妻熟女", "type_id": "25"},
                {"type_name": "亚洲情色", "type_id": "26"},
                {"type_name": "制服丝袜", "type_id": "27"},
                {"type_name": "SM捆绑",   "type_id": "28"},
                {"type_name": "自淫系列", "type_id": "29"},
                {"type_name": "三级伦理", "type_id": "30"},
            ],
            "filters": {},
            "list": [],
        }

    def categoryContent(self, tid, pg, filter, extend):
        url = f"{self.siteUrl}/cn/home/web/index.php/vod/type/id/{tid}.html"
        if int(pg) > 1:
            url = f"{self.siteUrl}/cn/home/web/index.php/vod/type/id/{tid}-{pg}.html"
        try:
            html = self._http(url)
        except Exception:
            html = ""

        items = re.findall(
            r'<a[^>]*class="fed-list-pics[^"]*"[^>]*href="([^"]*)"[^>]*'
            r'data-original="([^"]*)"[^>]*>.*?'
            r'<a[^>]*class="fed-list-title[^"]*"[^>]*>([^<]*)</a>',
            html, re.S,
        )
        video_list = []
        for href, pic, title in items[:120]:
            m = re.search(r'/id/(\d+)/', href)
            vid = m.group(1) if m else href
            video_list.append({
                "vod_id": vid,
                "vod_name": html_lib.unescape(title).strip(),
                "vod_pic": pic,
                "vod_remarks": "",
            })
        return {
            "list": video_list,
            "page": pg,
            "pagecount": 100,
            "limit": 120,
            "total": 12000,
        }

    # ==================== 搜索 ====================

    def searchContent(self, key, quick, pg="1"):
        page_num = str(pg or "1").strip()
        keyword = urllib.parse.quote(str(key or "").strip())
        search_url = (f"{self.siteUrl}/cn/home/web/index.php/vod/search.html"
                      f"?searchword={keyword}")
        if page_num != "1":
            search_url += f"&page={page_num}"

        try:
            html = self._http(search_url)
        except Exception:
            return {"list": [], "page": 1, "pagecount": 1,
                    "limit": 0, "total": 0}

        pattern = (r'<a[^>]*class="fed-list-pics[^"]*"[^>]*href="([^"]*)"[^>]*'
                   r'data-original="([^"]*)"[^>]*>.*?'
                   r'<h3[^>]*class="fed-part-eone"[^>]*><a[^>]*>([^<]*)</a></h3>')
        items = re.findall(pattern, html, re.S)

        video_list = []
        for href, pic, title in items:
            m = re.search(r'/id/(\d+)/', href)
            if not m:
                continue
            vid = m.group(1)
            title_clean = html_lib.unescape(title).strip() or f"视频 {vid}"
            video_list.append({
                "vod_id": vid,
                "vod_name": title_clean,
                "vod_pic": pic.strip(),
                "vod_remarks": "",
            })

        return {
            "list": video_list,
            "page": int(page_num) if page_num.isdigit() else 1,
            "pagecount": 99,
            "limit": len(video_list),
            "total": len(video_list),
        }

    # ==================== 详情 ====================

    def detailContent(self, ids):
        vid = str(ids[0])

        # ★ 5 分钟内存缓存，避免播放器反复拉详情导致"加载慢"
        cached = self._detail_cache.get(vid)
        if cached and time.time() - cached[0] < 300:
            return cached[1]

        url = (f"{self.siteUrl}/cn/home/web/index.php/vod/play/"
               f"id/{vid}/sid/1/nid/1.html")
        try:
            html = self._http(url, timeout=12)
        except Exception:
            html = ""

        # 标题
        title = ""
        m = re.search(r'<h1[^>]*>([^<]*)</h1>', html)
        if m:
            title = html_lib.unescape(m.group(1)).strip()
        if not title:
            m = re.search(r'<title>([^<]*)</title>', html)
            title = html_lib.unescape(m.group(1)).strip() if m else vid

        # 封面
        pic = ""
        m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html)
        if m:
            pic = m.group(1)
        if not pic:
            m = re.search(r'data-original="([^"]+\.(?:jpg|jpeg|png|webp))"', html)
            pic = m.group(1) if m else ""

        # 多线路
        sources = self._extract_player(html)
        play_from, play_url = self._build_play(sources)

        item = {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": "",
            "vod_year": "",
            "vod_area": "",
            "vod_letter": "",
            "vod_class": "",
            "vod_duration": "",
            "vod_content": "",
            "vod_play_from": play_from,
            "vod_play_url": play_url,
        }
        result = {"list": [item]}
        self._detail_cache[vid] = (time.time(), result)
        return result

    # ==================== 播放 ====================

    def playerContent(self, flag, id, vipFlags):
        url = (id or "").strip()
        header = {
            "User-Agent": self.headers["User-Agent"],
            "Referer": self.siteUrl + "/",
        }
        # 直链 m3u8/mp4 → parse=0 秒播；网页 → parse=1 嗅探
        parse = 0 if self.isVideoFormat(url) else 1
        return {
            "parse": parse,
            "jx": 0,
            "url": url,
            "header": header,
        }

    def isVideoFormat(self, url):
        u = (url or "").lower()
        return any(x in u for x in (".m3u8", ".mp4", ".flv", ".ts"))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [404, "text/plain", ""]

    def getName(self):
        return "茄子精品"