#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import json
import base64
import re
import ssl
import time
import zlib
import gzip
import urllib.request
import urllib.parse
from urllib.parse import quote, unquote

# ---------------------------------------------------------------- 站点常量
SITE_NAME = "UU视频"
API_DEFAULT = "https://7l8.7l81uq.com:51000"
SITE_DEFAULT = "https://i68.i68q77.com:51888"
CHANNEL_DEFAULT = "tz"
UA_DEFAULT = ("Mozilla/5.0 (Linux; Android 12; SM-G991B) "
              "AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/120.0.0.0 Mobile Safari/537.36")

PIC_KEY_STR = "H0Z%7n#k$H8*M7xSE^N@8xXZPG*RZ&wY"
DECRYPT_API_DEFAULT = "https://2.h8.ccwu.cc/?url="
PIC_BUCKET = "encryption-ts"

CDN_LIST = [
    "https://jqsp.xn--xhq15jk0k96h.cn",
    "https://lmcsxdd.xn--xhq15jk0k96h.cn",
]

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    class BaseSpider(object):
        def getCache(self, key): return None
        def setCache(self, key, value): return "fail"
        def delCache(self, key): return "fail"


STATIC_CLASSES = [
    {"type_id": "last", "type_name": "最新更新"},
    {"type_id": "hot", "type_name": "热门"},
    {"type_id": "good", "type_name": "精选"},
    {"type_id": "c360", "type_name": "探花"},
    {"type_id": "c358", "type_name": "麻豆"},
    {"type_id": "c357", "type_name": "新闻"},
    {"type_id": "c356", "type_name": "擦边短剧"},
    {"type_id": "c346", "type_name": "VR"},
    {"type_id": "c345", "type_name": "女主播"},
    {"type_id": "c344", "type_name": "AV中字"},
    {"type_id": "c343", "type_name": "AV无码"},
    {"type_id": "c342", "type_name": "AI换脸"},
    {"type_id": "c341", "type_name": "三级"},
    {"type_id": "c267", "type_name": "动漫"},
    {"type_id": "c264", "type_name": "欧美"},
    {"type_id": "c266", "type_name": "传媒"},
    {"type_id": "c263", "type_name": "日本AV"},
    {"type_id": "c347", "type_name": "黑料"},
    {"type_id": "c262", "type_name": "国产"},
    {"type_id": "l131", "type_name": "AV有码"},
    {"type_id": "l133", "type_name": "自拍"},
    {"type_id": "l118", "type_name": "丝袜"},
    {"type_id": "l153", "type_name": "人妻"},
    {"type_id": "l158", "type_name": "学生"},
    {"type_id": "l377", "type_name": "偷拍"},
]


def format_remarks(brand=SITE_NAME, meta=""):
    clean_meta = str(meta or "").strip()
    clean_meta = re.sub(r"[\r\n\t]+", " ", clean_meta).strip()
    if clean_meta:
        return "%s | %s" % (brand, clean_meta)
    return brand


def clean_label(text):
    t = str(text or "").strip()
    t = t.replace("$", "").replace("#", "")
    t = re.sub(r"\s+", " ", t)
    return t[:24]


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.api = SITE_DEFAULT
        self.site = SITE_DEFAULT
        self.channel = CHANNEL_DEFAULT
        self.ua = UA_DEFAULT
        self.timeout = 5
        self.decrypt_api = DECRYPT_API_DEFAULT
        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE
        self.token = ""
        self.token_exp = 0
        self._cdns = CDN_LIST

    def getName(self):
        return SITE_NAME

    def init(self, extend=""):
        pass

    # ------------------------------------------------------------- HTTP
    def _headers(self, token=False, json_body=False):
        h = {
            "User-Agent": self.ua,
            "Accept": "application/json, text/plain, */*",
            "Accept-Encoding": "gzip, deflate",
            "channel": self.channel,
            "Origin": self.site,
            "Referer": self.site + "/",
        }
        if json_body:
            h["Content-Type"] = "application/json"
        if token and self.token:
            h["Authorization"] = "Bearer " + self.token
        return h

    def _http(self, url, data=None, token=False, referer=None):
        req = urllib.request.Request(url, data=data,
                                     headers=self._headers(token=token,
                                                           json_body=data is not None))
        if referer:
            req.add_header("Referer", referer)
        with urllib.request.urlopen(req, timeout=self.timeout, context=self.ctx) as resp:
            content = resp.read()
            enc = (resp.headers.get("Content-Encoding") or "").lower()
            if "gzip" in enc or content.startswith(b"\x1f\x8b"):
                try:
                    content = gzip.decompress(content)
                except Exception:
                    pass
            elif "deflate" in enc:
                try:
                    content = zlib.decompress(content, -zlib.MAX_WBITS)
                except Exception:
                    pass
            return json.loads(content.decode("utf-8", "replace"))

    @staticmethod
    def _unxor(text, key):
        s = str(text or "").strip().replace("-", "+").replace("_", "/")
        s += "=" * ((4 - len(s) % 4) % 4)
        try:
            buf = base64.b64decode(s)
        except Exception:
            return None
        kb = key.encode("utf-8")
        return bytes(b ^ kb[i % len(kb)] for i, b in enumerate(buf)).decode("utf-8", "replace")

    def _api(self, path, params=None, token=False):
        q = path
        if params:
            q += "?" + urllib.parse.urlencode(params)
        url = self.api + q
        try:
            j = self._http(url, token=token)
        except Exception:
            j = self._http(API_DEFAULT + q, token=token)
        if not isinstance(j, dict) or j.get("code") != 200:
            return None
        data = j.get("data")
        if isinstance(data, str) and j.get("key"):
            txt = self._unxor(data, j["key"])
            if txt:
                try:
                    return json.loads(txt)
                except Exception:
                    return txt
        return data

    def _fingerprint(self):
        h = 2166136261
        for ch in (self.ua + self.channel):
            h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
        return "fp-%08x" % h

    def _login(self):
        try:
            body = json.dumps({"channel": self.channel,
                               "fingerPrint": self._fingerprint()}).encode()
            j = self._http(self.api + "/api-user/v2/login/fingerprint", data=body)
            dd = j.get("data") if isinstance(j, dict) else None
            if isinstance(dd, str) and j.get("key"):
                dd = json.loads(self._unxor(dd, j["key"]) or "{}")
            tok = (dd or {}).get("accessToken")
            if tok:
                self.token = tok
                self.token_exp = time.time() + 1400
                return tok
        except Exception:
            pass
        return ""

    def _ensure_token(self):
        if self.token and time.time() < self.token_exp:
            return self.token
        return self._login()

    # ------------------------------------------------------------- 海报
    def _pic(self, thumb):
        t = str(thumb or "").strip()
        if not t:
            return ""
        if t.startswith("data:"):
            return t
        if t.startswith("//"):
            return "https:" + t
        if t.startswith("http://") or t.startswith("https://"):
            return t
        if not t.startswith("/"):
            t = "/" + t
        enc = "%s/%s%s" % (self._cdns[0].rstrip("/"), PIC_BUCKET, t)
        if self.decrypt_api:
            return "%s%s&key=%s" % (
                self.decrypt_api,
                urllib.parse.quote(enc, safe=""),
                urllib.parse.quote(PIC_KEY_STR, safe="")
            )
        return enc

    def _clean(self, s):
        s = str(s or "")
        return (s.replace("&nbsp;", " ")
                 .replace("&amp;", "&")
                 .replace("&quot;", '"')
                 .strip())

    def _vod(self, it):
        vid = str(it.get("id") or "")
        name = self._clean(it.get("title")) or ("视频 " + vid)
        tags = self._clean(it.get("labelTitles") or it.get("classifyTitles"))
        meta_info = tags.replace(",", " · ")[:20] if tags else self._clean(it.get("createdAt"))[:10]
        pic_url = self._pic(it.get("thumb"))
        return {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic_url,
            "vod_bg": pic_url,
            "vod_background": pic_url,
            "vod_banner": pic_url,
            "vod_remarks": format_remarks(SITE_NAME, meta_info),
            "style": {"type": "rect", "ratio": 1.78},
        }

    # ------------------------------------------------------------- 首页
    def homeContent(self, filter):
        return {"class": STATIC_CLASSES, "filters": {}}

    def homeVideoContent(self):
        return self.categoryContent("last", 1, False, {})

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        tid = str(tid or "last")
        params = {"page": pg, "limit": 20, "videoType": "long"}
        if tid in ("last", "hot", "good", "collect"):
            params["type"] = tid
        elif tid.startswith("c") and tid[1:].isdigit():
            params["type"] = "cate"
            params["typeId"] = tid[1:]
        elif tid.startswith("l") and tid[1:].isdigit():
            params["type"] = "label"
            params["typeId"] = tid[1:]
        else:
            params["type"] = "last"

        try:
            d = self._api("/api/v2/home/public/video/list", params) or {}
            lst = d.get("list") or []
            if not lst and params.get("type") == "cate":
                alt = dict(params)
                alt["type"] = "label"
                try:
                    d_alt = self._api("/api/v2/home/public/video/list", alt) or {}
                    if d_alt.get("list"):
                        d = d_alt
                        lst = d_alt.get("list")
                except Exception:
                    pass

            total = int(d.get("total") or 0)
            limit = int(params.get("limit") or 20)
            return {
                "page": pg,
                "pagecount": max(1, (total + limit - 1) // limit) if total else 1,
                "limit": limit,
                "total": total,
                "list": [self._vod(it) for it in lst],
            }
        except Exception:
            return {"page": pg, "pagecount": 1, "limit": 20, "total": 0, "list": []}

    # ------------------------------------------------------------- 详情
    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids).strip()
        try:
            raw_detail = self._api("/api/v2/home/public/video/long/detail", {"id": vid}) or {}
            v = self._vod(raw_detail)

            title = v["vod_name"]
            desc = self._clean(raw_detail.get("content") or "")
            if not desc or len(desc) < 2:
                desc = self._clean(title)

            v["vod_content"] = desc if desc else "暂无简介"

            episodes = ["正片$%s@@720p@@@%s" % (vid, quote(title))]
            seen_ids = set([str(vid)])

            next_obj = raw_detail.get("next")
            if isinstance(next_obj, dict) and next_obj.get("id"):
                n_id = str(next_obj.get("id"))
                n_title = self._clean(next_obj.get("title") or "下一部")
                if n_id not in seen_ids:
                    seen_ids.add(n_id)
                    episodes.append("下一部·%s$%s@@720p@@@%s" % (
                        clean_label(n_title), n_id, quote(n_title)))

            prev_obj = raw_detail.get("prev")
            if isinstance(prev_obj, dict) and prev_obj.get("id"):
                p_id = str(prev_obj.get("id"))
                p_title = self._clean(prev_obj.get("title") or "上一部")
                if p_id not in seen_ids:
                    seen_ids.add(p_id)
                    episodes.append("上一部·%s$%s@@720p@@@%s" % (
                        clean_label(p_title), p_id, quote(p_title)))

            classify_raw = str(raw_detail.get("classify") or "").strip()
            if classify_raw:
                c_ids = [x for x in classify_raw.split(",") if x.isdigit()]
                if c_ids:
                    first_cid = c_ids[0]
                    rel_data = self._api(
                        "/api/v2/home/public/video/list",
                        {"page": 1, "limit": 12, "videoType": "long",
                         "type": "cate", "typeId": first_cid}) or {}
                    rel_items = rel_data.get("list") or []
                    rel_idx = 1
                    for r_it in rel_items:
                        r_id = str(r_it.get("id") or "")
                        if not r_id or r_id in seen_ids:
                            continue
                        seen_ids.add(r_id)
                        r_title = self._clean(r_it.get("title") or "")
                        clean_t = clean_label(r_title)
                        episodes.append("%02d·%s$%s@@720p@@@%s" % (
                            rel_idx, clean_t, r_id, quote(r_title)))
                        rel_idx += 1
                        if rel_idx > 10:
                            break

            v["vod_remarks"] = format_remarks(SITE_NAME, "全%s部连播" % len(episodes))
            v["vod_play_from"] = SITE_NAME
            v["vod_play_url"] = "#".join(episodes)
            return {"list": [v]}
        except Exception:
            return {"list": []}

    # ------------------------------------------------------------- 搜索
    def searchContent(self, key, quick, page="1"):
        try:
            pg = max(1, int(page or 1))
        except Exception:
            pg = 1
        try:
            d = self._api(
                "/api/v2/home/public/video/search",
                {"page": pg, "limit": 20, "keyword": key, "videoType": "long"}) or {}
            lst = d.get("list") or []
            return {
                "page": pg,
                "pagecount": 1,
                "limit": 20,
                "total": len(lst),
                "list": [self._vod(it) for it in lst],
            }
        except Exception:
            return {"page": pg, "pagecount": 1, "limit": 20, "total": 0, "list": []}

    # ------------------------------------------------------------- 播放
    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "").strip()
        desc_title = ""
        if "@@@" in raw:
            target, raw_title = raw.split("@@@", 1)
            desc_title = unquote(raw_title)
        else:
            target = raw

        vid, _, variant = target.partition("@@")
        variant = variant or "720p"
        header = {"User-Agent": self.ua, "Referer": self.site + "/"}
        try:
            self._ensure_token()
            d = self._api(
                "/api/v2/home/user/video/play/url",
                {"id": vid, "channel": self.channel},
                token=True) or {}
            key = {"720p": "p720Url", "480p": "p480Url"}.get(variant, "masterUrl")
            url = str(d.get(key) or d.get("p720Url") or d.get("masterUrl") or "")
            if url:
                if url.startswith("/"):
                    url = self.api + url
                if "cdnId=2" in url:
                    url = url.replace("cdnId=2", "cdnId=1", 1)
                res = {"parse": 0, "playUrl": "", "url": url, "header": header}
                if desc_title:
                    res["desc"] = desc_title
                return res
        except Exception:
            pass
        res = {
            "parse": 1,
            "playUrl": "",
            "url": "%s/video/player/embed?id=%s" % (self.site, vid),
            "header": header,
        }
        if desc_title:
            res["desc"] = desc_title
        return res

    def isVideoFormat(self, url):
        u = str(url or "").lower()
        return ".m3u8" in u or ".mp4" in u

    def destroy(self):
        pass