#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 香女园 - TVBox 爬虫（性能版 v3：命中率 + 海报提速）

import re
import json
import base64
import time
import html as html_lib
import urllib.request
import urllib.parse
import urllib.error
import gzip
import zlib
import ssl

try:
    from base.spider import Spider as SpiderBase
except ImportError:
    class SpiderBase(object):
        pass


# ---------- 模块级正则/常量（编译一次，全程复用） ----------
_A_TAG_RE = re.compile(r'<a\b[^>]*>.*?</a>', re.I | re.S)
_PIC_BAD_RE = re.compile(
    r'(?:^data:|\.svg(?:$|\?)|loading\.(?:gif|png|jpe?g)|'
    r'placeholder|spacer|transparent|grey\.gif|blank\.gif|'
    r'/template/|/static/img/|/static/image/|/public/static/|'
    r'nopic|no[-_]?image|no[-_]?pic|default[-_]?(?:img|pic)|'
    r'1px\.|pixel\.gif|empty\.gif)',
    re.I
)
_VOD_LINK_GOOD = (
    '/vod/play/', '/vod/detail/', '/vod/info/',
    '/vodplay/', '/voddetail/', '/vodinfo/',
    '/content/', '/detail/id/', '/play/id/', '/info/id/',
)
_VOD_LINK_BAD = ('/vod/type/', '/vod/show/', '/vod/search', '/vod/top', '/vod/map')


class Spider(SpiderBase):
    def __init__(self):
        super(Spider, self).__init__()
        self.siteUrl = "https://ikt.xny6.makeup"
        self.entryPrefix = "/cn/home/web/index.php"
        self._ua = ("Mozilla/5.0 (Linux; Android 12; Pixel 6) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/126.0.6478.134 Mobile Safari/537.36")

        self.classes = [
            {"type_name": "亚洲情色", "type_id": "20"},
            {"type_name": "强奸乱伦", "type_id": "21"},
            {"type_name": "偷拍自拍", "type_id": "22"},
            {"type_name": "风骚寡妇", "type_id": "23"},
            {"type_name": "制服师生", "type_id": "24"},
            {"type_name": "欧美性爱", "type_id": "25"},
            {"type_name": "JAV高清", "type_id": "26"},
            {"type_name": "VR虚拟", "type_id": "27"},
            {"type_name": "无码视频", "type_id": "28"},
            {"type_name": "有码视频", "type_id": "29"},
            {"type_name": "国产视频", "type_id": "30"},
            {"type_name": "女同", "type_id": "31"},
            {"type_name": "动漫", "type_id": "32"},
            {"type_name": "三级伦理", "type_id": "33"},
        ]

        self.ssl_context = ssl.create_default_context()
        self.ssl_context.check_hostname = False
        self.ssl_context.verify_mode = ssl.CERT_NONE
        try:
            self.ssl_context.set_ciphers("DEFAULT:@SECLEVEL=1")
        except Exception:
            pass

        # 短生命周期内存缓存（60 秒），减少重复请求
        self._cache = {}
        self._cache_ttl = 60

    def init(self, extend=""):
        return True

    def _cache_get(self, key):
        item = self._cache.get(key)
        if item and time.time() - item[0] < self._cache_ttl:
            return item[1]
        return None

    def _cache_set(self, key, text):
        if len(self._cache) > 40:
            now = time.time()
            self._cache = {k: v for k, v in self._cache.items() if now - v[0] < self._cache_ttl}
        self._cache[key] = (time.time(), text)

    # ---------- HTTP ----------
    def _http_get(self, url, headers=None, timeout=12, use_cache=False):
        if not url:
            return {"code": 0, "text": "", "err": "URL 为空"}
        if url.startswith("/"):
            url = self.siteUrl.rstrip("/") + url

        if use_cache:
            cached = self._cache_get(url)
            if cached is not None:
                return {"code": 200, "text": cached, "err": ""}

        req_headers = {
            "User-Agent": self._ua,
            "Referer": self.siteUrl + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Connection": "close"
        }
        if headers:
            req_headers.update(headers)

        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=timeout, context=self.ssl_context) as resp:
                code = resp.getcode()
                raw = resp.read()
                resp_headers = dict(resp.headers)
                if raw.startswith(b"\x1f\x8b"):
                    raw = gzip.decompress(raw)
                elif resp_headers.get("Content-Encoding") == "deflate":
                    try:
                        raw = zlib.decompress(raw)
                    except Exception:
                        raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                text = None
                for enc in ("utf-8", "gbk", "gb2312", "latin1"):
                    try:
                        text = raw.decode(enc)
                        break
                    except Exception:
                        continue
                if text is None:
                    text = raw.decode("utf-8", errors="replace")
                if use_cache and text:
                    self._cache_set(url, text)
                return {"code": code, "text": text, "err": ""}
        except urllib.error.HTTPError as e:
            return {"code": e.code, "text": "", "err": "HTTPError: %s" % str(e)}
        except Exception as e:
            return {"code": -1, "text": "", "err": "%s: %s" % (e.__class__.__name__, str(e))}

    def _http_post(self, url, data, headers=None, timeout=12):
        if not url:
            return {"code": 0, "text": "", "err": "URL 为空"}
        if url.startswith("/"):
            url = self.siteUrl.rstrip("/") + url

        body = urllib.parse.urlencode(data).encode("utf-8")
        req_headers = {
            "User-Agent": self._ua,
            "Referer": self.siteUrl + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Content-Type": "application/x-www-form-urlencoded",
            "Connection": "close"
        }
        if headers:
            req_headers.update(headers)

        try:
            req = urllib.request.Request(url, data=body, headers=req_headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout, context=self.ssl_context) as resp:
                code = resp.getcode()
                raw = resp.read()
                if raw.startswith(b"\x1f\x8b"):
                    raw = gzip.decompress(raw)
                text = None
                for enc in ("utf-8", "gbk", "gb2312", "latin1"):
                    try:
                        text = raw.decode(enc)
                        break
                    except Exception:
                        continue
                if text is None:
                    text = raw.decode("utf-8", errors="replace")
                return {"code": code, "text": text, "err": ""}
        except urllib.error.HTTPError as e:
            return {"code": e.code, "text": "", "err": "HTTPError: %s" % str(e)}
        except Exception as e:
            return {"code": -1, "text": "", "err": "%s: %s" % (e.__class__.__name__, str(e))}

    # ---------- URL/图片规范化 ----------
    def _normalize_pic(self, pic):
        """把海报地址整理成 TVBox 能立刻加载的形态：
        - 去空白、HTML 实体
        - 补全协议/域名
        - 过滤明显占位图
        """
        if not pic:
            return ""
        pic = html_lib.unescape(str(pic)).strip()
        if not pic:
            return ""
        # 去掉外层多余引号
        if (pic[0] == pic[-1]) and pic[0] in "\"'":
            pic = pic[1:-1].strip()
        if not pic:
            return ""
        low = pic.lower()
        if low.startswith(("data:", "javascript:", "mailto:")):
            return ""
        if _PIC_BAD_RE.search(pic):
            return ""
        # 补协议
        if pic.startswith("//"):
            return "https:" + pic
        if pic.startswith("http://") or pic.startswith("https://"):
            return pic
        # 相对路径
        if pic.startswith("/"):
            return self.siteUrl.rstrip("/") + pic
        return self.siteUrl.rstrip("/") + "/" + pic.lstrip("/")

    def _normalize_link(self, href):
        if not href:
            return ""
        href = html_lib.unescape(href).strip()
        if not href:
            return ""
        if href.startswith("//"):
            return "https:" + href
        if href.startswith(("http://", "https://")):
            return href
        if href.startswith("/"):
            return self.siteUrl.rstrip("/") + href
        return self.siteUrl.rstrip("/") + "/" + href.lstrip("/")

    # ---------- 详情链接识别 ----------
    def _is_vod_link(self, href):
        if not href:
            return False
        href = href.strip()
        if not href or href.startswith(("#", "javascript:", "mailto:")):
            return False
        low = href.lower()
        if any(b in low for b in _VOD_LINK_BAD):
            return False
        if not re.search(r'\d', href):
            return False
        if any(g in low for g in _VOD_LINK_GOOD):
            return True
        # 兜底：包含 /vod/ 且带数字 ID
        if '/vod/' in low and re.search(r'/(?:id/)?\d+', low):
            return True
        return False

    def _extract_vid_key(self, href):
        m = re.search(r'/id/(\d+)', href)
        if m:
            return m.group(1)
        m = re.search(r'/(\d+)(?:-\d+-\d+)?\.html', href)
        if m:
            return m.group(1)
        return href

    # ---------- 图片抽取 ----------
    def _extract_pic(self, block):
        """按懒加载属性优先级抽取封面；跳过占位图。"""
        for attr in ("data-original", "data-src", "data-lazy-src", "data-lazy",
                     "data-echo", "data-url", "data-actualsrc", "src"):
            # 保证是独立属性名（避免 data-src 中的 src）
            pattern = r'(?:^|\s)%s=["\']([^"\']+)["\']' % re.escape(attr)
            for m in re.finditer(pattern, block, re.I):
                val = m.group(1).strip()
                if not val:
                    continue
                if _PIC_BAD_RE.search(val):
                    continue
                fixed = self._normalize_pic(val)
                if fixed:
                    return fixed
        return ""

    # ---------- 单个块解析 ----------
    def _parse_block(self, block, items, seen):
        href = ""
        for m in _A_TAG_RE.finditer(block) if block.startswith('<a') else re.finditer(r'<a\b[^>]*href=["\']([^"\']+)["\']', block, re.I):
            # 简化写法：优先取第一个 href
            pass
        # 用更稳妥的方式：从整个 block 中找所有 a 标签的 href
        for m in re.finditer(r'<a\b[^>]*href=["\']([^"\']+)["\']', block, re.I):
            cand = m.group(1).strip()
            if self._is_vod_link(cand):
                href = cand
                break
        if not href:
            return

        key = self._extract_vid_key(href)
        if key in seen:
            return
        seen.add(key)

        # 标题：alt > span > h1-h6 > title 属性 > a 文本
        title = ""
        for pat in (r'<img[^>]+alt=["\']([^"\']+)["\']',
                    r'<span[^>]*>([^<]+)</span>',
                    r'<h[1-6][^>]*>([^<]+)</h[1-6]>',
                    r'title=["\']([^"\']+)["\']'):
            m = re.search(pat, block)
            if m:
                t = html_lib.unescape(m.group(1)).strip()
                if t and len(t) < 200:
                    title = t
                    break
        if not title:
            m = re.search(r'<a\b[^>]*>([^<]+)</a>', block)
            if m:
                title = html_lib.unescape(m.group(1)).strip()
        if not title:
            return

        pic = self._extract_pic(block)

        date = ""
        m = re.search(r'<div[^>]*class="[^"]*actress[^"]*"[^>]*>([^<]+)</div>', block)
        if m:
            date = m.group(1).strip()

        items.append({
            "raw_path": self._normalize_link(href),
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": date or "高清"
        })

    # ---------- 列表解析（多容器 + 去重） ----------
    def _parse_items(self, html):
        items = []
        seen = set()
        if not html:
            return items

        # 1) article
        for block in re.findall(r'<article[^>]*>([\s\S]*?)</article>', html, re.I):
            self._parse_block(block, items, seen)

        # 2) li（article 命中不理想时使用；有去重不怕重复）
        if len(items) < 5:
            for block in re.findall(r'<li[^>]*>([\s\S]*?)</li>', html, re.I):
                self._parse_block(block, items, seen)

        # 3) 常见 div 容器
        if len(items) < 5:
            for block in re.findall(
                r'<div[^>]+class="[^"]*(?:item|module-item|public-list-box|vod-item|movie-item|list-item)[^"]*"[^>]*>([\s\S]*?)</div>',
                html, re.I
            ):
                self._parse_block(block, items, seen)

        # 4) 兜底：全页 a 标签扫描
        if len(items) < 5:
            for m in _A_TAG_RE.finditer(html):
                self._parse_block(m.group(0), items, seen)

        return items

    # ---------- 分页解析 ----------
    def _parse_pagecount(self, html, pg):
        pagecount = int(pg) if str(pg).isdigit() else 1
        if not html:
            return pagecount
        nums = re.findall(r'/page/(\d+)\.html', html)
        if nums:
            try:
                pagecount = max(int(n) for n in nums)
            except Exception:
                pass
        if 'title="下一页"' not in html and 'rel="next"' not in html and '>下一页<' not in html:
            pagecount = int(pg) if str(pg).isdigit() else 1
        return pagecount

    def _parse_search_pagecount(self, html, pg):
        if not html:
            return 1
        try:
            cur = int(pg)
        except Exception:
            cur = 1
        nums = [cur, 1]
        for pat in (r'/page/(\d+)\.html', r'[?&]page=(\d+)', r'共\s*(\d+)\s*页'):
            for m in re.finditer(pat, html):
                try:
                    v = int(m.group(1))
                    if 1 < v <= 1000:
                        nums.append(v)
                except Exception:
                    pass
        return max(nums)

    @staticmethod
    def _make_vod_id(raw_path):
        return "v_" + base64.urlsafe_b64encode(raw_path.encode("utf-8")).decode("utf-8").rstrip("=")

    def _to_vod_list(self, items):
        return [{
            "vod_id": self._make_vod_id(it["raw_path"]),
            "vod_name": it["vod_name"],
            "vod_pic": it["vod_pic"],
            "vod_remarks": it["vod_remarks"]
        } for it in items]

    # ---------- 详情字段解析 ----------
    def _parse_detail_fields(self, html):
        fields = {
            "vod_actor": "", "vod_director": "", "vod_content": "",
            "vod_area": "", "vod_year": "", "vod_lang": "", "type_name": "",
        }
        if not html:
            return fields

        def grab(*keys):
            for k in keys:
                pat = r'(?:%s)\s*[:：]\s*([^<\n\r]{1,200})' % "|".join(keys)
                m = re.search(pat, html)
                if m:
                    v = re.sub(r'\s+', ' ', m.group(1)).strip()
                    if v:
                        return v
            return ""

        fields["vod_actor"] = grab("主演", "演员")
        fields["vod_director"] = grab("导演", "監督")
        fields["type_name"] = grab("类型", "分類")
        fields["vod_area"] = grab("地区", "國家")
        fields["vod_year"] = grab("年份")
        fields["vod_lang"] = grab("语言", "語言")
        content = grab("简介", "剧情", "内容")
        if not content:
            cm = re.search(r'<div[^>]*class="[^"]*(?:detail-content|video-content|vod_content|content)[^"]*"[^>]*>(.*?)</div>', html, re.S)
            if cm:
                content = re.sub(r'<[^>]+>', '', cm.group(1)).strip()
        fields["vod_content"] = content
        return fields

    # ---------- 1. 首页 ----------
    def homeContent(self, *args, **kwargs):
        return {"class": self.classes}

    # ---------- 2. 分类 ----------
    def categoryContent(self, tid, pg="1", *args, **kwargs):
        tid = str(tid)
        try:
            pg_int = int(str(pg))
        except Exception:
            pg_int = 1

        if pg_int == 1:
            path = "%s/vod/type/id/%s.html" % (self.entryPrefix, tid)
        else:
            path = "%s/vod/type/id/%s/page/%s.html" % (self.entryPrefix, tid, pg_int)

        res = self._http_get(path, timeout=10, use_cache=True)
        html = res.get("text", "")
        items = self._parse_items(html)
        pagecount = self._parse_pagecount(html, pg_int)

        return {
            "page": pg_int,
            "pagecount": pagecount,
            "limit": len(items) if items else 30,
            "total": pagecount * 30,
            "list": self._to_vod_list(items)
        }

    # ---------- 3. 详情 ----------
    def detailContent(self, ids):
        raw_id = ids[0] if isinstance(ids, (list, tuple)) else str(ids)
        raw_id = str(raw_id).strip()

        play_path = ""
        if raw_id.startswith("v_"):
            b64_str = raw_id[2:]
            pad = len(b64_str) % 4
            if pad:
                b64_str += "=" * (4 - pad)
            try:
                play_path = base64.urlsafe_b64decode(b64_str.encode("utf-8")).decode("utf-8")
            except Exception:
                play_path = raw_id
        else:
            play_path = raw_id

        if not play_path:
            return {"list": []}

        res = self._http_get(play_path, timeout=10, use_cache=True)
        html = res.get("text", "")

        fields = self._parse_detail_fields(html)

        title = ""
        h1 = re.search(r'<h1[^>]*>([^<]+)</h1>', html)
        if h1:
            title = h1.group(1).strip()
        if not title:
            t = re.search(r'<title>([^<]+)</title>', html)
            if t:
                title = re.sub(r'(-|\||_).*$', '', t.group(1)).strip()
        if not title:
            title = "精彩视频"

        raw_url = ""
        encrypt_flag = "0"

        p_match = re.search(
            r'(?:player_data|player_aaaa|mac_player_data)[\s\S]*?["\']url["\']\s*:\s*["\']([^"\']+)["\']',
            html
        )
        if p_match:
            raw_url = p_match.group(1).strip()
            enc_match = re.search(
                r'(?:player_data|player_aaaa|mac_player_data)[\s\S]*?["\']encrypt["\']\s*:\s*(\d+)',
                html
            )
            if enc_match:
                encrypt_flag = enc_match.group(1).strip()

        if not raw_url:
            v_tag = re.search(r'<video[^>]+src=["\']([^"\']+)["\']', html, re.I)
            if v_tag:
                raw_url = v_tag.group(1).strip()

        if not raw_url:
            m3u8_m = re.search(r'["\'](https?://[^"\']+\.m3u8[^"\']*)["\']', html, re.I)
            if m3u8_m:
                raw_url = m3u8_m.group(1).strip()
            else:
                mp4_m = re.search(r'["\'](https?://[^"\']+\.mp4[^"\']*)["\']', html, re.I)
                if mp4_m:
                    raw_url = mp4_m.group(1).strip()

        decrypted_url = ""
        if raw_url:
            if encrypt_flag == "0":
                decrypted_url = raw_url
            elif encrypt_flag == "1":
                decrypted_url = urllib.parse.unquote(raw_url)
            elif encrypt_flag == "2":
                try:
                    decrypted_url = urllib.parse.unquote(
                        base64.b64decode(raw_url.encode("utf-8")).decode("utf-8")
                    )
                except Exception:
                    decrypted_url = raw_url

        if decrypted_url:
            decrypted_url = decrypted_url.replace(r"\/", "/")

        play_target = decrypted_url if decrypted_url.startswith("http") else play_path

        return {
            "list": [{
                "vod_id": raw_id,
                "vod_name": title,
                "vod_pic": "",
                "vod_actor": fields["vod_actor"],
                "vod_director": fields["vod_director"],
                "vod_area": fields["vod_area"],
                "vod_year": fields["vod_year"],
                "vod_lang": fields["vod_lang"],
                "vod_remarks": fields["type_name"] or "高清直链",
                "vod_content": fields["vod_content"],
                "vod_play_from": "香女园",
                "vod_play_url": "正片$%s" % play_target
            }]
        }

    # ---------- 4. 播放 ----------
    def playerContent(self, flag, id, vipFlags=None):
        url = str(id).strip()
        return {
            "parse": 0,
            "playUrl": "",
            "url": url,
            "header": json.dumps({
                "User-Agent": self._ua,
                "Referer": self.siteUrl + "/"
            })
        }

    # ---------- Ajax 搜索 ----------
    def _try_ajax_search(self, keyword, timeout):
        kw = urllib.parse.quote(keyword, safe='')
        urls = [
            "%s/ajax/suggest?mid=1&wd=%s&limit=20" % (self.entryPrefix, kw),
            "%s/ajax/suggest?wd=%s&limit=20" % (self.entryPrefix, kw),
            "%s/ajax/data?mid=1&wd=%s&limit=20" % (self.entryPrefix, kw),
        ]
        for url in urls:
            res = self._http_get(url, timeout=timeout)
            text = (res.get("text") or "").strip()
            if not text or text[0] not in "{[":
                continue
            try:
                data = json.loads(text)
            except Exception:
                continue
            items = data if isinstance(data, list) else (
                data.get("list") or data.get("data") or []
            )
            if not isinstance(items, list):
                continue
            out = []
            seen = set()
            for it in items:
                if not isinstance(it, dict):
                    continue
                rid = str(it.get("vod_id") or it.get("id") or "").strip()
                name = (it.get("vod_name") or it.get("name") or "").strip()
                if not rid or not name or rid in seen:
                    continue
                seen.add(rid)
                pic = self._normalize_pic(it.get("vod_pic") or it.get("pic") or "")
                # 拼一条合理的详情页路径，供 detailContent 复用
                href = "%s/vod/detail/id/%s.html" % (self.entryPrefix, rid)
                out.append({
                    "vod_id": self._make_vod_id(self._normalize_link(href)),
                    "vod_name": html_lib.unescape(name),
                    "vod_pic": pic,
                    "vod_remarks": ""
                })
            if out:
                return out
        return []

    # ---------- 5. 搜索（多路由 + Ajax + 兜底） ----------
    def searchContent(self, key, quick=False, pg="1"):
        kw = (key or "").strip()
        try:
            pg_int = int(pg)
        except Exception:
            pg_int = 1
        if pg_int < 1:
            pg_int = 1
        if not kw:
            return {"list": [], "page": pg_int, "pagecount": 1, "limit": 0, "total": 0}

        kw_q = urllib.parse.quote(kw, safe='')
        timeout = 6 if quick else 10

        # 1) Ajax suggest（最快，命中即返回）
        vods = self._try_ajax_search(kw, timeout)
        if vods:
            return {"list": vods, "page": 1, "pagecount": 1,
                    "limit": len(vods), "total": 0}

        # 2) HTML 多路由 + GET/POST 组合
        candidates = [
            ("GET",  "%s/vod/search.html?wd=%s&page=%d" % (self.entryPrefix, kw_q, pg_int), None),
            ("GET",  "%s/vod/search/page/%d/wd/%s.html" % (self.entryPrefix, pg_int, kw_q), None),
            ("GET",  "%s/vod/search.html?searchword=%s&page=%d" % (self.entryPrefix, kw_q, pg_int), None),
            ("GET",  "%s/vod/search.html?wd=%s" % (self.entryPrefix, kw_q), None),
            ("POST", "%s/vod/search.html" % self.entryPrefix, {"wd": kw, "page": pg_int}),
            ("POST", "%s/vod/search.html" % self.entryPrefix, {"wd": kw}),
            ("POST", "%s/vod/search.html" % self.entryPrefix, {"searchword": kw}),
            ("POST", "%s/vod/search.html" % self.entryPrefix, {"key": kw}),
        ]
        for method, url, data in candidates:
            try:
                if method == "GET":
                    res = self._http_get(url, timeout=timeout)
                else:
                    res = self._http_post(url, data, timeout=timeout)
            except Exception:
                continue
            html = (res.get("text") or "")
            if not html:
                continue
            if re.search(r'(没有找到|暂无相关|无结果|未找到|搜索内容为空|nothing found|nothing here)', html, re.I):
                continue
            items = self._parse_items(html)
            if items:
                return {
                    "list": self._to_vod_list(items),
                    "page": pg_int,
                    "pagecount": self._parse_search_pagecount(html, pg_int),
                    "limit": len(items),
                    "total": 0
                }

        # 3) 兜底：从热门分类页筛选
        for tid in ("20", "22", "30"):
            try:
                res = self._http_get(
                    "%s/vod/type/id/%s.html" % (self.entryPrefix, tid),
                    timeout=timeout, use_cache=True
                )
            except Exception:
                continue
            html = res.get("text") or ""
            items = self._parse_items(html)
            matched = [it for it in items if kw.lower() in (it["vod_name"] or "").lower()]
            if matched:
                return {
                    "list": self._to_vod_list(matched),
                    "page": 1, "pagecount": 1,
                    "limit": len(matched), "total": 0
                }

        return {"list": [], "page": pg_int, "pagecount": 0, "limit": 0, "total": 0}

    def destroy(self):
        self._cache.clear()
        pass