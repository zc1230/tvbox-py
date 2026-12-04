# -*- coding: utf-8 -*-
# 抖音吃瓜 T4 Spider（大图版）
# 站点: https://dychigua.com
# 首页推荐 / 分类列表 / 详情封面统一使用横版大图（16:9 卡片）
# 封面优先 images.weserv.nl 中转；init 传入 {"imgProxy": 0} 时封面直接用原始图片直链
# 播放：详情页 #article-videos data-url 出 m3u8 直链，playerContent 直连 parse=0

import gzip
import json
import re
import ssl
import zlib

try:
    import urllib2 as _urlreq
    import urllib as _urlpar
    from urlparse import urljoin as _urljoin
    from urlparse import parse_qsl as _parse_qsl
    _PY2 = True
except ImportError:
    import urllib.request as _urlreq
    import urllib.parse as _urlpar
    from urllib.parse import urljoin as _urljoin
    from urllib.parse import parse_qsl as _parse_qsl
    _PY2 = False

try:
    import html as _html_lib
except ImportError:
    try:
        from HTMLParser import HTMLParser as _HP
    except ImportError:
        _HP = None
    _html_lib = None

try:
    from base.spider import Spider as SpiderBase
except ImportError:
    class SpiderBase(object):
        def getCache(self, key):
            return None

        def setCache(self, key, value):
            return "fail"

        def delCache(self, key):
            return "fail"


SITE = u"https://dychigua.com"
UA = (u"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      u"(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36")

# 大图卡片：横版 16:9（单层定义，卡片出 "style": dict(_BIG)）
_BIG = {"type": "rect", "ratio": 1.33}

_CLASSES = [
    (u"root_home", u"全部最新"),
    (u"newUpdate", u"今日推荐"),
    (u"rmdg", u"混剪PMV"),
    (u"hwcg", u"主题大赛"),
    (u"hjll", u"热搜吃瓜"),
    (u"whmx", u"网红黑料"),
    (u"xsxy", u"校园学生"),
    (u"fcmg", u"每日大赛"),
    (u"snsn", u"声控ASMR"),
    (u"tqzj", u"网黄合集"),
    (u"shsj", u"原创投稿"),
    (u"flkp", u"福利看片"),
    (u"qqbk", u"cos写真"),
]

# 站点把广告位混排在列表里，特征是卡片内带 ads 标记且没有标题
# 注意：广告卡外层的 <a ... sponsored nofollow> 会落在上一张卡片的尾部，
# 因此只能用卡片内部的 post-card-ads 标记判断，不能匹配外层的推广标签
AD_MARKERS = (u"post-card-ads",)
PIC_BAD_WORDS = (u"logo", u"avatar", u"loading", u"icon", u"placeholder")
PAGE_SIZE = 20

# data-url / data-config 里可能存在的转义
URL_ESCAPES = (
    (u"\\u0068ttps", u"https"),
    (u"\\u0068ttp", u"http"),
    (u"\\/", u"/"),
    (u"&amp;", u"&"),
    (u"&quot;", u""),
)


def _STR(x):
    try:
        return basestring
    except NameError:
        return str


_STR = _STR(None)

try:
    _UNICODE = unicode
except NameError:
    _UNICODE = str


def _txt(s):
    if s is None:
        return u""
    if isinstance(s, _UNICODE):
        return s
    if isinstance(s, _STR):
        try:
            return s.decode("utf-8")
        except Exception:
            try:
                return s.decode("gbk", "ignore")
            except Exception:
                return s.decode("latin1", "ignore")
    try:
        return unicode(s)
    except Exception:
        return u""


def _q(s):
    """quote：py2 下 safe 先转字节串再传（含非 ASCII 字节串会抛 UnicodeDecodeError）"""
    u = _txt(s)
    try:
        b = u.encode("utf-8")
    except Exception:
        b = u"".encode("utf-8")
    if _PY2:
        return _urlpar.quote(b, safe=b"")
    return _urlpar.quote(b, safe="")


def _unescape(s):
    s = _txt(s)
    if _html_lib is not None:
        try:
            return _html_lib.unescape(s)
        except Exception:
            pass
    if _HP is not None:
        try:
            h = _HP()
            return h.unescape(s)
        except Exception:
            pass
    for a, b in ((u"&amp;", u"&"), (u"&quot;", u'"'), (u"&#39;", u"'"),
                 (u"&lt;", u"<"), (u"&gt;", u">"), (u"&nbsp;", u" ")):
        s = s.replace(a, b)
    return s


def _gunzip(raw):
    if not raw:
        return raw
    try:
        return gzip.decompress(raw)
    except AttributeError:
        pass
    except Exception:
        pass
    try:
        d = zlib.decompressobj(31)
        out = d.decompress(raw)
        try:
            out += d.flush()
        except Exception:
            pass
        if out:
            return out
    except Exception:
        pass
    return raw


def clean_title(raw):
    if not raw:
        return u""
    t = re.sub(u"<[^>]+>", u" ", _txt(raw))
    t = _unescape(t)
    t = re.sub(u"[\r\n\t]+", u" ", t)
    t = re.sub(u"\\s+", u" ", t).strip()
    return t


def norm_date(raw):
    if not raw:
        return u""
    s = _txt(raw).strip()
    m = re.match(u"(\\d{4})\\D+(\\d{1,2})\\D+(\\d{1,2})", s)
    if m:
        return u"%04d-%02d-%02d" % (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.match(u"(\\d{4})[-/](\\d{1,2})[-/](\\d{1,2})", s)
    if m:
        return u"%04d-%02d-%02d" % (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return s[:16]


def _tag_link(name):
    n = _txt(name).replace(u'"', u"").strip()
    if not n:
        return u""
    return u'[a=cr:{"name":"%s"}/]%s[/a]' % (n, n)


class Spider(SpiderBase):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.siteUrl = SITE
        self.ua = UA
        self.proxyImg = True
        self.homeFirstId = u""
        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE
        # 强制直连：空 ProxyHandler 顶掉默认代理配置（盒端取流失败先疑代理配置）
        self._opener = _urlreq.build_opener(
            _urlreq.ProxyHandler({}),
            _urlreq.HTTPSHandler(context=self.ctx),
            _urlreq.HTTPHandler(),
        )

    def init(self, extend=""):
        opts = {}
        if isinstance(extend, dict):
            opts = extend
        elif extend:
            try:
                opts = json.loads(_txt(extend))
            except Exception:
                opts = {}
        if isinstance(opts, dict) and _txt(opts.get("imgProxy", "1")).lower() in (u"0", u"false", u"no"):
            self.proxyImg = False
        return True

    def getName(self):
        return u"抖音吃瓜"

    def isVideoFormat(self, url):
        low = _txt(url).lower()
        return any(k in low for k in (u".m3u8", u".mp4", u".flv", u".mkv", u".ts"))

    def manualVideoCheck(self):
        return 0

    def destroy(self):
        self.homeFirstId = u""

    # ---------- 网络 ----------

    def _fetch(self, url, referer=u"", extra_headers=None, timeout=12):
        if not url:
            return {"code": 0, "text": u"", "bytes": b"", "err": u""}
        url = _txt(url)
        if url.startswith(u"//"):
            url = u"https:" + url
        elif url.startswith(u"/"):
            url = self.siteUrl + url

        headers = {
            "User-Agent": self.ua,
            "Referer": referer or (self.siteUrl + u"/"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
        }
        if extra_headers:
            for k, v in extra_headers.items():
                headers[_txt(k)] = _txt(v)

        err = u""
        for attempt in range(3):
            try:
                req = _urlreq.Request(url, headers=headers)
                resp = self._opener.open(req, timeout=timeout)
                try:
                    raw = resp.read()
                    code = resp.getcode()
                    try:
                        enc = (resp.headers.get("Content-Encoding") or "").lower()
                    except Exception:
                        enc = u""
                finally:
                    try:
                        resp.close()
                    except Exception:
                        pass
                if raw[:2] == b"\x1f\x8b" or enc == "gzip":
                    raw = _gunzip(raw)
                elif enc == "deflate":
                    try:
                        raw = zlib.decompress(raw)
                    except Exception:
                        try:
                            raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                        except Exception:
                            pass
                try:
                    text = raw.decode("utf-8")
                except Exception:
                    text = raw.decode("latin1", "ignore")
                return {"code": code, "text": text, "bytes": raw, "err": u""}
            except _urlreq.HTTPError as e:
                err = u"HTTP %s" % e.code
                if e.code in (403, 408, 429, 451, 500, 502, 503, 504) and attempt < 2:
                    continue
                return {"code": e.code, "text": u"", "bytes": b"", "err": err}
            except Exception as e:
                # chunked 流截断：IncompleteRead 的 partial 兜底
                partial = None
                try:
                    partial = getattr(e, "partial", None)
                    if partial is None and getattr(e, "__cause__", None) is not None:
                        partial = getattr(e.__cause__, "partial", None)
                except Exception:
                    partial = None
                if partial:
                    try:
                        raw = _gunzip(partial)
                    except Exception:
                        raw = partial
                    try:
                        text = raw.decode("utf-8")
                    except Exception:
                        text = raw.decode("latin1", "ignore")
                    return {"code": 200, "text": text, "bytes": raw, "err": u""}
                err = _txt(e)
                if attempt < 2:
                    continue
                return {"code": -1, "text": u"", "bytes": b"", "err": err}
        return {"code": -1, "text": u"", "bytes": b"", "err": err}

    # ---------- 图片 ----------

    def _pic_url(self, raw):
        if not raw:
            return u""
        p = _txt(raw).strip().strip(u"'\"")
        if p.startswith(u"//"):
            return u"https:" + p
        if p.startswith(u"http://") or p.startswith(u"https://"):
            return p
        if p.startswith(u"/"):
            return self.siteUrl + p
        if p.startswith(u"upload"):
            return self.siteUrl + u"/" + p
        return p

    def _pic_ok(self, raw):
        if not raw:
            return False
        low = _txt(raw).lower()
        if low.endswith(u".svg"):
            return False
        for bad in PIC_BAD_WORDS:
            if bad in low:
                return False
        return True

    def _wrap_pic(self, raw):
        u = self._pic_url(raw)
        if not u:
            return u""
        if not self.proxyImg:
            return u
        # 封面优先 images.weserv.nl 中转（实测 200）；不可用时回退 localProxy
        bare = u
        for pre in (u"https://", u"http://"):
            if bare.startswith(pre):
                bare = bare[len(pre):]
                break
        return u"https://images.weserv.nl/?url=" + _q(bare)

    def _sniff(self, raw):
        if raw[:3] == b"\xff\xd8\xff":
            return "image/jpeg"
        if raw[:4] == b"\x89PNG":
            return "image/png"
        if raw[:4] == b"GIF8":
            return "image/gif"
        if raw[:4] == b"RIFF" and b"WEBP" in raw[:16]:
            return "image/webp"
        return "image/jpeg"

    # ---------- 列表解析 ----------

    def _card_blocks(self, html_text):
        if not html_text:
            return []
        clean = re.sub(u"<aside[\\s\\S]*?</aside>", u" ", html_text)
        clean = re.sub(
            u'<div[^>]+class="[^"]*xqbj-recommand[^"]*"[\\s\\S]*?</div>\\s*</div>\\s*</div>',
            u" ", clean)
        starts = [m.start() for m in re.finditer(
            u'<div[^>]+class=["\'][^"\']*post-card[^"\']*["\'][^>]*id=["\']post-card-\\d+["\']',
            clean)]
        if not starts:
            starts = [m.start() for m in re.finditer(u'id=["\']post-card-\\d+["\']', clean)]
        blocks = []
        for i, s in enumerate(starts):
            e = starts[i + 1] if i + 1 < len(starts) else min(len(clean), s + 6000)
            blocks.append(clean[s:e])
        return blocks

    def _card_pic(self, block):
        for attr in (u"data-banner", u"data-original", u"data-src", u"data-bg", u"data-thumb"):
            m = re.search(u'%s=["\']([^"\']+)["\']' % attr, block, re.I)
            if m and self._pic_ok(m.group(1)):
                return m.group(1)
        for pat in (u"loadBannerDirect\\s*\\(\\s*['\"]([^'\"]+)",
                    u"loadImage\\s*\\(\\s*['\"]([^'\"]+)"):
            m = re.search(pat, block, re.S)
            if m and self._pic_ok(m.group(1)):
                return m.group(1)
        m = re.search(u'background(?:-image)?\\s*:\\s*url\\((["\']?)([^"\'\\)]+)\\1\\)', block, re.I)
        if m and self._pic_ok(m.group(2)):
            return m.group(2)
        return u""

    def _parse_card(self, block):
        if not block:
            return None
        for mark in AD_MARKERS:
            if mark in block:
                return None

        m_id = re.search(u'id=["\']post-card-(\\d+)["\']', block)
        if not m_id:
            return None

        m_t = re.search(u"<h[1-3][^>]*>([\\s\\S]*?)</h[1-3]>", block)
        if not m_t:
            return None
        name = clean_title(m_t.group(1))
        if not name:
            return None

        remark = u""
        m_d = re.search(u'datePublished["\'][^>]*content=["\']([^"\']+)', block)
        if m_d:
            remark = norm_date(m_d.group(1))

        return {
            "vod_id": m_id.group(1),
            "vod_name": name,
            "vod_pic": self._wrap_pic(self._card_pic(block)),
            "vod_remarks": remark or u"现场实录",
            "style": dict(_BIG),
        }

    def _parse_list(self, html_text):
        items = []
        seen = set()
        for block in self._card_blocks(html_text):
            item = self._parse_card(block)
            if not item:
                continue
            if item["vod_id"] in seen:
                continue
            seen.add(item["vod_id"])
            items.append(item)
        return items

    def _list_url(self, slug, page):
        if slug in (u"", u"root_home", u"home"):
            if page > 1:
                return u"%s/page/%d/" % (self.siteUrl, page)
            return u"%s/" % self.siteUrl
        if page > 1:
            return u"%s/category/%s/%d/" % (self.siteUrl, slug, page)
        return u"%s/category/%s/" % (self.siteUrl, slug)

    def _pack(self, page, items, end=False):
        if end:
            pagecount = page
        else:
            pagecount = page + 1 if len(items) >= PAGE_SIZE else page
        if pagecount < 1:
            pagecount = 1
        return {
            "page": page,
            "pagecount": pagecount,
            "limit": PAGE_SIZE,
            "total": PAGE_SIZE * pagecount,
            "list": items,
        }

    def _classes(self):
        cls = []
        for slug, name in _CLASSES:
            cls.append({"type_id": slug, "type_name": name})
        return cls

    # ---------- 接口 ----------

    def homeContent(self, filter):
        try:
            hv = self.homeVideoContent(1)
            lst = hv.get("list", []) if isinstance(hv, dict) else []
        except Exception:
            lst = []
        return {"class": self._classes(), "list": lst}

    def homeVideoContent(self, pg=1):
        try:
            p = int(pg)
        except Exception:
            p = 1
        if p < 1:
            p = 1
        res = self._fetch(self._list_url(u"root_home", p))
        items = self._parse_list(res.get("text", u""))
        if items and p == 1:
            self.homeFirstId = items[0]["vod_id"]
        return {"list": items}

    def categoryContent(self, tid, pg="1", filter=False, extend=None):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1

        slug = _txt(tid).strip(u"/")
        res = self._fetch(self._list_url(slug, page))
        items = self._parse_list(res.get("text", u""))

        # 首页翻页超出范围时站点会回退成首页内容，这里直接判定为到底
        if slug in (u"", u"root_home", u"home"):
            if page == 1:
                if items:
                    self.homeFirstId = items[0]["vod_id"]
            elif items and self.homeFirstId and items[0]["vod_id"] == self.homeFirstId:
                return self._pack(page, [], end=True)

        return self._pack(page, items)

    def searchContent(self, key, quick, pg="1"):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1

        kw = _q(_txt(key).strip())
        if page > 1:
            target = u"%s/search/%s/%d/" % (self.siteUrl, kw, page)
        else:
            target = u"%s/search/%s/" % (self.siteUrl, kw)

        res = self._fetch(target)
        return self._pack(page, self._parse_list(res.get("text", u"")))

    def _clean_stream(self, raw):
        if not raw:
            return u""
        u = _txt(raw).strip().strip(u"'\"")
        for src, dst in URL_ESCAPES:
            u = u.replace(src, dst)
        u = re.sub(u"[\\s\\]\\},]+$", u"", u)
        u = u.strip(u"'\"")
        if u.startswith(u"//"):
            u = u"https:" + u
        return u

    def _episodes(self, html_text):
        urls = []
        seen = set()

        def add(raw):
            u = self._clean_stream(raw)
            if not u or u in seen:
                return
            if not re.match(u"^https?://", u):
                return
            if u"logo" in u.lower():
                return
            seen.add(u)
            urls.append(u)

        m = re.search(
            u'id=["\']article-videos["\'][^>]*data-url=(["\'])([\\s\\S]*?)\\1',
            html_text, re.I)
        if not m:
            m = re.search(
                u'<div[^>]+id=["\']article-videos["\'][\\s\\S]{0,600}?data-url=(["\'])([\\s\\S]*?)\\1',
                html_text, re.I)

        if m:
            raw_val = _unescape(m.group(2)).strip()
            arr = None
            try:
                arr = json.loads(raw_val)
            except Exception:
                arr = None
            if isinstance(arr, _STR):
                arr = [arr]
            if isinstance(arr, list):
                for one in arr:
                    if isinstance(one, dict):
                        one = one.get("url", u"")
                    add(one)
            else:
                for one in re.findall(u"https?://[^\\s\"'<>\\\\]+", raw_val):
                    add(one)

        if not urls:
            for mm in re.finditer(u'data-config=(["\'])([\\s\\S]*?)\\1', html_text):
                cfg = _unescape(mm.group(2))
                v = u""
                try:
                    obj = json.loads(cfg)
                    v = (obj.get("video") or {}).get("url", u"")
                except Exception:
                    mm2 = re.search(u'["\']url["\']\\s*:\\s*["\']([^"\']+)', cfg)
                    if mm2:
                        v = mm2.group(1)
                add(v)

        if not urls:
            for tag in re.findall(u"<video[^>]+>", html_text):
                mm = re.search(u'(?:data-hls-src|data-src|src)=["\']([^"\']+)', tag)
                if mm:
                    add(mm.group(1))

        if not urls:
            for mm in re.finditer(
                    u'["\'](https?:[\\\\/]+[^"\'\\s]+\\.(?:m3u8|mp4)[^"\'\\s]*)["\']', html_text):
                add(mm.group(1))

        return urls

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, (list, tuple)) else _txt(ids)
        aid = re.sub(u"[^0-9A-Za-z_\\-]", u"", _txt(raw))
        if not aid:
            return {"list": []}

        res = self._fetch(u"%s/archives/%s/" % (self.siteUrl, aid))
        t = res.get("text", u"")

        title = u""
        m = re.search(u"<h1[^>]*>([\\s\\S]*?)</h1>", t)
        if m:
            title = clean_title(m.group(1))
        if not title:
            title = u"热点爆料 %s" % aid

        cover = u""
        for pat in (u'itemprop=["\']image["\'][^>]*content=["\']([^"\']+)',
                    u'property=["\']og:image["\'][^>]*content=["\']([^"\']+)',
                    u"loadBannerDirect\\s*\\(\\s*['\"]([^'\"]+)"):
            m = re.search(pat, t, re.S | re.I)
            if m and m.group(1):
                cover = m.group(1)
                break

        # 站内自带：作者（itemprop author）与标签（/tag/ 链接）
        author = u""
        m = re.search(u'itemprop=["\']name["\']\\s+content=["\']([^"\']+)', t)
        if m:
            author = clean_title(m.group(1))
        tags = []
        seen = set()
        for mm in re.finditer(u'href="/tag[s]?/[^"]*"[^>]*>([^<]+)<', t):
            name = clean_title(mm.group(1)).strip(u", ")
            if name and name not in seen and len(name) <= 20:
                seen.add(name)
                tags.append(name)
        tags = tags[:12]

        desc = u""
        m = re.search(u'property=["\']og:description["\'][^>]*content=["\']([^"\']*)', t)
        if m:
            desc = clean_title(m.group(1))

        eps = self._episodes(t)

        play = []
        if len(eps) == 1:
            play.append(u"正片$%s" % eps[0])
        else:
            for i, u in enumerate(eps):
                play.append(u"片段 %02d$%s" % (i + 1, u))

        if not play:
            remark = u"暂无片源"
            play_url = u"暂无片源$http://127.0.0.1"
        elif len(play) == 1:
            remark = u"正片实录"
            play_url = play[0]
        else:
            remark = u"共%d个片段" % len(play)
            play_url = u"#".join(play)

        content = desc
        tag_links = u" ".join([_tag_link(x) for x in tags])
        if tag_links:
            content = (content + u"\n\n" + tag_links).strip() if content else tag_links

        actor = _tag_link(author) if author else u""

        return {
            "list": [{
                "vod_id": aid,
                "vod_name": title,
                "vod_pic": self._wrap_pic(cover),
                "vod_actor": actor,
                "vod_director": u"",
                "vod_remarks": remark,
                "vod_content": content,
                "vod_play_from": u"正片",
                "vod_play_url": play_url,
                "style": dict(_BIG),
            }]
        }

    def _rewrite_m3u8(self, text, base_url, proxy):
        """清单重写：KEY URI 绝对化；.jpg 分片走 localProxy 透传（do=ts，末尾挂 &ext=.ts）"""
        out = []
        for line in _txt(text).splitlines():
            s = line.strip()
            if not s:
                out.append(line)
                continue
            if s.startswith(u"#EXT-X-KEY"):
                m = re.search(u'URI="([^"]+)"', s)
                if m:
                    uri = m.group(1)
                    if not uri.lower().startswith(u"http"):
                        absu = _urljoin(base_url, uri)
                        s = s[:m.start(1)] + absu + s[m.end(1):]
                out.append(s)
                continue
            if s.startswith(u"#"):
                out.append(s)
                continue
            absu = s if s.lower().startswith(u"http") else _urljoin(base_url, s)
            if u".jpg" in absu.lower().split(u"?")[0]:
                out.append(proxy + u"?do=ts&url=" + _q(absu) + u"&ext=.ts")
            else:
                out.append(absu)
        return u"\n".join(out) + u"\n"

    def playerContent(self, flag, id, vipFlags):
        url = _txt(id).strip()
        headers = {
            "User-Agent": self.ua,
            "Referer": self.siteUrl + u"/",
        }
        if not url:
            return {"parse": 1, "playUrl": "", "url": self.siteUrl + u"/", "header": headers}
        if not url.lower().startswith(u"http"):
            # 纯数字 id：拼详情页
            aid = re.sub(u"[^0-9A-Za-z_\\-]", u"", url)
            return {"parse": 1, "playUrl": "", "url": u"%s/archives/%s/" % (self.siteUrl, aid), "header": headers}
        res = self._fetch(url, referer=self.siteUrl + u"/")
        body = res.get("bytes", b"")
        text = res.get("text", u"")
        if res.get("code") != 200 or not body or u"#EXTM3U" not in text[:4096]:
            return {"parse": 1, "playUrl": "", "url": url, "header": headers}
        # .jpg 分片须走代理透传，否则 ffmpeg 系播放器拒收
        if len(body) <= 262144:
            has_jpg = False
            for line in text.splitlines():
                s = line.strip()
                if s and not s.startswith(u"#") and u".jpg" in s.lower().split(u"?")[0]:
                    has_jpg = True
                    break
            if has_jpg:
                try:
                    proxy = self.getProxyUrl()
                except Exception:
                    proxy = u""
                if proxy:
                    return {"parse": 0, "playUrl": "",
                            "url": proxy + u"?do=m3u8&url=" + _q(url) + u"&ext=.m3u8",
                            "header": headers}
        return {"parse": 0, "playUrl": "", "url": url, "header": headers}

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self):
        return ""

    def localProxy(self, params):
        if isinstance(params, _STR):
            try:
                params = dict(_parse_qsl(params))
            except Exception:
                params = {}
        if not isinstance(params, dict):
            params = {}

        do = _txt(params.get("do", u""))
        url = _txt(params.get("url", u""))
        if not url:
            return [404, "text/plain; charset=utf-8", "missing url"]
        real_url = _urlpar.unquote(url)
        try:
            proxy = self.getProxyUrl()
        except Exception:
            proxy = u""

        if do == u"m3u8":
            res = self._fetch(real_url, referer=self.siteUrl + u"/")
            raw = res.get("bytes", b"")
            if not raw:
                return [502, "text/plain; charset=utf-8", "fetch failed"]
            try:
                text = raw.decode("utf-8")
            except Exception:
                text = raw.decode("latin1", "ignore")
            out = self._rewrite_m3u8(text, real_url, proxy)
            return [200, "application/vnd.apple.mpegurl", out.encode("utf-8")]

        res = self._fetch(real_url, referer=self.siteUrl + u"/")
        raw = res.get("bytes", b"")
        if not raw:
            return [502, "text/plain; charset=utf-8", "fetch failed"]
        if do == u"ts":
            return [200, "video/MP2T", raw]
        return [200, self._sniff(raw), raw]
