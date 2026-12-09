#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 悠悠乐园 - 多壳兼容版 v6
# 兼容：TVBox(T3)、FongMi/TV、WebHomeTV、PeekPro
# 方法签名遵循 CatVod Spider 标准 Python 接口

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
        self.siteBase = "https://nzgyz-58190-thndpm.miyoooooo666oom72.top"
        self.siteUrl = "https://nzgyz-58190-thndpm.miyoooooo666oom72.top/yoooooo"
        self.playSiteUrl = "https://nzgyz-58190-thndpm.miyoooooo666oom72.top"
        self.playUrl2 = "https://yb1.yoooooo666oo7.com"

        self._ua = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )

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
            {"type_id": "20", "type_name": "国产"},
            {"type_id": "114", "type_name": "传媒系列"},
            {"type_id": "142", "type_name": "探花系列"},
            {"type_id": "21", "type_name": "日本有码"},
            {"type_id": "26", "type_name": "国产精品"},
            {"type_id": "29", "type_name": "国产自拍"},
            {"type_id": "91", "type_name": "网曝系列"},
            {"type_id": "115", "type_name": "麻豆传媒"},
            {"type_id": "119", "type_name": "天美传媒"},
            {"type_id": "167", "type_name": "综合探花"},
            {"type_id": "143", "type_name": "91沈先生"},
            {"type_id": "157", "type_name": "网红黑料"}
        ]

        year_filter = [
            {"n": "全部", "v": ""},
            {"n": "2026", "v": "2026"},
            {"n": "2025", "v": "2025"},
            {"n": "2024", "v": "2024"},
            {"n": "2023", "v": "2023"},
            {"n": "2022", "v": "2022"},
            {"n": "2021", "v": "2021"},
            {"n": "2020", "v": "2020"}
        ]

        self.filters = {}
        for c in self.classList:
            self.filters[c["type_id"]] = [
                {"key": "year", "name": "年份", "value": year_filter}
            ]

    # ---------- 标准入口 ----------
    def init(self, extend=""):
        self.extend = extend or ""
        return None

    def getName(self):
        return "悠悠乐园"

    # ---------- 标准内容方法（统一签名） ----------
    def homeContent(self, filter=False):
        return {
            "class": self.classList,
            "filters": self.filters
        }

    def categoryContent(self, tid, pg, filter=False, extend=None):
        pg_int = 1
        try:
            pg_int = int(pg)
        except Exception:
            pass

        tid_str = str(tid).strip("/")
        year = ""
        if isinstance(extend, dict):
            year = extend.get("year", "")

        if year:
            req_url = "%s/s/year/%s/page/%d/" % (self.siteUrl, year, pg_int)
        else:
            req_url = "%s/t/%s/page/%d/" % (self.siteUrl, tid_str, pg_int)

        res = self._fetch(req_url, referer=self.siteUrl + "/")
        html_text = res.get("text", "")

        if not html_text or len(html_text) < 500:
            if year:
                req_url = "%s/s/year/%s/page/%d/" % (self.playUrl2, year, pg_int)
            else:
                req_url = "%s/t/%s/page/%d/" % (self.playUrl2, tid_str, pg_int)
            res = self._fetch(req_url, referer=self.playUrl2 + "/")
            html_text = res.get("text", "")

        vod_list = self._parse_list_html(html_text)

        return {
            "list": vod_list,
            "page": pg_int,
            "pagecount": 999 if len(vod_list) >= 15 else pg_int,
            "limit": 30,
            "total": 9999
        }

    def searchContent(self, key, quick=False, pg="1", category=""):
        wd = (key or "").strip()
        if not wd:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}

        pg_int = 1
        try:
            pg_int = int(pg)
        except Exception:
            pass

        search_url = "%s/s/%s/page/%d/" % (self.siteUrl, urllib.parse.quote(wd), pg_int)
        res = self._fetch(search_url, referer=self.siteUrl + "/")
        html_text = res.get("text", "")

        if not html_text or len(html_text) < 500:
            search_url = "%s/s/%s/page/%d/" % (self.playUrl2, urllib.parse.quote(wd), pg_int)
            res = self._fetch(search_url, referer=self.playUrl2 + "/")
            html_text = res.get("text", "")

        vod_list = self._parse_list_html(html_text)

        return {
            "list": vod_list,
            "page": pg_int,
            "pagecount": pg_int if len(vod_list) < 15 else (pg_int + 1),
            "limit": len(vod_list),
            "total": 9999
        }

    def detailContent(self, ids):
        raw_id_param = ids[0] if isinstance(ids, (list, tuple)) else str(ids)
        real_id = self._decode_id(raw_id_param)

        detail_url = "%s/voddetail/%s/" % (self.playUrl2, real_id)
        res = self._fetch(detail_url, referer=self.playUrl2 + "/")
        html_text = res.get("text", "")

        if not html_text or len(html_text) < 500:
            detail_url = "%s/voddetail/%s/" % (self.playSiteUrl, real_id)
            res = self._fetch(detail_url, referer=self.playSiteUrl + "/")
            html_text = res.get("text", "")

        if not html_text:
            return {"list": []}

        vod_name = ""
        m_h1 = re.search(r'<h1[^>]*>([\s\S]*?)</h1>', html_text, re.I)
        if m_h1:
            vod_name = re.sub(r'<[^>]+>', '', m_h1.group(1)).strip()
        if not vod_name:
            m_title = re.search(r'<title>([^<]+)</title>', html_text, re.I)
            if m_title:
                vod_name = re.sub(r'\s*[-—–]\s*[^-]*$', '', m_title.group(1)).strip()

        vod_pic = ""
        orig_match = re.search(r'data-original=["\']([^"\']+)["\']', html_text, re.I)
        if orig_match:
            vod_pic = orig_match.group(1)
        else:
            style_match = re.search(r'style=["\']([^"\']*background-image:[^"\']+)["\']', html_text, re.I)
            if style_match:
                vod_pic = self._extract_bg_url(style_match.group(1))
        vod_pic = self._fix_url(vod_pic)

        vod_year = ""
        m_year = re.search(r'/s/year/(\d+)/', html_text)
        if m_year:
            vod_year = m_year.group(1)

        class_links = re.findall(r'/s/class/([^/]+)/', html_text)
        classes = []
        seen_class = set()
        for cl in class_links:
            if cl not in seen_class:
                seen_class.add(cl)
                try:
                    classes.append(urllib.parse.unquote(cl))
                except Exception:
                    classes.append(cl)
        vod_class = ",".join(classes)

        vod_remarks = ""
        m_status = re.search(r'状态：([^<]+)', html_text)
        if m_status:
            vod_remarks = m_status.group(1).strip()

        # 线路名
        line_names = []
        for m in re.finditer(
            r'<a[^>]+class=["\'][^"\']*titleName[^"\']*["\'][^>]*>([\s\S]*?)</a>',
            html_text, re.I
        ):
            name = re.sub(r'<[^>]+>', '', m.group(1)).strip()
            name = self._unesc(name)
            if name:
                line_names.append(name)

        # 播放链接
        play_links = re.findall(
            r'<a[^>]+href=["\']([^"\']*/v/(\d+)/sid/(\d+)/nid/(\d+)/[^"\']*)["\'][^>]*>([\s\S]*?)</a>',
            html_text, re.I
        )
        if not play_links:
            play_links = [
                (href, vid, sid, nid, "")
                for href, vid, sid, nid in re.findall(
                    r'href=["\']([^"\']*/v/(\d+)/sid/(\d+)/nid/(\d+)/[^"\']*)["\']',
                    html_text, re.I
                )
            ]

        sid_groups = {}
        for href, vid, sid, nid, text in play_links:
            sid_key = str(sid)
            sid_groups.setdefault(sid_key, []).append({
                "nid": int(nid),
                "href": href.strip(),
                "text": self._unesc(re.sub(r'<[^>]+>', '', text)).strip()
            })

        play_from = []
        play_urls = []

        sorted_sids = sorted(
            sid_groups.keys(),
            key=lambda x: int(x) if x.isdigit() else 0
        )

        for idx, sid_key in enumerate(sorted_sids):
            eps = sorted(sid_groups[sid_key], key=lambda x: x["nid"])
            ep_items = []
            for ep in eps:
                ep_name = ep["text"] if ep["text"] else "第%d集" % ep["nid"]
                ep_items.append("%s$%s" % (ep_name, ep["href"]))

            if idx < len(line_names) and line_names[idx]:
                line_name = line_names[idx]
            else:
                line_name = "播放" if len(sorted_sids) == 1 else "线路%d" % (idx + 1)

            play_from.append(line_name)
            play_urls.append("#".join(ep_items))

        if not play_from:
            default_line = line_names[0] if line_names else "播放"
            play_from = [default_line]
            play_urls = ["第1集$/v/%s/sid/1/nid/1/" % real_id]

        play_from_str = "$$$".join(play_from)
        play_url_str = "$$$".join(play_urls)

        return {
            "list": [{
                "vod_id": raw_id_param,
                "vod_name": self._unesc(vod_name) if vod_name else "未知片名",
                "vod_pic": vod_pic,
                "vod_type_name": vod_class,
                "vod_year": vod_year,
                "vod_area": vod_class,
                "vod_remarks": self._unesc(vod_remarks),
                "vod_actor": "",
                "vod_director": "",
                "vod_content": "",
                "vod_play_from": play_from_str,
                "vod_play_url": play_url_str
            }]
        }

    def playerContent(self, flag, id, vipFlags=None):
        play_id = str(id).strip()

        if play_id.startswith("http") and (".m3u8" in play_id or ".mp4" in play_id):
            return {
                "parse": 0,
                "url": play_id,
                "header": json.dumps({
                    "User-Agent": self._ua,
                    "Referer": self.playSiteUrl + "/"
                })
            }

        if "/v/" in play_id:
            m3u8_url = self._fetch_play_m3u8(play_id)
            if m3u8_url:
                return {
                    "parse": 0,
                    "url": m3u8_url,
                    "header": json.dumps({
                        "User-Agent": self._ua,
                        "Referer": self.playSiteUrl + "/"
                    })
                }
            if not play_id.startswith("http"):
                play_id = self.siteUrl + play_id

        if play_id.startswith("http"):
            res = self._fetch(play_id, referer=self.playSiteUrl + "/")
            if res.get("text"):
                m3u8_url = self._extract_player_url(res.get("text"))
                if m3u8_url:
                    return {
                        "parse": 0,
                        "url": m3u8_url,
                        "header": json.dumps({
                            "User-Agent": self._ua,
                            "Referer": play_id
                        })
                    }

        return {
            "parse": 1,
            "url": play_id if play_id else "",
            "header": json.dumps({
                "User-Agent": self._ua,
                "Referer": self.playSiteUrl + "/"
            })
        }

    # ---------- 工具方法（保持不变） ----------
    def isVideoFormat(self, url):
        low = (url or "").lower()
        return any(k in low for k in (".m3u8", ".mp4", ".flv", ".mkv", ".avi", ".ts"))

    def manualVideoCheck(self):
        return False

    def _fetch(self, target_url, referer=""):
        if not target_url:
            return {"code": 0, "text": "", "err": "URL 为空"}

        if target_url.startswith("/"):
            if not target_url.startswith("/yoooooo"):
                target_url = self.siteUrl + target_url
            else:
                target_url = self.siteBase + target_url

        headers = {
            "User-Agent": self._ua,
            "Referer": referer if referer else (self.siteUrl + "/"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7",
            "Connection": "close"
        }

        try:
            req = urllib.request.Request(target_url, headers=headers)
            with self.opener.open(req, timeout=15) as resp:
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
            return self.siteBase + u
        return u

    def _extract_bg_url(self, style_str):
        if not style_str:
            return ""
        m = re.search(r'url\([\'"]?([^\'")]+)', style_str)
        return m.group(1) if m else ""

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

    def _extract_player_url(self, html_text):
        if not html_text or len(html_text) < 50:
            return ""

        var_names = ["player_aaaa", "player_data"]
        for var_name in var_names:
            start_idx = html_text.find(var_name)
            if start_idx == -1:
                continue

            brace_start = html_text.find("{", start_idx)
            if brace_start == -1:
                continue

            depth = 0
            in_str = False
            esc = False
            end_idx = -1
            for ci in range(brace_start, len(html_text)):
                c = html_text[ci]
                if in_str:
                    if esc:
                        esc = False
                    elif c == '\\':
                        esc = True
                    elif c == '"':
                        in_str = False
                else:
                    if c == '"':
                        in_str = True
                    elif c == '{':
                        depth += 1
                    elif c == '}':
                        depth -= 1
                        if depth == 0:
                            end_idx = ci + 1
                            break

            if end_idx > brace_start:
                try:
                    raw_json = html_text[brace_start:end_idx]
                    player_data = json.loads(raw_json)

                    video_url = player_data.get("url", "")
                    encrypt = str(player_data.get("encrypt", "0"))

                    if encrypt == "0":
                        pass
                    elif encrypt == "1":
                        video_url = urllib.parse.unquote(video_url)
                    elif encrypt == "2":
                        try:
                            video_url = urllib.parse.unquote(
                                base64.b64decode(video_url).decode("utf-8", errors="ignore")
                            )
                        except Exception:
                            pass
                    elif encrypt == "3":
                        try:
                            temp = urllib.parse.unquote(video_url)
                            video_url = urllib.parse.unquote(
                                base64.b64decode(temp).decode("utf-8", errors="ignore")
                            )
                        except Exception:
                            pass

                    video_url = video_url.replace(r"\/", "/")
                    if video_url and video_url.startswith("http"):
                        return video_url
                except Exception as e:
                    print(f"[播放解析] {var_name} 解析失败: {e}")

        m_json = re.search(r'["\']url["\']\s*:\s*["\'](https?://[^"\']+\.m3u8[^"\']*)["\']', html_text, re.I)
        if m_json:
            return m_json.group(1).replace(r"\/", "/")

        m3u8_match = re.search(r'https?://[^"\'\s<>\\]+\.m3u8[^"\'\s<>\\]*', html_text)
        if m3u8_match:
            return m3u8_match.group(0).replace(r"\/", "/")

        mp4_match = re.search(r'https?://[^"\'\s<>\\]+\.mp4[^"\'\s<>\\]*', html_text)
        if mp4_match:
            return mp4_match.group(0).replace(r"\/", "/")

        return ""

    def _fetch_play_m3u8(self, play_path):
        if not play_path:
            return ""

        play_path = str(play_path).strip()

        candidates = []
        if play_path.startswith("http"):
            candidates.append(play_path)
        else:
            if not play_path.startswith("/"):
                play_path = "/" + play_path
            candidates = [
                self.playUrl2 + play_path,
                self.playUrl2 + "/yoooooo" + play_path,
                self.siteUrl + play_path,
                self.siteBase + play_path,
            ]

        seen = set()
        for url in candidates:
            if url in seen:
                continue
            seen.add(url)
            try:
                res = self._fetch(url, referer=self.siteUrl + "/")
                m3u8 = self._extract_player_url(res.get("text", ""))
                if m3u8:
                    return m3u8
            except Exception as e:
                print("[_fetch_play_m3u8] %s: %s" % (url, e))
                continue

        return ""

    def _parse_list_html(self, html_text):
        videos = []
        seen = set()

        items = re.findall(
            r'<div[^>]+class=["\'][^"\']*movie-list-item[^"\']*["\'][^>]*>([\s\S]*?)(?=<div[^>]+class=["\'][^"\']*movie-list-item|$)',
            html_text, re.I
        )

        if not items:
            items = re.findall(
                r'(<a[^>]+href=["\'][^"\']*/voddetail/\d+/[^"\']*["\'][\s\S]*?</a>)',
                html_text, re.I
            )

        for item in items:
            href_match = re.search(r'href=["\']([^"\']*/voddetail/(\d+)/[^"\']*)["\']', item, re.I)
            if not href_match:
                continue

            vod_id = href_match.group(2)
            if vod_id in seen:
                continue
            seen.add(vod_id)

            title = ""
            title_match = re.search(
                r'class=["\'][^"\']*movie-title[^"\']*["\'][^>]*title=["\']([^"\']+)["\']',
                item, re.I
            )
            if title_match:
                title = title_match.group(1)
            if not title:
                title_tag = re.search(
                    r'class=["\'][^"\']*movie-title[^"\']*["\'][^>]*>([\s\S]*?)</',
                    item, re.I
                )
                if title_tag:
                    title = re.sub(r'<[^>]+>', '', title_tag.group(1)).strip()
            if not title:
                t_attr = re.search(r'title=["\']([^"\']+)["\']', item, re.I)
                if t_attr:
                    title = t_attr.group(1)

            title = re.sub(r'影片信息$', '', title).strip()

            pic = ""
            orig_match = re.search(r'data-original=["\']([^"\']+)["\']', item, re.I)
            if orig_match:
                pic = orig_match.group(1)
            else:
                src_match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', item, re.I)
                if src_match and not src_match.group(1).startswith("data:"):
                    pic = src_match.group(1)
                else:
                    style_match = re.search(r'style=["\']([^"\']+)["\']', item, re.I)
                    if style_match:
                        pic = self._extract_bg_url(style_match.group(1))
                        if "/template/" in pic:
                            pic = ""

            rating_match = re.search(
                r'class=["\'][^"\']*movie-rating[^"\']*["\'][^>]*>([\s\S]*?)<',
                item, re.I
            )
            rating = rating_match.group(1).strip() if rating_match else ""
            remarks = ("%s分" % rating) if rating else ""

            if title:
                videos.append({
                    "vod_id": self._encode_id(vod_id),
                    "vod_name": self._unesc(title),
                    "vod_pic": self._fix_url(pic),
                    "vod_remarks": remarks
                })

        return videos