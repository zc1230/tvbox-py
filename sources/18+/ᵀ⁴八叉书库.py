#!/usr/bin/env python
# -*- coding: utf-8 -*-
# 八叉书库 (8xsk.net) - TVBox/FongMi py 书源 (T4)
# 结构: 列表/详情/目录均为静态 HTML; 章节正文不在页面里, 由章节页内嵌参数
# POST /conapi.php 取 JSON {success, content} 纯文本。本源为纯文本小说源,
# 不产出任何音视频直链 (无 m3u8 / #EXTM3U 媒体), 走壳子小说阅读模式:
# 详情 vod_player=novel + 线路 "小说阅读", playerContent 取正文返回
# novel://{title,content} JSON 交阅读器; localProxy 保留同一正文的 HTML 兜底。

import re
import io
import json
import time
import zlib
import gzip
import ssl

# =====================================================================
# 导入层: Python3 / Jython 2.7 双回退
# =====================================================================
try:
    import urllib.request as _urlreq
    from urllib.parse import quote as _quote, unquote as _unquote, urljoin as _urljoin
    import http.cookiejar as _cookiejar
except ImportError:
    import urllib2 as _urlreq
    from urllib import quote as _quote, unquote as _unquote
    from urlparse import urljoin as _urljoin
    import cookielib as _cookiejar

try:
    import html as _html_mod

    def _unescape(s):
        try:
            return _html_mod.unescape(s)
        except Exception:
            return s
except ImportError:
    try:
        import HTMLParser as _hp_mod
        _hp = _hp_mod.HTMLParser()

        def _unescape(s):
            try:
                return _hp.unescape(s)
            except Exception:
                return s
    except Exception:
        def _unescape(s):
            return s

# =====================================================================
# 文本助手 (Jython 2.7 铁律: 不裸 str() 外部文本, JSON 值用 _STR 判断)
# =====================================================================
try:
    _STR = basestring  # noqa: F821  (py2/Jython)
except NameError:
    _STR = str

try:
    _UNICODE = unicode  # noqa: F821
except NameError:
    _UNICODE = str


def _txt(x):
    """安全转文本: bytes 按 utf-8 解码, 已是文本原样返回, 绝不裸 str() 强转."""
    if x is None:
        return u""
    if isinstance(x, _STR):
        return x if isinstance(x, _UNICODE) else _to_unicode(x)
    if isinstance(x, bytes):
        try:
            return x.decode("utf-8", "ignore")
        except Exception:
            return u""
    try:
        return _UNICODE(x)
    except Exception:
        return u""


def _to_unicode(b):
    try:
        return b.decode("utf-8", "ignore")
    except Exception:
        return u""


def _to_bytes(x):
    """文本转 utf-8 字节 (测长度/发请求用)."""
    if x is None:
        return b""
    if isinstance(x, bytes):
        return x
    if isinstance(x, _STR):
        try:
            return x.encode("utf-8", "ignore")
        except Exception:
            return b""
    try:
        return _UNICODE(x).encode("utf-8", "ignore")
    except Exception:
        return b""


def _strip_tags(s):
    s = re.sub(r"<[^>]+>", u"", _txt(s))
    s = _unescape(s)
    if re.search(r"&(ldquo|rdquo|hellip|mdash|nbsp|amp|lt|gt|quot);", s):
        s = _unescape(s)  # 站点偶有双重转义, 再解一层
    return s.strip()


def _esc_html(s):
    s = _txt(s)
    return s.replace(u"&", u"&amp;").replace(u"<", u"&lt;").replace(u">", u"&gt;")


def _gunzip(raw):
    try:
        return gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
    except Exception:
        return raw


def _inflate(raw):
    try:
        return zlib.decompress(raw)
    except Exception:
        try:
            return zlib.decompressobj(-zlib.MAX_WBITS).decompress(raw)
        except Exception:
            return raw


def _decode_body(raw, enc):
    if not raw:
        return raw
    e = _txt(enc).lower()
    if raw[:2] == b"\x1f\x8b" or "gzip" in e:
        return _gunzip(raw)
    if "deflate" in e:
        return _inflate(raw)
    return raw


# 大图样式: 单层定义, 视频/书籍卡用 "style": dict(_BIG)
_BIG = {"type": "rect", "ratio": 1.33}

# =====================================================================
# T4 基类: 壳子提供 base.spider.Spider (六接口/生命周期由它兜底)
# =====================================================================
from base.spider import Spider


class Spider(Spider):
    HOSTS = [u"https://8xsk.net", u"https://baxsk.com"]

    # 静态分类 (homeContent 零网络): 最新更新排首位
    CATS = [
        (u"latest", u"最新更新"),
        (u"bl1", u"长篇"),
        (u"bl2", u"综合"),
        (u"bl3", u"武侠"),
        (u"bl4", u"历史"),
        (u"bl5", u"都市"),
        (u"bl6", u"玄幻"),
        (u"bl7", u"女生"),
        (u"bl8", u"其他"),
        (u"bl9", u"现代"),
    ]

    CALL_BUDGET = 20.0  # 单接口总预算(秒)

    # =====================================================================
    # 初始化
    # =====================================================================
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self._ensure_state()

    def _ensure_state(self):
        if getattr(self, "_state_ready", False):
            return
        self._state_ready = True
        self._ua = (u"Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    u"AppleWebKit/537.36 (KHTML, like Gecko) "
                    u"Chrome/120.0 Safari/537.36")
        self._cj = None
        self.opener = None
        self._good_host = None
        self._build_opener()

    def _build_opener(self):
        try:
            self._cj = _cookiejar.CookieJar()
            handlers = [_urlreq.HTTPCookieProcessor(self._cj)]
            try:
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                handlers.append(_urlreq.HTTPSHandler(context=ctx))
            except Exception:
                pass
            self.opener = _urlreq.build_opener(*handlers)
        except Exception:
            try:
                self.opener = _urlreq.build_opener()
            except Exception:
                self.opener = None

    def getName(self):
        return u"八叉书库"

    def init(self, extend=""):
        self._ensure_state()
        return True

    def isVideoFormat(self, url):
        try:
            return u"do=read" in _txt(url)
        except Exception:
            return False

    def manualVideoCheck(self):
        return 0

    # =====================================================================
    # 网络层 (唯一抓取缝: _fetch_text / _post_form, 测试可替换)
    # =====================================================================
    def _resp_header(self, resp, name):
        try:
            h = resp.headers
        except Exception:
            h = None
        if h is not None:
            try:
                v = h.get(name)
                if v:
                    return v
            except Exception:
                pass
        try:
            info = resp.info()
            return info.get(name) or ""
        except Exception:
            return ""

    def _open_read(self, req, timeout):
        if self.opener is None:
            self._build_opener()
        resp = self.opener.open(req, timeout=timeout)
        try:
            try:
                raw = resp.read()
            except Exception as e:
                raw = getattr(e, "partial", b"") or b""
            enc = self._resp_header(resp, "Content-Encoding")
            return _decode_body(raw, enc)
        finally:
            try:
                resp.close()
            except Exception:
                pass

    def _host_order(self):
        """域名顺序: 上次成功的域名排前面 (盒端某域名慢/不通时不逐页重复罚时)."""
        g = getattr(self, "_good_host", None)
        if g and g in self.HOSTS:
            return [g] + [h for h in self.HOSTS if h != g]
        return list(self.HOSTS)

    def _fetch_text(self, url, ref=u"", timeout=10):
        """GET 文本: 成功域名优先、其余同路径兜底, 失败返回空串."""
        self._ensure_state()
        url = _txt(url)
        path = url
        for host in self.HOSTS:
            if url.startswith(host):
                path = url[len(host):]
                break
        for host in self._host_order():
            full = host + path if path.startswith(u"/") else url
            try:
                h = {
                    "User-Agent": self._ua,
                    "Accept": u"text/html,application/xhtml+xml,application/json,*/*",
                    "Accept-Encoding": u"gzip, deflate",
                    "Accept-Language": u"zh-CN,zh;q=0.9",
                }
                if ref:
                    h["Referer"] = _txt(ref)
                req = _urlreq.Request(_txt(full), headers=h)
                raw = self._open_read(req, timeout)
                if raw:
                    self._good_host = host
                    return _txt(raw)
            except Exception:
                pass
        return u""

    def _post_form(self, url, pairs, ref=u"", timeout=10):
        """POST 表单 (pairs 为有序 (k, v) 列表), 返回响应文本."""
        self._ensure_state()
        url = _txt(url)
        path = url
        for host in self.HOSTS:
            if url.startswith(host):
                path = url[len(host):]
                break
        body_parts = []
        for k, v in pairs:
            body_parts.append(_quote(_to_bytes(k), safe="") + "=" +
                              _quote(_to_bytes(v), safe=""))
        body = "&".join(body_parts)
        if not isinstance(body, bytes):
            body = _to_bytes(body)
        for host in self._host_order():
            full = host + path if path.startswith(u"/") else url
            try:
                h = {
                    "User-Agent": self._ua,
                    "Accept": u"application/json, text/javascript, */*; q=0.01",
                    "Accept-Encoding": u"gzip, deflate",
                    "Accept-Language": u"zh-CN,zh;q=0.9",
                    "Content-Type": u"application/x-www-form-urlencoded; charset=UTF-8",
                    "X-Requested-With": u"XMLHttpRequest",
                }
                if ref:
                    h["Referer"] = _txt(ref)
                req = _urlreq.Request(_txt(full), data=body, headers=h)
                raw = self._open_read(req, timeout)
                if raw:
                    self._good_host = host
                    return _txt(raw)
            except Exception:
                pass
        return u""

    # =====================================================================
    # 卡片解析 (列表/书库/搜索结果同构)
    # =====================================================================
    def _parse_cards(self, html):
        out = []
        if not html:
            return out
        # 不用 re.split 前瞻切分 (Jython 的 re 对零宽匹配切分不生效), 改 finditer 定位切片
        marker = r'<div class="col-md-3 col-sm-6 col-xs-6 home-truyendecu"'
        starts = [mm.start() for mm in re.finditer(marker, html)]
        blocks = []
        for i, st in enumerate(starts):
            en = starts[i + 1] if i + 1 < len(starts) else len(html)
            blocks.append(html[st:en])
        seen = set()
        for b in blocks:
            m = re.search(r'href="/novel(\d+)/"\s+title="([^"]+)"', b)
            if not m:
                continue
            bid = m.group(1)
            if bid in seen:
                continue
            seen.add(bid)
            name = _unescape(m.group(2)).strip()
            pic = u""
            im = re.search(r'<img[^>]*?\ssrc="(https?://[^"]+)"', b)
            if im:
                pic = im.group(1)
            status = u""
            sm = re.search(r'class="hoan-thanh-mau">([^<]+)</span>', b)
            if sm:
                status = sm.group(1).strip()
            author = u""
            am = re.search(r'chuyen-muc"\s*>\s*<span[^>]*></span>\s*<a>([^<]+)</a>', b)
            if am:
                author = _unescape(am.group(1)).strip()
            latest = u""
            lm = re.search(r'href="/novel\d+/chapter\d+\.html"[^>]*>([\s\S]*?)</a>', b)
            if lm:
                latest = re.sub(r"\s+", u" ", _strip_tags(lm.group(1))).strip()
                if status and latest.startswith(status):
                    latest = latest[len(status):].strip()
            date = u""
            dm = re.findall(r'(\d{4}-\d{2}-\d{2})', b)
            if dm:
                date = dm[-1]
            remarks = status
            if latest:
                remarks = (status + u" · " + latest) if status else latest
            card = {
                "vod_id": bid,
                "vod_name": name,
                "vod_pic": pic,
                "vod_remarks": remarks,
                "style": dict(_BIG),
            }
            if author:
                card["vod_actor"] = author
            if date:
                card["vod_year"] = date[:4]
            out.append(card)
        return out

    # =====================================================================
    # 首页
    # =====================================================================
    def homeContent(self, filter):
        self._ensure_state()
        classes = [{"type_name": nm, "type_id": tid} for tid, nm in self.CATS]
        return {"class": classes, "filters": {}, "list": []}

    def homeVideoContent(self):
        self._ensure_state()
        try:
            html = self._fetch_text(self.HOSTS[0] + u"/latest/", timeout=6)
            lst = self._parse_cards(html)
            if not lst:
                html = self._fetch_text(self.HOSTS[0] + u"/booklist1", timeout=6)
                lst = self._parse_cards(html)
            return {"list": lst}
        except Exception:
            return {"list": []}

    # =====================================================================
    # 分类
    # =====================================================================
    def _cat_url(self, tid, pg):
        if tid == u"latest":
            if pg <= 1:
                return self.HOSTS[0] + u"/latest/"
            return self.HOSTS[0] + u"/latest/index_%d.html" % pg
        n = tid[2:] if tid.startswith(u"bl") else u"1"
        if pg <= 1:
            return self.HOSTS[0] + u"/booklist" + n
        return self.HOSTS[0] + u"/booklist%s/%d.html" % (n, pg)

    def _cat_pagecount(self, html, tid, pg, got):
        mx = 0
        if tid == u"latest":
            nums = [int(x) for x in re.findall(r'/latest/index_(\d+)\.html', html or u"")]
        else:
            n = tid[2:] if tid.startswith(u"bl") else u"1"
            nums = [int(x) for x in re.findall(r'/booklist%s/(\d+)\.html' % n, html or u"")]
        if nums:
            mx = max(nums)
        if mx < pg:
            mx = pg + 1 if got else pg
        return mx

    def categoryContent(self, tid, pg, filter, extend):
        self._ensure_state()
        try:
            page = int(pg) if _txt(pg).isdigit() else 1
        except Exception:
            page = 1
        tid = _txt(tid)
        lst = []
        html = u""
        try:
            html = self._fetch_text(self._cat_url(tid, page), timeout=10)
            lst = self._parse_cards(html)
        except Exception:
            lst = []
        pagecount = self._cat_pagecount(html, tid, page, bool(lst))
        return {
            "page": page,
            "pagecount": pagecount,
            "limit": len(lst),
            "total": 999999,
            "list": lst,
        }

    # =====================================================================
    # 详情 + 目录
    # =====================================================================
    def _og(self, html, prop):
        m = re.search(r'property="%s"\s+content="([^"]*)"' % re.escape(prop), html)
        if not m:
            m = re.search(r'content="([^"]*)"\s+property="%s"' % re.escape(prop), html)
        return _unescape(m.group(1)).strip() if m else u""

    def _toc_page(self, html, bid):
        """取一页目录的 (章序号 -> 章标题): 跳过分隔符 9999999 与页眉页脚噪声."""
        pat = r'href="/novel%s/chapter(\d+)\.html"[^>]*>([\s\S]*?)</a>' % re.escape(bid)
        found = {}
        for num_s, t in re.findall(pat, html or u""):
            try:
                num = int(num_s)
            except Exception:
                continue
            if num >= 9999999:
                continue
            title = _strip_tags(t)
            old = found.get(num)
            if old is None or (old == u"开始阅读" and title != u"开始阅读") or len(title) > len(old):
                if title != u"开始阅读" or old is None:
                    found[num] = title
        return found

    def detailContent(self, ids):
        self._ensure_state()
        try:
            raw = ids[0] if isinstance(ids, (list, tuple)) else ids
        except Exception:
            raw = ids
        bid = re.sub(r"\D", u"", _txt(raw))
        if not bid:
            return {"list": []}
        base = self.HOSTS[0] + u"/novel" + bid + u"/"
        try:
            html = self._fetch_text(base, timeout=8)
            if not html:
                return {"list": []}
            name = self._og(html, u"og:novel:book_name")
            if not name:
                tm = re.search(r"<title>([^_<]+)", html)
                name = _unescape(tm.group(1)).strip() if tm else (u"小说" + bid)
            author = self._og(html, u"og:novel:author")
            cate = self._og(html, u"og:novel:category")
            status = self._og(html, u"og:novel:status")
            upd = self._og(html, u"og:novel:update_time")
            pic = self._og(html, u"og:image")
            # 简介取 meta description: "书名 :简介" 形态
            intro = u""
            dm = re.search(r'<meta name="description" content="([^"]*)"', html)
            if dm:
                intro = _unescape(dm.group(1)).strip()
                if intro.startswith(name):
                    intro = intro[len(name):].strip().lstrip(u":： ").strip()
            content = intro
            if cate:
                tag = u'[a=cr:{"name":"%s"}/]%s[/a]' % (cate.replace(u'"', u""), cate)
                content = (tag + u"\n" + intro) if intro else tag
            # 目录: 先定总量再补标题。第 1 页带"最新章节"块, 其最大序号即
            # 总章数-1 (实测 3 本书全对上); 分页链接给总页数作兜底信号。
            # 先按总量合成全量条目, 真实标题只在 12s 预算内逐页补 (单页 6s),
            # 任一页失败/超时都不影响整本线路出齐。
            chapters = self._toc_page(html, bid)
            pnums = [int(x) for x in re.findall(r'/novel%s/\?p=(\d+)' % re.escape(bid), html)]
            if not pnums:
                pnums = [int(x) for x in re.findall(r'\?p=(\d+)', html)]
            total_pages = max(pnums) if pnums else 1
            seen_max = max(chapters.keys()) if chapters else -1
            # 第 1 页已露出 >=50 的序号 => 真末章在第 1 页定死, 总量精确
            exact_end = seen_max >= 50
            total_count = seen_max + 1
            toc_deadline = time.time() + 12.0
            fetched_all = total_pages <= 1
            for p in range(2, total_pages + 1):
                remain = toc_deadline - time.time()
                if remain <= 0.5:
                    break
                try:
                    ph = self._fetch_text(base + u"?p=%d" % p,
                                          timeout=max(1, int(min(6, remain))))
                    part = self._toc_page(ph, bid)
                    for k, v in part.items():
                        if k not in chapters or (chapters[k] == u"开始阅读" and v != u"开始阅读"):
                            chapters[k] = v
                    if part:
                        total_count = max(total_count, max(part.keys()) + 1)
                except Exception:
                    pass
                if p == total_pages:
                    fetched_all = True
            if not fetched_all and not exact_end and total_pages > 1:
                # 没能逐页确认总量时按总页数x50 兜底合成 (宁可尾部少量虚章
                # 点开是提示页, 不可整段缺失真章)
                total_count = max(total_count, total_pages * 50)
            if total_count <= 0:
                return {"list": [{
                    "vod_id": bid, "vod_name": name, "vod_pic": pic,
                    "vod_actor": author, "vod_content": content,
                    "vod_remarks": status,
                }]}
            full = []
            for i in range(0, total_count):
                t = chapters.get(i)
                if not t or t == u"开始阅读":
                    t = u"第%d章" % (i + 1)
                full.append((i, t))
            froms, urls = self._build_play(full, bid)
            item = {
                "vod_id": bid,
                "vod_name": name,
                "vod_pic": pic,
                "vod_actor": author,
                "vod_director": u"",
                "vod_content": content,
                "vod_remarks": status,
                "vod_play_from": u"$$$".join(froms),
                "vod_play_url": u"$$$".join(urls),
                "vod_player": u"novel",
                "style": dict(_BIG),
            }
            if upd:
                item["vod_year"] = upd[:4]
            return {"list": [item]}
        except Exception:
            return {"list": []}

    def _build_play(self, chapters, bid):
        """小说模式单线路: vod_play_from="小说阅读", 全部章节以 # 连接进
        vod_play_url, 每集 "标题$bid:idx" 便于 playerContent 还原章节正文."""
        eps = []
        for idx, title in chapters:
            t = _txt(title)
            for bad in (u"#", u"$"):
                t = t.replace(bad, u" ")
            t = re.sub(r"\s+", u" ", t).strip()
            if len(t) > 40:
                t = t[:40]
            if not t:
                t = u"第%d章" % (idx + 1)
            eps.append(t + u"$" + bid + u":" + _txt(idx))
        return [u"小说阅读"], [u"#".join(eps)]

    # =====================================================================
    # 搜索 (帝国CMS: POST /e/search/index.php -> 302 结果页)
    # =====================================================================
    def searchContent(self, key, quick, pg="1"):
        self._ensure_state()
        kw = _txt(key).strip()
        if not kw:
            return {"list": []}
        lst = []
        try:
            pairs = [(u"keyboard", kw), (u"show", u"title"), (u"searchget", u"1")]
            html = self._post_form(self.HOSTS[0] + u"/e/search/index.php",
                                   pairs, ref=self.HOSTS[0] + u"/", timeout=10)
            lst = self._parse_cards(html)
        except Exception:
            lst = []
        try:
            page = int(pg) if _txt(pg).isdigit() else 1
        except Exception:
            page = 1
        return {
            "page": page,
            "pagecount": page,
            "limit": len(lst),
            "total": len(lst),
            "list": lst,
        }

    # =====================================================================
    # 播放/阅读: 返回 novel:// 协议正文, 交壳子小说阅读器
    # =====================================================================
    def playerContent(self, flag, id, vipFlags=None):
        self._ensure_state()
        token = _txt(id).strip()
        m = re.match(r"(\d+):(\d+)", token)
        if not m:
            return {"parse": 0, "jx": 0, "url": u"", "header": u""}
        bid, idx = m.group(1), m.group(2)
        try:
            title, body = self._fetch_chapter_text(bid, idx)
        except Exception:
            title, body = u"", u""
        if not title:
            try:
                title = u"第%d章" % (int(idx) + 1)
            except Exception:
                title = u"正文"
        text = u"\n".join(self._clean_paras(body))
        if not text:
            text = u"正文加载失败，请稍后重试。"
        payload = json.dumps({"title": title, "content": text},
                             ensure_ascii=False)
        return {"parse": 0, "jx": 0, "url": u"novel://" + payload,
                "header": u""}

    # =====================================================================
    # localProxy: 取章节正文, 清洗为 HTML 交阅读器
    # =====================================================================
    def localProxy(self, params):
        try:
            p = {}
            if isinstance(params, dict):
                for k, v in params.items():
                    p[_txt(k)] = _txt(v)
            elif isinstance(params, _STR):
                qs = _txt(params)
                if u"?" in qs:
                    qs = qs.split(u"?", 1)[1]
                for pair in qs.split(u"&"):
                    if u"=" in pair:
                        k, v = pair.split(u"=", 1)
                        p[_unquote(k)] = _unquote(v)
            # 触发口径放宽: type/do 任一为 read, 或 b&c 一对都在 (本源代理
            # 只做阅读一件事) —— 防壳子参数表把 do 顶成 py 时整链落空
            want_read = (p.get(u"type") == u"read" or p.get(u"do") == u"read"
                         or (u"b" in p and u"c" in p))
            if want_read:
                bid = re.sub(r"\D", u"", p.get(u"b", u""))
                idx = re.sub(r"\D", u"", p.get(u"c", u""))
                if bid and idx != u"":
                    try:
                        html = self._read_chapter(bid, idx)
                    except Exception:
                        html = self._hint_page(u"正文加载失败，请稍后重试。")
                    return [200, u"text/html; charset=utf-8",
                            _to_bytes(html), {}]
                # 读请求但参数不全: 也回 200 提示页, 不让阅读器吃 404 判死
                hint = self._hint_page(u"无法确定章节，请返回目录重新打开。")
                return [200, u"text/html; charset=utf-8", _to_bytes(hint), {}]
            return [404, u"text/plain; charset=utf-8", u"", u""]
        except Exception:
            return [404, u"text/plain; charset=utf-8", u"", u""]

    def _page_wrap(self, title, inner):
        return (u"<!DOCTYPE html><html><head><meta charset=\"utf-8\">"
                u"<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
                u"<title>" + _esc_html(title) + u"</title>"
                u"<style>body{font-size:19px;line-height:1.95;padding:14px;"
                u"background:#f7f3ea;color:#222}p{text-indent:2em;margin:0.7em 0}"
                u"h3{font-size:21px;text-align:center}</style></head><body>"
                u"<h3>" + _esc_html(title) + u"</h3>" + inner +
                u"</body></html>")

    def _hint_page(self, msg):
        return self._page_wrap(u"提示", u"<p>" + _esc_html(msg) + u"</p>")

    def _chapter_params(self, page_html):
        body = None
        for pat in (r'\$\.post\("/conapi\.php",\s*\{([\s\S]*?)\}',
                    r"\$\.post\('/conapi\.php',\s*\{([\s\S]*?)\}",
                    r'conapi\.php",\s*\{([\s\S]*?)\}'):
            m = re.search(pat, page_html or u"")
            if m:
                body = m.group(1)
                break
        if body is None:
            return None
        pairs = []
        for k, v in re.findall(r'["\'](\w+)["\']\s*:\s*["\']?([^"\',}]+)["\']?', body):
            pairs.append((_txt(k), _txt(v).strip()))
        return pairs if pairs else None

    def _fetch_chapter_text(self, bid, idx):
        """走 conapi 取正文, 返回 (标题, 正文文本或站点提示)."""
        chap_url = self.HOSTS[0] + u"/novel%s/chapter%s.html" % (bid, idx)
        title = u""
        for attempt in range(2):
            page = self._fetch_text(chap_url, timeout=8)
            if not page:
                continue
            tm = re.search(r"<title>([^_<]+)", page)
            if tm:
                title = _unescape(tm.group(1)).strip()
            pairs = self._chapter_params(page)
            if not pairs:
                continue
            resp = self._post_form(self.HOSTS[0] + u"/conapi.php", pairs,
                                   ref=chap_url, timeout=10)
            if not resp:
                continue
            try:
                data = json.loads(resp)
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            ok = data.get("success")
            body = _txt(data.get("content"))
            if _txt(ok) == u"1" and body:
                return title, body
            if body and attempt == 1:
                return title, body  # 站点提示(如访问异常)原样交阅读器展示
        return title, u""

    def _clean_paras(self, body):
        """正文按行切自然段: 去空行与站点推广行, 返回段落文本列表."""
        body = _txt(body).replace(u"\r\n", u"\n").replace(u"\r", u"\n")
        paras = []
        for line in body.split(u"\n"):
            t = line.strip().strip(u"　").strip()
            if not t:
                continue
            if u"八叉书库" in t and (u"http" in t or u"www." in t):
                continue  # 站点推广行
            paras.append(t)
        return paras

    def _read_chapter(self, bid, idx):
        self._ensure_state()
        try:
            title, body = self._fetch_chapter_text(bid, idx)
        except Exception:
            title, body = u"", u""
        if not title:
            try:
                title = u"第%d章" % (int(idx) + 1)
            except Exception:
                title = u"正文"
        paras = self._clean_paras(body)
        if not paras:
            paras = [u"正文加载失败，请稍后重试。"]
        inner = u"".join(u"<p>" + _esc_html(t) + u"</p>" for t in paras)
        return self._page_wrap(title, inner)

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self):
        return ""

    def destroy(self):
        pass
