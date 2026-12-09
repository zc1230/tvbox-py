# -*- coding: utf-8 -*-
"""少女学妹 —— 全分类版 v10（77 分类，搜索走 /addons/Rank JSON API 支持多页）"""

import re
import json
import time
import requests
import urllib3
from urllib.parse import urljoin, urlencode, quote

try:
    from base.spider import Spider
except ImportError:
    class Spider(object):
        pass

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

SITE_SCHEME = "https"
SITE_DOMAIN = "yzme--hkdt.wangpudpan-108.com"
SITE_ORIGIN = "%s://%s" % (SITE_SCHEME, SITE_DOMAIN)
HOME_URL = SITE_ORIGIN + "/oooo/"
ROOT_URL = SITE_ORIGIN + "/"
RANK_API = SITE_ORIGIN + "/addons/Rank"

CLASSES = [
    {"type_id": "t:20", "type_name": "奥斯卡资源"},
    {"type_id": "t:22", "type_name": "奶香香资源"},
    {"type_id": "t:21", "type_name": "JKUN资源"},
    {"type_id": "t:1143", "type_name": "玉兔资源"},
    {"type_id": "t:24", "type_name": "国产视频"},
    {"type_id": "t:25", "type_name": "中文字幕"},
    {"type_id": "t:26", "type_name": "国产传媒"},
    {"type_id": "t:27", "type_name": "日本有码"},
    {"type_id": "t:28", "type_name": "日本无码"},
    {"type_id": "t:29", "type_name": "欧美无码"},
    {"type_id": "t:30", "type_name": "强奸乱伦"},
    {"type_id": "t:31", "type_name": "制服诱惑"},
    {"type_id": "t:32", "type_name": "国产主播"},
    {"type_id": "t:33", "type_name": "激情动漫"},
    {"type_id": "t:34", "type_name": "明星换脸"},
    {"type_id": "t:35", "type_name": "抖阴视频"},
    {"type_id": "t:36", "type_name": "女优明星"},
    {"type_id": "t:40", "type_name": "网曝黑料"},
    {"type_id": "t:41", "type_name": "伦理三级"},
    {"type_id": "t:42", "type_name": "AV解说"},
    {"type_id": "t:43", "type_name": "SM调教"},
    {"type_id": "t:45", "type_name": "萝莉少女"},
    {"type_id": "t:46", "type_name": "极品媚黑"},
    {"type_id": "t:47", "type_name": "女同性恋"},
    {"type_id": "t:72", "type_name": "国产自拍"},
    {"type_id": "t:73", "type_name": "主播诱惑"},
    {"type_id": "t:74", "type_name": "探花约炮"},
    {"type_id": "t:75", "type_name": "偷拍偷窥"},
    {"type_id": "t:76", "type_name": "网曝吃瓜"},
    {"type_id": "t:77", "type_name": "抖阴短片"},
    {"type_id": "t:78", "type_name": "传媒剧情"},
    {"type_id": "t:80", "type_name": "日韩无码"},
    {"type_id": "t:81", "type_name": "中文字幕2"},
    {"type_id": "t:82", "type_name": "AV解说2"},
    {"type_id": "t:83", "type_name": "换脸明星"},
    {"type_id": "t:84", "type_name": "强奸乱伦2"},
    {"type_id": "t:85", "type_name": "女优明星2"},
    {"type_id": "t:87", "type_name": "重口激情"},
    {"type_id": "t:88", "type_name": "三级伦理2"},
    {"type_id": "t:89", "type_name": "剧情动漫"},
    {"type_id": "t:90", "type_name": "SM调教2"},
    {"type_id": "t:91", "type_name": "女同性恋2"},
    {"type_id": "t:92", "type_name": "VR视角"},
    {"type_id": "t:53", "type_name": "中文字幕3"},
    {"type_id": "t:54", "type_name": "日本有码2"},
    {"type_id": "t:55", "type_name": "日本无码2"},
    {"type_id": "t:56", "type_name": "AV解说3"},
    {"type_id": "t:57", "type_name": "cosplay"},
    {"type_id": "t:58", "type_name": "黑丝诱惑"},
    {"type_id": "t:59", "type_name": "SWAG"},
    {"type_id": "t:61", "type_name": "激情动漫2"},
    {"type_id": "t:62", "type_name": "网红主播"},
    {"type_id": "t:63", "type_name": "探花系列"},
    {"type_id": "t:65", "type_name": "VR视角2"},
    {"type_id": "t:66", "type_name": "国产传媒2"},
    {"type_id": "t:67", "type_name": "素人搭讪"},
    {"type_id": "t:68", "type_name": "门事件"},
    {"type_id": "t:1144", "type_name": "精品推荐"},
    {"type_id": "t:1145", "type_name": "国产精品"},
    {"type_id": "t:1146", "type_name": "主播秀色"},
    {"type_id": "t:1147", "type_name": "日本有码3"},
    {"type_id": "t:1148", "type_name": "日本无码3"},
    {"type_id": "t:1149", "type_name": "中文字幕4"},
    {"type_id": "t:1150", "type_name": "童颜巨乳"},
    {"type_id": "t:1151", "type_name": "性感人妻"},
    {"type_id": "t:1152", "type_name": "欧美情色"},
    {"type_id": "t:1153", "type_name": "三级伦理3"},
    {"type_id": "t:1154", "type_name": "卡通动漫"},
    {"type_id": "t:1155", "type_name": "丝袜OL"},
    {"type_id": "t:1156", "type_name": "自拍偷拍"},
    {"type_id": "t:1157", "type_name": "日本片商"},
    {"type_id": "t:1158", "type_name": "剧情介绍"},
    {"type_id": "t:1159", "type_name": "网曝系列"},
    {"type_id": "t:1160", "type_name": "麻豆传媒"},
    {"type_id": "t:1161", "type_name": "国产丝袜"},
    {"type_id": "t:1162", "type_name": "国产SM"},
    {"type_id": "t:1163", "type_name": "国产人妻"},
]

_CLASS_PAT = re.compile(r'href="/t/(\d+)/?"[^>]*>\s*([^<]+?)\s*</a>', re.I)
_SKIP_NAMES = {"首页", "更多", "全部", "上一页", "下一页", "末页", "最新", "热门"}


def _parse_json_safe(text):
    if not text:
        return None
    text = text.strip()
    try:
        obj, _ = json.JSONDecoder().raw_decode(text)
        return obj
    except Exception:
        pass
    start = text.find("{")
    if start < 0:
        return None
    depth, in_str, esc = 0, False, False
    for i in range(start, len(text)):
        ch = text[i]
        if esc:
            esc = False
            continue
        if ch == "\\":
            esc = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start:i+1])
                except Exception:
                    return None
    return None


class Spider(Spider):

    name = "少女学妹"
    base_url = SITE_ORIGIN
    site_url = SITE_ORIGIN

    class_name = [c["type_name"] for c in CLASSES]
    class_url = [c["type_id"] for c in CLASSES]

    def init(self, extend=""):
        self.ua = ("Mozilla/5.0 (Linux; Android 12) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
        self.headers = {
            "User-Agent": self.ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": ROOT_URL,
            "X-Requested-With": "XMLHttpRequest",
        }
        self.timeout = 12
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self._cache = {}
        try:
            self.session.get(HOME_URL, timeout=8, verify=False)
            time.sleep(0.3)
        except Exception:
            pass

    def _ensure(self):
        if not hasattr(self, "session"):
            self.init()

    @staticmethod
    def getName():
        return "少女学妹"

    def isVideoFormat(self, url):
        return bool(url and (".m3u8" in url or ".mp4" in url))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        try:
            self.session.close()
        except Exception:
            pass

    def localProxy(self, param):
        return None

    def _cache_get(self, key, ttl=180):
        item = self._cache.get(key)
        if item and time.time() - item[0] < ttl:
            return item[1]
        return None

    def _cache_set(self, key, data):
        self._cache[key] = (time.time(), data)
        if len(self._cache) > 500:
            oldest = sorted(self._cache.items(),
                            key=lambda kv: kv[1][0])[:150]
            for k, _ in oldest:
                self._cache.pop(k, None)

    def _get(self, url, timeout=None, referer=None, retries=2):
        self._ensure()
        timeout = timeout or self.timeout
        headers = dict(self.headers)
        if referer:
            headers["Referer"] = referer
        for attempt in range(retries):
            try:
                r = self.session.get(url, headers=headers,
                                     timeout=timeout, verify=False)
                if r.status_code == 404:
                    return ""
                r.encoding = "utf-8"
                text = r.text
                if text and len(text) > 500:
                    if "跳转中" in text[:500] and len(text) < 3000:
                        time.sleep(0.5)
                        continue
                    return text
                elif text:
                    return text
            except Exception:
                if attempt < retries - 1:
                    time.sleep(0.3)
                    continue
        return ""

    def _get_json(self, url, timeout=None):
        txt = self._get(url, timeout)
        return _parse_json_safe(txt) if txt else None

    def _get_json_with_headers(self, url, extra_headers=None, timeout=None):
        """带自定义 header 的 JSON GET（搜索 API 专用）"""
        self._ensure()
        timeout = timeout or self.timeout
        headers = dict(self.headers)
        if extra_headers:
            headers.update(extra_headers)
        try:
            r = self.session.get(url, headers=headers, timeout=timeout, verify=False)
            if r.status_code != 200:
                return None
            r.encoding = "utf-8"
            return _parse_json_safe(r.text)
        except Exception:
            return None

    @staticmethod
    def _clean(s):
        if not s:
            return ""
        try:
            import html as _h
            s = _h.unescape(s)
        except Exception:
            pass
        s = re.sub(r'<[^>]+>', '', s)
        return re.sub(r'\s+', ' ', s).strip()

    def _proxy_pic(self, url):
        if not url:
            return ""
        url = url.strip()
        if url.startswith("//"):
            url = "https:" + url
        elif url.startswith("/"):
            url = SITE_ORIGIN + url
        if "@Referer=" in url:
            return url
        return url + "@Referer=" + ROOT_URL

    def _normalize_url(self, u):
        if not u:
            return ""
        u = u.replace("\\/", "/").replace("\\\\", "\\").strip()
        if u.startswith("//"):
            u = "https:" + u
        if u.startswith("http://"):
            u = "https://" + u[7:]
        return u

    def _load_classes(self):
        ck = "classes_v9"
        hit = self._cache_get(ck, ttl=3600)
        if hit is not None:
            return hit

        html = self._get(HOME_URL, retries=1)
        classes = []
        seen = set()
        if html:
            for tid, name in _CLASS_PAT.findall(html):
                name = self._clean(name)
                if not name or tid in seen:
                    continue
                if name in _SKIP_NAMES:
                    continue
                if len(name) > 15:
                    continue
                seen.add(tid)
                classes.append({"type_id": "t:" + tid, "type_name": name})

        if len(classes) < 5:
            classes = [{"type_id": c["type_id"], "type_name": c["type_name"]}
                       for c in CLASSES]
        else:
            for c in CLASSES:
                tid = c["type_id"]
                if tid.replace("t:", "") not in seen:
                    seen.add(tid.replace("t:", ""))
                    classes.append({"type_id": tid, "type_name": c["type_name"]})

        self._cache_set(ck, classes)
        return classes

    def _fetch_list(self, tid, pg=1):
        ck = "list_%s_%s" % (tid, pg)
        hit = self._cache_get(ck, ttl=120)
        if hit is not None:
            return hit

        n = tid.split(":")[-1] if ":" in tid else tid
        url = RANK_API + "?" + urlencode({
            "page": pg, "size": 24, "type": "time",
            "tid": n, "letter": "",
        })
        data = self._get_json(url)
        if not data or data.get("code") != 1:
            self._cache_set(ck, [])
            return []

        items = []
        for item in (data.get("data") or []):
            vod_url = item.get("vod_url", "")
            vod_name = self._clean(item.get("vod_name", "") or item.get("tag_x", ""))
            if not vod_name:
                continue
            vid_m = re.search(r'/voddetail/(\d+)/', vod_url or "")
            vid = vid_m.group(1) if vid_m else vod_url
            items.append({
                "vod_id":      vid,
                "vod_name":    vod_name,
                "vod_pic":     self._proxy_pic(item.get("vod_pic", "")),
                "vod_remarks": item.get("type_name", ""),
            })
            self._cache["name_" + vid] = (time.time(), vod_name)

        self._cache_set(ck, items)
        return items

    def _fetch_detail(self, vid):
        ck = "detail_%s" % vid
        hit = self._cache_get(ck, ttl=600)
        if hit is not None:
            return hit

        info = {"name": "", "pic": "", "episodes": []}

        cached_name = self._cache_get("name_" + vid, ttl=1800)
        if cached_name:
            info["name"] = cached_name

        det_url = "%s/voddetail/%s/" % (SITE_ORIGIN, vid)
        html = self._get(det_url, retries=2)

        if not info["name"]:
            for pat in (
                r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
                r'<h1[^>]*>(.*?)</h1>',
                r'<title>(.*?)</title>',
            ):
                m = re.search(pat, html, re.S | re.I)
                if m:
                    t = self._clean(m.group(1))
                    n = re.split(r'\s*[-|_]\s*', t)[0].strip()
                    if n and len(n) >= 2 and "模板文件不存在" not in n and "404" not in n:
                        info["name"] = n
                        break

        m = re.search(
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
            html, re.I)
        if m:
            info["pic"] = self._proxy_pic(self._normalize_url(m.group(1)))

        sid_set = set()
        for sid in re.findall(r'/v/%s/sid/(\d+)/' % re.escape(vid), html, re.I):
            sid_set.add(int(sid))
        if not sid_set:
            sid_set = {1, 2, 3}
        for idx, sid in enumerate(sorted(sid_set), 1):
            ep_url = "%s/v/%s/sid/%d/nid/1/" % (SITE_ORIGIN, vid, sid)
            info["episodes"].append(("线路%d" % idx, ep_url))

        self._cache_set(ck, info)
        return info

    def homeContent(self, filter=False):
        classes = self._load_classes()
        videos = []
        if classes:
            videos = self._fetch_list(classes[0]["type_id"], 1)
        return {"class": classes, "list": videos}

    def homeVideoContent(self):
        return self.homeContent(False)

    def categoryContent(self, tid, pg, filter=False, extend=None):
        pg = int(pg) if str(pg).isdigit() and int(pg) > 0 else 1
        videos = self._fetch_list(tid, pg)
        return {"list": videos, "page": pg, "pagecount": 100,
                "limit": len(videos) or 20, "total": (len(videos) or 20) * 100}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        vod_id = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
        vid_m = re.search(r'(\d+)', vod_id)
        vid = vid_m.group(1) if vid_m else vod_id

        info = self._fetch_detail(vid)

        froms = []
        urls = []
        for name, url in info["episodes"]:
            froms.append(name)
            urls.append("正片$" + url)

        vod = {
            "vod_id":        vid,
            "vod_name":      info["name"] or ("视频" + vid),
            "vod_pic":       info["pic"],
            "vod_content":   "",
            "vod_play_from": "$$$".join(froms),
            "vod_play_url":  "$$$".join(urls),
        }
        return {"list": [vod]}

    # ==================================================================
    # 搜索（依据源码 /addons/Rank JSON API 精修，支持多页加载）
    # ==================================================================
    def searchContent(self, key, quick=False, pg="1"):
        page = int(pg) if str(pg).isdigit() and int(pg) > 0 else 1
        kw = str(key or "").strip()
        empty = {"list": [], "page": page, "pagecount": 1, "limit": 24, "total": 0}
        if not kw:
            return empty

        ck = "search_%s_%s" % (kw, page)
        hit = self._cache_get(ck, ttl=180)
        if hit is not None:
            return hit

        # 该关键词的总页数缓存（供后续页兜底）
        ck_pc = "search_pc_" + kw
        cached_pc = self._cache_get(ck_pc, ttl=600) or 0

        # 始终优先走 JSON API（唯一真实分页源）
        result = self._search_via_rank_api(kw, page, cached_pc)

        # 第 1 页 API 失败才回退 HTML（第 2 页+ 不回退，避免重复数据）
        if not result["list"] and page <= 1:
            html_res = self._search_via_html(kw, page)
            if html_res["list"]:
                result = html_res

        # 有数据才缓存
        if result["list"]:
            self._cache_set(ck, result)
            # 记录总页数，供后续页兜底
            if result.get("pagecount", 1) > 1:
                self._cache_set(ck_pc, result["pagecount"])

        return result

    def _search_via_rank_api(self, kw, pg, cached_pc=0):
        """源码 loadHotList 用法：/addons/Rank?page=N&size=24&type=&wd=关键词"""
        empty = {"list": [], "page": pg, "pagecount": 1, "limit": 24, "total": 0}

        try:
            url = RANK_API + "?" + urlencode({
                "page": pg, "size": 24, "type": "", "wd": kw,
            })
        except Exception:
            return empty

        # 模拟浏览器 fetch：Accept=json，Referer=搜索页，X-Requested-With
        referer = "%s/s/?wd=%s" % (SITE_ORIGIN, quote(kw, safe=""))
        data = self._get_json_with_headers(url, {
            "Accept": "application/json, text/plain, */*",
            "Referer": referer,
            "X-Requested-With": "XMLHttpRequest",
        })
        if not data or not isinstance(data, dict):
            return empty

        # code 兼容 int/str/bool
        code = data.get("code")
        if code not in (1, "1", True):
            return empty

        # 解析 pagecount（多字段兜底）
        pagecount = 0
        paging = data.get("__PAGING__")
        if isinstance(paging, dict):
            for k in ("page_total", "pageTotal", "total_page", "totalPages",
                      "total", "totalPage", "page_count", "pageCount"):
                v = paging.get(k)
                if v:
                    try:
                        pagecount = int(v)
                        break
                    except Exception:
                        pass
            if pagecount <= 0:
                nums = paging.get("page_num") or paging.get("pageNum") or []
                if isinstance(nums, list):
                    for n in nums:
                        try:
                            pagecount = max(pagecount, int(n))
                        except Exception:
                            pass

        # 数据项
        raw_list = data.get("data")
        if not isinstance(raw_list, list):
            raw_list = []

        items = []
        seen = set()
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            vod_url = item.get("vod_url", "")
            vod_name = self._clean(
                item.get("tag_x", "") or item.get("vod_name", "") or item.get("title", "")
            )
            if not vod_name:
                continue
            vid_m = re.search(r'/voddetail/(\d+)/', vod_url or "")
            vid = vid_m.group(1) if vid_m else ""
            if not vid or vid in seen:
                continue
            seen.add(vid)

            type_name = self._clean(item.get("type_name", ""))
            hits = item.get("vod_hits")
            remark = type_name
            if hits:
                remark = ("%s · %s播放" % (type_name, hits)) if type_name else ("%s播放" % hits)

            items.append({
                "vod_id": vid,
                "vod_name": vod_name,
                "vod_pic": self._proxy_pic(item.get("vod_pic", "")),
                "vod_remarks": remark,
            })
            self._cache["name_" + vid] = (time.time(), vod_name)

        # pagecount 兜底
        if pagecount <= 0:
            if items and len(items) >= 24:
                pagecount = pg + 1
            elif cached_pc > 0:
                pagecount = cached_pc
            else:
                pagecount = pg

        return {
            "list": items,
            "page": pg,
            "pagecount": max(1, pagecount),
            "limit": 24,
            "total": len(items) * pagecount if items else 0,
        }

    def _search_via_html(self, kw, pg):
        """HTML 兜底（仅第 1 页），因为站点 SSR 数据不确定对应哪一页"""
        empty = {"list": [], "page": pg, "pagecount": 1, "limit": 24, "total": 0}
        if pg > 1:
            return empty
        q = quote(kw, safe="")
        candidates = [
            "%s/s/?wd=%s" % (SITE_ORIGIN, q),
            "%s/s/wd/%s/" % (SITE_ORIGIN, q),
        ]
        for url in candidates:
            try:
                html = self._get(url)
                if not html:
                    continue
                items = self._parse_search_page(html)
                if items:
                    pagecount = self._parse_search_pagecount(html, pg)
                    return {
                        "list": items,
                        "page": pg,
                        "pagecount": max(1, pagecount),
                        "limit": 24,
                        "total": len(items) * pagecount,
                    }
            except Exception:
                continue
        return empty

    def _parse_search_page(self, html):
        """从 #loadHotList 区域解析 a.top-item"""
        items = []
        seen = set()
        # 截取 #loadHotList 到 .v-page 之间，避开推荐榜 #rankList
        scope_m = re.search(
            r'id=["\']loadHotList["\'][^>]*>([\s\S]*?)<div\s+class=["\']v-page',
            html, re.I
        )
        scope = scope_m.group(1) if scope_m else html

        for am in re.finditer(
            r'<a\b[^>]*href=["\']/voddetail/(\d+)/["\'][^>]*>([\s\S]*?)</a>',
            scope, re.I
        ):
            vid = am.group(1)
            inner = am.group(2)
            full = am.group(0)
            if vid in seen:
                continue

            title = ""
            tm = re.search(r'\btitle=["\']([^"\']+)["\']', full, re.I)
            if tm:
                title = self._clean(tm.group(1))
            if not title:
                sm = re.search(
                    r'class=["\'][^"\']*\bseo_hide\b[^"\']*["\'][^>]*>([\s\S]*?)</span>',
                    inner, re.I
                )
                if sm:
                    title = self._clean(sm.group(1))
            if not title:
                continue

            pic = ""
            pm = re.search(r'data-original=["\']([^"\']+)["\']', inner, re.I)
            if pm:
                pic = pm.group(1).strip()
            if not pic:
                pm = re.search(
                    r'style=["\'][^"\']*background-image:\s*url\(["\']?([^"\')]+)["\']?\)',
                    inner, re.I
                )
                if pm:
                    pic = pm.group(1).strip()

            type_name = ""
            ttm = re.search(
                r'<span[^>]*class=["\'][^"\']*\btype\b[^"\']*["\'][^>]*>([^<]+)</span>',
                inner, re.I
            )
            if ttm:
                type_name = self._clean(ttm.group(1))

            hits = ""
            hm = re.search(
                r'<p[^>]*class=["\'][^"\']*\bvideo-n\b[^"\']*["\'][^>]*>[\s\S]*?<span[^>]*>\s*(\d+)\s*</span>\s*</p>',
                inner, re.I
            )
            if hm:
                hits = hm.group(1)

            remark = type_name
            if hits:
                remark = ("%s · %s播放" % (type_name, hits)) if type_name else ("%s播放" % hits)

            seen.add(vid)
            items.append({
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": self._proxy_pic(pic),
                "vod_remarks": remark,
            })
            self._cache["name_" + vid] = (time.time(), title)

        return items

    def _parse_search_pagecount(self, html, current):
        """从 #hotListPagination 的 data-page 提取最大页码"""
        m = re.search(
            r'id=["\']hotListPagination["\'][^>]*>([\s\S]*?)</ul>',
            html, re.I
        )
        scope = m.group(1) if m else html
        values = [current]
        for pm in re.finditer(r'\bdata-page=["\'](\d+)["\']', scope, re.I):
            try:
                v = int(pm.group(1))
                if v > 0:
                    values.append(v)
            except Exception:
                pass
        return max(values) if values else current

    def _parse_player_aaaa(self, html):
        if not html:
            return None
        idx = html.find("player_aaaa")
        if idx < 0:
            return None
        brace = html.find("{", idx)
        if brace < 0:
            return None
        obj = _parse_json_safe(html[brace:])
        if obj:
            return obj
        seg = html[brace:brace + 4000]
        um = re.search(r'["\']url["\']\s*:\s*["\']([^"\']+)["\']', seg)
        if um:
            return {"url": um.group(1)}
        return None

    def _extract_video_url(self, html, referer):
        if not html:
            return ""
        pj = self._parse_player_aaaa(html)
        if pj:
            for k in ("url", "video", "src", "play_url"):
                v = pj.get(k)
                if v and isinstance(v, str):
                    u = self._normalize_url(v)
                    if u and (".m3u8" in u or ".mp4" in u):
                        return u
        for m in re.finditer(
                r'(https?://[^\s"\'<>\\]+?\.(?:m3u8|mp4)(?:\?[^\s"\'<>\\]*)?)',
                html, re.I):
            u = self._normalize_url(m.group(1))
            if u:
                return u
        for m in re.finditer(
                r'<(?:video|source)[^>]+src=["\']([^"\']+)["\']', html, re.I):
            u = self._normalize_url(m.group(1))
            if u and (".m3u8" in u or ".mp4" in u):
                return u
        return ""

    def playerContent(self, flag, id, vipFlags=None):
        self._ensure()
        url = str(id or "").strip()

        if "$" in url:
            url = url.split("$", 1)[1]
        if "#" in url:
            url = url.split("#", 1)[0]

        if url and (".m3u8" in url or ".mp4" in url):
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": self.ua, "Referer": ROOT_URL}}

        if not url.startswith("http"):
            url = SITE_ORIGIN + url if url.startswith("/") else ROOT_URL

        headers = {
            "User-Agent": self.ua,
            "Referer": url,
            "Origin": SITE_ORIGIN,
            "Accept": "*/*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }

        html = self._get(url, retries=2)
        play_url = self._extract_video_url(html, url)
        if play_url:
            return {"parse": 0, "playUrl": "", "url": play_url,
                    "header": headers}

        alt_url = re.sub(r'/sid/\d+/', '/sid/1/', url)
        if alt_url != url:
            alt_html = self._get(alt_url, retries=1)
            play_url = self._extract_video_url(alt_html, alt_url)
            if play_url:
                return {"parse": 0, "playUrl": "", "url": play_url,
                        "header": headers}

        return {"parse": 1, "playUrl": "", "url": url, "header": headers}


if __name__ == "__main__":
    pass