# -*- coding: utf-8 -*-
# Jable · x99dh 导航「优选访问」动态线路 Python 源（T4 / 羊壳）
#
# 数据来源（全部运行时解析，不写死可用域名）：
#   1) 导航页 https://x99dh.github.io/ 把整张站点表 base64 藏在 encodedData 里；
#      JSON 形如 [{name, url, urls:[{testUrl:"https://<mirror>/status.html", url:"https://<mirror>/enter"}]}]
#   2) 站点的「优选访问」= 并发 GET <mirror>/status.html?ts=now，正文为 ok 即活；
#      延迟 = 单程耗时，取最小者 → 打开 <mirror>/enter（镜像本站同一套应用，路径通用）
#   本源照抄这套判活逻辑：并发探活 → 取延迟最低镜像作为 base，缓存 HOST_TTL 后自动重选，
#   某条线在真实请求里失效就立刻拉黑并换线，因此域名轮换不会让源过期。
#
# 结构：
#   列表 /latest-updates/{pg}/  /hot/{pg}/  /categories/{slug}/{pg}/  /search/{kw}/{pg}/
#   详情 /videos/{slug}/  →  var hlsUrl = '/pumpres/.../xxx.m3u8'（AES-128，KEY 为同目录相对地址）
#   卡片 .video-img-box → a[href$=/videos/slug/] + img[data-src] + h6.title + span.label(时长)
import base64
import html as _html
import json
import re
import threading
import time
import urllib.parse

import requests

from base.spider import Spider

# ---------------------------------------------------------------- 常量
NAV_PAGES = [
    "https://x99dh.github.io/",
    "https://99dh.one/",
    "https://99dh.sbs/",
]
NAV_KEY = "jable"

# 导航页长期不可达时的种子线（与导航页 urls 同构，仅用于探活，不直接当 base 用）
SEED_HOSTS = [
    "jable02.net", "jable02.com", "jable01.com", "jable666.com", "jable666.net",
    "jable01.net", "jable888.net", "jable1.net", "jable888.com", "jable1.com",
    "jable.cfd", "91jable.top", "91jable.icu", "jable1.cc", "jable1.xyz",
    "jable1.lat", "jable1.vip", "jable18.top",
]

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

HOST_TTL = 1200      # 选中线路复用时长（秒）
NAV_TTL = 1800       # 导航页站点表缓存
CAT_TTL = 21600      # 分类表缓存
BAD_TTL = 600        # 失效线路拉黑时长
PROBE_TO = 4         # 单线探活超时
PROBE_BUDGET = 3.2   # 探活总预算（秒）：冷启动一次 TLS 要 1.4s，预算给足
PROBE_OK = 2         # 拿到几条 ok 就收工，按已到者取最快
PAGE_SIZE = 24       # 列表每页实际条数

FALLBACK_CATS = [
    ("bdsm", "主奴调教"), ("sex-only", "直接开啪"), ("chinese-subtitle", "中文字幕"),
    ("insult", "凌辱快感"), ("uniform", "制服诱惑"), ("roleplay", "角色剧情"),
    ("private-cam", "盗摄偷拍"), ("uncensored", "无码解放"), ("pov", "男友视角"),
    ("groupsex", "多P群交"), ("pantyhose", "丝袜美腿"), ("lesbian", "女同欢愉"),
]


class Spider(Spider):
    # 跨实例共享：壳端可能反复 new Spider()
    _ST = {"host": "", "host_ts": 0.0, "lines": [], "lines_ts": 0.0,
           "cats": [], "cats_ts": 0.0, "bad": {}, "hot": ("", 0.0)}

    def init(self, extend=""):
        self.extend = extend if isinstance(extend, str) else ""
        self.timeout = 12
        self.s = requests.session()
        self.s.headers.update({
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,ja;q=0.8,en;q=0.7",
        })
        # extend 里给了线路就直接用（调试通道）
        if self.extend and "." in self.extend and " " not in self.extend:
            h = re.sub(r"^https?://", "", self.extend.strip()).split("/")[0]
            if h:
                self._ST["host"] = h
                self._ST["host_ts"] = time.time() + HOST_TTL * 3

    def getName(self):
        return "Jable"

    # ------------------------------------------------------------ 优选线路
    def _get(self, url, ref="", timeout=0):
        hdr = {"Referer": ref} if ref else {}
        try:
            r = self.s.get(url, headers=hdr, timeout=timeout or self.timeout)
        except Exception:
            try:
                r = self.s.get(url, headers=hdr, timeout=timeout or self.timeout, verify=False)
            except Exception:
                return ""
        if r.status_code != 200:
            return ""
        r.encoding = "utf-8"
        return r.text or ""

    def _site_lines(self):
        st = self._ST
        now = time.time()
        if st["lines"] and now - st["lines_ts"] < NAV_TTL:
            return list(st["lines"])
        lines = []
        for nav in NAV_PAGES:
            txt = self._get(nav, timeout=8)
            if not txt:
                continue
            lines = self._parse_nav(txt)
            if lines:
                break
        if not lines:
            lines = [(h, "https://%s/status.html" % h) for h in SEED_HOSTS]
        st["lines"], st["lines_ts"] = lines, now
        return list(lines)

    def _parse_nav(self, txt):
        m = (re.search(r"encodedData\s*=\s*'([A-Za-z0-9+/=]{100,})'", txt)
             or re.search(r'encodedData\s*=\s*"([A-Za-z0-9+/=]{100,})"', txt))
        if not m:
            return []
        try:
            raw = urllib.parse.unquote(base64.b64decode(m.group(1)).decode("utf-8", "ignore"))
            data = json.loads(raw)
        except Exception:
            return []
        out = []
        for it in (data if isinstance(data, list) else []):
            if not isinstance(it, dict):
                continue
            urls = it.get("urls") or []
            blob = " ".join([str(it.get("name", "")), str(it.get("url", ""))] +
                            [str(x.get("url", "")) for x in urls if isinstance(x, dict)]).lower()
            if NAV_KEY not in blob:
                continue
            for x in urls:
                if not isinstance(x, dict):
                    continue
                tu = str(x.get("testUrl") or "").strip()
                host = re.sub(r"^https?://", "", tu).split("/")[0]
                if host and tu.startswith("http"):
                    out.append((host, tu))
        return out

    def _probe(self, cands):
        """照抄导航站优选逻辑：并发打 status.html，正文 ok 才算活，取延迟最低。
        带总预算 —— 慢线不等，先到的几条里挑最快。"""
        got, lock = [], threading.Lock()

        def one(host, test):
            t0 = time.time()
            try:
                r = self.s.get(test, params={"ts": str(int(t0 * 1000))},
                               headers={"Referer": "https://%s/" % host}, timeout=PROBE_TO)
                if r.status_code == 200 and r.text.strip().lower().startswith("ok"):
                    with lock:
                        got.append((host, (time.time() - t0) * 1000.0))
            except Exception:
                pass

        for h, u in cands:
            threading.Thread(target=one, args=(h, u), daemon=True).start()
        deadline = time.time() + PROBE_BUDGET
        while time.time() < deadline:
            time.sleep(0.05)
            with lock:
                if len(got) >= PROBE_OK:
                    break
        with lock:
            hits = sorted(got, key=lambda x: x[1])
        return [x[0] for x in hits]

    def _pick(self):
        st = self._ST
        now = time.time()
        lines = self._site_lines()
        cands = [(h, u) for h, u in lines if now - st["bad"].get(h, 0) > BAD_TTL]
        if not cands:
            st["bad"] = {}
            cands = lines
        best = self._probe(cands)
        return best[0] if best else ""

    def _base(self):
        st = self._ST
        now = time.time()
        if st["host"] and now - st["host_ts"] < HOST_TTL:
            return "https://" + st["host"]
        # 优选没跑出结果（冷启动 DNS/TLS 慢）也不能空手，退种子线，下一轮再挑
        host = self._pick() or (SEED_HOSTS[0] if SEED_HOSTS else "")
        if host:
            st["host"], st["host_ts"] = host, now
            return "https://" + host
        if st["host"]:
            st["host_ts"] = now
            return "https://" + st["host"]
        return ""

    def _drop(self):
        st = self._ST
        if st["host"]:
            st["bad"][st["host"]] = time.time()
        st["host"], st["host_ts"] = "", 0.0

    def _page(self, path):
        for _ in range(2):
            base = self._base()
            if not base:
                return ""
            url = base + path if path.startswith("/") else path
            txt = self._get(url, ref=base + "/")
            if txt and len(txt) > 2000:
                return txt
            self._drop()
        return ""

    # ------------------------------------------------------------ 解析
    def _find(self, pat, txt):
        m = re.search(pat, txt or "", re.S)
        return _html.unescape(m.group(1)).strip() if m else ""

    def _clean(self, s):
        s = re.sub(r"<[^>]+>", " ", s or "")
        return re.sub(r"\s+", " ", _html.unescape(s)).strip()

    def _cards(self, txt):
        out, seen = [], set()
        if not txt:
            return out
        for ch in txt.split('<div class="video-img-box')[1:]:
            m = re.search(r'href="[^"]*?/videos/([a-z0-9\-]+)/"', ch)
            if not m:
                continue
            vid = m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            pic = self._find(r'data-src="([^"]+)"', ch) or self._find(r'src="(https?://[^"]+)"', ch)
            name = self._clean(self._find(r'<h6 class="title">[\s\S]{0,200}?<a[^>]*>([\s\S]*?)</a>', ch))
            rem = self._clean(self._find(r'<span class="label">([^<]+)</span>', ch))
            out.append({"vod_id": "/videos/%s/" % vid, "vod_name": name or vid.upper(),
                        "vod_pic": pic, "vod_remarks": rem})
        return out

    def _pages(self, txt, pg, n):
        """总页数：优先读分页条里的最大页码（含末页链接），读不到才用满页 +1 推。"""
        blk = self._find(r'(<ul class="pagination">[\s\S]*?</ul>)', txt)
        nums = [int(x) for x in re.findall(r"/(\d{1,5})/", blk)] if blk else []
        if not nums:
            nums = [int(x) for x in re.findall(r'class="page-link"[^>]*>\s*(\d{1,5})\s*<', txt or "")]
        mx = max(nums) if nums else 0
        if mx >= pg:
            return mx
        return pg + 1 if n >= 20 else pg

    def _classes(self):
        st = self._ST
        now = time.time()
        if st["cats"] and now - st["cats_ts"] < CAT_TTL:
            return list(st["cats"])
        cats = []
        txt = self._page("/categories/")
        if txt:
            for slug, name in re.findall(
                    r'href="(?:https?://[^"]*?)?/categories/([a-z0-9\-]+)/"[\s\S]{0,400}?<h4>([^<]+)</h4>', txt):
                if (slug, name.strip()) not in cats:
                    cats.append((slug, name.strip()))
        if not cats:
            cats = list(FALLBACK_CATS)
        st["cats"], st["cats_ts"] = cats, now
        return list(cats)

    # ------------------------------------------------------------ 六接口
    def homeContent(self, filter):
        classes = [
            {"type_id": "new", "type_name": "新片优先"},
            {"type_id": "hot", "type_name": "热度优先"},
        ]
        for slug, name in self._classes():
            classes.append({"type_id": "c:" + slug, "type_name": name})
        return {"class": classes}

    def homeVideoContent(self):
        st = self._ST
        now = time.time()
        if st["hot"][0] and now - st["hot"][1] < 300:
            return {"list": st["hot"][0]}
        lst = self._cards(self._page("/hot/"))
        if lst:
            st["hot"] = (lst, now)
        return {"list": lst}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            p = max(1, int(pg))
        except Exception:
            p = 1
        if tid == "new":
            path = "/latest-updates/%d/" % p
        elif tid == "hot":
            path = "/hot/%d/" % p
        elif str(tid).startswith("c:"):
            path = "/categories/%s/%d/" % (str(tid)[2:], p)
        else:
            path = "/latest-updates/%d/" % p
        txt = self._page(path)
        lst = self._cards(txt)
        return {"page": p, "pagecount": self._pages(txt, p, len(lst)),
                "limit": PAGE_SIZE, "total": len(lst), "list": lst}

    def detailContent(self, ids):
        pid = ids[0] if isinstance(ids, (list, tuple)) and ids else str(ids)
        pid = str(pid).strip()
        if not pid.startswith("/videos/"):
            m = re.search(r"/videos/([a-z0-9\-]+)", pid)
            pid = "/videos/%s/" % m.group(1) if m else pid
        if not pid.endswith("/"):
            pid += "/"
        txt = self._page(pid)
        if not txt:
            return {"list": []}
        name = self._clean(self._find(r'<div class="header-left">\s*<h4[^>]*>([\s\S]*?)</h4>', txt))
        if not name:
            name = self._clean(self._find(r'<meta property="og:title" content="([^"]*)"', txt))
        pic = self._find(r'<meta property="og:image" content="([^"]*)"', txt)
        if not pic:
            pic = self._find(r"var posterUrl\s*=\s*'([^']+)'", txt)
        hls = self._find(r"var hlsUrl\s*=\s*'([^']+)'", txt) or self._find(r'"hlsUrl"\s*:\s*"([^"]+)"', txt)
        if hls.startswith("/"):
            hls = self._base() + hls
        elif hls.startswith("//"):
            hls = "https:" + hls
        date = self._find(r"上市于\s*([\d\-]{6,10})", txt)
        models = []
        for blk in re.findall(r'<div class="models">([\s\S]*?)</div>', txt):
            for n in re.findall(r'title="([^"]+)"', blk):
                n = n.strip()
                if n and n not in models:
                    models.append(n)
        tags = [t.strip() for t in self._find(r'<meta name="keywords" content="([^"]*)"', txt).split(",") if t.strip()]
        desc = []
        if models:
            desc.append("女优：" + " / ".join(models))
        if tags:
            desc.append("标签：" + " / ".join(tags))
        if date:
            desc.append("上市：" + date)
        host = re.sub(r"^https?://", "", self._base()).split("/")[0]
        if host:
            desc.append("线路：" + host)
        vod = {
            "vod_id": pid,
            "vod_name": name or pid,
            "vod_pic": pic,
            "vod_year": date[:4] if date else "",
            "vod_remarks": date or "",
            "vod_actor": " / ".join(models),
            "vod_content": " · ".join(desc),
            "vod_play_from": "Jable直连",
            "vod_play_url": ("正片$" + hls) if hls else "",
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg):
        try:
            p = max(1, int(pg))
        except Exception:
            p = 1
        kw = urllib.parse.quote(str(key or "").strip())
        txt = self._page("/search/%s/%d/" % (kw, p)) if kw else ""
        lst = self._cards(txt)
        return {"page": p, "pagecount": self._pages(txt, p, len(lst)),
                "limit": PAGE_SIZE, "total": len(lst), "list": lst}

    def _probe_media(self, url, hdr):
        if not url.startswith("http"):
            return False
        for verify in (True, False):
            try:
                r = self.s.get(url, headers=hdr, timeout=8, verify=verify)
                if r.status_code == 200 and "#EXTM3U" in (r.text or "")[:1200]:
                    return True
            except Exception:
                continue
        return False

    def playerContent(self, flag, id, vipFlags):
        url = str(id or "").strip()
        base = self._base()
        hdr = {"User-Agent": UA, "Referer": (base + "/") if base else "https://jable02.net/"}
        # 清单里带的是详情页当前线路的签名路径，先用原样；原线路已死才套当前 base 重试
        ok = self._probe_media(url, hdr)
        if not ok and base and re.match(r"^https?://", url):
            alt = re.sub(r"^https?://[^/]+", base, url)
            if alt != url and self._probe_media(alt, hdr):
                url, ok = alt, True
        return {"parse": 0 if ok else 1, "playUrl": "", "url": url, "header": hdr}
