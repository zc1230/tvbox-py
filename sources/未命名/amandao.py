# -*- coding: utf-8 -*-
# 爱漫岛 · x99dh 导航「优选访问」动态线路 Python 源（T4 / 羊壳）
#
# 网站定性：MacCMS10 定制模板 + 18comic(JM) 阅读器（本站是漫画站，一本 = 一「集」= N 页图）
#   /vodshow/{cid}--------{pg}---.html   列表，每页 60 条（/vodtype/{id}-{pg}.html 分页是死的）
#   /voddetail/{id}.html                 详情：标题 / 封面 data-original / 年份 / 地区 / 状态 / 作家
#   /vodplay-{vid}-1-1.html              播放页：var player_aaaa 内嵌 url JSON {aid,s2,scramble_id}
#   页图 /jmpimg/cdn-msp.{dom_string}/media/photos/{aid}/{0000N}.webp → 301 到 simg-71 CDN 明文 webp
#
# 线路：导航页 encodedData → base64 → unquote → JSON，取 amdcomic 条目的 urls[].testUrl
#       并发 GET {mirror}/status.html?ts=ms，正文 ok 判活，延迟最低者为 base
import base64
import html as _html
import json
import re
import threading
import time
import urllib.parse

import requests

from base.spider import Spider

NAV_PAGES = [
    "https://x99dh.github.io/",
    "https://99dh.one/",
    "https://99dh.sbs/",
]
NAV_KEY = "amdcomic"          # 站点表里按 url 域名片段匹配（name 是中文「爱漫岛」）
SEED_HOSTS = [
    "www.amdcomic.art", "www.amdcomic.one", "www.amdcomic.ws",
    "amdcomic.art", "amdcomic.one", "amdcomic.ws",
]

# 移动 UA 是硬要求：桌面 UA 打 / 得 500「站点维护中」，/index.php/vod/... 得 503
UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/129.0.0.0 Mobile Safari/537.36")

HOST_TTL = 1200
NAV_TTL = 1800
BAD_TTL = 600
PROBE_TO = 4
PROBE_BUDGET = 3.6
PROBE_OK = 2
PAGE_SIZE = 60

# 实测只有 1/2/6/7/8/9 能出列表（3 短篇、4 韩漫 连续 503），按「没数据不占位」只写能用的
CATS = [
    ("1", "同人", "最新同人"),
    ("2", "单本", "最新单本"),
    ("6", "校园", "最新校园"),
    ("7", "幻想", "最新幻想"),
    ("8", "都市", "最新都市"),
    ("9", "搞笑", "最新搞笑"),
]

_HDR = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
}


class Spider(Spider):  # noqa: F811
    def getName(self):
        return "amandao漫画"

    def init(self, extend=""):
        self._host = ""
        self._host_at = 0.0
        self._bad = {}
        self._nav = None
        self._nav_at = 0.0
        self._sess = requests.Session()
        self._sess.headers.update(_HDR)

    # ---------------------------------------------------------- 线路
    def _nav_hosts(self):
        now = time.time()
        if self._nav is not None and now - self._nav_at < NAV_TTL:
            return self._nav
        hosts = []
        for page in NAV_PAGES:
            try:
                r = self._sess.get(page, timeout=8)
                m = re.search(r"encodedData\s*=\s*'([A-Za-z0-9+/=]{100,})'", r.text or "")
                if not m:
                    continue
                raw = base64.b64decode(m.group(1)).decode("utf-8", "ignore")
                for it in json.loads(urllib.parse.unquote(raw)):
                    name = str(it.get("name", ""))
                    url = str(it.get("url", ""))
                    if NAV_KEY not in url.lower() and "爱漫" not in name:
                        continue
                    for u in it.get("urls") or []:
                        h = urllib.parse.urlparse(str(u.get("testUrl") or "")).netloc
                        if h and h not in hosts:
                            hosts.append(h)
            except Exception:
                continue
            if hosts:
                break
        if not hosts:
            hosts = list(SEED_HOSTS)
        self._nav, self._nav_at = hosts, now
        return hosts

    def _probe(self, hosts):
        res = []
        lock = threading.Lock()

        def one(h):
            t0 = time.time()
            try:
                r = self._sess.get("https://%s/status.html?ts=%d" % (h, int(t0 * 1000)),
                                   timeout=PROBE_TO)
                if r.status_code == 200 and (r.text or "").strip().lower() == "ok":
                    with lock:
                        res.append((time.time() - t0, h))
            except Exception:
                return

        ths = [threading.Thread(target=one, args=(h,), daemon=True) for h in hosts]
        for t in ths:
            t.start()
        end = time.time() + PROBE_BUDGET
        while time.time() < end:
            with lock:
                if len(res) >= PROBE_OK:
                    break
            time.sleep(0.05)
        with lock:
            return [h for _, h in sorted(res)]

    def _base(self):
        now = time.time()
        if self._host and now - self._host_at < HOST_TTL and self._bad.get(self._host, 0) < now:
            return "https://" + self._host
        hosts = [h for h in self._nav_hosts() if self._bad.get(h, 0) < now]
        good = self._probe(hosts)
        if good:
            self._host, self._host_at = good[0], now
        else:
            self._host = self._host or (hosts[0] if hosts else SEED_HOSTS[0])
            self._host_at = now - HOST_TTL + 60
        return "https://" + self._host

    def _drop(self, base):
        h = urllib.parse.urlparse(base).netloc
        self._bad[h] = time.time() + BAD_TTL
        if h == self._host:
            self._host = ""

    def _get(self, path, tries=3, timeout=8):
        # 503/502 = 该站限流，就地短退避（换镜像反而更慢）；连接异常才换线路
        for i in range(tries):
            base = self._base()
            url = path if path.startswith("http") else base + path
            try:
                r = self._sess.get(url, timeout=(5, timeout), allow_redirects=True)
                if r.status_code == 200 and r.text and len(r.text) > 800:
                    return r.text
                if r.status_code in (429, 500, 502, 503, 504):
                    if i < tries - 1:
                        time.sleep(1.0 * (i + 1))
                        continue
                    return ""
                if r.status_code in (403, 404, 410):
                    return ""
            except Exception:
                self._drop(base)
                continue
        return ""

    # ---------------------------------------------------------- 解析
    @staticmethod
    def _clean(s):
        s = re.sub(r"<[^>]+>", "", s or "")
        s = re.sub(r"&nbsp;?", " ", s)
        return re.sub(r"\s+", " ", _html.unescape(s)).strip()

    def _cards(self, t):
        # 列表页卡片 class=vodlist_item，搜索结果页是 searchlist_item，两种都要吃
        segs = re.split(r'<li class="(?:vodlist_item|searchlist_item)', t or "")
        if len(segs) < 2:
            segs = re.split(r"<li[ >]", t or "")
        out, seen = [], set()
        for seg in segs[1:]:
            m = re.search(r'href="/voddetail/(\d+)\.html"', seg)
            if not m:
                continue
            vid = m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            mt = re.search(r'class="vodlist_title"[^>]*>\s*<a[^>]*title="([^"]{1,200})"', seg)
            if not mt:
                mt = re.search(r'title="([^"]{1,200})"', seg)
            mp = re.search(r'data-original="(https?://[^"]+)"', seg)
            if not mp:
                mp = re.search(r'data-original="(//[^"]+)"', seg)
            rem = re.search(r'class="pic_text text_right">([^<]{1,20})<', seg)
            sub = re.search(r'class="vodlist_sub">([^<]{0,80})<', seg)
            out.append({
                "vod_id": vid,
                "vod_name": self._clean(mt.group(1)) if mt else vid,
                "vod_pic": (mp.group(1) if mp else ""),
                "vod_remarks": self._clean(rem.group(1)) if rem else "",
                "vod_actor": self._clean(sub.group(1)) if sub else "",
            })
        return out

    # ---------------------------------------------------------- 接口
    def homeContent(self, filter=False, **kw):
        return {"class": [{"type_id": c[0], "type_name": c[1] + "（" + c[2] + "）",
                           "type_flag": "1"} for c in CATS], "filters": {}}

    def homeVideoContent(self):
        return {"list": self._cards(self._get("/vodshow/1--------1---.html"))[:40]}

    def categoryContent(self, tid, pg, filter=False, extend=None, **kw):
        pg = max(1, int(pg or 1))
        cid = str(tid or "1").split("/")[0]
        t = self._get("/vodshow/%s--------%d---.html" % (cid, pg))
        lst = self._cards(t)
        pc = pg + 1 if len(lst) >= PAGE_SIZE - 5 and pg < 200 else pg
        return {"list": lst, "page": pg, "pagecount": pc, "limit": PAGE_SIZE,
                "total": len(lst) if pc == pg else pc * PAGE_SIZE}

    def detailContent(self, ids, **kw):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids).split("/")[0]
        t = self._get("/voddetail/%s.html" % vid)
        if not t:
            return {"list": []}
        m = re.search(r"<title>([^<]{1,200}?)</title>", t)
        name = self._clean(m.group(1)) if m else vid
        name = re.sub(r"\s*[-_]\s*爱漫岛\s*$", "", name)
        name = re.sub(r"_更新至第\d+集$", "", name)
        pic = ""
        mp = re.search(r'class="vodlist_thumb[^"]*"[^>]+data-original="([^"]+)"', t)
        if mp:
            pic = mp.group(1)
        year = ""
        my = re.search(r'年份：</span><a[^>]*>(\d{4})</a>', t)
        if my:
            year = my.group(1)
        area = ""
        ma = re.search(r'地区：</span><a[^>]*>([^<]{1,12})</a>', t)
        if ma:
            area = self._clean(ma.group(1))
        state = ""
        mst = re.search(r'状态：</span><span[^>]*>([^<]{1,24})<', t)
        if mst:
            state = self._clean(mst.group(1))
        author = ""
        mau = re.search(r'作家：</span><a[^>]*>([^<]{1,60})</a>', t)
        if mau:
            author = self._clean(mau.group(1))
        tags = []
        for m2 in re.finditer(r'类型：</span><a[^>]*>([^<]{1,12})</a>', t):
            nm = self._clean(m2.group(1))
            if nm and nm not in tags:
                tags.append(nm)
        desc = []
        if state:
            desc.append("状态 " + state)
        if year:
            desc.append("年份 " + year)
        if area:
            desc.append("地区 " + area)
        desc.append("本站为漫画源：点击播放会打开站内阅读器，逐页翻看")
        return {"list": [{
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_year": year,
            "vod_area": area,
            "vod_remarks": state,
            "vod_actor": author,
            "vod_director": author,
            "vod_content": "　".join(desc),
            "vod_play_from": "网页阅读",
            "vod_play_url": "打开阅读器$" + vid,
        }]}

    def searchContent(self, key, quick=False, pg="1", **kw):
        kw_ = urllib.parse.quote(str(key or "").strip())
        pg = max(1, int(pg or 1))
        t = self._get("/vodsearch/%s----------%d---.html" % (kw_, pg))
        lst = self._cards(t)
        if not lst and pg > 1:
            return {"list": [], "page": pg, "pagecount": pg, "limit": PAGE_SIZE, "total": 0}
        # 该站搜索第 2 页会回落到默认清单，实测只有前 29 条是真命中
        pc = 1 if pg == 1 and len(lst) < 40 else pg + 1
        return {"list": lst, "page": pg, "pagecount": pc, "limit": PAGE_SIZE,
                "total": len(lst) if pc == pg else pc * PAGE_SIZE}

    def playerContent(self, flag, id, vipFlags=None, **kw):
        vid = str(id).split("/")[0]
        base = self._base()
        page = "/vodplay-%s-1-1.html" % vid
        t = self._get(page)
        if not t:
            return {"parse": 1, "url": base + page, "header": {"User-Agent": UA}}
        info = self._player_info(t)
        url = info.get("read_url") or (base + page)
        header = {"User-Agent": UA, "Referer": base + "/"}
        if info.get("aid") and info.get("s2"):
            # 漫画站没有视频流：把阅读页交给壳的 webview（parse:1），
            # 同时把第 1 页图片直链塞进 header 供壳端看图兜底
            header["X-Page-Count"] = str(info["s2"])
            header["X-First-Page"] = info.get("first_pic") or ""
        return {"parse": 1, "url": url, "header": header}

    def _player_info(self, t):
        out = {}
        try:
            m = re.search(r"var player_aaaa\s*=\s*\{", t)
            if not m:
                return out
            j = t.index("{", m.end() - 1)
            data, _ = json.JSONDecoder().raw_decode(t[j:])
            inner = json.loads(data.get("url") or "{}")
            aid = str(inner.get("aid") or "")
            s2 = int(inner.get("s2") or 0)
            doms = re.findall(r"dom_string = '([^']+)'", t)
            dom = doms[-1] if doms else ""
            out["aid"], out["s2"] = aid, s2
            if aid and dom:
                out["first_pic"] = ("https://simg-71.vcwinford.cc/28,l2wte2PjdCFYm0IO8X_v1qNULQAU"
                                    "/media/photos/%s/%s.webp" % (aid, self._name1(1)))
        except Exception:
            pass
        return out

    @staticmethod
    def _name1(k):
        if k < 10:
            return "0000%d" % k
        if k < 100:
            return "000%d" % k
        if k < 1000:
            return "00%d" % k
        return str(k)

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return None
