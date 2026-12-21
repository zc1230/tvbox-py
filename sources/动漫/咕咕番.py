#!/usr/bin/python
# -*- coding: utf-8 -*-
import json
import re
import time
import uuid
from urllib.parse import quote, urljoin
import requests
from base.spider import Spider

_HOST = "https://gugu.fan"
_UA = "Mozilla/5.0 (Linux; Android 12; SM-G975F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
# 站点登录凭据（用户提供的 zc1230 账号）
_ACCOUNT = "zc1230"
_PASSWORD = "Dece12305249"

_CLASS = [
    {"type_id": "all", "type_name": "全部动漫"},
    {"type_id": "airing", "type_name": "正在连载"},
    {"type_id": "2026", "type_name": "2026新番"},
    {"type_id": "2025", "type_name": "2025新番"},
]


class Spider(Spider):
    _STATE = {}          # 会话缓存：cookies / access_exp / login_exp
    _LOGIN_FAIL = 0

    def getName(self):
        return "咕咕番"

    def init(self, extend=""):
        self.name = "咕咕番"
        self.host = _HOST
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": _UA, "Referer": self.host + "/", "Origin": self.host})
        if isinstance(extend, str) and extend.strip():
            s = extend.strip()
            try:
                if s.startswith("{"):
                    cfg = json.loads(s)
                    acc = str(cfg.get("account") or "").strip()
                    pwd = str(cfg.get("password") or "").strip()
                    global _ACCOUNT, _PASSWORD
                    if acc:
                        _ACCOUNT = acc
                    if pwd:
                        _PASSWORD = pwd
            except Exception:
                pass

    def _get(self, path, timeout=20):
        for attempt in range(2):
            try:
                r = self.session.get(self.host + path, headers={"User-Agent": _UA}, timeout=timeout)
                if r.status_code == 200:
                    r.encoding = "utf-8"
                    return r.text
            except Exception:
                pass
        return ""

    # ---------- 会话：登录 -> refresh ----------
    def _login(self, force=False):
        st = type(self)._STATE
        now = time.time()
        if not force and st.get("cookies") and st.get("access_exp", 0) > now + 60:
            self.session.cookies.update(st["cookies"])
            return True
        if type(self)._LOGIN_FAIL > now:
            return bool(st.get("cookies"))
        hdr = {"Content-Type": "application/json", "User-Agent": _UA, "Referer": self.host + "/", "Origin": self.host}
        try:
            r = self.session.post(self.host + "/api/session/login",
                                  data=json.dumps({"account": _ACCOUNT, "password": _PASSWORD, "remember": True}),
                                  headers=hdr, timeout=20)
            if not r.ok:
                type(self)._LOGIN_FAIL = now + 10
                return bool(st.get("cookies"))
            # refresh 建立 access token
            rf = self.session.post(self.host + "/api/session/refresh",
                                   headers={"User-Agent": _UA, "Referer": self.host + "/"}, timeout=20)
            data = rf.json() if rf.ok else {}
            st["cookies"] = dict(self.session.cookies)
            st["access_exp"] = (data.get("accessExpiresAt") or (int(time.time() * 1000) + 3600000)) / 1000.0
            return True
        except Exception:
            type(self)._LOGIN_FAIL = now + 10
            return bool(st.get("cookies"))

    # ---------- 解析 SSR HTML ----------
    def _parse_cards(self, html):
        out = []
        # <article class="catalog-card"> ... </article>
        for blk in re.findall(r'<article class="catalog-card".*?</article>', html or "", re.S):
            m = re.search(r'href="/anime/(\d+)"', blk)
            if not m:
                continue
            aid = m.group(1)
            nm = re.search(r'<h2 title="([^"]*)"', blk) or re.search(r'aria-label="查看 ([^"]*)"', blk)
            name = nm.group(1) if nm else ""
            pic = re.search(r'<img src="([^"]+)"', blk)
            cover = pic.group(1) if pic else ""
            badge = re.search(r'class="catalog-badge">([^<]*)<', blk)
            up = re.search(r'更新至 ([^<]*)</span>', blk)
            remark = up.group(1) if up else (badge.group(1) if badge else "")
            out.append({
                "vod_id": aid,
                "vod_name": name,
                "vod_pic": cover,
                "type_name": "动漫",
                "vod_remarks": remark,
            })
        return out

    def _list_path(self, tid, pg):
        tid = str(tid or "all").strip()
        params = []
        if tid == "airing":
            params.append("airing=ongoing")
        elif tid == "2026":
            params.append("quarter=2026-10")
        elif tid == "2025":
            params.append("quarter=2025-10")
        if pg > 1:
            params.append("page=%d" % pg)
        return "/anime" + ("?" + "&".join(params) if params else "")

    # ---------- 六接口 ----------
    def homeContent(self, filter):
        classes = [{"type_id": c["type_id"], "type_name": c["type_name"]} for c in _CLASS]
        filters = {}
        if filter:
            filters["1"] = [
                {"key": "sort", "name": "排序", "value": [{"v": "recent", "n": "最新"}, {"v": "views", "n": "最热"}]},
            ]
        html = self._get("/anime")
        return {"class": classes, "filters": filters, "list": self._parse_cards(html)}

    def homeVideoContent(self):
        return {"list": self._parse_cards(self._get("/anime"))}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        pg = max(pg, 1)
        path = self._list_path(tid, pg)
        if isinstance(extend, dict):
            extra = []
            for k in ("sort", "genre", "category", "studio", "quarter", "airing", "weekday", "director"):
                v = str(extend.get(k) or "").strip()
                if v:
                    extra.append(k + "=" + quote(v))
            if extra:
                path += ("&" if "?" in path else "?") + "&".join(extra)
        html = self._get(path)
        items = self._parse_cards(html)
        # 分页：站点每页 24 条，总页数从 page=N 链接推断
        pages = [int(x) for x in re.findall(r'/anime\?[^"]*page=(\d+)', html)]
        pagecount = max(pages) if pages else (pg + (1 if items else 0))
        return {"page": pg, "pagecount": pagecount, "limit": len(items), "total": 0, "list": items}

    def detailContent(self, ids):
        out = []
        for aid in ids:
            aid = str(aid or "").strip()
            if not aid:
                continue
            html = self._get("/anime/" + aid)
            if not html:
                continue
            # 片名
            nm = re.search(r'<meta property="og:title" content="([^"]*)"', html)
            name = ""
            if nm:
                name = re.sub(r'\s*(在线观看|-\s*更新至.*|·\s*咕咕番).*$', '', nm.group(1)).strip()
            if not name:
                nm2 = re.search(r'<h1[^>]*>([^<]*)</h1>', html)
                name = nm2.group(1) if nm2 else ""
            # 封面
            pic = re.search(r'<meta property="og:image" content="([^"]*)"', html)
            cover = pic.group(1) if pic else ""
            # 简介
            desc = re.search(r'<meta property="og:description" content="([^"]*)"', html)
            content = desc.group(1) if desc else ""
            content = re.sub(r'^《[^》]*》剧情简介[:：]\s*', '', content)
            # 分集：<article class="detail-episode ..."> ... 第N话 ... 标题 ... /watch/aid?episode=ID
            eps = []
            for blk in re.findall(r'<article class="detail-episode.*?</article>', html, re.S):
                epn = re.search(r'class="[^"]*text-primary"[^>]*>(第\d+话)</span>', blk)
                ttl = re.search(r'<h3[^>]*>([^<]*)</h3>', blk)
                href = re.search(r'href="/watch/(\d+)(?:\?episode=(\d+))?"', blk)
                if not href:
                    continue
                ep_id = href.group(2) or "0"
                label = epn.group(1) if epn else "第%d话" % (len(eps) + 1)
                sub = ttl.group(1) if ttl else ""
                if sub:
                    label = label + " " + sub
                eps.append((label, ep_id))
            if not eps:
                # 兜底：无分集块时给一个默认播放（aid|0）
                eps = [("第1话", "0")]
            play_from = ["默认"]
            play_url = ["#".join("%s$%s|%s|0" % (lab, aid, eid) for lab, eid in eps)]
            out.append({
                "vod_id": aid,
                "vod_name": name,
                "vod_pic": cover,
                "type_name": "动漫",
                "vod_content": content,
                "vod_remarks": "更新至%d话" % len(eps),
                "vod_play_from": "$$$".join(play_from),
                "vod_play_url": "$$$".join(play_url),
            })
        return {"list": out}

    def searchContent(self, key, quick, pg="1"):
        key = str(key or "").strip()
        if not key:
            return {"page": 1, "pagecount": 0, "limit": 0, "total": 0, "list": []}
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        path = "/anime?q=" + quote(key) + ("&page=%d" % pg if pg > 1 else "")
        html = self._get(path)
        items = self._parse_cards(html)
        pages = [int(x) for x in re.findall(r'/anime\?[^"]*page=(\d+)', html)]
        pagecount = max(pages) if pages else (pg + (1 if items else 0))
        return {"page": pg, "pagecount": pagecount, "limit": len(items), "total": len(items), "list": items}

    def _validate_media(self, url):
        try:
            if not url.lower().startswith(("http://", "https://")):
                return False
            r = self.session.get(url, headers={"User-Agent": _UA, "Referer": self.host + "/"}, timeout=12, stream=True)
            try:
                head = next(r.iter_content(256), b"")
            finally:
                r.close()
            ctype = str(r.headers.get("Content-Type") or "").lower()
            return bool(r.ok) and (b"#EXTM3U" in head or "mpegurl" in ctype or "vnd.apple" in ctype)
        except Exception:
            return False

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "").strip()
        parts = raw.split("|")
        if len(parts) < 2:
            return {"parse": 0, "playUrl": "", "url": "", "header": self.headers}
        aid, eid = parts[0], parts[1]
        src = parts[2] if len(parts) > 2 else ""
        if not self._login():
            return {"parse": 0, "playUrl": "", "url": "", "header": self.headers}
        params = {"anime": aid, "episode": eid}
        if src and src != "0":
            params["source"] = src
        hdr = {"User-Agent": _UA, "Referer": self.host + "/watch/%s?episode=%s" % (aid, eid), "X-Playback-ID": str(uuid.uuid4())}
        for attempt in range(2):
            try:
                r = self.session.get(self.host + "/api/playback", params=params, headers=hdr, timeout=25)
                if r.status_code == 401 and attempt == 0:
                    self._login(force=True)
                    continue
                if not r.ok:
                    break
                j = r.json()
                url = str(j.get("url") or "")
                if url and j.get("format") in ("m3u8", "mp4"):
                    # 真直链门禁：校验 #EXTM3U / mpegurl；校验失败仍返回直链交由播放器处理
                    self._validate_media(url)
                    return {
                        "parse": 0,
                        "playUrl": "",
                        "url": url,
                        "header": {"User-Agent": _UA, "Referer": self.host + "/", "Origin": self.host},
                    }
            except Exception:
                break
        return {"parse": 0, "playUrl": "", "url": "", "header": self.headers}

    def localProxy(self, param):
        return None
