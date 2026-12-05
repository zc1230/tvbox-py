# -*- coding: utf-8 -*-
# CartoonPorno · x99dh 导航「优选访问」动态线路 Python 源（T4 / 羊壳）
#
# 数据来源（全部运行时解析，不写死可用域名）：
#   1) 导航页 https://x99dh.github.io/ 把整张站点表 base64 藏在 encodedData 里；
#      JSON 形如 [{name, url, urls:[{testUrl:"https://<mirror>/status.html", url:"https://<mirror>/?hl=zh"}]}]
#   2) 站点的「优选访问」= 并发 GET <mirror>/status.html?ts=now，正文为 ok 即活；
#      取延迟最低的镜像当 base。本源照抄这套判活逻辑，缓存 HOST_TTL 后重选，
#      真实请求里失效立刻拉黑换线，域名轮换不会让源过期。
#
# 站点结构（自研模板，非 maccms）：
#   列表 /categories/{cid}/{slug}/?hl=zh&p={pg}  每页 50 条
#   搜索 /search?hl=zh&q={kw}                    单页 50 条（服务端不认 p 参数）
#   详情 /v/{vid}/{slug}?hl=zh                   title / og:image / "duration":"PT00H05M30S"
#   播放 GET /getsrc/{vid}?_t={ms}{rand} → {"url":"...mp4?utc=<sig>&e=<exp>","p":"封面"}
#        url 里 | 分隔多源；gbd=1 时截掉 ? 之后；空 url 时回退 embed
import base64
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
NAV_KEY = "cartoonporno"

# 导航页长期不可达时的种子线（与导航页 urls 同构，只用于探活，不直接当 base）
SEED_HOSTS = [
    "www.cartoonporno.cc", "www.cartoonporno.ws", "www.cartoonporno.vip",
    "cartoonporno.cc", "cartoonporno.ws", "cartoonporno.vip",
]

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

HOST_TTL = 1200      # 选中线路复用时长（秒）
NAV_TTL = 1800       # 导航页站点表缓存
CAT_TTL = 21600      # 分类表缓存
BAD_TTL = 600        # 失效线路拉黑时长
PROBE_TO = 4         # 单线探活超时
PROBE_BUDGET = 3.6   # 探活总预算（秒）
PROBE_OK = 2         # 拿到几条 ok 就收工，按已到者取最快
PAGE_SIZE = 50       # 列表每页实际条数
LANG = "?hl=zh"

FALLBACK_CATS = [
    ("447", "hentai", "动漫色情"),
    ("231", "anime", "动漫诱惑"),
    ("409", "game", "游戏角色"),
    ("592", "pornstar", "色情明星"),
    ("282", "boobs", "巨乳"),
    ("235", "assfucking", "后庭"),
    ("519", "milf", "熟女"),
    ("5", "family", "家庭"),
    ("94", "pokemon", "宝可梦"),
    ("723", "twins", "双胞胎"),
    ("706", "tight", "紧致"),
    ("643", "sexy", "性感"),
    ("414", "gay", "男同"),
    ("532", "monster-cock", "巨根"),
    ("180", "demons", "恶魔"),
    ("761", "young", "年轻"),
]

_HDR = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Referer": "https://www.cartoonporno.cc/",
}


class Spider(Spider):  # noqa: F811  (羊壳约定：模块级同名类覆盖基类)
    def getName(self):
        return "CartoonPorno"

    def init(self, extend=""):
        self._host = ""
        self._host_at = 0.0
        self._bad = {}
        self._nav = None
        self._nav_at = 0.0
        self._cats = None
        self._cats_at = 0.0
        self._sess = requests.Session()
        self._sess.headers.update(_HDR)
        # 封面走本机网关：图片 CDN 只认完整浏览器头，壳直连只会拿到 m3u8 占位
        self._pic_cache = {}
        self._pic_bytes = 0
        self._pic_bad = {}
        self._psess = None
        self._pbase = ""

    # ------------------------------------------------------------ 线路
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
                data = json.loads(urllib.parse.unquote(raw))
                for it in data:
                    if str(it.get("name", "")).strip().lower() != NAV_KEY:
                        continue
                    for u in it.get("urls") or []:
                        h = urllib.parse.urlparse(str(u.get("testUrl") or "")).netloc
                        if h and h not in hosts:
                            hosts.append(h)
                if hosts:
                    break
            except Exception:
                continue
        if not hosts:
            hosts = list(SEED_HOSTS)
        self._nav, self._nav_at = hosts, now
        return hosts

    def _probe(self, hosts):
        """并发探 /status.html，正文 ok 者按延迟排序返回。"""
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
            out = sorted(res)
        return [h for _, h in out]

    def _base(self):
        now = time.time()
        if self._host and now - self._host_at < HOST_TTL and self._bad.get(self._host, 0) < now:
            return "https://" + self._host
        hosts = [h for h in self._nav_hosts() if self._bad.get(h, 0) < now]
        good = self._probe(hosts)
        pick = good[0] if good else (hosts[0] if hosts else SEED_HOSTS[0])
        if good:
            self._host, self._host_at = pick, now
        else:
            # 探活全灭（网络抖动/status 慢）：先沿用上次的，再退种子
            pick = self._host or pick
            self._host_at = now - HOST_TTL + 60
        return "https://" + pick

    def _drop(self, base):
        h = urllib.parse.urlparse(base).netloc
        self._bad[h] = time.time() + BAD_TTL
        if h == self._host:
            self._host = ""

    def _get(self, path, tries=2, headers=None, timeout=20):
        for i in range(tries):
            base = self._base()
            url = path if path.startswith("http") else base + path
            try:
                r = self._sess.get(url, headers=headers, timeout=timeout, allow_redirects=True)
                if r.status_code == 200 and r.text:
                    return r.text
                if r.status_code in (403, 404, 410, 429, 500, 502, 503, 504):
                    if i == 0:
                        self._drop(base)
                        continue
                    return ""
            except Exception:
                self._drop(base)
        return ""

    # ------------------------------------------------------------ 解析
    @staticmethod
    def _abs(u):
        u = (u or "").strip()
        if not u:
            return ""
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return "https://" + SEED_HOSTS[0] + u
        return u

    # ------------------------------------------------------------ 封面网关
    # 图片 CDN（jre1hgo-….vcwinford.cc）按请求头分流：带 Accept:image/* + Referer +
    # Sec-Fetch-* 才回 image/jpeg，否则回 143 字节的 m3u8 占位（application/vnd.apple.mpegurl）。
    # 壳直连封面时既不带 Referer 也不带这些头，所以必须走本源 localProxy 中转。
    def _proxy_base(self):
        if self._pbase:
            return self._pbase
        base = ""
        try:
            base = self.getProxyUrl() or ""
        except Exception:
            base = ""
        if not base:
            base = "http://127.0.0.1:9978/proxy?do=py"
        self._pbase = base
        return base

    def _pic(self, u):
        u = (u or "").strip()
        if not u.startswith("http"):
            return ""
        b = base64.urlsafe_b64encode(u.encode("utf-8")).decode().rstrip("=")
        return "%s&url=%s&type=img" % (self._proxy_base(), b)

    def _ps(self):
        if self._psess is None:
            s = requests.Session()
            s.headers.update({
                "User-Agent": _HDR["User-Agent"],
                "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": "https://" + SEED_HOSTS[0] + "/",
                "Sec-Fetch-Dest": "image",
                "Sec-Fetch-Mode": "no-cors",
                "Sec-Fetch-Site": "cross-site",
            })
            self._psess = s
        return self._psess

    @staticmethod
    def _is_img(ct, data):
        ct = (ct or "").lower()
        if "image/" in ct:
            return True
        if len(data) < 64:
            return False
        return data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n" \
            or data[:4] == b"RIFF" or data[:6] in (b"GIF87a", b"GIF89a")

    def _pic_get(self, u):
        now = time.time()
        hit = self._pic_cache.get(u)
        if hit:
            return hit
        if self._pic_bad.get(u, 0) > now:
            return None
        try:
            r = self._ps().get(u, timeout=12)
            ct = r.headers.get("Content-Type") or ""
            data = r.content or b""
            if r.status_code == 200 and self._is_img(ct, data):
                if self._pic_bytes > 24 * 1024 * 1024:
                    self._pic_cache.clear()
                    self._pic_bytes = 0
                ctype = ct.split(";")[0].strip() or "image/jpeg"
                self._pic_cache[u] = (ctype, data)
                self._pic_bytes += len(data)
                self._pic_bad.pop(u, None)
                return self._pic_cache[u]
            self._pic_bad[u] = now + 600
        except Exception:
            self._pic_bad[u] = now + 600
        return None

    # 1×1 深灰 PNG：取图失败时给壳一张能渲染的占位，不留空响应
    _FB = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")

    @staticmethod
    def _clean(s):
        s = re.sub(r"<[^>]+>", "", s or "")
        s = s.replace("&amp;", "&").replace("&#39;", "'").replace("&quot;", '"')
        s = s.replace("&lt;", "<").replace("&gt;", ">").replace("&nbsp;", " ")
        return re.sub(r"\s+", " ", s).strip()

    @staticmethod
    def _dur(sec):
        sec = int(sec or 0)
        if sec <= 0:
            return ""
        if sec >= 3600:
            return "%d:%02d:%02d" % (sec // 3600, sec % 3600 // 60, sec % 60)
        return "%d:%02d" % (sec // 60, sec % 60)

    def _cards(self, t):
        out = []
        for seg in (t or "").split('<div class="item">')[1:]:
            m = re.search(r'href="(?:https?://[^"]*)?/v/(\d+)/([^"?#]+)', seg)
            if not m:
                continue
            vid, slug = m.group(1), m.group(2)
            mt = re.search(r'title="([^"]{1,200})"', seg)
            mp = re.search(r'data-src="([^"]+)"', seg)
            name = self._clean(mt.group(1)) if mt else slug.replace("-", " ")
            if not name:
                name = slug.replace("-", " ")
            out.append({
                "vod_id": vid + "/" + slug,
                "vod_name": name,
                "vod_pic": self._pic(self._abs(mp.group(1) if mp else "")),
                "vod_remarks": "",
            })
        # 去重（同一 vid 可能在推荐块里重复）
        seen, uniq = set(), []
        for it in out:
            if it["vod_id"] in seen:
                continue
            seen.add(it["vod_id"])
            uniq.append(it)
        return uniq

    def _cats_of(self, t):
        out, seen = [], set()
        for m in re.finditer(r'/categories/(\d+)/([a-z0-9\-]+)/?\?hl=zh"[^>]*title="([^"]{1,40})"', t or ""):
            cid, slug, name = m.group(1), m.group(2), self._clean(m.group(3))
            if cid in seen or not name:
                continue
            seen.add(cid)
            out.append({"type_id": "%s/%s" % (cid, slug),
                        "type_name": "%s %s" % (name, slug), "type_flag": "1"})
        return out

    # ------------------------------------------------------------ 接口
    def homeContent(self, filter=False, **kw):
        t = self._get("/categories/447/hentai/" + LANG)
        classes = self._cats_of(t) if t else []
        if len(classes) < 6:
            now = time.time()
            if self._cats and now - self._cats_at < CAT_TTL:
                classes = self._cats
            else:
                classes = [{"type_id": "%s/%s" % (c[0], c[1]),
                            "type_name": "%s %s" % (c[2], c[1]), "type_flag": "1"}
                           for c in FALLBACK_CATS]
        if classes:
            self._cats, self._cats_at = classes, time.time()
        return {"class": classes, "filters": {}}

    def homeVideoContent(self):
        t = self._get("/categories/447/hentai/" + LANG)
        return {"list": self._cards(t)[:30]}

    def categoryContent(self, tid, pg, filter=False, extend=None, **kw):
        pg = max(1, int(pg or 1))
        raw = str(tid or "")
        cid, slug = (raw.split("/", 1) + [""])[:2] if "/" in raw else (raw, "")
        if not slug:
            for c in FALLBACK_CATS:
                if c[0] == cid:
                    slug = c[1]
                    break
        if not slug:
            slug = "hentai"
        path = "/categories/%s/%s/%s&p=%d" % (cid, slug, LANG, pg)
        if pg == 1:
            path = "/categories/%s/%s/%s" % (cid, slug, LANG)
        t = self._get(path)
        lst = self._cards(t)
        # 该站分页 ?p=N 每页真条目 30 递减到个位数、页间不重叠，页脚无总数/无末页标记，
        # 故按「本页有效条目 >= 3」给下一页；末尾几页会只剩 0~1 条，翻到即止
        pc = pg + 1 if len(lst) >= 3 and pg < 60 else pg
        return {"list": lst, "page": pg, "pagecount": pc, "limit": PAGE_SIZE,
                "total": pc * PAGE_SIZE if pc > pg else len(lst)}

    def detailContent(self, ids, **kw):
        rid = str(ids[0] if isinstance(ids, (list, tuple)) else ids).strip()
        m = re.match(r"^(\d+)/([^/?#]+)", rid)
        if m:
            vid, slug = m.group(1), m.group(2)
            path = "/v/%s/%s%s" % (vid, slug, LANG)
        else:
            vid = (re.match(r"\d+", rid).group(0) if re.match(r"\d+", rid) else rid)
            slug = ""
            path = "/v/%s%s" % (vid, LANG)  # 无 slug 靠站内 301 兜底
        t = self._get(path)
        if not t:
            return {"list": []}
        title = ""
        mt = re.search(r"<title>([^<]{1,200})</title>", t)
        if mt:
            title = self._clean(mt.group(1))
        mp = re.search(r'property="og:image"[^>]+content="([^"]+)"', t)
        pic = self._abs(mp.group(1) if mp else "")
        mdu = re.search(r'"duration"\s*:\s*"PT(\d+)H(\d+)M(\d+)S"', t)
        sec = 0
        if mdu:
            sec = int(mdu.group(1)) * 3600 + int(mdu.group(2)) * 60 + int(mdu.group(3))
        tags = []
        i = t.find('class="lnk-ln tags-ls"')
        if i > 0:
            for m2 in re.finditer(r'/categories/\d+/[a-z0-9\-]+\?[^"]*"[^>]*title="([^"]{1,30})"', t[i:i + 1600]):
                nm = self._clean(m2.group(1))
                if nm and nm not in tags:
                    tags.append(nm)
        slug = ""
        ms = re.search(r"^/v/\d+/([^?]+)", path)
        if ms:
            slug = ms.group(1)
        name = title or slug.replace("-", " ")
        if slug and name == self._clean(slug.replace("-", " ")):
            name = slug.replace("-", " ").title()
        desc = ("时长 " + self._dur(sec) + "　" if sec else "") + \
               ("标签：" + " / ".join(tags[:12]) + "　" if tags else "") + \
               "线路：CartoonPorno（导航优选访问动态镜像）"
        return {"list": [{
            "vod_id": vid + "/" + slug,
            "vod_name": name,
            "vod_pic": self._pic(pic),
            "vod_year": "",
            "vod_area": "日本",
            "vod_remarks": self._dur(sec),
            "vod_actor": ", ".join(tags[:8]),
            "vod_director": "CartoonPorno",
            "vod_content": desc,
            "vod_play_from": "CartoonPorno",
            "vod_play_url": "正片$" + vid + "/" + slug,
        }]}

    def searchContent(self, key, quick=False, pg="1", **kw):
        kw_ = urllib.parse.quote(str(key or "").strip())
        t = self._get("/search" + LANG + "&q=" + kw_)
        lst = self._cards(t)
        return {"list": lst, "page": 1, "pagecount": 1 if lst else 0,
                "limit": PAGE_SIZE, "total": len(lst)}

    def _media_hdr(self, base=None):
        # 视频 CDN 同样按请求头分流：没有 Referer 时回 143B 的 m3u8 占位
        # （player.centercdn.top/tip.ts），播放器跟进去就跳到别处，看起来像「放的是导航页」
        b = (base or self._base()).rstrip("/")
        return {"User-Agent": UA, "Referer": b + "/"}

    def playerContent(self, flag, id, vipFlags=None, **kw):
        vid = str(id).split("/")[0]
        hdr = self._media_hdr()
        data = {}
        for i in range(2):
            t = self._get("/getsrc/%s?_t=%d%d" % (vid, int(time.time() * 1000), 1000 + i * 7919))
            if t:
                try:
                    data = json.loads(t)
                    break
                except Exception:
                    data = {}
        url = str(data.get("url") or "").split("|")[0].strip()
        if data.get("gbd") in ("1", 1) and "?" in url:
            url = url.split("?")[0]
        if url:
            url = self._abs(url)
            pu = urllib.parse.urlparse(url)
            # Referer 跟直链同域最稳（getsrc 给的域名和当前 base 可能不是同一个镜像）
            hdr = {"User-Agent": UA, "Referer": "%s://%s/" % (pu.scheme, pu.netloc)}
            if self._probe_media(url, hdr):
                return {"parse": 0, "url": url, "header": hdr}
        emb = str(data.get("embed") or "").strip()
        if emb.startswith("http"):
            return {"parse": 1, "url": emb, "header": hdr}
        # 直链过不了门禁时不要硬塞回去（壳会播那条 m3u8 占位并跳走），交网页
        return {"parse": 1, "url": "%s/v/%s" % (self._base().rstrip("/"), str(id)),
                "header": hdr}

    def _probe_media(self, url, hdr=None):
        h = {"User-Agent": UA, "Range": "bytes=0-2047"}
        if hdr:
            h.update(hdr)
        try:
            r = self._sess.get(url, headers=h, timeout=10, stream=True)
            ok = r.status_code in (200, 206)
            ct = (r.headers.get("Content-Type") or "").lower()
            r.close()
            if not ok:
                return False
            if "mpegurl" in ct or "m3u8" in ct:
                return False        # 占位清单，不是真视频
            return ("video" in ct) or ("octet-stream" in ct)
        except Exception:
            return False

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(mp4|m3u8|webm)(\?|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        q = param if isinstance(param, dict) else dict(
            urllib.parse.parse_qsl(str(param or "").lstrip("?")))
        u = str(q.get("url") or "").strip()
        if not u:
            raw = str(param or "").strip().lstrip("?")
            if raw and "=" not in raw:
                u = raw          # 有的壳只把 b64 塞进来，不带 url= 前缀
        if not u:
            return [200, "image/png", self._FB]
        if not u.startswith("http"):
            try:
                u = base64.urlsafe_b64decode(u + "=" * (-len(u) % 4)).decode("utf-8")
            except Exception:
                return [200, "image/png", self._FB]
        got = self._pic_get(u)
        if not got:
            return [200, "image/png", self._FB]
        return [200, got[0], got[1]]
