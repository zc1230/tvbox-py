#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 青禾视界 - 修复版 v3
# 修复：搜索多路由、分页解析、列表兜底、请求超时

import sys
import os
import re
import json
import base64
import html as html_lib
import urllib.request
import urllib.parse
import urllib.error
import http.cookiejar
import gzip
import zlib
import ssl

try:
    from base.spider import Spider as SpiderBase
except ImportError:
    class SpiderBase(object):
        pass


class Spider(SpiderBase):
    def __init__(self):
        super(Spider, self).__init__()
        self.siteUrl = "https://msdtcd6h.student29.xyz"
        self._ua = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"

        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE
        try:
            self.ctx.set_ciphers('DEFAULT@SECLEVEL=1')
        except Exception:
            pass

        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj),
            urllib.request.HTTPSHandler(context=self.ctx)
        )

        self.classList = [
            {"type_id": "55",  "type_name": "偷拍自拍"},
            {"type_id": "63",  "type_name": "国产制作"},
            {"type_id": "58",  "type_name": "乱伦三观"},
            {"type_id": "60",  "type_name": "嫖妓过程"},
            {"type_id": "57",  "type_name": "淫乱学妹"},
            {"type_id": "65",  "type_name": "黑料打烊"},
            {"type_id": "61",  "type_name": "主播网红"},
            {"type_id": "80",  "type_name": "高清无码"},
            {"type_id": "81",  "type_name": "中文字幕"},
            {"type_id": "20",  "type_name": "媚黑母狗"},
            {"type_id": "25",  "type_name": "3D动漫"},
            {"type_id": "26",  "type_name": "剧情故事"},
            {"type_id": "105", "type_name": "麻豆视频"},
            {"type_id": "106", "type_name": "91制片厂"},
            {"type_id": "107", "type_name": "天美传媒"},
            {"type_id": "108", "type_name": "蜜桃传媒"},
            {"type_id": "110", "type_name": "星空传媒"},
            {"type_id": "111", "type_name": "精东影业"},
            {"type_id": "112", "type_name": "乐播传媒"},
            {"type_id": "113", "type_name": "兔子先生"},
            {"type_id": "92",  "type_name": "国产精品"},
            {"type_id": "93",  "type_name": "华语AV"},
            {"type_id": "94",  "type_name": "黑料吃瓜"},
            {"type_id": "95",  "type_name": "欧美精品"},
            {"type_id": "96",  "type_name": "动漫禁漫"},
            {"type_id": "97",  "type_name": "学生合集"},
            {"type_id": "98",  "type_name": "乱伦精品"},
            {"type_id": "99",  "type_name": "探花约炮"},
            {"type_id": "100", "type_name": "日本无码"},
            {"type_id": "101", "type_name": "日本有码"},
            {"type_id": "102", "type_name": "主播网红"},
            {"type_id": "103", "type_name": "日本素人"}
        ]
        self.filters = {}

    def init(self, extend=""):
        return True

    def isVideoFormat(self, url):
        low = (url or "").lower()
        return any(k in low for k in (".m3u8", ".mp4", ".flv", ".mkv", ".avi", ".ts"))

    def manualVideoCheck(self):
        return False

    # ============ 请求 ============
    def _fetch(self, target_url, referer="", timeout=15):
        if not target_url:
            return {"code": 0, "text": "", "err": "URL 为空"}
        if target_url.startswith("/"):
            target_url = self.siteUrl + target_url

        headers = {
            "User-Agent": self._ua,
            "Referer": referer if referer else (self.siteUrl + "/"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Connection": "close"
        }

        try:
            req = urllib.request.Request(target_url, headers=headers)
            with self.opener.open(req, timeout=timeout) as resp:
                code = resp.getcode()
                raw = resp.read()
                if raw.startswith(b"\x1f\x8b"):
                    raw = gzip.decompress(raw)
                elif getattr(resp, "headers", {}).get("Content-Encoding") == "deflate":
                    try:
                        raw = zlib.decompress(raw)
                    except Exception:
                        raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                try:
                    text = raw.decode("utf-8")
                except Exception:
                    text = raw.decode("latin1", errors="ignore")
                return {"code": code, "text": text, "err": ""}
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                raw_err = e.read()
                if raw_err.startswith(b"\x1f\x8b"):
                    raw_err = gzip.decompress(raw_err)
                err_body = raw_err.decode("utf-8", errors="ignore")
            except Exception:
                pass
            return {"code": e.code, "text": err_body, "err": "HTTPError: %s" % str(e)}
        except Exception as e:
            return {"code": -1, "text": "", "err": "Exception: %s" % str(e)}

    def _unesc(self, s):
        try:
            return html_lib.unescape(s or "").strip()
        except Exception:
            return (s or "").strip()

    def _fix_url(self, u):
        if not u:
            return ""
        if u.startswith("http"):
            return u
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return self.siteUrl + u
        return u

    def _encode_id(self, raw_id):
        safe_str = base64.urlsafe_b64encode(str(raw_id).encode("utf-8")).decode("utf-8").rstrip("=")
        return "v_" + safe_str

    def _decode_id(self, safe_id):
        if not str(safe_id).startswith("v_"):
            return str(safe_id)
        b64_str = str(safe_id)[2:]
        pad = len(b64_str) % 4
        if pad:
            b64_str += "=" * (4 - pad)
        try:
            return base64.urlsafe_b64decode(b64_str.encode("utf-8")).decode("utf-8")
        except Exception:
            return str(safe_id)

    # ============ 播放链接提取 ============
    def _extract_m3u8_from_play_html(self, html):
        m = re.search(r'(?:player_aaaa|player_data)\s*=\s*(\{[\s\S]+?\})\s*;?\s*</script>', html, re.I)
        if not m:
            m = re.search(r'(?:player_aaaa|player_data)\s*=\s*(\{[^\n<]*\})', html, re.I)
        if m:
            try:
                player_data = json.loads(m.group(1))
                video_url = player_data.get("url", "")
                enc = player_data.get("encrypt", 0)
                if enc == 1 and video_url:
                    video_url = urllib.parse.unquote(video_url)
                elif enc == 2 and video_url:
                    try:
                        video_url = urllib.parse.unquote(base64.b64decode(video_url).decode("utf-8", errors="ignore"))
                    except Exception:
                        pass
                video_url = video_url.replace(r"\/", "/")
                if video_url:
                    return video_url
            except Exception as e:
                print(f"[播放解析] player_data 解析失败: {e}")

        m_json = re.search(r'["\']url["\']\s*:\s*["\'](https?://[^"\']+\.m3u8[^"\']*)["\']', html, re.I)
        if m_json:
            return m_json.group(1).replace(r"\/", "/")

        m_direct = re.search(r'(https?:\\?/\\?/[^\s"\'<>]+\.m3u8[^\s"\'<>]*)', html, re.I)
        if m_direct:
            return m_direct.group(1).replace(r"\/", "/")

        iframe = re.search(r'<iframe[^>]+src=["\']([^"\']+)["\']', html, re.I)
        if iframe:
            src = iframe.group(1)
            if src.startswith("http"):
                return src

        return ""

    # ============ 列表解析（增强兜底） ============
    def _extract_pic(self, block):
        m_img = re.search(r'<img[^>]+>', block, re.I)
        if not m_img:
            return ""
        img_tag = m_img.group(0)
        for attr in ("data-src", "data-original", "src"):
            m_attr = re.search(r'%s=["\']([^"\']+)["\']' % attr, img_tag, re.I)
            if not m_attr:
                continue
            val = m_attr.group(1)
            if not val or "loading" in val or "template/" in val or val.startswith("data:"):
                continue
            return val
        return ""

    def _extract_title(self, block, anchor_html="", inner=""):
        for tag in ("h2", "h3", "h4"):
            m_tag = re.search(r'<%s[^>]*>([\s\S]*?)</%s>' % (tag, tag), block, re.I)
            if m_tag:
                t = re.sub(r'<[^>]+>', '', m_tag.group(1)).strip()
                if t:
                    return t
        if anchor_html:
            m_t = re.search(r'title=["\']([^"\']+)["\']', anchor_html, re.I)
            if m_t:
                return m_t.group(1)
        m_alt = re.search(r'<img[^>]+alt=["\']([^"\']+)["\']', block, re.I)
        if m_alt:
            return m_alt.group(1)
        if inner:
            t = re.sub(r'<[^>]+>', '', inner).strip()
            if t:
                return t
        return ""

    def _parse_list_html(self, html):
        list_data = []
        seen_ids = set()

        li_blocks = re.findall(r'<li[^>]*>([\s\S]*?)</li>', html, re.I)
        for li in li_blocks:
            m_link = re.search(r'<a[^>]+href=["\']([^"\']*/voddetail/(\d+)\.html)["\'][^>]*>([\s\S]*?)</a>', li, re.I)
            if not m_link:
                continue
            href, vod_id, inner = m_link.group(1), m_link.group(2), m_link.group(3)
            if vod_id in seen_ids:
                continue
            title = self._extract_title(li, m_link.group(0), inner)
            pic = self._extract_pic(li)
            clean_title = self._unesc(title)
            if clean_title and vod_id:
                seen_ids.add(vod_id)
                list_data.append({
                    "vod_id": self._encode_id(vod_id),
                    "vod_name": clean_title,
                    "vod_pic": self._fix_url(pic.strip()),
                    "vod_remarks": ""
                })

        # 兜底：直接扫描 a 标签（兼容搜索页 div.item 结构）
        if not list_data:
            for m in re.finditer(
                r'(<a\b[^>]+href=["\'][^"\']*?/voddetail/(\d+)\.html["\'][^>]*>[\s\S]*?</a>)',
                html, re.I
            ):
                full_a, vod_id = m.group(1), m.group(2)
                if vod_id in seen_ids:
                    continue
                title = self._extract_title(full_a, full_a, "")
                pic = self._extract_pic(full_a)
                clean_title = self._unesc(title)
                if clean_title:
                    seen_ids.add(vod_id)
                    list_data.append({
                        "vod_id": self._encode_id(vod_id),
                        "vod_name": clean_title,
                        "vod_pic": self._fix_url(pic.strip()),
                        "vod_remarks": ""
                    })

        return list_data

    def _parse_page_count(self, html):
        pages = re.findall(r'/vodtype/\d+-(\d+)\.html', html)
        last_page = 1
        for p in pages:
            try:
                val = int(p)
                if val > last_page:
                    last_page = val
            except Exception:
                pass
        return last_page

    def _parse_search_page_count(self, html):
        if not html:
            return 1
        last_page = 1
        patterns = [
            r'/vodsearch/[^"\'<>]*?------------(\d+)---/',
            r'/vodsearch/[^"\'<>]*?/page/(\d+)',
            r'/vodsearch/[^"\'<>]*?-(\d+)\.html',
            r'/index\.php/vod/search/page/(\d+)/',
            r'[?&]page=(\d+)',
            r'共\s*(\d+)\s*页',
        ]
        for pat in patterns:
            for m in re.finditer(pat, html):
                try:
                    v = int(m.group(1))
                    if 1 < v <= 5000:
                        last_page = max(last_page, v)
                except Exception:
                    pass
        return last_page

    # ============ Ajax 搜索（MacCMS suggest 接口） ============
    def _try_ajax_search(self, keyword, timeout=8):
        kw = urllib.parse.quote(keyword, safe='')
        ajax_urls = [
            "%s/index.php/ajax/suggest?mid=1&wd=%s&limit=20" % (self.siteUrl, kw),
            "%s/ajax/suggest?mid=1&wd=%s&limit=20" % (self.siteUrl, kw),
        ]
        for url in ajax_urls:
            try:
                res = self._fetch(url, referer=self.siteUrl + "/", timeout=timeout)
            except Exception:
                continue
            text = (res.get("text") or "").strip()
            if not text or text[0] not in "{[":
                continue
            try:
                data = json.loads(text)
            except Exception:
                continue
            items = data if isinstance(data, list) else (data.get("data") or data.get("list") or [])
            if not isinstance(items, list):
                continue
            out = []
            seen = set()
            for it in items:
                if not isinstance(it, dict):
                    continue
                rid = str(it.get("vod_id") or it.get("id") or it.get("vodid") or "").strip()
                if not rid or rid in seen:
                    continue
                seen.add(rid)
                name = self._unesc(it.get("vod_name") or it.get("name") or "")
                pic = self._fix_url(it.get("vod_pic") or it.get("pic") or "")
                if name:
                    out.append({
                        "vod_id": self._encode_id(rid),
                        "vod_name": name,
                        "vod_pic": pic,
                        "vod_remarks": ""
                    })
            if out:
                return out
        return []

    # ============ 首页 ============
    def homeContent(self, *args, **kwargs):
        return {
            "class": self.classList,
            "filters": self.filters
        }

    # ============ 分类 ============
    def categoryContent(self, tid, pg, *args, **kwargs):
        pg_int = 1
        try:
            pg_int = int(pg)
        except Exception:
            pass
        if pg_int < 1:
            pg_int = 1

        tid_str = str(tid).strip("/")
        if pg_int > 1:
            req_url = "%s/vodtype/%s-%d.html" % (self.siteUrl, tid_str, pg_int)
        else:
            req_url = "%s/vodtype/%s.html" % (self.siteUrl, tid_str)

        res = self._fetch(req_url, referer=self.siteUrl + "/")
        html_text = res.get("text", "")

        vod_list = self._parse_list_html(html_text)
        page_count = self._parse_page_count(html_text)

        return {
            "list": vod_list,
            "page": pg_int,
            "pagecount": max(page_count, 1),
            "limit": 20,
            "total": max(page_count, 1) * 20
        }

    # ============ 详情 ============
    def detailContent(self, ids):
        raw_id_param = ids[0] if isinstance(ids, (list, tuple)) else str(ids)
        real_id = self._decode_id(raw_id_param)

        detail_url = "%s/voddetail/%s.html" % (self.siteUrl, real_id)
        res = self._fetch(detail_url, referer=self.siteUrl + "/")
        html_text = res.get("text", "")

        if not html_text:
            return {"list": []}

        vod_name = ""
        h1_matches = re.findall(r'<h1[^>]*>([\s\S]*?)</h1>', html_text, re.I)
        if len(h1_matches) >= 2:
            vod_name = re.sub(r'<[^>]+>', '', h1_matches[1]).strip()
        elif h1_matches:
            vod_name = re.sub(r'<[^>]+>', '', h1_matches[0]).strip()
        if not vod_name:
            m_title = re.search(r'<title>([^<]+)</title>', html_text, re.I)
            if m_title:
                vod_name = re.sub(r'详情介.*$', '', m_title.group(1)).strip()

        vod_pic = ""
        m_upload_pic = re.search(r'<img[^>]+(?:data-src|data-original)=["\']([^"\']*upload/vod/[^"\']+)["\']', html_text, re.I)
        if m_upload_pic:
            vod_pic = m_upload_pic.group(1)
        else:
            m_any_pic = re.search(r'<img[^>]+(?:data-src|data-original)=["\']([^"\']+)["\']', html_text, re.I)
            if m_any_pic:
                vod_pic = m_any_pic.group(1)

        clean_content = ""
        m_desc = re.search(r'<div[^>]+class=["\'][^"\']*(?:content|vod_content|detail-content|info)[^"\']*["\'][^>]*>([\s\S]*?)</div>', html_text, re.I)
        if m_desc:
            clean_content = re.sub(r'<[^>]+>', '', m_desc.group(1)).strip()

        type_name = ""
        m_type = re.search(r'<div[^>]+class=["\'][^"\']*(?:category|type)[^"\']*["\'][^>]*>([\s\S]*?)</div>', html_text, re.I)
        if m_type:
            type_name = re.sub(r'<[^>]+>', '', m_type.group(1)).strip()

        vod_content = ""

        play_from = []
        play_urls = []
        play_a_tags = re.findall(r'<a[^>]+href=["\']([^"\']*/vodplay/(\d+-\d+-\d+)\.html)["\'][^>]*>([\s\S]*?)</a>', html_text, re.I)
        for href, slug, name_html in play_a_tags:
            ep_name = re.sub(r'<[^>]+>', '', name_html).strip() or "播放线路"
            if ep_name not in play_from:
                play_from.append(ep_name)
                play_urls.append(urllib.parse.urljoin(self.siteUrl, href))

        if not play_from:
            img_link = re.search(r'<a[^>]+href=["\']([^"\']*?/vodplay/[^"\']+)["\'][^>]*>', html_text, re.I)
            if img_link:
                play_from.append("播放线路一")
                play_urls.append(urllib.parse.urljoin(self.siteUrl, img_link.group(1)))

        if play_from and play_urls:
            play_from_str = "$$$".join(play_from)
            play_url_str = "$$$".join(play_urls)
        else:
            play_from_str = "专线"
            play_url_str = "%s/vodplay/%s-1-1.html" % (self.siteUrl, real_id)

        return {
            "list": [{
                "vod_id": raw_id_param,
                "vod_name": self._unesc(vod_name) if vod_name else "未知片名",
                "vod_pic": self._fix_url(vod_pic.strip()),
                "vod_type_name": type_name,
                "vod_year": "",
                "vod_area": type_name,
                "vod_remarks": "",
                "vod_actor": "",
                "vod_director": "",
                "vod_content": vod_content,
                "vod_play_from": play_from_str,
                "vod_play_url": play_url_str
            }]
        }

    # ============ 播放 ============
    def playerContent(self, flag, id, vipFlags=None):
        play_id = str(id).strip()

        if play_id.startswith("http") and (".m3u8" in play_id or ".mp4" in play_id or ".ts" in play_id):
            return {
                "parse": 0,
                "url": play_id,
                "header": json.dumps({
                    "User-Agent": self._ua,
                    "Referer": self.siteUrl + "/",
                    "Origin": self.siteUrl
                })
            }

        if "/vodplay/" in play_id:
            full_play_url = self._fix_url(play_id)
            res = self._fetch(full_play_url, referer=self.siteUrl + "/")
            html = res.get("text", "")
            extracted = self._extract_m3u8_from_play_html(html)

            if extracted and self.isVideoFormat(extracted):
                return {
                    "parse": 0,
                    "url": extracted,
                    "header": json.dumps({
                        "User-Agent": self._ua,
                        "Referer": full_play_url,
                        "Origin": self.siteUrl
                    })
                }

            if extracted and "/vodplay/" in extracted:
                full_play_url2 = self._fix_url(extracted)
                res2 = self._fetch(full_play_url2, referer=full_play_url)
                html2 = res2.get("text", "")
                extracted2 = self._extract_m3u8_from_play_html(html2)
                if extracted2 and self.isVideoFormat(extracted2):
                    return {
                        "parse": 0,
                        "url": extracted2,
                        "header": json.dumps({
                            "User-Agent": self._ua,
                            "Referer": full_play_url2,
                            "Origin": self.siteUrl
                        })
                    }

        if "/voddetail/" in play_id:
            res = self._fetch(play_id, referer=self.siteUrl + "/")
            html = res.get("text", "")
            play_link = re.search(r'<a[^>]+href=["\']([^"\']*?/vodplay/[^"\']+)["\'][^>]*>', html, re.I)
            if play_link:
                return self.playerContent(flag, play_link.group(1), vipFlags)

        return {
            "parse": 1,
            "url": play_id if play_id else "",
            "header": json.dumps({
                "User-Agent": self._ua,
                "Referer": self.siteUrl + "/"
            })
        }

    # ============ 搜索（已修复：Ajax + 多路由 + 分页） ============
    def searchContent(self, key, quick=False, pg="1"):
        wd = (key or "").strip()
        if not wd:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}

        pg_int = 1
        try:
            pg_int = int(pg)
        except Exception:
            pass
        if pg_int < 1:
            pg_int = 1

        timeout = 8 if quick else 12

        # 1) Ajax suggest 接口（最快，命中即返回）
        try:
            ajax_vods = self._try_ajax_search(wd, timeout=timeout)
        except Exception:
            ajax_vods = []
        if ajax_vods:
            return {
                "list": ajax_vods,
                "page": 1,
                "pagecount": 1,
                "limit": len(ajax_vods),
                "total": 0
            }

        # 2) HTML 多路由尝试
        kw_q = urllib.parse.quote(wd, safe='')
        candidate_urls = [
            "%s/vodsearch/%s------------%d---/" % (self.siteUrl, kw_q, pg_int),
            "%s/index.php/vod/search.html?wd=%s&page=%d" % (self.siteUrl, kw_q, pg_int),
            "%s/index.php/vod/search/page/%d/wd/%s.html" % (self.siteUrl, pg_int, kw_q),
            "%s/vodsearch.html?wd=%s&page=%d" % (self.siteUrl, kw_q, pg_int),
            "%s/search.php?searchword=%s&page=%d" % (self.siteUrl, kw_q, pg_int),
        ]
        if pg_int == 1:
            candidate_urls.append("%s/vodsearch/%s.html" % (self.siteUrl, kw_q))
            candidate_urls.append("%s/?s=%s" % (self.siteUrl, kw_q))

        for search_url in candidate_urls:
            try:
                res = self._fetch(search_url, referer=self.siteUrl + "/", timeout=timeout)
            except Exception:
                continue
            if not res:
                continue
            code = res.get("code", 0)
            if code != -1 and not (200 <= int(code) < 400):
                continue
            html_text = res.get("text", "")
            if not html_text:
                continue
            if re.search(r'(没有找到|暂无相关|无相关|未找到|搜索结果为空|没有任何内容)', html_text):
                continue
            vod_list = self._parse_list_html(html_text)
            if vod_list:
                page_count = self._parse_search_page_count(html_text)
                if page_count < pg_int:
                    page_count = pg_int
                return {
                    "list": vod_list,
                    "page": pg_int,
                    "pagecount": page_count,
                    "limit": len(vod_list),
                    "total": 0
                }

        return {"list": [], "page": pg_int, "pagecount": 0, "limit": 0, "total": 0}