#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一直看 TVBox Spider
站点多域名 failover · API 直连 · 站点账号自动注册（业务需要）
播放策略：拿到真实地址即 parse=0 自动播放；m3u8 master 深度解包，选带视频轨的最高码率变体
"""

# ═══════════════════════════════════════════════════════════
#  一、站点配置（放在最前面）
# ═══════════════════════════════════════════════════════════

SITE_NAME = "一直看"

# 多域名 failover（按序尝试，失败自动切换）
SITE_HOSTS = [
    "https://1zk.me",
    "https://1zk.top",
    "https://1zk.app",
    "https://54kk.net",
]

SITE_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36")

# 播放源显示名
PLAY_FROM_NAME = SITE_NAME

# 分类列表
SITE_CLASSES = [
    {"type_name": "🔥 热门推荐", "type_id": "trending"},
    {"type_name": "📅 最近更新", "type_id": "released"},
    {"type_name": "📈 播放趋势", "type_id": "recently"},
    {"type_name": "🤖 Ai短剧",   "type_id": "137"},
    {"type_name": "🇨🇳 华语专区", "type_id": "59"},
    {"type_name": "🇯🇵 东瀛专区", "type_id": "60"},
    {"type_name": "🇺🇸 欧美精选", "type_id": "61"},
    {"type_name": "🔞 经典三级", "type_id": "62"},
]

# 缓存 key（保存自动注册账号）
CACHE_ACCOUNT_KEY = "1zk_auto_account"

# ═══════════════════════════════════════════════════════════

import re
import json
import random
import string
import urllib.request
import urllib.error
import urllib.parse
from urllib.parse import quote
import http.cookiejar
import gzip
import zlib
import ssl

try:
    from base.spider import Spider as SpiderBase
except ImportError:
    class SpiderBase(object):
        def getCache(self, key): return None
        def setCache(self, key, value): return "fail"
        def delCache(self, key): return "fail"


def format_remarks(brand, meta=""):
    """格式化 vod_remarks：品牌名 + 元数据"""
    clean_meta = str(meta or "").strip()
    clean_meta = re.sub(r"[\r\n\t]+", " ", clean_meta).strip()
    if clean_meta:
        return "%s | %s" % (brand, clean_meta)
    return brand


class Spider(SpiderBase):
    def __init__(self):
        super(Spider, self).__init__()
        self.siteName = SITE_NAME
        self.hosts = SITE_HOSTS[:]
        self._host_idx = 0
        self.siteUrl = self.hosts[0]
        self._ua = SITE_UA
        self.options = {}

        # film_id -> detail 页提取的 playUrl 线索
        self._film_meta_cache = {}

        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE

        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj),
            urllib.request.HTTPSHandler(context=self.ctx)
        )

    def init(self, extend=""):
        if isinstance(extend, dict):
            self.options = extend
        elif extend:
            try:
                self.options = json.loads(extend)
            except Exception:
                self.options = {}
        if "siteUrl" in self.options:
            self.siteUrl = self.options["siteUrl"].rstrip("/")
        self._ensure_login()
        return True

    def getName(self):
        return self.siteName

    def isVideoFormat(self, url):
        if not url:
            return False
        low = url.lower()
        if any(bad in low for bad in ("preview.mp4", "sample.mp4", "trailer.mp4", "55287.mp4")):
            return False
        return any(k in low for k in (".m3u8", ".mp4", ".flv", ".mkv", ".ts", "index.png"))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        self.options = {}

    # ── 多域名切换 ──
    def _switch_host(self):
        self._host_idx = (self._host_idx + 1) % len(self.hosts)
        self.siteUrl = self.hosts[self._host_idx]

    # ── 站点账号（自动注册 / 登录，业务需要）──
    def _ensure_login(self):
        cached_acc = self.getCache(CACHE_ACCOUNT_KEY)
        if cached_acc:
            try:
                acc_info = json.loads(cached_acc)
                if acc_info.get("u") and acc_info.get("p"):
                    login_res = self._fetch("/api/v1/auth/login",
                                            data={"account": acc_info["u"],
                                                  "password": acc_info["p"]})
                    if login_res.get("code") == 200:
                        return True
            except Exception:
                pass

        rnd_str = "".join(random.sample(string.ascii_lowercase + string.digits, 8))
        username = "bt_%s" % rnd_str
        password = "Abc%s9" % rnd_str

        reg_payload = {
            "username": username,
            "password": password,
            "confirmPassword": password,
        }
        res = self._fetch("/api/v1/auth/register", data=reg_payload)
        if res.get("code") == 200:
            self.setCache(CACHE_ACCOUNT_KEY,
                          json.dumps({"u": username, "p": password}))
            return True

        login_res = self._fetch("/api/v1/auth/login",
                                data={"account": username, "password": password})
        if login_res.get("code") == 200:
            self.setCache(CACHE_ACCOUNT_KEY,
                          json.dumps({"u": username, "p": password}))
            return True

        return False

    # ── HTTP 请求 ──
    def _fetch(self, path, data=None, headers_extra=None):
        req_data = None
        headers = {
            "User-Agent": self._ua,
            "Referer": self.siteUrl + "/",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
        }
        if headers_extra:
            headers.update(headers_extra)

        if data is not None:
            if isinstance(data, dict):
                req_data = json.dumps(data).encode("utf-8")
                headers["Content-Type"] = "application/json;charset=UTF-8"
            elif isinstance(data, (bytes, str)):
                req_data = data.encode("utf-8") if isinstance(data, str) else data

        for _ in range(len(self.hosts)):
            full_url = self.siteUrl + path if path.startswith("/") else path
            headers["Referer"] = self.siteUrl + "/"

            for retry in range(2):
                try:
                    req = urllib.request.Request(full_url, data=req_data, headers=headers)
                    with self.opener.open(req, timeout=10) as resp:
                        raw = resp.read()
                        enc = getattr(resp, "headers", {}).get("Content-Encoding", "")
                        if raw.startswith(b"\x1f\x8b") or enc == "gzip":
                            raw = gzip.decompress(raw)
                        elif enc == "deflate":
                            try:
                                raw = zlib.decompress(raw)
                            except Exception:
                                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                        try:
                            text = raw.decode("utf-8")
                        except Exception:
                            text = raw.decode("latin1", errors="ignore")
                        return {"code": resp.getcode(), "text": text,
                                "bytes": raw, "err": ""}
                except urllib.error.HTTPError as e:
                    if e.code in (451, 403, 429) and retry == 0:
                        continue
                    err_txt = ""
                    try:
                        err_txt = e.read().decode("utf-8", errors="ignore")
                    except Exception:
                        pass
                    return {"code": e.code, "text": err_txt,
                            "bytes": b"", "err": str(e)}
                except Exception:
                    if retry == 0:
                        continue
                    break

            self._switch_host()

        return {"code": -1, "text": "", "bytes": b"", "err": "all_hosts_failed"}

    # ══════════════════════════════════════════════════════════
    #  TVBox 接口
    # ══════════════════════════════════════════════════════════

    def homeContent(self, filter):
        classes = [dict(c) for c in SITE_CLASSES]
        filters = {}
        if filter:
            sub_map = {
                "137": [{"n": "全部", "v": "137"}, {"n": "成人短剧", "v": "138"}],
                "59": [
                    {"n": "全部", "v": "59"},
                    {"n": "国产精选", "v": "129"},
                    {"n": "网红黑料", "v": "130"},
                    {"n": "主播直播", "v": "131"},
                    {"n": "探花系列", "v": "132"},
                    {"n": "制服诱惑", "v": "133"},
                    {"n": "美女系列", "v": "134"},
                    {"n": "家庭伦理", "v": "135"},
                ],
                "60": [
                    {"n": "全部", "v": "60"},
                    {"n": "中文字幕", "v": "105"},
                    {"n": "精选无码", "v": "106"},
                    {"n": "全家乱操", "v": "107"},
                    {"n": "人妻NTR", "v": "108"},
                    {"n": "强奸系列", "v": "109"},
                    {"n": "FC2素人", "v": "110"},
                    {"n": "群P大乱交", "v": "111"},
                    {"n": "巨乳美乳", "v": "112"},
                    {"n": "办公室性侵", "v": "113"},
                    {"n": "稚嫩学生妹", "v": "114"},
                    {"n": "黑鬼巨根", "v": "115"},
                    {"n": "SM系列", "v": "116"},
                    {"n": "电车痴汉", "v": "117"},
                    {"n": "家政妇", "v": "118"},
                    {"n": "风俗娘", "v": "119"},
                    {"n": "时间停止", "v": "120"},
                ],
                "61": [
                    {"n": "全部", "v": "61"},
                    {"n": "欧美精选", "v": "121"},
                    {"n": "户外搭讪", "v": "122"},
                    {"n": "美女自慰", "v": "123"},
                    {"n": "成人剧情", "v": "124"},
                    {"n": "黑人大屌", "v": "125"},
                    {"n": "群P大作战", "v": "126"},
                    {"n": "欧美重口", "v": "127"},
                ],
                "62": [
                    {"n": "全部", "v": "62"},
                    {"n": "经典三级", "v": "128"},
                ],
            }

            year_opts = [{"n": "全部", "v": ""}]
            for yr in range(2026, 1999, -1):
                year_opts.append({"n": str(yr), "v": str(yr)})
            for dec in range(1990, 1969, -10):
                year_opts.append({"n": "%s年代" % str(dec)[2:], "v": "%ss" % dec})
            year_opts.append({"n": "更早", "v": "older"})

            sort_opts = [
                {"n": "最近更新", "v": "recent"},
                {"n": "按年份",   "v": "release_date"},
                {"n": "热门",     "v": "hot"},
                {"n": "热度",     "v": "views"},
            ]

            common_filters = [
                {"key": "year", "name": "年份", "init": "", "value": year_opts},
                {"key": "sort", "name": "排序", "init": "recent", "value": sort_opts},
            ]

            for c in classes:
                cid = c["type_id"]
                if cid in ("trending", "released", "recently"):
                    continue
                c_filter = []
                if cid in sub_map:
                    c_filter.append({
                        "key": "sub_cat",
                        "name": "子分类",
                        "init": cid,
                        "value": sub_map[cid],
                    })
                c_filter.extend(common_filters)
                filters[cid] = c_filter

        return {"class": classes, "filters": filters}

    def homeVideoContent(self):
        vod_list = []
        res = self._fetch("/api/v1/films/home")
        if res.get("code") == 200 and res.get("text"):
            try:
                j_obj = json.loads(res.get("text"))
                data = j_obj.get("data", {})
                sections = [
                    ("trendingFilms", "热门"),
                    ("releasedFilms", "最新"),
                    ("recentlyFilms", "热播"),
                ]
                seen_ids = set()
                for sec_key, tag in sections:
                    for item in data.get(sec_key, []):
                        fid = item.get("id")
                        if fid and fid not in seen_ids:
                            seen_ids.add(fid)
                            cat_info = item.get("category", {})
                            cat_name = cat_info.get("name", "") if isinstance(cat_info, dict) else tag
                            vod_list.append({
                                "vod_id": str(fid),
                                "vod_name": item.get("title", ""),
                                "vod_pic": item.get("cover_url", ""),
                                "vod_remarks": format_remarks(SITE_NAME, cat_name),
                                "style": {"type": "rect", "ratio": 1.78},
                            })
            except Exception:
                pass
        return {"list": vod_list}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if pg else 1
        page_size = 20
        raw_tid = str(tid).strip()

        tab_home_map = {
            "trending": ("trendingFilms", "热门推荐",
                         "sortBy=sort_order&sortOrder=DESC&isRecommend=true"),
            "released": ("releasedFilms", "最近更新",
                         "sortBy=created_at&sortOrder=DESC"),
            "recently": ("recentlyFilms", "播放趋势",
                         "sortBy=play_count&sortOrder=DESC"),
        }

        if raw_tid in tab_home_map:
            home_key, default_lbl, page_query = tab_home_map[raw_tid]
            if page == 1:
                home_res = self._fetch("/api/v1/films/home")
                if home_res.get("code") == 200 and home_res.get("text"):
                    try:
                        h_obj = json.loads(home_res.get("text"))
                        h_list = h_obj.get("data", {}).get(home_key, [])
                        if h_list:
                            vod_list = []
                            for item in h_list:
                                fid = item.get("id")
                                if fid:
                                    cat_info = item.get("category", {})
                                    cat_name = cat_info.get("name", "") if isinstance(cat_info, dict) else default_lbl
                                    vod_list.append({
                                        "vod_id": str(fid),
                                        "vod_name": item.get("title", ""),
                                        "vod_pic": item.get("cover_url", ""),
                                        "vod_remarks": format_remarks(SITE_NAME, cat_name),
                                        "style": {"type": "rect", "ratio": 1.78},
                                    })
                            return {
                                "page": 1, "pagecount": 99,
                                "limit": len(vod_list), "total": 999,
                                "list": vod_list,
                            }
                    except Exception:
                        pass

            api_path = "/api/v1/films?status=published&page=%d&pageSize=%d&%s" % (
                page, page_size, page_query)
            res = self._fetch(api_path)
            vod_list = []
            total = 0
            page_count = 1
            if res.get("code") == 200 and res.get("text"):
                try:
                    j_obj = json.loads(res.get("text"))
                    data = j_obj.get("data", {})
                    items = data.get("list", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
                    total = data.get("total", len(items)) if isinstance(data, dict) else len(items)
                    page_count = data.get("totalPages", 1) if isinstance(data, dict) else 1
                    for item in items:
                        fid = item.get("id")
                        if fid:
                            cat_info = item.get("category", {})
                            cat_name = cat_info.get("name", "") if isinstance(cat_info, dict) else default_lbl
                            vod_list.append({
                                "vod_id": str(fid),
                                "vod_name": item.get("title", ""),
                                "vod_pic": item.get("cover_url", ""),
                                "vod_remarks": format_remarks(SITE_NAME, cat_name),
                                "style": {"type": "rect", "ratio": 1.78},
                            })
                except Exception:
                    pass

            return {
                "page": page, "pagecount": max(page_count, 1),
                "limit": page_size, "total": total,
                "list": vod_list,
            }

        target_id = raw_tid
        sort_val = ""
        year_raw = ""

        if extend and isinstance(extend, dict):
            if extend.get("sub_cat"):
                target_id = str(extend.get("sub_cat")).strip()
            if extend.get("sort"):
                sort_val = str(extend.get("sort")).strip()
            if extend.get("year"):
                year_raw = str(extend.get("year")).strip()

        if not sort_val:
            sort_val = "recent"

        query_params = [
            "page=%d" % page,
            "pageSize=%d" % page_size,
            "sort=%s" % quote(sort_val),
        ]

        if year_raw:
            if year_raw.isdigit():
                query_params.append("year=%s" % year_raw)
            elif year_raw.endswith("s") and year_raw[:-1].isdigit():
                base_year = int(year_raw[:-1])
                query_params.append("yearStart=%d" % base_year)
                query_params.append("yearEnd=%d" % (base_year + 9))
            elif year_raw == "older":
                query_params.append("yearStart=0")
                query_params.append("yearEnd=1969")

        param_str = "&".join(query_params)
        api_path = "/api/v1/categories/%s/films?%s" % (target_id, param_str)

        res = self._fetch(api_path)
        vod_list = []
        total = 0
        page_count = 1

        if res.get("code") == 200 and res.get("text"):
            try:
                j_obj = json.loads(res.get("text"))
                data = j_obj.get("data", {})
                if isinstance(data, dict):
                    items = data.get("list", [])
                    total = data.get("total", len(items))
                    page_count = data.get("totalPages", 1)
                elif isinstance(data, list):
                    items = data
                    total = len(items)
                    page_count = 1
                else:
                    items = []

                for item in items:
                    fid = item.get("id")
                    if fid:
                        cat_info = item.get("category", {})
                        cat_name = cat_info.get("name", "") if isinstance(cat_info, dict) else "正片"
                        vod_list.append({
                            "vod_id": str(fid),
                            "vod_name": item.get("title", ""),
                            "vod_pic": item.get("cover_url", ""),
                            "vod_remarks": format_remarks(SITE_NAME, cat_name),
                            "style": {"type": "rect", "ratio": 1.78},
                        })
            except Exception:
                pass

        if page_count < 1:
            page_count = 1

        return {
            "page": page, "pagecount": page_count,
            "limit": page_size, "total": total,
            "list": vod_list,
        }

    def detailContent(self, ids):
        raw_id = ids[0] if isinstance(ids, (list, tuple)) else str(ids)
        target_id = str(raw_id).strip()

        res = self._fetch("/api/v1/films/%s" % target_id)
        if res.get("code") != 200 or not res.get("text"):
            return {"list": []}

        try:
            j_obj = json.loads(res.get("text"))
            data = j_obj.get("data", {})
            title = data.get("title", "正片")
            pic = data.get("cover_url", "")
            cat_info = data.get("category", {})
            cat_name = cat_info.get("name", "") if isinstance(cat_info, dict) else ""
            desc = data.get("description", "") or "海量高清短视频在线观看，每日极速更新。"

            # 缓存 detail 里的 playUrl 线索，播放时优先使用
            hint = self._extract_play_hint_from_detail(data)
            if hint:
                self._film_meta_cache[str(target_id)] = hint

            play_urls = []
            ep_count = data.get("episode_count", 1)
            if ep_count and ep_count > 1:
                for ep in range(1, ep_count + 1):
                    play_urls.append("第%d集$%s@%d" % (ep, target_id, ep))
            else:
                play_urls.append("正片$%s@1" % target_id)

            vod = {
                "vod_id": target_id,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": format_remarks(SITE_NAME, cat_name or "全集"),
                "vod_content": desc,
                "vod_play_from": PLAY_FROM_NAME,
                "vod_play_url": "#".join(play_urls),
            }
            return {"list": [vod]}
        except Exception:
            return {"list": []}

    # ══════════════════════════════════════════════════════════
    #  播放辅助方法
    # ══════════════════════════════════════════════════════════

    def _default_header(self, referer=None):
        """播放请求 header：补齐 Referer/Origin/Cookie，避免分片 403。"""
        cookie_str = ""
        try:
            parts = []
            for c in self.cj:
                parts.append("%s=%s" % (c.name, c.value))
            cookie_str = "; ".join(parts)
        except Exception:
            pass

        h = {
            "User-Agent": self._ua,
            "Referer": referer or (self.siteUrl + "/"),
            "Origin": self.siteUrl,
            "Accept": "*/*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
        if cookie_str:
            h["Cookie"] = cookie_str
        return h

    def _abs_url(self, u):
        if not u:
            return ""
        u = u.strip()
        if not u:
            return ""
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("http://") or u.startswith("https://"):
            return u
        if u.startswith("/"):
            return self.siteUrl + u
        return self.siteUrl + "/" + u.lstrip("./")

    @staticmethod
    def _parse_play_id(raw):
        """解析 id → (film_id, ep_num)。"""
        if not raw:
            return "", 1
        raw = raw.strip()
        if "@" in raw:
            fid, _, ep = raw.partition("@")
            return fid.strip(), (int(ep) if ep.isdigit() else 1)
        m = re.search(r'/films?/(\d+)', raw)
        if m:
            em = re.search(r'[?&](?:ep|episode|ep_num)=(\d+)', raw)
            return m.group(1), (int(em.group(1)) if em else 1)
        if raw.isdigit():
            return raw, 1
        return "", 1

    def _fetch_url_direct(self, url, timeout=10):
        """直连 URL（不走多域名 failover），用于 m3u8 主清单探测。"""
        h = {
            "User-Agent": self._ua,
            "Referer": self.siteUrl + "/",
            "Accept": "*/*",
        }
        try:
            req = urllib.request.Request(url, headers=h)
            with self.opener.open(req, timeout=timeout) as resp:
                raw = resp.read()
                enc = getattr(resp, "headers", {}).get("Content-Encoding", "")
                if raw.startswith(b"\x1f\x8b") or enc == "gzip":
                    raw = gzip.decompress(raw)
                return raw.decode("utf-8", errors="ignore")
        except Exception:
            return ""

    def _resolve_master(self, m3u8_url, depth=0):
        """深度解包 m3u8 主清单：
        - 解析 #EXT-X-STREAM-INF 每段
        - 优先选「有 RESOLUTION 且 BANDWIDTH 最大」的变体（保证含视频，避免只有声）
        - 返回子清单的绝对 URL；若本身就是媒体清单则原样返回
        - 最多再钻一层，防死循环
        """
        if not m3u8_url or depth > 1:
            return m3u8_url

        txt = self._fetch_url_direct(m3u8_url)
        if not txt or "#EXTM3U" not in txt:
            return m3u8_url

        # 媒体清单（直接有 #EXTINF 或 #EXT-X-TARGETDURATION）→ 原样返回
        if "#EXT-X-STREAM-INF" not in txt:
            return m3u8_url

        # master 清单 → 逐段解析
        lines = [l.strip() for l in txt.splitlines()]
        variants = []
        i = 0
        while i < len(lines):
            line = lines[i]
            if line.startswith("#EXT-X-STREAM-INF:"):
                attrs = line[len("#EXT-X-STREAM-INF:"):]
                j = i + 1
                uri = ""
                while j < len(lines):
                    nxt = lines[j]
                    if not nxt:
                        j += 1
                        continue
                    if nxt.startswith("#"):
                        j += 1
                        continue
                    uri = nxt
                    break
                if uri:
                    bandwidth = 0
                    resolution = ""
                    m_bw = re.search(r'BANDWIDTH=(\d+)', attrs)
                    if m_bw:
                        bandwidth = int(m_bw.group(1))
                    m_res = re.search(r'RESOLUTION=(\d+x\d+)', attrs)
                    if m_res:
                        resolution = m_res.group(1)
                    variants.append({
                        "uri": uri,
                        "bandwidth": bandwidth,
                        "resolution": resolution,
                    })
                i = j
            else:
                i += 1

        if not variants:
            return m3u8_url

        # 优先含视频（有 RESOLUTION）的变体
        video_variants = [v for v in variants if v["resolution"]]
        pool = video_variants or variants

        # 按 BANDWIDTH 降序，选最大的（如 1080p）
        pool.sort(key=lambda v: v["bandwidth"], reverse=True)
        best_uri = pool[0]["uri"]

        abs_uri = urllib.parse.urljoin(m3u8_url, best_uri)

        # 递归解一层（有些站 master → master）
        if depth < 1:
            return self._resolve_master(abs_uri, depth + 1)
        return abs_uri

    def _pick_best_source(self, items):
        """从候选列表里选最佳播放地址。"""
        candidates = []
        for it in items:
            if isinstance(it, str):
                u = it.strip()
                if u:
                    candidates.append((u, ""))
            elif isinstance(it, dict):
                url = ""
                for k in ("url", "playUrl", "play_url", "src", "file", "videoUrl"):
                    v = it.get(k)
                    if isinstance(v, str) and v.strip():
                        url = v.strip()
                        break
                if url:
                    q = str(it.get("quality") or it.get("label") or it.get("name") or "")
                    candidates.append((url, q))
        if not candidates:
            return ""

        m3 = [c for c in candidates if ".m3u8" in c[0].lower()]
        pool = m3 or candidates

        def q_score(pair):
            q = pair[1].lower()
            score = 0
            if "2160" in q or "4k" in q:
                score += 4000
            if "1080" in q:
                score += 3000
            if "720" in q:
                score += 2000
            if "480" in q:
                score += 1000
            return score

        pool.sort(key=q_score, reverse=True)
        return pool[0][0] if pool else ""

    @staticmethod
    def _extract_play_hint_from_detail(data):
        """从 film detail 的 data 里找播放地址线索。"""
        if not isinstance(data, dict):
            return ""
        for key in ("playUrl", "play_url", "videoUrl", "video_url", "url", "src", "file"):
            v = data.get(key)
            if isinstance(v, str) and v.strip().startswith(("http", "/")):
                return v.strip()
        for key in ("episodes", "episodeList", "playList", "sources", "urls"):
            eps = data.get(key)
            if isinstance(eps, list) and eps:
                first = eps[0]
                if isinstance(first, str) and first.strip().startswith(("http", "/")):
                    return first.strip()
                if isinstance(first, dict):
                    for k in ("url", "playUrl", "play_url", "src", "file"):
                        v = first.get(k)
                        if isinstance(v, str) and v.strip().startswith(("http", "/")):
                            return v.strip()
        return ""

    def _call_play_api(self, film_id, ep_num, source):
        """调 play API，返回 {url, need_relogin}。"""
        payload = {"episode": ep_num}
        if source:
            payload["source"] = source

        res = self._fetch("/api/v1/films/%s/play" % film_id, data=payload)

        if res.get("code") in (401, 403):
            return {"url": "", "need_relogin": True}

        if res.get("code") != 200 or not res.get("text"):
            return {"url": "", "need_relogin": False}

        try:
            j_obj = json.loads(res.get("text"))
        except Exception:
            return {"url": "", "need_relogin": False}

        data = j_obj.get("data")

        if isinstance(data, str):
            u = data.strip()
            if u.startswith(("http", "/")):
                return {"url": u, "need_relogin": False}
            return {"url": "", "need_relogin": False}

        if isinstance(data, dict):
            for key in ("playUrl", "play_url", "videoUrl", "video_url", "url", "src", "file"):
                v = data.get(key)
                if isinstance(v, str) and v.strip().startswith(("http", "/")):
                    return {"url": v.strip(), "need_relogin": False}
            for key in ("sources", "urls", "playSources", "playUrls", "lines"):
                v = data.get(key)
                if isinstance(v, list) and v:
                    best = self._pick_best_source(v)
                    if best:
                        return {"url": best, "need_relogin": False}

        return {"url": "", "need_relogin": False}

    def _force_relogin(self):
        """账号失效：清缓存 + 清 cookie + 重新注册/登录。"""
        try:
            self.delCache(CACHE_ACCOUNT_KEY)
        except Exception:
            pass
        try:
            self.cj.clear()
        except Exception:
            pass
        return self._ensure_login()

    # ══════════════════════════════════════════════════════════
    #  playerContent：拿到直链即 parse=0 自动播放，m3u8 master 深度解包
    # ══════════════════════════════════════════════════════════
    def playerContent(self, flag, id, vipFlags):
        raw_val = str(id).strip()
        if not raw_val:
            return {"parse": 1, "playUrl": "", "url": "",
                    "header": self._default_header()}

        # ── 1. 已是直链 ──
        low = raw_val.lower()
        if any(x in low for x in (".m3u8", ".mp4", ".ts")):
            url = self._abs_url(raw_val)
            if ".m3u8" in url:
                url = self._resolve_master(url)   # 解包 master，避免有声无画
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": self._default_header()}

        # ── 2. 解析 (film_id, ep) ──
        film_id, ep_num = self._parse_play_id(raw_val)
        if not film_id:
            return {"parse": 1, "playUrl": "", "url": raw_val,
                    "header": self._default_header(raw_val)}

        # ── 3. detail 缓存里有线索优先用 ──
        play_url = self._film_meta_cache.get(str(film_id), "")

        # ── 4. 尝试多种 source ──
        if not play_url:
            tried_relogin = False
            for src in ("direct", "hls", "m3u8", ""):
                r = self._call_play_api(film_id, ep_num, src)
                if r.get("need_relogin"):
                    if tried_relogin:
                        break
                    tried_relogin = True
                    if self._force_relogin():
                        r = self._call_play_api(film_id, ep_num, src)
                if r.get("url"):
                    play_url = r["url"]
                    break

        # ── 5. 兜底拉 detail ──
        if not play_url:
            d_res = self._fetch("/api/v1/films/%s" % film_id)
            if d_res.get("code") == 200 and d_res.get("text"):
                try:
                    d_obj = json.loads(d_res.get("text"))
                    hint = self._extract_play_hint_from_detail(d_obj.get("data", {}))
                    if hint:
                        play_url = hint
                except Exception:
                    pass

        # ── 6. 规范化 + m3u8 master 深度解包 ──
        if play_url:
            play_url = self._abs_url(play_url)

            if ".m3u8" in play_url:
                play_url = self._resolve_master(play_url)

            if any(x in play_url.lower() for x in (".m3u8", ".mp4", ".ts")):
                return {"parse": 0, "playUrl": "", "url": play_url,
                        "header": self._default_header()}
            else:
                return {"parse": 1, "playUrl": "", "url": play_url,
                        "header": self._default_header(play_url)}

        # ── 7. 全失败：嗅探详情页 ──
        sniff_url = "%s/films/%s" % (self.siteUrl, film_id)
        return {"parse": 1, "playUrl": "", "url": sniff_url,
                "header": self._default_header(sniff_url)}

    def searchContent(self, key, quick, pg="1"):
        page = int(pg) if pg else 1
        page_size = 20
        encoded_kw = quote(str(key).strip())
        api_path = "/api/v1/films?keyword=%s&page=%d&pageSize=%d" % (
            encoded_kw, page, page_size)

        res = self._fetch(api_path)
        vod_list = []
        total = 0
        page_count = 1

        if res.get("code") == 200 and res.get("text"):
            try:
                j_obj = json.loads(res.get("text"))
                data = j_obj.get("data", {})
                if isinstance(data, dict):
                    items = data.get("list", [])
                    total = data.get("total", len(items))
                    page_count = data.get("totalPages", 1)
                elif isinstance(data, list):
                    items = data
                    total = len(items)
                else:
                    items = []

                for item in items:
                    fid = item.get("id")
                    if fid:
                        cat_info = item.get("category", {})
                        cat_name = cat_info.get("name", "") if isinstance(cat_info, dict) else ""
                        vod_list.append({
                            "vod_id": str(fid),
                            "vod_name": item.get("title", ""),
                            "vod_pic": item.get("cover_url", ""),
                            "vod_remarks": format_remarks(SITE_NAME, cat_name or "匹配"),
                            "style": {"type": "rect", "ratio": 1.78},
                        })
            except Exception:
                pass

        if page_count < 1:
            page_count = 1

        return {
            "page": page, "pagecount": page_count,
            "limit": page_size, "total": total,
            "list": vod_list,
        }

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self):
        return ""

    def localProxy(self, params):
        return [404, "text/plain; charset=utf-8", "Proxy not configured"]