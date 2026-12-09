import sys
import json
import re
import requests
from urllib.parse import urljoin

try:
    from base.spider import Spider as BaseSpider
except:
    class BaseSpider:
        def getName(self): return ""
        def init(self, extend=""): pass
        def homeContent(self, filter): pass
        def homeVideoContent(self): pass
        def categoryContent(self, tid, pg, filter, extend): pass
        def detailContent(self, ids): pass
        def searchContent(self, key, quick, pg="1"): pass
        def playerContent(self, flag, id, vipFlags): pass
        def localProxy(self, param): pass
        def isVideoFormat(self, url): pass
        def manualVideoCheck(self): pass
        def getCache(self, key): return None
        def setCache(self, key, value): pass
        def delCache(self, key): pass
        def getProxyUrl(self, local=""): return ""

class Spider(BaseSpider):
    def __init__(self):
        self.siteUrl = "http://tmx.nysk6.yachts"
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": self.siteUrl + "/nysk/",
        })

    def getName(self):
        return "女优色库"

    def init(self, extend=""):
        pass

    def homeContent(self, filter):
        classes = [
            {"type_name": "国产精品", "type_id": "20"},
            {"type_name": "精品三级", "type_id": "21"},
            {"type_name": "主播大秀", "type_id": "22"},
            {"type_name": "抖阴视频", "type_id": "23"},
            {"type_name": "女神学生", "type_id": "24"},
            {"type_name": "美熟少妇", "type_id": "25"},
            {"type_name": "娇妻素人", "type_id": "26"},
            {"type_name": "空姐模特", "type_id": "27"},
            {"type_name": "国产爬灰聚麀", "type_id": "28"},
            {"type_name": "自慰群交", "type_id": "29"},
            {"type_name": "野合车震", "type_id": "30"},
            {"type_name": "职场同事", "type_id": "31"},
            {"type_name": "国产名人", "type_id": "32"},
        ]
        return {"class": classes}

    def homeVideoContent(self):
        return self.categoryContent("20", "1", False, {})

    # 从页面中提取 m3u8/mp4 播放地址
    def _extract_play_url(self, html):
        patterns = [
            r"const\s+rawUrl\s*=\s*['\"]([^'\"]+)['\"]",
            r"var\s+rawUrl\s*=\s*['\"]([^'\"]+)['\"]",
            r"let\s+rawUrl\s*=\s*['\"]([^'\"]+)['\"]",
            r"rawUrl\s*[:=]\s*['\"]([^'\"]+)['\"]",
            r"['\"](https?://[^'\"]+?\.m3u8[^'\"]*)['\"]",
            r"['\"](https?://[^'\"]+?\.mp4[^'\"]*)['\"]",
        ]
        for p in patterns:
            m = re.search(p, html, re.S)
            if m:
                return m.group(1).replace("\\/", "/")
        return ""

    def categoryContent(self, tid, pg, filter, extend):
        if int(pg) <= 1:
            url = self.siteUrl + "/vodtype/" + tid + ".html"
        else:
            url = self.siteUrl + "/vodtype/" + tid + "-" + pg + ".html"
        r = self.session.get(url, timeout=15)
        html = r.text
        videos = []
        lis = re.findall(r'<li>(.*?)</li>', html, re.S)
        for li in lis:
            a_match = re.search(r'<a\s+href=["\']([^"\']+)["\']\s+title=["\']([^"\']+)["\']', li, re.S)
            if a_match:
                href = a_match.group(1)
                title = a_match.group(2)
                img_match = re.search(r'<img\s+src=["\']([^"\']+)["\']', li, re.S)
                pic = img_match.group(1) if img_match else ""
                score_match = re.search(r'<span\s+class=["\']score["\']>([^<]+)</span>', li, re.S)
                score = score_match.group(1).strip() if score_match else ""
                # 保留完整路径（去掉开头的 /），否则详情页 URL 会拼错
                vid = href.lstrip("/")
                videos.append({
                    "vod_id": vid,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": score,
                })
        total_match = re.search(r'for\s*\(\s*var\s+i\s*=\s*0\s*;\s*i\s*<\s*(\d+)', html)
        total_page = int(total_match.group(1)) if total_match else 999
        return {
            "list": videos,
            "page": pg,
            "pagecount": total_page,
            "limit": 108,
            "total": total_page * 108,
        }

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        vid = ids[0]
        # 正确拼接详情页地址
        if vid.startswith("http"):
            url = vid
        else:
            url = self.siteUrl + "/" + vid.lstrip("/")

        r = self.session.get(url, timeout=15)
        html = r.text

        title_match = re.search(r'<title>(.*?)</title>', html, re.I | re.S)
        title = title_match.group(1).split("-")[0].strip() if title_match else vid

        desc_match = re.search(r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)', html, re.I)
        desc = desc_match.group(1) if desc_match else ""

        pic = ""
        pic_match = re.search(
            r'<img[^>]+src=["\']([^"\']+)["\'][^>]*class=["\'][^"\']*(?:poster|thumb|vod_pic|pic)["\']',
            html, re.I)
        if pic_match:
            pic = pic_match.group(1)
        if not pic:
            imgs = re.findall(r'<img[^>]+src=["\'](https?://[^"\']+\.(?:jpg|png|jpeg|webp))["\']', html, re.I)
            if imgs:
                pic = imgs[0]

        # 1) 先从详情页找播放地址
        play_url = self._extract_play_url(html)

        # 2) 详情页没有，去播放页（vodplay）抓取，实现点击详情自动拿地址
        if not play_url:
            play_links = re.findall(r'<a[^>]+href=["\']([^"\']*vodplay[^"\']*)["\']', html, re.I)
            seen = set()
            for href in play_links:
                if href in seen:
                    continue
                seen.add(href)
                full = urljoin(url, href)
                try:
                    rr = self.session.get(full, timeout=15)
                    play_url = self._extract_play_url(rr.text)
                    if play_url:
                        break
                except Exception:
                    continue

        if play_url:
            if play_url.startswith("//"):
                play_url = "http:" + play_url
            elif play_url.startswith("/"):
                play_url = urljoin(url, play_url)
            vod_play_url = "第1集$" + play_url
        else:
            vod_play_url = ""

        vod = {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_content": desc,
            "vod_play_from": "女优色库",
            "vod_play_url": vod_play_url,
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        url = self.siteUrl + "/s/" + key + ".html"
        r = self.session.get(url, timeout=15)
        html = r.text
        videos = []
        lis = re.findall(r'<li>(.*?)</li>', html, re.S)
        for li in lis:
            a_match = re.search(r'<a\s+href=["\']([^"\']+)["\']\s+title=["\']([^"\']+)["\']', li, re.S)
            if a_match:
                href = a_match.group(1)
                title = a_match.group(2)
                img_match = re.search(r'<img\s+src=["\']([^"\']+)["\']', li, re.S)
                pic = img_match.group(1) if img_match else ""
                score_match = re.search(r'<span\s+class=["\']score["\']>([^<]+)</span>', li, re.S)
                score = score_match.group(1).strip() if score_match else ""
                vid = href.lstrip("/")
                videos.append({
                    "vod_id": vid,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": score,
                })
        return {"list": videos, "page": pg}

    def playerContent(self, flag, id, vipFlags):
        url = id
        if url.startswith("//"):
            url = "http:" + url
        elif not url.startswith("http"):
            url = urljoin(self.siteUrl + "/", url)
        return {
            "parse": 0,
            "playUrl": "",
            "url": url,
            "header": json.dumps({
                "Referer": self.siteUrl + "/",
                "User-Agent": self.session.headers.get("User-Agent"),
                "Origin": self.siteUrl,
            }),
        }

    def localProxy(self, param):
        return [200, "application/vnd.apple.mpegurl", ""]

    def isVideoFormat(self, url):
        return any(url.split("?")[0].endswith(ext) for ext in [".m3u8", ".mp4", ".flv", ".ts"])

    def manualVideoCheck(self):
        return True