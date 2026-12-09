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
    # ==================== 网址与基础配置（置于最前） ====================
    # 双站访问：主站 + 备用站，主站失败自动切换备用站
    SITE_URLS = [
        "https://zcl.ssm4.xyz",
        "https://bgm.ssm4.xyz",
    ]
    SITE_URL = SITE_URLS[0]
    SITE_NAME = "爽水妹"          # 网站名，用于替换原品牌文字
    UA = ("Mozilla/5.0 (Linux; Android 12; Pixel 6) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/126.0.6478.134 Mobile Safari/537.36")
    REFERER = SITE_URL + "/ssm/"

    def __init__(self):
        super(Spider, self).__init__()
        self.siteUrl = self.SITE_URL
        self.siteUrls = list(self.SITE_URLS)
        self.siteName = self.SITE_NAME
        self._ua = self.UA

    def init(self, extend=""):
        return True

    def isVideoFormat(self, url):
        low = (url or "").lower()
        return any(k in low for k in (".m3u8", ".mp4", ".flv", ".mkv", ".avi", ".ts"))

    def manualVideoCheck(self):
        return False

    # ==================== 多站点支持 ====================
    def _site_bases(self):
        bases = []
        for b in self.siteUrls:
            b = (b or "").strip().rstrip("/")
            if b and b not in bases:
                bases.append(b)
        main = (self.siteUrl or "").strip().rstrip("/")
        if main and main not in bases:
            bases.insert(0, main)
        return bases

    def _referer_for(self, url):
        for base in self._site_bases():
            if url.startswith(base):
                return base + "/ssm/"
        return self.REFERER

    def _build_opener(self):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        try:
            ctx.set_ciphers("DEFAULT:@SECLEVEL=1")
        except Exception:
            pass
        cj = http.cookiejar.CookieJar()
        return urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(cj),
            urllib.request.HTTPSHandler(context=ctx)
        )

    def _fetch_one(self, target_url, referer=None):
        if not target_url:
            return {"code": 0, "text": "", "err": ""}
        if not target_url.startswith("http"):
            target_url = self.SITE_URL.rstrip("/") + "/" + target_url.lstrip("/")

        headers = {
            "User-Agent": self._ua,
            "Referer": referer or self._referer_for(target_url),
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
                for enc in ("utf-8", "gbk", "gb2312", "latin1"):
                    try:
                        return {"code": code, "text": raw.decode(enc), "err": ""}
                    except Exception:
                        continue
                return {"code": code, "text": raw.decode("utf-8", errors="replace"), "err": ""}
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

    def _fetch(self, target_url, referer=None):
        """双站访问：优先主站，失败自动切换备用站点。"""
        if not target_url:
            return {"code": 0, "text": "", "err": ""}

        bases = self._site_bases()
        candidates = []

        if target_url.startswith("http"):
            matched = False
            path = ""
            for base in bases:
                if target_url.startswith(base):
                    path = target_url[len(base):]
                    matched = True
                    break
            if matched:
                for base in bases:
                    candidates.append(base + path)
            else:
                candidates.append(target_url)
        elif target_url.startswith("/"):
            for base in bases:
                candidates.append(base + target_url)
        else:
            for base in bases:
                candidates.append(base + "/" + target_url)

        # 去重
        seen = set()
        uniq = []
        for c in candidates:
            if c not in seen:
                seen.add(c)
                uniq.append(c)

        last_res = {"code": 0, "text": "", "err": ""}
        for url in uniq:
            ref = referer or self._referer_for(url)
            res = self._fetch_one(url, ref)
            last_res = res
            if res.get("code") == 200 and res.get("text"):
                return res
        return last_res

    def _unesc(self, s):
        try:
            return html_lib.unescape(s or "").strip()
        except Exception:
            return (s or "").strip()

    def _clean_text(self, s):
        s = re.sub(r'<script[\s\S]*?</script>', '', s or '', flags=re.I)
        s = re.sub(r'<style[\s\S]*?</style>', '', s, flags=re.I)
        s = re.sub(r'<[^>]+>', '', s)
        s = self._unesc(s)
        s = re.sub(r'\s+', ' ', s).strip()
        return s

    def _abs_pic(self, pic):
        if not pic:
            return ""
        if pic.startswith("//"):
            return "https:" + pic
        if pic.startswith("/"):
            return self.SITE_URL.rstrip("/") + pic
        return pic

    # ---------- 简介 / 剧情提取（修复影视介绍/剧情/简介） ----------
    def _extract_intro(self, html_text):
        """从详情页提取真实简介，优先结构化字段，其次 meta description，最后兜底段落。"""
        if not html_text:
            return ""

        # 1) 常见简介容器（苹果CMS module-info-introduction 优先）
        patterns = [
            r'<div[^>]+class=["\'][^"\']*module-info-introduction[^"\']*["\'][^>]*>([\s\S]*?)</div>',
            r'<div[^>]+(?:class|id)=["\'][^"\']*(?:intro|description|content|plot|jianjie|juqing|story)[^"\']*["\'][^>]*>([\s\S]*?)</div>',
            r'<p[^>]*class=["\'][^"\']*(?:intro|desc|content)[^"\']*["\'][^>]*>([\s\S]*?)</p>',
            r'<span[^>]*>\s*(?:剧情简介|简介|剧情|内容简介|故事简介)\s*[：:]\s*</span>\s*([\s\S]*?)(?=<div|<p|</div|</li|$)',
        ]
        for pat in patterns:
            for mm in re.finditer(pat, html_text, re.I):
                txt = self._clean_text(mm.group(1))
                txt = re.sub(r'^(剧情简介|简介|剧情|内容简介|故事简介)\s*[：:]', '', txt).strip()
                if 10 <= len(txt) <= 3000:
                    return txt

        # 2) meta description
        for pat in (
            r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']*)["\']',
            r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+name=["\']description["\']',
        ):
            m = re.search(pat, html_text, re.I)
            if m and m.group(1).strip():
                txt = self._clean_text(m.group(1))
                if len(txt) >= 10:
                    return txt

        # 3) 兜底：取页面中较长的 <p> 段落
        best = ""
        for p in re.findall(r'<p[^>]*>([\s\S]*?)</p>', html_text, re.I):
            txt = self._clean_text(p)
            if len(txt) > len(best):
                best = txt
        if len(best) >= 20:
            return best

        return ""

    # ---------- 导演 / 演员字段提取 ----------
    def _extract_label_value(self, html_text, labels):
        if not html_text:
            return ""
        for label in labels:
            lab = re.escape(label)
            patterns = [
                # <span>导演：</span>内容
                r'<span[^>]*>\s*%s\s*[：:]\s*</span>\s*([\s\S]*?)(?=<br\s*/?>|</p>|</div>|</li>|</dd>|<span|</dl>|$)' % lab,
                # <li>导演：内容</li>
                r'<(?:li|p|dd|div|span)[^>]*>\s*%s\s*[：:]\s*([\s\S]*?)</(?:li|p|dd|div|span)>' % lab,
                # 裸文本：导演：张三
                r'(?:^|[>\s])%s\s*[：:]\s*([^<\n\r]{1,200})' % lab,
            ]
            for pat in patterns:
                for mm in re.finditer(pat, html_text, re.I):
                    txt = self._clean_text(mm.group(1))
                    txt = re.sub(
                        r'^(导演|主演|演员|出演|类型|地区|年份|年代|语言|更新|状态|别名|片长|集数|评分)\s*[：:]',
                        '', txt).strip()
                    if txt and txt not in ("暂无", "未知", "-", "无", "N/A", "null"):
                        return txt
        return ""

    # ---------- JSON-LD 结构化字段（导演/演员/简介/封面） ----------
    def _extract_jsonld(self, html_text):
        info = {}
        if not html_text:
            return info
        for m in re.finditer(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>([\s\S]*?)</script>',
                             html_text, re.I):
            try:
                data = json.loads(m.group(1).strip())
            except Exception:
                continue
            items = data if isinstance(data, list) else [data]
            for it in items:
                if not isinstance(it, dict):
                    continue
                if not info.get("director"):
                    d = it.get("director")
                    if isinstance(d, dict):
                        d = d.get("name")
                    elif isinstance(d, list):
                        d = ", ".join([x.get("name", "") if isinstance(x, dict) else str(x) for x in d])
                    if d:
                        info["director"] = self._clean_text(str(d))
                if not info.get("actor"):
                    a = it.get("actor")
                    if isinstance(a, dict):
                        a = a.get("name")
                    elif isinstance(a, list):
                        a = ", ".join([x.get("name", "") if isinstance(x, dict) else str(x) for x in a])
                    if a:
                        info["actor"] = self._clean_text(str(a))
                if not info.get("description"):
                    desc = it.get("description")
                    if desc:
                        txt = self._clean_text(str(desc))
                        if len(txt) >= 10:
                            info["description"] = txt
                if not info.get("image"):
                    img = it.get("image")
                    if isinstance(img, dict):
                        img = img.get("url")
                    elif isinstance(img, list):
                        img = img[0] if img else ""
                    if img:
                        info["image"] = str(img).strip()
        return info

    # ---------- 封面提取 ----------
    def _extract_pic(self, html_text):
        if not html_text:
            return ""
        for pat in (
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
        ):
            m = re.search(pat, html_text, re.I)
            if m:
                return self._abs_pic(self._unesc(m.group(1)))
        m = re.search(r'["\']?pic["\']?\s*[:=]\s*["\']([^"\']+\.(?:jpg|jpeg|png|webp))["\']',
                      html_text, re.I)
        if m:
            return self._abs_pic(m.group(1).strip())
        return ""

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        return {
            "class": [
                {"type_name": "女神学生", "type_id": "21"},
                {"type_name": "美女直播", "type_id": "22"},
                {"type_name": "人妻系列", "type_id": "23"},
                {"type_name": "强纳聚麀", "type_id": "24"},
                {"type_name": "自拍偷拍", "type_id": "25"},
                {"type_name": "制服诱惑", "type_id": "26"},
                {"type_name": "巨乳系列", "type_id": "27"},
                {"type_name": "自慰系列", "type_id": "28"},
                {"type_name": "国产视频", "type_id": "29"},
                {"type_name": "无码视频", "type_id": "30"},
                {"type_name": "有码视频", "type_id": "31"},
                {"type_name": "中文字幕", "type_id": "32"},
                {"type_name": "日韩精品", "type_id": "33"},
                {"type_name": "欧美精品", "type_id": "34"},
                {"type_name": "动漫精品", "type_id": "35"},
                {"type_name": "三级伦理", "type_id": "36"}
            ]
        }

    def homeVideoContent(self):
        return {"list": []}

    # ---------- 分类列表 ----------
    def categoryContent(self, tid, pg="1", filter=False, extend=None):
        page_num = str(pg or "1").strip()
        tid = str(tid).strip()

        if page_num == "1":
            target_path = "/vodtype/%s.html" % tid
        else:
            target_path = "/vodtype/%s-%s.html" % (tid, page_num)

        res = self._fetch(target_path)
        html_text = res.get("text", "")

        blocks = re.split(r"<li\b", html_text)
        vod_dict = {}
        bases = self._site_bases()

        for b in blocks:
            m = re.search(r'<a\b[^>]*class="[^"]*v-playBtn[^"]*"[^>]*>', b, re.I)
            if not m:
                continue
            tag = m.group(0)
            hm = re.search(r'href=["\']\s*([^"\']+?)\s*["\']', tag, re.I)
            if not hm:
                continue
            clean_href = hm.group(1).strip()
            for base in bases:
                if clean_href.startswith(base):
                    clean_href = clean_href[len(base):]
                    break

            title = ""
            tm = re.search(r'title=["\']([^"\']*)["\']', tag, re.I)
            if tm and tm.group(1).strip() and tm.group(1).strip().lower() != "play":
                title = tm.group(1).strip()

            if not title:
                am = re.search(r'<img\b[^>]*alt=["\']([^"\']*)["\']', b, re.I)
                if am and am.group(1).strip() and am.group(1).strip().lower() != "play":
                    title = am.group(1).strip()

            if not title:
                text_clean = re.sub(r'<[^>]+>', '', b).strip()
                if text_clean and text_clean.lower() != "play":
                    title = text_clean

            if not title or any(k in title for k in ("下一页", "上一页", "首页", "尾页", "返回")):
                continue

            pic = ""
            im = re.search(r'<img\b[^>]*src=["\']([^"\']+)["\']', b, re.I)
            if not im:
                im = re.search(r'<img\b[^>]*data-original=["\']([^"\']+)["\']', b, re.I)
            if im:
                val = im.group(1).strip()
                if not val.startswith("data:image"):
                    pic = self._abs_pic(val)

            rm = re.search(r'<span class="fr">([^<]*)</span>', b, re.I)
            rem = rm.group(1).strip() if rm else "高清"

            if clean_href not in vod_dict:
                vod_dict[clean_href] = {"title": title, "pic": pic, "rem": rem}
            else:
                if len(title) > len(vod_dict[clean_href]["title"]):
                    vod_dict[clean_href]["title"] = title
                if not vod_dict[clean_href]["pic"] and pic:
                    vod_dict[clean_href]["pic"] = pic

        vod_list = []
        for href, item in vod_dict.items():
            safe_id = "v_" + base64.urlsafe_b64encode(href.encode("utf-8")).decode("utf-8").rstrip("=")
            vod_list.append({
                "vod_id": safe_id,
                "vod_name": self._unesc(item["title"]),
                "vod_pic": item["pic"],
                "vod_remarks": item["rem"]
            })

        return {
            "page": int(page_num) if page_num.isdigit() else 1,
            "pagecount": 99,
            "limit": len(vod_list),
            "total": 99,
            "list": vod_list
        }

    # ---------- 详情（修复导演 / 演员 / 简介 / 剧情 / 封面） ----------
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

            if not play_path.startswith("http"):
                if not play_path.startswith("/"):
                    play_path = "/" + play_path
                if not play_path.endswith(".html"):
                    play_path += ".html"

            res = self._fetch(play_path)
            html_text = res.get("text", "")

            raw_url = ""
            encrypt_flag = "0"

            m = re.search(r"const rawUrl\s*=\s*['\"]([^'\"]+)['\"]", html_text, re.I)
            if m:
                raw_url = m.group(1).strip()

            if not raw_url:
                p_match = re.search(
                    r'(?:player_data|player_aaaa|mac_player_data)[\s\S]*?["\']url["\']\s*:\s*["\']([^"\']+)["\']',
                    html_text)
                if p_match:
                    raw_url = p_match.group(1).strip()
                    enc_match = re.search(
                        r'(?:player_data|player_aaaa|mac_player_data)[\s\S]*?["\']encrypt["\']\s*:\s*(\d+)',
                        html_text)
                    if enc_match:
                        encrypt_flag = enc_match.group(1).strip()

            if not raw_url:
                v_tag = re.search(r'<video[^>]+src=["\']([^"\']+)["\']', html_text, re.I)
                if v_tag:
                    raw_url = v_tag.group(1).strip()

            if not raw_url:
                m3u8_m = re.search(r'["\'](https?://[^"\']+\.m3u8[^"\']*)["\']', html_text, re.I)
                if m3u8_m:
                    raw_url = m3u8_m.group(1).strip()
                else:
                    mp4_m = re.search(r'["\'](https?://[^"\']+\.mp4[^"\']*)["\']', html_text, re.I)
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
                            base64.b64decode(raw_url.encode("utf-8")).decode("utf-8"))
                    except Exception:
                        decrypted_url = raw_url

            if decrypted_url:
                decrypted_url = decrypted_url.replace(r"\/", "/")

            tm = re.search(r"<title>(?:正在播放\s*)?(.*?)</title>", html_text, re.I)
            page_title = tm.group(1).strip() if tm else "精彩视频"
            page_title = re.sub(r'(-|\||_).*$', '', page_title).strip()
            page_title = self._unesc(page_title)

            # ===== 修复：导演 / 演员 / 简介 / 剧情 / 封面 =====
            director = self._extract_label_value(html_text, ["导演"])
            actor = self._extract_label_value(html_text, ["主演", "演员", "出演"])
            pic = self._extract_pic(html_text)
            clean_content = self._extract_intro(html_text)

            # JSON-LD 兜底补充
            jsonld = self._extract_jsonld(html_text)
            if not director:
                director = jsonld.get("director", "")
            if not actor:
                actor = jsonld.get("actor", "")
            if not pic:
                pic = self._abs_pic(jsonld.get("image", ""))
            if not clean_content:
                clean_content = jsonld.get("description", "")

            # player_data 里若有简介字段再补一次
            if not clean_content:
                cm = re.search(
                    r'["\'](?:content|intro|desc|blurb|story|plot)["\']\s*:\s*["\']([^"\']{10,})["\']',
                    html_text)
                if cm:
                    clean_content = self._clean_text(cm.group(1))

            if not clean_content:
                clean_content = "暂无详细简介。"

            final_play_url = decrypted_url if (decrypted_url and decrypted_url.startswith("http")) else "http://127.0.0.1"

            return {
                "list": [{
                    "vod_id": raw_id,
                    "vod_name": page_title,
                    "vod_pic": pic,
                    "vod_actor": actor or "",
                    "vod_director": director or "",
                    "vod_remarks": "高清直链",
                    "vod_content": clean_content,
                    "vod_play_from": self.siteName + "专线",
                    "vod_play_url": "正片$%s" % final_play_url
                }]
            }
        except Exception:
            return {"list": []}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        real_url = str(id).strip()
        ref = self.REFERER
        for base in self._site_bases():
            if real_url.startswith(base):
                ref = base + "/ssm/"
                break
        return {
            "parse": 0,
            "playUrl": "",
            "url": real_url,
            "header": json.dumps({
                "User-Agent": self._ua,
                "Referer": ref
            })
        }

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        return {"list": []}