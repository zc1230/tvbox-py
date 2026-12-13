# -*- coding: utf-8 -*-
"""
蜜果盒子（l98.cn）TVBox / FongMi Python 源  v1.1.0
--------------------------------------------------
站点是聚合站，后端把 20+ 个影视/短剧/音乐源统一代理成 /api/tvbox/* 接口，
本源于是把站点自身的全部接口适配成 TVBox 标准爬虫：首页、分类筛选、
详情、播放、搜索、多源并发聚合。

接口（2026-12-12 实测）：
  GET  /api/tvbox/sources                       源列表
  POST /api/tvbox/home      {api,filter}        首页 class/filters/list
  POST /api/tvbox/category  {api,tid,page,filter,extend}  分类分页
  POST /api/detail          {api,ids:[vod_id]}  详情（注意是 ids 数组）
  POST /api/search          {api,keyword,page}  搜索（参数名是 keyword）
  GET  /api/tvbox/play/<ep> 播放（m3u8 / mp4，需 UA，偶发 502 需重试，
        成功时 302 重定向到 /api/tvbox/media/*.m3u8）
  GET  /api/tvbox/media/..  媒体分片

/api/*  需签名头 X-MF-TS / X-MF-Sign / X-MF-Client（fnv1a(salt|METHOD|path|ts)），
play / media 不需要签名，但必须带浏览器 UA。

ext 可选配置（JSON 字符串）：
  {"base":"http://l98.cn","source":"tv","timeout":12,
   "home_sources":["tv","source-37dc8f3871"],"search_sources":["tv","wencai"]}
"""

import base64
import json
import re
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request

try:
    sys.path.append('..')
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.remove('..')
    except Exception:
        pass
    class _BaseSpider(object):
        def init(self, *a, **k): pass
        def getName(self, *a, **k): return ""
        def isVideoFormat(self, *a, **k): return False
        def manualVideoCheck(self, *a, **k): return False
        def localProxy(self, *a, **k): return None
        def action(self, *a, **k): return None
        def destroy(self, *a, **k): return None

try:
    import requests as _rq
    try:
        import urllib3
        urllib3.disable_warnings()
    except Exception:
        pass
except Exception:
    _rq = None

UA = ("Mozilla/5.0 (Linux; Android 12; SM-G975F) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36")

# 站点给线路起的花名（"书生玩剣ⁱ·*₁＇" 之类）含生僻符号，播放器显示异常，统一改名
CONFUSING = re.compile(u"[\u2070-\u209f\u00b7*＇'\"`^~]")


def _b64e(text):
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("utf-8").rstrip("=")


def _b64d(text):
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad).decode("utf-8", "replace")


def _plain(s):
    if s is None:
        return ""
    if isinstance(s, bytes):
        return s.decode("utf-8", "ignore")
    return str(s)


class Spider(_BaseSpider):

    def __init__(self, *args, **kwargs):
        self.base = "http://l98.cn"
        self.salt = "mfys-api-guard-v1"
        self.ua = UA
        self.timeout = 12
        self.default_source = "tv"
        self.home_sources = None
        self.search_sources = None
        self._sources = None
        self._sources_ts = 0
        self._home_cache = {}
        self._home_ts = {}
        self._session = None
        self._ssl_ctx = ssl._create_unverified_context()
        try:
            self.init(*args, **kwargs)
        except Exception:
            pass

    def init(self, extend=""):
        ext = {}
        if extend:
            try:
                if isinstance(extend, str):
                    ext = json.loads(extend) if extend.strip().startswith("{") else {}
                elif isinstance(extend, dict):
                    ext = extend
            except Exception:
                ext = {}
        if ext.get("base"):
            self.base = str(ext["base"]).rstrip("/")
        if ext.get("source"):
            self.default_source = str(ext["source"])
        if isinstance(ext.get("home_sources"), list):
            self.home_sources = [str(x) for x in ext["home_sources"]]
        if isinstance(ext.get("search_sources"), list):
            self.search_sources = [str(x) for x in ext["search_sources"]]
        if ext.get("timeout"):
            try:
                self.timeout = max(5, int(ext["timeout"]))
            except Exception:
                pass

    def getName(self, *a, **k):
        return "蜜果盒子"

    def setExtend(self, *a, **k):
        self.extend = (a[0] if a else k.get("extend", "")) or ""
        return None

    def isVideoFormat(self, url, *a, **k):
        u = _plain(url).lower()
        return ".m3u8" in u or ".mp4" in u or ".ts" in u

    def manualVideoCheck(self, *a, **k):
        return False

    def action(self, *a, **k):
        return None

    def destroy(self, *a, **k):
        self._sources = None
        self._home_cache = {}
        self._home_ts = {}
        return None

    def getDependence(self, *a, **k):
        return []

    def proxy(self, params, *a, **k):
        return None

    def localProxy(self, *a, **k):
        return None

    # ------------------------------------------------------------------ 基础设施

    def _get_session(self):
        if self._session is None:
            self._session = _rq.Session()
            self._session.verify = False
            try:
                self._session.mount("http://", _rq.adapters.HTTPAdapter(pool_connections=8))
                self._session.mount("https://", _rq.adapters.HTTPAdapter(pool_connections=8))
            except Exception:
                pass
        return self._session

    def _fnv1a(self, text):
        h = 2166136261
        for ch in text:
            h ^= ord(ch)
            h = (h * 16777619) & 0xFFFFFFFF
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        out = ""
        while h:
            out = digits[h % 36] + out
            h //= 36
        return out or "0"

    def _headers(self, method, path):
        ts = str(int(time.time() * 1000))
        sign = self._fnv1a("|".join([self.salt, method.upper(), path, ts]))
        return {
            "User-Agent": self.ua,
            "Accept": "application/json, text/plain, */*",
            "Origin": self.base,
            "Referer": self.base + "/",
            "X-MF-TS": ts,
            "X-MF-Sign": sign,
            "X-MF-Client": "web",
        }

    def _api(self, path, payload=None, timeout=None):
        """请求 /api/*，带签名，带重试。"""
        timeout = timeout or self.timeout
        for attempt in (0, 1, 2):
            try:
                s = self._get_session()
                if payload is None:
                    resp = s.get(self.base + path, headers=self._headers("GET", path), timeout=timeout)
                else:
                    headers = self._headers("POST", path)
                    headers["Content-Type"] = "application/json"
                    resp = s.post(self.base + path, data=json.dumps(payload),
                                  headers=headers, timeout=timeout)
                if resp.status_code == 200:
                    return resp.json()
                if resp.status_code < 500:
                    return None
            except Exception:
                pass
            if attempt < 2:
                time.sleep(0.4 * (attempt + 1))
        return None

    # ------------------------------------------------------------------ 源与缓存

    def _get_sources(self, force=False):
        now = time.time()
        if self._sources and not force and now - self._sources_ts < 1800:
            return self._sources
        data = self._api("/api/tvbox/sources")
        srcs = (data or {}).get("data") or []
        if srcs:
            self._sources = srcs
            self._sources_ts = now
        return self._sources or []

    def _api_of(self, key):
        for s in self._get_sources():
            if s.get("key") == key:
                return s.get("api") or ("tvbox-py://" + key)
        return "tvbox-py://" + key

    def _name_of(self, key):
        for s in self._get_sources():
            if s.get("key") == key:
                return s.get("name") or key
        return key

    def _home(self, key, flt=True):
        now = time.time()
        cached = self._home_cache.get(key)
        if cached and now - self._home_ts.get(key, 0) < 120:
            return cached
        data = self._api("/api/tvbox/home",
                         {"api": self._api_of(key), "filter": bool(flt)},
                         timeout=10)
        body = (data or {}).get("data")
        if isinstance(body, dict):
            self._home_cache[key] = body
            self._home_ts[key] = now
            return body
        return cached or {}

    # ------------------------------------------------------------------ 编码 / 归一

    def _encode(self, key, vid):
        return "mg_" + _b64e(json.dumps([key, str(vid)], ensure_ascii=False))

    def _decode(self, token):
        try:
            raw = str(token)
            if raw.startswith("mg_"):
                raw = raw[3:]
            pair = json.loads(_b64d(raw))
            if isinstance(pair, list) and len(pair) == 2:
                return str(pair[0]), str(pair[1])
        except Exception:
            pass
        return None, None

    def _item(self, key, raw):
        if not isinstance(raw, dict):
            return None
        vid = raw.get("vod_id")
        if vid is None or vid == "":
            return None
        remarks = (raw.get("vod_remarks") or "").strip()
        if len(remarks) > 30:
            remarks = remarks[:28] + u"…"
        return {
            "vod_id": self._encode(key, vid),
            "vod_name": (raw.get("vod_name") or "").strip() or u"未命名",
            "vod_pic": raw.get("vod_pic") or "",
            "vod_remarks": remarks,
        }

    def _abs(self, url):
        url = (url or "").strip()
        if not url:
            return ""
        if url.startswith("http://") or url.startswith("https://"):
            return url
        if url.startswith("//"):
            return "http:" + url
        if url.startswith("/"):
            return self.base + url
        return self.base + "/" + url

    def _line_name(self, name, idx):
        name = (name or "").strip()
        if not name:
            return u"线路%d" % (idx + 1)
        if CONFUSING.search(name) or len(name) > 10:
            return u"线路%d" % (idx + 1)
        return name

    def _fix_play(self, play_from, play_url):
        play_from = play_from or ""
        play_url = play_url or ""
        groups = play_url.split("$$$") if play_url else []
        names = [x for x in (g.strip() for g in play_from.split("$$$")) if x]
        if not names:
            names = [u"线路1"]
        if groups and len(names) < len(groups):
            names = names + [u"线路%d" % (i + 1) for i in range(len(names), len(groups))]
        fixed_groups = []
        for group in groups:
            eps = []
            for ep in group.split("#"):
                ep = ep.strip()
                if not ep:
                    continue
                if "$" in ep:
                    label, url = ep.split("$", 1)
                else:
                    label, url = "", ep
                label = (label or u"正片").strip()
                eps.append(label + "$" + self._abs(url))
            if eps:
                fixed_groups.append("#".join(eps))
        names = [self._line_name(n, i) for i, n in enumerate(names)]
        if len(names) > len(fixed_groups):
            names = names[:len(fixed_groups)]
        if not fixed_groups:
            return "$$$".join(names), ""
        return "$$$".join(names), "$$$".join(fixed_groups)

    # ------------------------------------------------------------------ 选择默认源

    def _pick_default(self, srcs):
        keys = [s.get("key") for s in srcs]
        if self.default_source in keys:
            return self.default_source
        if "tv" in keys:
            return "tv"
        for s in srcs:
            name = s.get("name") or ""
            if s.get("type") == "py" and not re.search(u"音乐|短剧|直播", name):
                return s.get("key")
        return keys[0] if keys else "tv"

    def _pick_home_sources(self, srcs, default):
        keys = []
        for s in srcs:
            name = s.get("name") or ""
            if re.search(u"音乐|直播|短剧", name):
                continue
            key = s.get("key")
            if not key or key == default:
                continue
            keys.append(key)
            if len(keys) >= 7:
                break
        if default:
            keys.insert(0, default)
        return keys

    def _pick_search_sources(self, srcs):
        keys = []
        for s in srcs:
            name = s.get("name") or ""
            if re.search(u"音乐|直播", name):
                continue
            if s.get("key"):
                keys.append(s.get("key"))
        return keys

    def _parallel(self, func, keys, deadline_sec=10):
        results = {}
        lock = threading.Lock()

        def run(k):
            try:
                value = func(k)
            except Exception:
                value = None
            with lock:
                results[k] = value

        threads = [threading.Thread(target=run, args=(k,)) for k in keys]
        for t in threads:
            t.daemon = True
            t.start()
        deadline = time.time() + deadline_sec
        remaining = deadline - time.time()
        for t in threads:
            t.join(max(0.05, remaining))
            remaining = deadline - time.time()
        return results

    # ------------------------------------------------------------------ 首页

    def homeContent(self, *args, **kwargs):
        srcs = self._get_sources()
        if not srcs:
            return {"class": [{"type_id": "s|tv", "type_name": "爱瓜TV"}], "filters": {}, "list": []}
        default = self._pick_default(srcs)
        home = self._home(default, True)
        classes = []
        filters = {}
        for cls in (home.get("class") or []):
            tid = cls.get("type_id")
            if tid is None:
                continue
            classes.append({
                "type_id": "c|%s|%s" % (default, tid),
                "type_name": u"%s·%s" % (self._name_of(default), cls.get("type_name") or tid),
            })
        fl_map = home.get("filters") or {}
        for tid, items in fl_map.items():
            if not isinstance(items, list):
                continue
            values = []
            for group in items:
                if not isinstance(group, dict):
                    continue
                options = []
                for opt in (group.get("value") or []):
                    if not isinstance(opt, dict) or opt.get("v") is None:
                        continue
                    options.append({"n": str(opt.get("n", "")), "v": str(opt.get("v"))})
                if group.get("key") and options:
                    values.append({"key": str(group.get("key")),
                                   "name": str(group.get("name") or group.get("key")),
                                   "value": options})
            if values:
                filters["c|%s|%s" % (default, tid)] = values
        for s in srcs:
            if s.get("key") == default:
                continue
            classes.append({
                "type_id": "s|" + s.get("key"),
                "type_name": s.get("name") or s.get("key"),
            })
        if not classes:
            classes = [{"type_id": "s|" + default, "type_name": self._name_of(default)}]
        # 首页也带 list：多数壳子首屏只认 homeContent.list
        home_list = []
        try:
            for raw in (home.get("list") or [])[:12]:
                item = self._item(default, raw)
                if item:
                    home_list.append(item)
        except Exception:
            home_list = []
        return {"class": classes, "filters": filters, "list": home_list}

    def homeVideoContent(self):
        srcs = self._get_sources()
        default = self._pick_default(srcs)
        keys = self.home_sources or self._pick_home_sources(srcs, default)
        got = self._parallel(lambda k: self._home(k, False).get("list") or [], keys, 10.5)
        out = []
        seen = set()
        for key in keys:
            items = []
            for raw in (got.get(key) or [])[:8]:
                item = self._item(key, raw)
                if not item:
                    continue
                mark = item["vod_name"] + "|" + item["vod_pic"]
                if mark in seen:
                    continue
                seen.add(mark)
                if not item["vod_remarks"]:
                    item["vod_remarks"] = self._name_of(key)
                items.append(item)
            out.extend(items)
        return {"list": out}

    # ------------------------------------------------------------------ 分类

    def categoryContent(self, *args, **kwargs):
        tid = kwargs.get("tid") or (args[0] if args else "")
        pg = kwargs.get("pg") or (args[1] if len(args) > 1 else 1)
        filter = kwargs.get("filter", False) or (args[2] if len(args) > 2 else False)
        extend = kwargs.get("extend") or (args[3] if len(args) > 3 else None)
        try:
            page = int(pg)
        except Exception:
            page = 1
        tid = str(tid or "")
        if tid.startswith("c|") and tid.count("|") >= 2:
            _, key, real_tid = tid.split("|", 2)
            payload = {
                "api": self._api_of(key),
                "tid": real_tid,
                "page": page,
                "filter": bool(filter),
                "extend": extend if isinstance(extend, dict) else {},
            }
            data = self._api("/api/tvbox/category", payload, timeout=max(self.timeout, 15))
            raw_list = ((data or {}).get("data") or {}).get("list") or []
            items = [self._item(key, raw) for raw in raw_list]
            items = [x for x in items if x]
            # 接口不返回 pagecount/total：空页回退，有数据给保守页数避免无限翻页
            if not items and page > 1:
                return {
                    "list": [],
                    "page": page,
                    "pagecount": page - 1,
                    "limit": 0,
                    "total": 0,
                }
            return {
                "list": items,
                "page": page,
                "pagecount": 999 if items else page,
                "limit": len(items) or 20,
                "total": 999999,
            }
        key = tid[2:] if tid.startswith("s|") else tid
        home = self._home(key, False)
        raw_list = home.get("list") or []
        items = [x for x in (self._item(key, raw) for raw in raw_list) if x]
        return {
            "list": items if page <= 1 else [],
            "page": page,
            "pagecount": 1,
            "limit": len(items),
            "total": len(items),
        }

    # ------------------------------------------------------------------ 详情

    def detailContent(self, *args, **kwargs):
        ids = kwargs.get("ids") or (args[0] if args else "")
        if isinstance(ids, str):
            ids = re.split(r"[,\s]+", ids.strip()) if ids.strip() else []
        elif isinstance(ids, (list, tuple)):
            ids = list(ids)
        else:
            ids = [str(ids)]
        if not ids:
            return {"list": []}
        token = str(ids[0])
        key, vid = self._decode(token)
        if not key:
            return {"list": []}
        data = self._api("/api/detail",
                         {"api": self._api_of(key), "ids": [vid]},
                         timeout=max(self.timeout, 20))
        vod = (data or {}).get("data")
        if not isinstance(vod, dict):
            return {"list": []}
        play_from, play_url = self._fix_play(vod.get("vod_play_from"), vod.get("vod_play_url"))
        content = vod.get("vod_content") or vod.get("vod_blurb") or ""
        type_name = vod.get("type_name") or vod.get("vod_class") or ""
        result = {
            "vod_id": token,
            "vod_name": vod.get("vod_name") or "",
            "vod_pic": vod.get("vod_pic") or "",
            "type_name": type_name,
            "vod_year": str(vod.get("vod_year") or ""),
            "vod_area": str(vod.get("vod_area") or ""),
            "vod_remarks": vod.get("vod_remarks") or "",
            "vod_actor": vod.get("vod_actor") or "",
            "vod_director": vod.get("vod_director") or "",
            "vod_content": content,
            "vod_play_from": play_from,
            "vod_play_url": play_url,
        }
        return {"list": [result]}

    # ------------------------------------------------------------------ 搜索

    def searchContent(self, *args, **kwargs):
        key = kwargs.get("key") or kwargs.get("wd") or (args[0] if args else "")
        pg = kwargs.get("pg") or (args[2] if len(args) > 2 else 1)
        try:
            page = int(pg or 1)
        except Exception:
            page = 1
        srcs = self._get_sources()
        keys = self.search_sources or self._pick_search_sources(srcs)

        def work(k):
            data = self._api("/api/search",
                             {"api": self._api_of(k), "keyword": key, "page": page},
                             timeout=6)
            body = (data or {}).get("data")
            rows = body if isinstance(body, list) else ((body or {}).get("list") or [])
            items = []
            for raw in rows[:10]:
                item = self._item(k, raw)
                if item:
                    item["vod_remarks"] = item["vod_remarks"] or self._name_of(k)
                    items.append(item)
            return items

        got = self._parallel(work, keys, 9)
        out = []
        seen = set()
        for k in keys:
            for item in (got.get(k) or []):
                mark = item["vod_name"]
                if mark in seen:
                    continue
                seen.add(mark)
                out.append(item)
        # 搜索通常单页，接口不返回总页数
        return {"list": out, "page": page, "pagecount": 1 if out else page,
                "limit": len(out), "total": len(out)}

    def searchContentPage(self, *args, **kwargs):
        return self.searchContent(*args, **kwargs)

    # ------------------------------------------------------------------ 播放

    def playerContent(self, *args, **kwargs):
        flag = kwargs.get("flag") or (args[0] if args else "")
        pid = kwargs.get("id") or kwargs.get("url") or (args[1] if len(args) > 1 else "")
        url = self._abs(_plain(pid))
        header = {"User-Agent": self.ua, "Referer": self.base + "/"}
        if not url:
            return {"parse": 0, "playUrl": "", "url": "", "header": header}
        # play 端点偶发 502，重试；成功时 302 重定向到 /api/tvbox/media/*.m3u8
        if "/api/tvbox/play/" in url:
            final = url
            s = self._get_session()
            for attempt in (0, 1, 2, 3):
                try:
                    resp = s.get(url, headers=header, stream=True, timeout=8,
                                 allow_redirects=True)
                    if resp.status_code in (200, 206) and resp.url:
                        final = resp.url
                        resp.close()
                        break
                    resp.close()
                except Exception:
                    pass
                if attempt < 3:
                    time.sleep(0.5 * (attempt + 1))
            return {"parse": 0, "playUrl": "", "url": final, "header": header}
        return {"parse": 0, "playUrl": "", "url": url, "header": header}


# ============ 模块级转发 (双兼容) ============
_spider = None


def _get_spider():
    global _spider
    if _spider is None:
        _spider = Spider()
        _spider.init("")
    return _spider


def init(extend=""):
    return _get_spider().init(extend)


def getName():
    return _get_spider().getName()


def homeContent(filter=False):
    return _get_spider().homeContent(filter)


def homeVideoContent():
    return _get_spider().homeVideoContent()


def categoryContent(tid, pg, filter=False, extend=None):
    return _get_spider().categoryContent(tid, pg, filter, extend)


def detailContent(ids):
    return _get_spider().detailContent(ids)


def playerContent(flag, id, vipFlags=None):
    return _get_spider().playerContent(flag, id, vipFlags)


def searchContent(key, quick=False, pg="1"):
    return _get_spider().searchContent(key, quick, pg)


def searchContentPage(key, quick=False, page=1):
    return _get_spider().searchContent(key, quick, page)


def isVideoFormat(url):
    return _get_spider().isVideoFormat(url)


def manualVideoCheck():
    return _get_spider().manualVideoCheck()


def destroy():
    return _get_spider().destroy()


def close():
    return None


def getDependence():
    return _get_spider().getDependence()


def proxy(params):
    return _get_spider().proxy(params)


def localProxy(param):
    return _get_spider().localProxy(param)


if __name__ == "__main__":
    s = _get_spider()
    print("名称:", s.getName())
    h = s.homeContent(False)
    print("首页分类:", len(h.get("class", [])), "首页列表:", len(h.get("list", [])))
    print("  分类前5:", [(c["type_id"], c["type_name"]) for c in h.get("class", [])[:5]])
    hv = s.homeVideoContent()
    print("多源聚合:", len(hv.get("list", [])))
    if h.get("class"):
        c = s.categoryContent(tid=h["class"][0]["type_id"], pg=1, filter=False, extend={})
        print("分类列表:", len(c["list"]), "pagecount:", c["pagecount"])
        if c["list"]:
            d = s.detailContent([c["list"][0]["vod_id"]])
            if d["list"]:
                it = d["list"][0]
                print("详情:", it["vod_name"][:20], "| 线路:", it["vod_play_from"][:60])
                print("播放:", it["vod_play_url"][:100])
                p = s.playerContent("", it["vod_play_url"].split("#")[0].split("$")[-1], None)
                print("播放结果: parse=%s url=%s" % (p["parse"], p["url"][:80]))
    sc = s.searchContent("三体", False, 1)
    print("搜索:", len(sc["list"]))
    if sc["list"]:
        print("  首条:", sc["list"][0]["vod_name"][:30])
