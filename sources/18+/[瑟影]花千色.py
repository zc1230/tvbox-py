#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import os
import re
import json
import base64
import html as html_lib
import urllib.request
import urllib.parse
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
        self.siteUrl = "https://cjg.hqs7.quest"
        self._ua = "Mozilla/5.0 (Linux; Android 12; Pixel 6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.6478.134 Mobile Safari/537.36"

        # ========== 广告过滤开关 ==========
        # True  : 过滤 m3u8 插片广告，通过 data: URI 回传清洗后的 m3u8
        # False : 关闭过滤，直接返回原始 m3u8 URL
        # 若播放器不兼容 data: m3u8（黑屏/无法播放），请改 False
        self._enable_m3u8_ad_filter = True

    def init(self, extend=""):
        return True

    def isVideoFormat(self, url):
        low = (url or "").lower()
        return any(k in low for k in (".m3u8", ".mp4", ".flv", ".mkv", ".avi", ".ts"))

    def manualVideoCheck(self):
        return False

    def _build_opener(self):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        cj = http.cookiejar.CookieJar()
        return urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(cj),
            urllib.request.HTTPSHandler(context=ctx)
        )

    def _fetch(self, target_url):
        if not target_url:
            return {"code": 0, "text": "", "err": ""}
        if target_url.startswith("/"):
            target_url = self.siteUrl.rstrip("/") + target_url

        headers = {
            "User-Agent": self._ua,
            "Referer": self.siteUrl + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7",
            "Sec-Ch-Ua": '"Chromium";v="126", "Not?A_Brand";v="8", "Android Chrome";v="126"',
            "Sec-Ch-Ua-Mobile": "?1",
            "Sec-Ch-Ua-Platform": '"Android"',
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1"
        }

        try:
            opener = self._build_opener()
            req = urllib.request.Request(target_url, headers=headers)
            with opener.open(req, timeout=12) as resp:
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

    # ---------- 公共视频卡片解析 ----------
    def _parse_video_list(self, html_text):
        card_matches = re.findall(
            r'(<a[^>]+href=["\']([^"\']*(?:/\d+\.html|/voddetail/|/vodplay/)[^"\']*)["\'][^>]*>([\s\S]*?)</a>)',
            html_text, re.I
        )

        vod_dict = {}
        for full_a, v_href, inner in card_matches:
            clean_href = v_href.strip()
            if "vodtype" in clean_href:
                continue

            title = ""
            alt_m = re.search(r'<img[^>]+alt=["\']([^"\']+)["\']', inner, re.I)
            if alt_m and alt_m.group(1).strip() and alt_m.group(1).strip().lower() != "play":
                title = alt_m.group(1).strip()

            if not title:
                title_m = re.search(r'title=["\']([^"\']+)["\']', full_a, re.I)
                if title_m and title_m.group(1).strip() and title_m.group(1).strip().lower() != "play":
                    title = title_m.group(1).strip()

            if not title:
                text_clean = re.sub(r'<[^>]+>', '', inner).strip()
                if text_clean and text_clean.lower() != "play":
                    title = text_clean

            pic = ""
            img_m = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', inner, re.I)
            if not img_m:
                img_m = re.search(r'<img[^>]+data-original=["\']([^"\']+)["\']', inner, re.I)
            if img_m:
                val = img_m.group(1).strip()
                if not val.startswith("data:image"):
                    pic = val

            if pic.startswith("//"):
                pic = "https:" + pic
            elif pic.startswith("/"):
                pic = self.siteUrl.rstrip("/") + pic

            if clean_href not in vod_dict:
                vod_dict[clean_href] = {"title": title if title else "精彩视频", "pic": pic}
            else:
                if title and len(title) > len(vod_dict[clean_href]["title"]):
                    vod_dict[clean_href]["title"] = title
                if not vod_dict[clean_href]["pic"] and pic:
                    vod_dict[clean_href]["pic"] = pic

        vod_list = []
        for href, item in vod_dict.items():
            t = item["title"]
            if any(k in t for k in ("下一页", "上一页", "首页", "尾页", "返回")):
                continue

            safe_id = "v_" + base64.urlsafe_b64encode(href.encode("utf-8")).decode("utf-8").rstrip("=")
            vod_list.append({
                "vod_id": safe_id,
                "vod_name": self._unesc(t),
                "vod_pic": item["pic"],
                "vod_remarks": "高清"
            })
        return vod_list

    # 1. 首页：静态分类
    def homeContent(self, filter=False):
        return {
            "class": [
                {"type_name": "亚洲情色", "type_id": "20"},
                {"type_name": "中文字幕", "type_id": "26"},
                {"type_name": "无码专区", "type_id": "29"},
                {"type_name": "偷拍自拍", "type_id": "25"},
                {"type_name": "制服师生", "type_id": "21"},
                {"type_name": "人妻熟女", "type_id": "28"},
                {"type_name": "强奸乱伦", "type_id": "24"},
                {"type_name": "欧美性爱", "type_id": "27"},
                {"type_name": "三级伦理", "type_id": "23"},
                {"type_name": "卡通动漫", "type_id": "22"}
            ]
        }

    def homeVideoContent(self):
        return {"list": []}

    # 2. 分类页
    def categoryContent(self, tid, pg="1", filter=False, extend=None):
        page_num = str(pg or "1").strip()
        tid = str(tid).strip()

        if page_num == "1":
            target_path = "/vodtype/%s.html" % tid
        else:
            target_path = "/vodtype/%s-%s.html" % (tid, page_num)

        res = self._fetch(target_path)
        vod_list = self._parse_video_list(res.get("text", ""))

        return {
            "page": int(page_num),
            "pagecount": 99,
            "limit": len(vod_list),
            "total": 99,
            "list": vod_list
        }

    # 3. 详情页
    def detailContent(self, ids):
        try:
            if isinstance(ids, (list, tuple)):
                raw_id = ids[0] if ids else ""
            else:
                raw_id = str(ids or "")
            raw_id = str(raw_id).strip()

            play_path = ""
            if raw_id.startswith("v_"):
                b64_str = raw_id[2:]
                pad = len(b64_str) % 4
                if pad:
                    b64_str += "=" * (4 - pad)
                play_path = base64.urlsafe_b64decode(b64_str.encode("utf-8")).decode("utf-8")
            else:
                play_path = raw_id

            if not play_path:
                return {"list": []}

            res = self._fetch(play_path)
            html_text = res.get("text", "")

            title_m = re.search(r'<title>(.*?)</title>', html_text, re.I)
            page_title = title_m.group(1).strip() if title_m else "精彩视频"
            page_title = re.sub(r'(-|\||_).*$', '', page_title).strip()

            raw_url = ""
            p_match = re.search(r'(?:player_data|player_aaaa)[\s\S]*?["\']url["\']\s*:\s*["\']([^"\']+)["\']', html_text)
            if p_match:
                raw_url = p_match.group(1).strip()

            if not raw_url:
                m3u8_m = re.search(r'["\'](https?://[^"\']+\.m3u8[^"\']*)["\']', html_text, re.I)
                if m3u8_m:
                    raw_url = m3u8_m.group(1).strip()
                else:
                    mp4_m = re.search(r'["\'](https?://[^"\']+\.mp4[^"\']*)["\']', html_text, re.I)
                    if mp4_m:
                        raw_url = mp4_m.group(1).strip()

            decrypted_url = raw_url.replace(r"\/", "/") if raw_url else ""

            desc_m = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']', html_text, re.I)
            vod_content = desc_m.group(1).strip() if desc_m else ""

            final_play_url = decrypted_url if (decrypted_url and decrypted_url.startswith("http")) else "http://127.0.0.1"

            return {
                "list": [{
                    "vod_id": raw_id,
                    "vod_name": self._unesc(page_title),
                    "vod_pic": "",
                    "vod_actor": "",
                    "vod_director": "",
                    "vod_remarks": "高清直链",
                    "vod_content": vod_content,
                    "vod_play_from": "花千色",
                    "vod_play_url": "正片$%s" % final_play_url
                }]
            }
        except Exception:
            return {"list": []}

    # ============ 广告过滤相关 ============

    def _download_m3u8(self, url):
        """下载 m3u8 文本，失败返回空串"""
        headers = {
            "User-Agent": self._ua,
            "Referer": self.siteUrl + "/",
            "Accept": "*/*",
        }
        try:
            opener = self._build_opener()
            req = urllib.request.Request(url, headers=headers)
            with opener.open(req, timeout=10) as resp:
                raw = resp.read()
                if raw.startswith(b"\x1f\x8b"):
                    raw = gzip.decompress(raw)
                return raw.decode("utf-8", errors="ignore")
        except Exception:
            return ""

    def _resolve_m3u8(self, url):
        """master playlist -> 子流 m3u8；普通 m3u8 原样返回"""
        if not url or ".m3u8" not in url.lower():
            return url
        text = self._download_m3u8(url)
        if not text:
            return url
        if "#EXT-X-STREAM-INF" not in text:
            return url
        for line in text.splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if s.startswith("http://") or s.startswith("https://"):
                return s
            return urllib.parse.urljoin(url, s)
        return url

    def _filter_m3u8_text(self, text):
        """
        过滤 m3u8 中的广告片段：
        1. #EXT-X-CUE-OUT ... #EXT-X-CUE-IN 之间整块删除
        2. #EXT-X-CUE-OUT-CONT 及 SCTE35 标记删除
        3. 分片 URL 命中广告关键词的行（连同其前一行 #EXTINF）删除
        """
        lines = text.splitlines()
        out = []
        in_ad_block = False
        i = 0
        n = len(lines)

        # 广告分片 URL 关键词（用带分隔符的，避免误伤 adult/glad 等）
        ad_keywords = (
            "/ad/", "/ads/", "/adv/", "/advert", "/preroll", "/midroll", "/postroll",
            "_ad_", "-ad-", ".ad.", "/ad_", "/ad-", "/ad.",
            "ads_", "_ads", "/ads_", "/ads-",
        )

        while i < n:
            raw_line = lines[i]
            s = raw_line.strip()

            # 广告块开始
            if s.startswith("#EXT-X-CUE-OUT"):
                in_ad_block = True
                i += 1
                continue
            # 广告块续播标记
            if s.startswith("#EXT-X-CUE-OUT-CONT"):
                in_ad_block = True
                i += 1
                continue
            # 广告块结束
            if s.startswith("#EXT-X-CUE-IN"):
                in_ad_block = False
                i += 1
                continue
            # SCTE35 / OATCLS 标记直接删
            if s.startswith("#EXT-OATCLS-SCTE35") or s.startswith("#EXT-X-SCTE35"):
                i += 1
                continue
            # 广告块内所有行删除
            if in_ad_block:
                i += 1
                continue
            # 非注释行 = 分片地址，命中关键词则删（连同前一行 EXTINF）
            if s and not s.startswith("#"):
                low = s.lower()
                if any(k in low for k in ad_keywords):
                    while out and out[-1].strip().startswith("#EXTINF"):
                        out.pop()
                    i += 1
                    continue

            out.append(raw_line)
            i += 1

        return "\n".join(out)

    def _absolutize_m3u8(self, text, base_url):
        """把 m3u8 内相对分片地址转为绝对地址（data URI 场景必须）"""
        out = []
        for line in text.splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                s = urllib.parse.urljoin(base_url, s)
                out.append(s)
            else:
                out.append(line)
        return "\n".join(out)

    def _has_segment(self, text):
        for line in text.splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                return True
        return False

    # 4. 播放器：master 解析 + 广告过滤
    def playerContent(self, flag, id, vipFlags):
        real_url = str(id).strip()

        # master playlist -> 子流
        resolved_url = self._resolve_m3u8(real_url)

        final_url = resolved_url

        # 对 m3u8 做广告过滤
        if self._enable_m3u8_ad_filter and ".m3u8" in resolved_url.lower():
            text = self._download_m3u8(resolved_url)
            if text:
                filtered = self._filter_m3u8_text(text)
                # 有变化 + 过滤后仍有有效分片 -> data: URI
                if filtered.strip() != text.strip() and self._has_segment(filtered):
                    filtered_abs = self._absolutize_m3u8(filtered, resolved_url)
                    b64 = base64.b64encode(filtered_abs.encode("utf-8")).decode("ascii")
                    final_url = "data:application/vnd.apple.mpegurl;base64," + b64

        return {
            "parse": 0,
            "playUrl": "",
            "url": final_url,
            "header": json.dumps({
                "User-Agent": self._ua,
                "Referer": self.siteUrl + "/"
            })
        }

    # 5. 搜索
    def searchContent(self, key, quick, pg="1"):
        page_num = str(pg or "1").strip()
        search_url = "%s/s/index.html?wd=%s" % (
            self.siteUrl.rstrip("/"),
            urllib.parse.quote(str(key or "").strip())
        )
        if page_num != "1":
            search_url += "&page=%s" % page_num

        res = self._fetch(search_url)
        vod_list = self._parse_video_list(res.get("text", ""))
        return {
            "page": int(page_num),
            "pagecount": 99,
            "limit": len(vod_list),
            "total": 99,
            "list": vod_list
        }