#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import os
import re
import json
import time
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
        self.siteHost = "https://ubi.lsavw6.pics"
        self.entryPrefix = "/cn/home/web/index.php"
        self._ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"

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
        try:
            ctx.set_ciphers('DEFAULT@SECLEVEL=1')
        except Exception:
            pass
        cj = http.cookiejar.CookieJar()
        return urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(cj),
            urllib.request.HTTPSHandler(context=ctx)
        )

    def _fetch(self, target_url, referer=""):
        if not target_url:
            return {"code": 0, "text": "", "err": ""}
        if target_url.startswith("/"):
            target_url = self.siteHost + target_url

        headers = {
            "User-Agent": self._ua,
            "Referer": referer if referer else (self.siteHost + self.entryPrefix + "/vod/type/id/20.html"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Sec-Ch-Ua": '"Chromium";v="128", "Not;A=Brand";v="24", "Google Chrome";v="128"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"Windows"',
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1"
        }

        last_err = ""
        for attempt in range(2):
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
                last_err = "请求异常: %s" % str(e)
                time.sleep(1)

        return {"code": -1, "text": "", "err": last_err}

    def _unesc(self, s):
        try:
            return html_lib.unescape(s or "").strip()
        except Exception:
            return (s or "").strip()

    # ---------- ID 编解码：play_path <-> safe_id ----------
    def _encode_safe_id(self, play_path):
        if not play_path:
            return ""
        return "v_" + base64.urlsafe_b64encode(
            play_path.encode("utf-8")).decode("utf-8").rstrip("=")

    def _decode_safe_id(self, safe_id):
        s = str(safe_id or "")
        if not s.startswith("v_"):
            return ""
        try:
            b64_str = s[2:]
            pad = len(b64_str) % 4
            if pad:
                b64_str += "=" * (4 - pad)
            return base64.urlsafe_b64decode(b64_str.encode("utf-8")).decode("utf-8")
        except Exception:
            return ""

    def _fix_pic(self, pic):
        if not pic:
            return ""
        pic = pic.strip()
        if pic.startswith("//"):
            return "https:" + pic
        if pic.startswith("/"):
            return self.siteHost + pic
        return pic

    # ---------- 通用卡片解析：同时支持 play / detail 链接 ----------
    def _parse_cards(self, html_text):
        vod_list = []
        seen = set()
        pattern = (r'(<a[^>]+href=["\']([^"\']*?(?:vod/play|vod/detail)/id/[^"\']+)["\']'
                   r'[^>]*>([\s\S]*?)</a>)')
        for full_a, href, inner in re.findall(pattern, html_text or "", re.I):
            href = (href or "").strip()
            vid_m = re.search(r'/id/(\d+)', href)
            if not vid_m:
                continue
            vid = vid_m.group(1)

            if "vod/play" in href:
                play_path = href
            else:
                play_path = "%s/vod/play/id/%s/sid/1/nid/1.html" % (self.entryPrefix, vid)
            if play_path.startswith("/"):
                play_path = self.siteHost + play_path

            if play_path in seen:
                continue
            seen.add(play_path)

            title_m = re.search(r'title=["\']([^"\']+)["\']', full_a, re.I)
            if title_m:
                title = title_m.group(1).strip()
            else:
                title = re.sub(r'<[^>]+>', '', inner).strip()
            title = self._unesc(title)
            if not title or any(k in title for k in ("上一页", "下一页", "尾页", "首页")):
                continue

            pic = ""
            img_m = re.search(
                r'<img[^>]+(?:data-original|data-src|src)=["\']([^"\']+)["\']',
                inner, re.I)
            if not img_m:
                img_m = re.search(
                    r'<img[^>]+(?:data-original|data-src|src)=["\']([^"\']+)["\']',
                    full_a, re.I)
            if img_m:
                pic = self._fix_pic(img_m.group(1))

            vod_list.append({
                "vod_id": self._encode_safe_id(play_path),
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": "高清"
            })
        return vod_list

    # 1. 首页：纯内存零网络请求
    def homeContent(self, *args, **kwargs):
        return {
            "class": [
                {"type_name": "国产精品", "type_id": "20"},
                {"type_name": "主播大秀", "type_id": "21"},
                {"type_name": "抖阴视频", "type_id": "22"},
                {"type_name": "女神学生", "type_id": "23"},
                {"type_name": "美熟少妇", "type_id": "24"},
                {"type_name": "娇妻素人", "type_id": "25"},
                {"type_name": "空姐模特", "type_id": "26"},
                {"type_name": "国产乱伦", "type_id": "27"},
                {"type_name": "自慰群交", "type_id": "28"},
                {"type_name": "野合车震", "type_id": "29"},
                {"type_name": "职场同事", "type_id": "30"},
                {"type_name": "国产名人", "type_id": "31"},
                {"type_name": "日本无码", "type_id": "32"},
                {"type_name": "精品三级", "type_id": "33"}
            ]
        }

    # 2. 列表页
    def categoryContent(self, tid, pg, *args, **kwargs):
        page_num = str(pg or "1").strip()
        tid = str(tid).strip()

        if page_num == "1":
            target_path = "%s/vod/type/id/%s.html" % (self.entryPrefix, tid)
        else:
            target_path = "%s/vod/type/id/%s/page/%s.html" % (self.entryPrefix, tid, page_num)

        res = self._fetch(target_path)
        html_text = res.get("text", "")
        vod_list = self._parse_cards(html_text)

        return {
            "page": int(page_num) if page_num.isdigit() else 1,
            "pagecount": 99,
            "limit": len(vod_list),
            "total": 99,
            "list": vod_list
        }

    # 3. 详情页
    def detailContent(self, ids):
        raw_id = ids[0] if isinstance(ids, (list, tuple)) else str(ids)
        play_path = self._decode_safe_id(raw_id)
        if not play_path:
            return {"list": []}

        res = self._fetch(play_path)
        html_text = res.get("text", "")

        player_obj = {}
        p_match = re.search(r'var\s+(?:player_aaaa|player_data)\s*=\s*(\{[\s\S]*?\});',
                            html_text, re.I)
        if p_match:
            player_json_raw = p_match.group(1).strip()
            try:
                player_obj = json.loads(player_json_raw)
            except Exception:
                url_m = re.search(r'["\']?url["\']?\s*:\s*["\']([^"\']+)["\']',
                                  player_json_raw)
                if url_m:
                    player_obj["url"] = url_m.group(1).strip()
                enc_m = re.search(r'["\']?encrypt["\']?\s*:\s*(\d+)', player_json_raw)
                if enc_m:
                    player_obj["encrypt"] = enc_m.group(1).strip()

        raw_url = player_obj.get("url", "")
        encrypt_flag = str(player_obj.get("encrypt", "0"))
        decrypted_url = ""

        if raw_url:
            if encrypt_flag == "0":
                decrypted_url = raw_url
            elif encrypt_flag == "1":
                decrypted_url = urllib.parse.unquote(raw_url)
            elif encrypt_flag == "2":
                try:
                    decrypted_url = urllib.parse.unquote(
                        base64.b64decode(raw_url.encode("utf-8")).decode("utf-8"))
                except Exception:
                    decrypted_url = raw_url
        else:
            stream_m = re.search(
                r'["\'](https?://[^"\']+\.(?:m3u8|mp4)[^"\']*)["\']',
                html_text, re.I)
            if stream_m:
                decrypted_url = stream_m.group(1).strip()

        title_m = re.search(r'<title>(.*?)</title>', html_text, re.I)
        page_title = title_m.group(1).strip() if title_m else "精彩视频"
        page_title = re.sub(r'(-|\||_).*$', '', page_title).strip()

        vod_content = ""
        desc_m = re.search(
            r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']',
            html_text, re.I)
        if desc_m:
            vod_content = desc_m.group(1).strip()

        final_play_url = (decrypted_url
                          if (decrypted_url and decrypted_url.startswith("http"))
                          else "http://127.0.0.1")

        return {
            "list": [{
                "vod_id": raw_id,
                "vod_name": self._unesc(page_title),
                "vod_pic": "",
                "vod_actor": "",
                "vod_director": "",
                "vod_remarks": "高清直链",
                "vod_content": vod_content,
                "vod_play_from": "露思AV网",
                "vod_play_url": "正片$%s" % final_play_url
            }]
        }

    # 4. 播放器
    def playerContent(self, flag, id, vipFlags=None):
        real_url = str(id).strip()
        return {
            "parse": 0,
            "playUrl": "",
            "url": real_url,
            "header": json.dumps({
                "User-Agent": self._ua,
                "Referer": self.siteHost + "/"
            })
        }

    # ---------- 搜索辅助 ----------
    def _parse_search_pagecount(self, html_text, current_page):
        if not html_text:
            return max(1, current_page)
        m = re.search(r'共\s*(\d+)\s*页', html_text)
        if m:
            try:
                return max(1, int(m.group(1)))
            except Exception:
                pass
        pages = []
        for mm in re.finditer(r'/vod/search[^"\']*?[/=](\d+)[^"\']*["\']',
                              html_text):
            try:
                n = int(mm.group(1))
                if 1 <= n <= 1000:
                    pages.append(n)
            except Exception:
                pass
        if pages:
            return max(pages)
        return max(1, current_page)

    def _try_json_search(self, path):
        res = self._fetch(path)
        txt = (res.get("text") or "").strip()
        if not txt or not txt.startswith("{"):
            return []
        try:
            j = json.loads(txt)
        except Exception:
            return []
        data = j.get("data") or j.get("list") or []
        if not isinstance(data, list):
            return []
        vods = []
        for it in data:
            if not isinstance(it, dict):
                continue
            vid = str(it.get("vod_id") or it.get("id") or "").strip()
            if not vid:
                continue
            title = self._unesc(it.get("vod_name") or it.get("name") or "")
            if not title:
                continue
            pic = self._fix_pic(it.get("vod_pic") or it.get("pic") or "")
            play_path = "%s/vod/play/id/%s/sid/1/nid/1.html" % (self.entryPrefix, vid)
            play_path = self.siteHost + play_path
            vods.append({
                "vod_id": self._encode_safe_id(play_path),
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": it.get("vod_remarks") or "高清"
            })
        return vods

    # 5. 搜索（已修复：JSON 接口 + 多路由 HTML + 首页兜底）
    def searchContent(self, key, quick, pg="1"):
        keyword = str(key or "").strip()
        try:
            page = int(pg)
        except (ValueError, TypeError):
            page = 1
        if page < 1:
            page = 1
        result = {"list": [], "page": page, "pagecount": 1, "limit": 24, "total": 0}
        if not keyword:
            return result

        q = urllib.parse.quote(keyword)

        # 1) MacCMS 的 ajax suggest 接口，返回 JSON，最快也最稳
        for ajax_path in (
            "%s/ajax/suggest?mid=1&wd=%s&limit=20" % (self.entryPrefix, q),
            "%s/vod/ajax/suggest?mid=1&wd=%s&limit=20" % (self.entryPrefix, q),
        ):
            vods = self._try_json_search(ajax_path)
            if vods:
                result["list"] = vods
                result["pagecount"] = 1
                return result

        # 2) HTML 搜索页多路由
        html_paths = [
            "%s/vod/search.html?wd=%s&page=%d" % (self.entryPrefix, q, page),
            "%s/vod/search/page/%d/wd/%s.html" % (self.entryPrefix, page, q),
            "%s/vod/search.html?searchword=%s&page=%d" % (self.entryPrefix, q, page),
        ]
        for path in html_paths:
            res = self._fetch(path)
            html_text = res.get("text", "")
            if not html_text:
                continue
            if re.search(r'(没有找到|暂无|无相关|未找到|无结果)', html_text):
                continue
            vods = self._parse_cards(html_text)
            if vods:
                result["list"] = vods
                result["pagecount"] = self._parse_search_pagecount(html_text, page)
                return result

        # 3) 兜底：从分类页抓取后按关键词过滤
        for fb_path in (
            "%s/vod/type/id/20.html" % self.entryPrefix,
            "%s/vod/type/id/21.html" % self.entryPrefix,
        ):
            res = self._fetch(fb_path)
            html_text = res.get("text", "")
            if not html_text:
                continue
            all_vods = self._parse_cards(html_text)
            kw = keyword.lower()
            matched = [v for v in all_vods
                       if kw in (v.get("vod_name") or "").lower()]
            if matched:
                result["list"] = matched
                return result

        return result