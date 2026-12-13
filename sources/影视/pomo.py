# -*- coding: utf-8 -*-
"""pomo.mom 4K资源站 py 源（FongMi / OSC / dsPlayer 通用）

说明：本站资源以磁力 / 网盘下载为主，同时提供在线播放；在线源由第三方采集接口下发，
      若某片在采集源中无匹配，则自动回退到磁力下载线路。
"""

import base64
import json
import re
import ssl
import time
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


class _Result(dict):
    """OSC 可能 toString() 消费返回值，dict 子类保证 str() 是合法 JSON。"""

    def __str__(self):
        try:
            return json.dumps(dict(self), ensure_ascii=False)
        except Exception:
            return dict.__repr__(self)

    def __repr__(self):
        return self.__str__()


try:
    import requests
except Exception:
    requests = None

try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

_PROXY_RE = re.compile(r'^https?://127\.0\.0\.1:\d+/proxy$')


def _valid_proxy_base(b):
    return isinstance(b, str) and _PROXY_RE.match(b.strip().rstrip("/")) is not None


def _normalize_injected_proxy(raw):
    if not raw:
        return ""
    try:
        sp = urllib.parse.urlsplit(str(raw).strip())
        if sp.scheme not in ("http", "https"):
            return ""
        if (sp.hostname or "").lower() not in ("127.0.0.1", "localhost", "::1"):
            return ""
        if not sp.port:
            return ""
        base = "{}://{}{}".format(sp.scheme, sp.netloc, sp.path or "").rstrip("/")
        if sp.query:
            base += "?" + sp.query
        return base
    except Exception:
        return ""


def _pyutil_get_proxy():
    try:
        from com.github.tvbox.osc.util import PyUtil
        try:
            return PyUtil.getProxy(True) or ""
        except Exception:
            return PyUtil.getProxy() or ""
    except Exception:
        return ""


def _detect_proxy_base(t4_api=""):
    try:
        from java import jclass
        server = jclass("com.github.tvbox.osc.server.RemoteServer").getInstance()
        b = "http://127.0.0.1:" + str(server.getPort()) + "/proxy"
        if _valid_proxy_base(b):
            return b, "osc"
    except Exception:
        pass
    try:
        from java import jclass
        b = jclass("com.fongmi.android.tv.server.Server").get().getAddress("/proxy")
        if _valid_proxy_base(b):
            return b.rstrip("/"), "fongmi"
    except Exception:
        pass
    try:
        from java import jclass
        b = jclass("com.undcover.freedom.pyramid.PythonLoader").getInstance().localProxyUrl()
        if _valid_proxy_base(b):
            b = b.rstrip("/")
            if not b.endswith("/proxy"):
                b = b + "/proxy"
            return b, "osc"
    except Exception:
        pass
    try:
        from com.github.catvod import Proxy as P
        b = P.getUrl(True)
        if _valid_proxy_base(b):
            return b.rstrip("/"), "fongmi"
    except Exception:
        pass
    for cand in (t4_api, _pyutil_get_proxy()):
        b = _normalize_injected_proxy(cand)
        if b:
            return b, "dsplayer"
    return "", "osc"


class Spider(BaseSpider):
    BASE_URL = "https://pomo.mom"
    # 站内在线播放 JSON 接口
    PLAYER_API = "https://pomo.mom/content/plugins/plyr_player/api.php"
    # 站点封面可直连（实测无防盗链）；置 True 时改用壳的图片代理，遇到防盗链再开
    USE_PIC_PROXY = False

    _inited = False
    session = None
    host = BASE_URL
    ua = UA
    pic_base = ""
    shell = ""
    _list_cache = {}
    _home_cache = None

    def __init__(self, *args, **kwargs):
        try:
            super().__init__(*args, **kwargs)
        except Exception:
            try:
                super().__init__()
            except Exception:
                pass
        self.t4_api = kwargs.get("t4_api") or getattr(self, "t4_api", "") or ""

    def getName(self):
        return "Pomo 4K"

    def init(self, extend=""):
        self.host = self.BASE_URL
        self.ua = UA
        self.pic_base, self.shell = _detect_proxy_base(getattr(self, "t4_api", "") or "")
        self._inited = True

    def _ensure(self):
        if not self._inited:
            try:
                self.init()
            except Exception:
                pass
        if self.session is None and requests is not None:
            try:
                s = requests.Session()
                s.trust_env = False
                self.session = s
            except Exception:
                self.session = None

    # ---------------- 请求层 ----------------
    def _get(self, url, referer=None, timeout=15, use_cache=False):
        self._ensure()
        url = self._fix_url(url)
        if use_cache:
            hit = self._list_cache.get(url)
            if hit and time.time() - hit[0] < 60:
                return hit[1]
        headers = {
            "User-Agent": self.ua,
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": referer or (self.host + "/"),
        }
        text = self._fetch(url, headers, timeout)
        if text and use_cache:
            self._list_cache[url] = (time.time(), text)
        return text

    def _fetch(self, url, headers, timeout):
        try:
            if self.session is not None:
                r = self.session.get(url, headers=headers, timeout=timeout, verify=False)
                r.encoding = "utf-8"
                return r.text
            req = urllib.request.Request(url, headers=headers)
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return resp.read().decode("utf-8", "ignore")
        except Exception:
            return ""

    def _get_json(self, url, referer=None, timeout=15):
        text = self._get(url, referer=referer, timeout=timeout)
        if not text:
            return None
        try:
            return json.loads(text)
        except Exception:
            # 兼容个别接口带 BOM / 前后空白
            try:
                return json.loads(text.strip().lstrip("\ufeff"))
            except Exception:
                return None

    def _fix_url(self, url):
        return str(url or "").strip()

    # ---------------- 首页 ----------------
    def homeContent(self, filter):
        self._ensure()
        # 本站无传统分类导航，只给一个“最新”入口，避免编造 type_id
        return _Result({
            "class": [{"type_id": "latest", "type_name": "最新资源"}],
            "filters": {},
            "list": [],
        })

    def homeVideoContent(self):
        self._ensure()
        if self._home_cache is not None:
            return _Result({"list": self._home_cache})
        html = self._get(self.host + "/", use_cache=True)
        data = self._parse_list(html)
        self._home_cache = data
        return _Result({"list": data})

    # ---------------- 分类 ----------------
    def categoryContent(self, tid, pg, filter, extend):
        self._ensure()
        page = self._to_int(pg, 1)
        if tid != "latest":
            return _Result({"page": page, "pagecount": page, "limit": 24, "total": 0, "list": []})
        if page <= 1:
            html = self._get(self.host + "/", use_cache=True)
        else:
            # 站点分页为 /page/N（不是 ?page=N）
            html = self._get("%s/page/%d" % (self.host, page), use_cache=True)
        data = self._parse_list(html)
        return _Result({
            "page": page,
            "pagecount": self._pagecount(html, page),
            "limit": 24, "total": 99999, "list": data,
        })

    # ---------------- 详情 ----------------
    def detailContent(self, ids):
        self._ensure()
        result = _Result({"list": []})
        if not ids:
            return result
        first = str(ids[0])
        url = first if first.startswith("http") else self.host + "/" + first.strip("/")
        html = self._get(url)
        if not html:
            return result

        # 标题：本站详情页无 og 标签，改用 <title> 去后缀
        title = self._clean(self._match(html, r'<title>(.*?)</title>'))
        name = title
        for suf in (" - 4K原盘免费下载", "-4K原盘免费下载", " - 4K原盘下载"):
            if name.endswith(suf):
                name = name[: -len(suf)]
        name = name.strip() or title

        content = self._clean(
            self._match(html, r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']*)')
        )

        # 站内封面：详情页第一张海报图
        raw_pic = self._match(html, r'<img[^>]+(?:data-src|data-original|src)=["\']([^"\']+)')

        # 详情页下载区（磁力 / 网盘）
        magnets, pans = [], []
        for u in dict.fromkeys(re.findall(r'data-url=["\']([^"\']+)["\']', html)):
            if u.startswith("magnet:"):
                magnets.append(u)
        for u in dict.fromkeys(re.findall(r'href=["\'](https?://pan\.(?:quark|baidu)\.cn/[^"\']+)["\']', html)):
            pans.append(u)

        play_from_list, play_url_list = [], []

        # 在线播放线路（采集接口下发的 m3u8）
        online_lines, online_cover = self._online_lines(name, referer=url)
        for label, line in online_lines:
            play_from_list.append(label)
            play_url_list.append(line)

        # 磁力下载线路
        if magnets:
            eps = []
            for i, u in enumerate(magnets, 1):
                eps.append("磁力%d$%s" % (i, u))
            play_from_list.append("磁力下载")
            play_url_list.append("#".join(eps))

        # 网盘线路
        if pans:
            eps = []
            for i, u in enumerate(pans, 1):
                eps.append("网盘%d$%s" % (i, u))
            play_from_list.append("网盘")
            play_url_list.append("#".join(eps))

        if not play_url_list and not content:
            content = "本片暂未提取到可用播放 / 下载链接。"

        result["list"].append({
            "vod_id": url,
            "vod_name": name,
            "vod_pic": self._pic(online_cover or raw_pic or ""),
            "type_name": "",
            "vod_year": "",
            "vod_area": "",
            "vod_remarks": "",
            "vod_actor": "",
            "vod_director": "",
            "vod_content": content,
            "vod_play_from": "$$$".join(play_from_list),
            "vod_play_url": "$$$".join(play_url_list),
        })
        return result

    # ---------------- 搜索 ----------------
    def searchContent(self, key, quick, pg="1"):
        self._ensure()
        page = self._to_int(pg, 1)
        q = urllib.parse.quote(str(key))
        url = "%s/?keyword=%s" % (self.host, q)
        if page > 1:
            url += "&page=%d" % page
        html = self._get(url)
        data = self._parse_list(html)
        return _Result({
            "page": page,
            "pagecount": self._pagecount(html, page),
            "limit": 24, "total": 99999, "list": data,
        })

    def searchContentPage(self, key, quick, page):
        return self.searchContent(key, quick, str(page))

    # ---------------- 在线播放源（站内采集接口） ----------------
    def _online_lines(self, title, referer=None):
        """按片名调用站内在线播放接口，返回 ([(线路名, '集名$地址#...'), ...], 封面)。"""
        lines, cover = [], ""
        kw = (title or "").strip()
        if not kw:
            return lines, cover
        api = "%s?type=auto_search&wd=%s" % (self.PLAYER_API, urllib.parse.quote(kw))
        js = self._get_json(api, referer=referer)
        if not isinstance(js, dict) or js.get("code") != 200:
            return lines, cover
        data = js.get("data")
        if not isinstance(data, dict):
            return lines, cover

        want = self._norm(kw)
        picked = {}
        order = []
        for src, items in data.items():
            if not isinstance(items, list):
                continue
            for it in items:
                if not isinstance(it, dict):
                    continue
                nm = self._norm(it.get("name") or "")
                if not nm or (want not in nm and nm not in want):
                    continue
                if not cover and it.get("cover"):
                    cover = it.get("cover")
                remark = self._clean(it.get("remarks") or "")
                label = "%s%s" % (src, ("-" + remark) if remark else "")
                for line in str(it.get("play_url") or "").split("$$$"):
                    line = line.strip()
                    if not line or "$" not in line:
                        continue
                    is_m3u8 = ".m3u8" in line.lower()
                    cur = picked.get(label)
                    if cur is None:
                        picked[label] = {"line": line, "m3u8": is_m3u8}
                        order.append(label)
                    elif is_m3u8 and not cur["m3u8"]:
                        # 同一线路名同时有“播放页”和“m3u8”时，优先保留 m3u8
                        cur["line"] = line
                        cur["m3u8"] = True
        m3u8_lines = [(lb, picked[lb]["line"]) for lb in order if picked[lb]["m3u8"]]
        other_lines = [(lb, picked[lb]["line"]) for lb in order if not picked[lb]["m3u8"]]
        # 优先可直连的 m3u8 线路
        return m3u8_lines + other_lines, cover

    # ---------------- 播放 ----------------
    def playerContent(self, flag, id, vipFlags):
        self._ensure()
        raw = str(id or "")
        # 剥集名前缀（正常壳只传 $ 之后的地址，这里做兼容）
        if "$" in raw:
            raw = raw.split("$")[-1]
        raw = raw.strip()
        low = raw.lower().split("?")[0]

        # 磁力链：直接交给壳（外部下载 / 播放器），不要走网页嗅探
        if raw.startswith("magnet:"):
            return _Result({
                "parse": 0,
                "url": raw,
                "jx": 0,
                "header": {"User-Agent": self.ua},
            })

        if raw.startswith(("http://", "https://")):
            # 直链可播
            if low.endswith((".m3u8", ".mp4", ".flv", ".mkv", ".ts")):
                return _Result({
                    "parse": 0,
                    "url": raw,
                    "jx": 0,
                    "header": {"User-Agent": self.ua},
                })
            # 网盘 / 播放页等非直链，交给壳解析
            return _Result({
                "parse": 1,
                "url": raw,
                "jx": 1,
                "header": {"User-Agent": self.ua, "Referer": self.host + "/"},
            })

        return _Result({
            "parse": 1,
            "url": raw,
            "jx": 1,
            "header": {"User-Agent": self.ua},
        })

    # ---------------- 图片代理 ----------------
    def localProxy(self, param):
        return self._do_proxy(param)

    def proxy(self, params):
        return self._do_proxy(params)

    def _do_proxy(self, param):
        if isinstance(param, str):
            s = param.strip()
            try:
                param = json.loads(s)
            except Exception:
                try:
                    param = {k: v[0] for k, v in urllib.parse.parse_qs(s).items()}
                except Exception:
                    return None
        if not isinstance(param, dict):
            return None
        b64 = str(param.get("b64") or "")
        if not b64:
            return None
        try:
            pad = (-len(b64)) % 4
            url = base64.urlsafe_b64decode((b64 + "=" * pad).encode("ascii")).decode("utf-8")
        except Exception:
            return None
        if not url.lower().startswith("http"):
            return None
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": self.ua, "Referer": self.host + "/"}
            )
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with urllib.request.urlopen(req, timeout=10, context=ctx) as r:
                data = r.read()
                mime = r.headers.get("Content-Type", "image/jpeg").split(";")[0]
            return [200, mime, data]
        except Exception:
            return None

    # ---------------- 收尾 ----------------
    def isVideoFormat(self, url):
        path = str(url or "").split("?")[0].lower()
        return path.endswith((".m3u8", ".mp4", ".flv", ".ts", ".mkv"))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def action(self, action):
        return ""

    def liveContent(self, url):
        return ""

    def destroy(self):
        try:
            if self.session is not None:
                self.session.close()
        except Exception:
            pass
        self.session = None

    # ---------------- 工具 ----------------
    def _pic(self, url):
        if not url:
            return ""
        url = urllib.parse.urljoin(self.host, url)
        if not self.USE_PIC_PROXY or not self.pic_base:
            return url
        b64 = base64.urlsafe_b64encode(url.encode("utf-8")).decode("ascii").rstrip("=")
        if "?" in self.pic_base:
            return "{}&type=pic&b64={}".format(self.pic_base, b64)
        return "{}?do=py&type=pic&b64={}".format(self.pic_base, b64)

    def _parse_list(self, html):
        """解析首页 / 搜索页卡片。

        改用于卡片详情链接做锚点，非贪婪匹配到该链接自身的 </a> 为止，这样
        <img>（封面）与 <h3>（标题）都落在同一个捕获片段内；不再用
        “class 含 card/item 的 div + 第一个 </div>”这种会被嵌套结构截断的写法。
        """
        data, seen = [], set()
        html = html or ""
        host = re.escape(self.host)

        blocks = re.findall(
            r'<a\s+href="(' + host + r'/\d+)"[^>]*class="[^"]*block h-full[^"]*"[^>]*>([\s\S]*?)</a>',
            html, re.S | re.I,
        )
        if not blocks:
            # 兜底：任意指向数字详情页的 <a>...</a>
            blocks = re.findall(
                r'<a\s+href="(' + host + r'/\d+)"[^>]*>([\s\S]*?)</a>',
                html, re.S | re.I,
            )

        for href, seg in blocks:
            pic = (
                self._match(seg, r'<img[^>]+(?:data-src|data-original|src)=["\']([^"\']+)')
                or self._match(seg, r'(?:data-src|data-original)=["\']([^"\']+)')
            )
            name = (
                self._match(seg, r'<h[23][^>]*>(.*?)</h[23]>')
                or self._match(seg, r'alt=["\']([^"\']+)')
                or self._match(seg, r'title=["\']([^"\']+)')
            )
            name = self._clean(name)
            if not name:
                continue
            full = urllib.parse.urljoin(self.host, href)
            if full in seen:
                continue
            seen.add(full)
            data.append({
                "vod_id": full,
                "vod_name": name,
                "vod_pic": self._pic(pic or ""),
                "vod_remarks": "",
            })

        if data:
            return data

        # 最后兜底：直接按 链接 + 图片 + 标题 顺序拼
        blocks = re.findall(
            r'<a[^>]+href=["\']([^"\']+)["\'][\s\S]*?<img[^>]+(?:src|data-src)=["\']([^"\']+)'
            r'["\'][\s\S]*?<h[23][^>]*>(.*?)</h[23]>',
            html, re.S | re.I,
        )
        for href, pic, title in blocks:
            name = self._clean(title)
            if not name:
                continue
            full = urllib.parse.urljoin(self.host, href)
            if full in seen:
                continue
            seen.add(full)
            data.append({
                "vod_id": full,
                "vod_name": name,
                "vod_pic": self._pic(urllib.parse.urljoin(self.host, pic or "")),
                "vod_remarks": "",
            })
        return data

    def _pagecount(self, html, page):
        nums = [int(n) for n in re.findall(r'/page/(\d+)', html or "")]
        nums = [n for n in nums if 0 < n < 10000]
        if nums:
            return max(nums)
        return page

    def _match(self, text, pattern):
        m = re.search(pattern, text or "", re.S | re.I)
        return m.group(1).strip() if m and m.lastindex else ""

    def _clean(self, text):
        text = re.sub(r'<.*?>', '', text or '')
        for a, b in (
            ('&nbsp;', ' '), ('&amp;', '&'), ('&#038;', '&'),
            ('&quot;', '"'), ('&#039;', "'"), ('&#8217;', '’'),
        ):
            text = text.replace(a, b)
        return re.sub(r'\s+', ' ', text).strip()

    def _norm(self, text):
        s = self._clean(str(text or ""))
        s = re.sub(r'[\s\-_:：·、,，.。!！?？"\'（）()\[\]【】《》]', '', s)
        return s.lower()

    def _to_int(self, value, default=0):
        try:
            return int(str(value).strip())
        except Exception:
            return default
