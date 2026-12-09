# coding=utf-8
import sys
import json
import re
import warnings
import urllib.parse
import requests

from urllib.parse import urljoin

warnings.filterwarnings("ignore")

try:
    from base.spider import Spider as BaseSpider
except:
    class BaseSpider:
        def init(self, extend=""):
            pass
        def homeContent(self, filter):
            pass
        def homeVideoContent(self):
            pass
        def categoryContent(self, tid, pg, filter, extend):
            pass
        def detailContent(self, ids):
            pass
        def searchContent(self, key, quick, pg="1"):
            pass
        def playerContent(self, flag, id, vipFlags):
            pass
        def localProxy(self, param):
            pass
        def isVideoFormat(self, url):
            pass
        def manualVideoCheck(self):
            pass
        def getName(self):
            pass
        def destroy(self):
            pass


class Spider(BaseSpider):
    def getName(self):
        return "巨乳阁"

    def init(self, extend=""):
        self.host = "https://cxg.jrg8.best"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": self.host + "/",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self.classes = [
            {"type_id": "20", "type_name": "韩国美眉"},
            {"type_id": "21", "type_name": "骑兵有码"},
            {"type_id": "22", "type_name": "日韩主播"},
            {"type_id": "23", "type_name": "国产偷拍"},
            {"type_id": "24", "type_name": "欧美激情"},
            {"type_id": "25", "type_name": "步兵无码"},
            {"type_id": "26", "type_name": "金发幼齿"},
            {"type_id": "27", "type_name": "三级伦理"},
            {"type_id": "28", "type_name": "岛国中文"},
            {"type_id": "29", "type_name": "岛国无码"},
        ]
        self.limit = 60

    def fetch(self, url):
        try:
            r = self.session.get(url, timeout=30, verify=False)
            r.encoding = "utf-8"
            return r.text
        except:
            return ""

    def homeContent(self, filter):
        result = {}
        result["class"] = self.classes
        result["filters"] = {}
        result["list"] = self._parse_list(self.fetch(self.host + "/jrg/"))
        return result

    def homeVideoContent(self):
        return {"list": self._parse_list(self.fetch(self.host + "/jrg/"))}

    def categoryContent(self, tid, pg, filter, extend):
        if int(pg) <= 1:
            url = self.host + "/vodtype/" + tid + ".html"
        else:
            url = self.host + "/vodtype/" + tid + "-" + str(pg) + ".html"
        html = self.fetch(url)
        videos = self._parse_list(html)
        total_match = re.search(r'href="/vodtype/\d+-(\d+)\.html"', html)
        total = int(total_match.group(1)) if total_match else 395
        result = {
            "list": videos,
            "page": int(pg),
            "pagecount": total,
            "limit": self.limit,
            "total": total * self.limit,
        }
        return result

    def detailContent(self, ids):
        vid = ids[0]
        url = self.host + "/" + vid + ".html"
        html = self.fetch(url)
        title = ""
        m = re.search(r'<title>(.*?)</title>', html)
        if m:
            title = m.group(1).replace("正在播放 ", "").strip()
        pic = ""
        m = re.search(r'const rawUrl\s*=\s*\'([^\']+)\'', html)
        play_url = m.group(1) if m else ""
        m3u8_match = re.search(r'https?://[^\s\'"$#]+\.m3u8(?:\?[^\s\'"#]*)?', play_url)
        if m3u8_match:
            play_url = m3u8_match.group(0)
        vod = {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": "",
            "type_name": "",
            "vod_year": "",
            "vod_area": "",
            "vod_actor": "",
            "vod_director": "",
            "vod_content": title,
            "vod_play_from": "巨乳阁",
            "vod_play_url": "第1集$" + play_url,
        }
        return {"list": [vod]}

    # ------------------------------------------------------------------
    # 搜索（依据源码 /search/?wd=&page=N + .uf3977 + .page_btn 精修）
    # ------------------------------------------------------------------
    def searchContent(self, key, quick, pg="1"):
        page = 1
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1

        kw = (key or "").strip()
        empty = {"list": [], "page": page, "pagecount": 1, "limit": self.limit, "total": 0}
        if not kw:
            return empty

        q = urllib.parse.quote(kw)

        # 多路径兜底：标准路由 + 备选
        candidates = []
        if page > 1:
            candidates.extend([
                self.host + "/search/?wd=" + q + "&page=" + str(page),
                self.host + "/search/" + q + "/page/" + str(page) + ".html",
                self.host + "/search/" + q + "/" + str(page) + ".html",
            ])
        candidates.extend([
            self.host + "/search/?wd=" + q,
            self.host + "/search/" + q + ".html",
            self.host + "/search/?keyword=" + q,
        ])

        html = ""
        videos = []
        for url in candidates:
            try:
                # 搜索页 Referer 用自身页面（源码 meta referrer=always）
                cur_html = self._fetch_with_referer(url, referer=url)
                if not cur_html or len(cur_html) < 500:
                    continue
                cur = self._parse_list(cur_html)
                if cur:
                    html = cur_html
                    videos = cur
                    break
            except Exception:
                continue

        if not videos:
            return empty

        pagecount = self._parse_pagecount(html, page)
        return {
            "list": videos,
            "page": page,
            "pagecount": max(1, pagecount),
            "limit": self.limit,
            "total": pagecount * self.limit if pagecount > 0 else len(videos),
        }

    def _fetch_with_referer(self, url, referer=""):
        """带自定义 Referer 的 GET，搜索页专用"""
        try:
            headers = dict(self.headers)
            if referer:
                headers["Referer"] = referer
            r = self.session.get(url, headers=headers, timeout=30, verify=False)
            r.encoding = "utf-8"
            return r.text
        except Exception:
            return ""

    def _parse_pagecount(self, html, current=1):
        """从 .page_btn / ?page=N / /vodtype/xxx-N.html 提取最大页码
        源码证据：<a class="page_btn">N</a>"""
        if not html:
            return current
        values = [current]
        try:
            # 1) 源码主用：<a class="page_btn" ...>N</a>
            for m in re.finditer(
                r'<a\b[^>]*class=["\'][^"\']*\bpage_btn\b[^"\']*["\'][^>]*>\s*(\d+)\s*</a>',
                html, re.I
            ):
                try:
                    values.append(int(m.group(1)))
                except Exception:
                    pass
            # 2) ?page=N / &page=N
            for m in re.finditer(r'[?&]page=(\d+)', html):
                try:
                    values.append(int(m.group(1)))
                except Exception:
                    pass
            # 3) /vodtype/xxx-N.html（分类页兜底）
            for m in re.finditer(r'/vodtype/\d+-(\d+)\.html', html):
                try:
                    values.append(int(m.group(1)))
                except Exception:
                    pass
        except Exception:
            pass
        return max(values) if values else current

    def _extract_card(self, block):
        """从卡片 HTML 块提取视频（通用）"""
        if not block:
            return None
        m = re.search(r'href=["\']\s*/?(\d+)\.html["\']', block)
        if not m:
            return None
        vid = m.group(1)

        title = ""
        tm = re.search(r'<p\s+class=["\']title["\'][^>]*>(.*?)</p>', block, re.S)
        if tm:
            title = re.sub(r'<[^>]+>', '', tm.group(1)).strip()
        if not title:
            am = re.search(r'<img\b[^>]*\balt=["\']([^"\']+)["\']', block)
            if am:
                title = am.group(1).strip()
        if not title:
            return None

        pic = ""
        for attr in ("data-original", "data-src", "data-lazy-src", "src"):
            pm = re.search(r'<img\b[^>]*\b' + attr + r'=["\']([^"\']+)', block, re.I)
            if not pm:
                continue
            cand = pm.group(1).strip()
            if not cand or cand.startswith("data:"):
                continue
            if any(bad in cand.lower() for bad in
                   ("loading", "placeholder", "jiazai.gif", "blank.gif", "lazy.gif")):
                continue
            pic = cand
            break
        if pic.startswith("//"):
            pic = "https:" + pic
        elif pic.startswith("/"):
            pic = self.host + pic

        remark = ""
        rm = re.search(r'class=["\']vlen["\'][^>]*>([^<]+)</span>', block)
        if rm:
            remark = rm.group(1).strip()

        return {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": remark,
        }

    def _parse_list(self, html):
        """多策略解析：.video 卡片 → .uf3977 卡片 → 全页兜底"""
        videos = []
        if not html:
            return videos
        seen = set()

        # ---------- 策略 1: <div class="video"> 卡片（列表/分类页） ----------
        if re.search(r'<div\b[^>]*class=["\'][^"\']*\bvideo\b[^"\']*["\'][^>]*>', html, re.I):
            parts = re.split(
                r'<div\b[^>]*class=["\'][^"\']*\bvideo\b[^"\']*["\'][^>]*>',
                html, flags=re.I
            )
            for part in parts[1:]:
                cut = len(part)
                for marker in (
                    '<div class="loading">', "<div class='loading'>",
                    '<div class="pagenation"', "<div class='pagenation'",
                    '<ul class="pagenation"', "<ul class='pagenation'",
                    '<div class="page', "<div class='page",
                ):
                    i = part.find(marker)
                    if 0 <= i < cut:
                        cut = i
                card = self._extract_card(part[:cut])
                if card and card["vod_id"] not in seen:
                    seen.add(card["vod_id"])
                    videos.append(card)
            if videos:
                return videos

        # ---------- 策略 2: <a class="uf3977 ..."> 卡片（搜索页 018lutube 模板） ----------
        for m in re.finditer(
            r'<a\b[^>]*class=["\'][^"\']*\buf3977\b[^"\']*["\'][^>]*>[\s\S]*?</a>',
            html, re.I
        ):
            full = m.group(0)
            open_tag = full[:full.find('>') + 1]
            # 跳过 TypeA/TypeB（横 banner 广告，宽高比 16:1 / 8:1）
            if 'TypeA_' in open_tag or 'TypeB_' in open_tag:
                continue
            card = self._extract_card(full)
            if card and card["vod_id"] not in seen:
                seen.add(card["vod_id"])
                videos.append(card)
        if videos:
            return videos

        # ---------- 策略 3: 全页 <a href="/数字.html"> 兜底 ----------
        for m in re.finditer(
            r'<a\b[^>]*href=["\']/?(\d+)\.html["\'][^>]*>([\s\S]{0,3000}?)</a>',
            html, re.I
        ):
            vid = m.group(1)
            if vid in seen:
                continue
            inner = m.group(2)
            title = ""
            tm = re.search(r'<p\s+class=["\']title["\'][^>]*>(.*?)</p>', inner, re.S)
            if tm:
                title = re.sub(r'<[^>]+>', '', tm.group(1)).strip()
            if not title:
                am = re.search(r'<img\b[^>]*\balt=["\']([^"\']+)["\']', inner)
                if am:
                    title = am.group(1).strip()
            if not title:
                continue
            pic = ""
            for attr in ("data-original", "data-src", "data-lazy-src", "src"):
                pm = re.search(r'<img\b[^>]*\b' + attr + r'=["\']([^"\']+)', inner, re.I)
                if not pm:
                    continue
                cand = pm.group(1).strip()
                if not cand or cand.startswith("data:"):
                    continue
                if any(bad in cand.lower() for bad in
                       ("loading", "placeholder", "jiazai.gif", "blank.gif", "lazy.gif")):
                    continue
                pic = cand
                break
            if pic.startswith("//"):
                pic = "https:" + pic
            elif pic.startswith("/"):
                pic = self.host + pic
            seen.add(vid)
            videos.append({
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": "",
            })
        return videos

    def playerContent(self, flag, id, vipFlags):
        return {
            "parse": 0,
            "playUrl": "",
            "url": id,
            "header": json.dumps({"Referer": self.host + "/", "User-Agent": self.headers["User-Agent"]}),
        }

    def localProxy(self, param):
        return [200, "application/vnd.apple.mpegurl", ""]

    def isVideoFormat(self, url):
        return url.endswith(".m3u8") or url.endswith(".mp4")

    def manualVideoCheck(self):
        return True