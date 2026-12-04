# -*- coding: utf-8 -*-
"""
导航:   https://www.qiushui.vip
           https://www.qiushuitv.cn
           https://www.qiushuiying.cn
由「影视py源生成器」自动生成 2026-09-15 17:53
站点: https://www.1234sp.cc
接口: T4 (检修版: 去 requests/bs4 硬依赖, 正则解析, Jython 2.7 兼容,
      分类补全为文件夹三级分层, pagecount 按站内真实总数;
      播放双线路: 直连 + localProxy 代理, douyinvod 链禁带 Referer)
"""

import re
import json
import time
import base64
import ssl

# ---------------------------------------------------------------------------
# 导入层: Python3 / Jython 2.7 双回退 (顶层只依赖标准库)
# ---------------------------------------------------------------------------
try:
    import urllib.request as _urlreq
    import urllib.error as _urlerr
    import urllib.parse as _urlparse
    import http.cookiejar as _cookiejar
    import http.client as _httpclient
except ImportError:
    import urllib2 as _urlreq
    import urllib2 as _urlerr
    import urllib as _urlparse
    from urlparse import urlparse as _urlparse_fn, parse_qs as _parse_qs_fn, \
        urljoin as _urljoin_fn
    import cookielib as _cookiejar
    import httplib as _httpclient

    class _ParseNS(object):
        pass
    _pns = _ParseNS()
    _pns.urlparse = _urlparse_fn
    _pns.quote = _urlparse.quote
    _pns.unquote = _urlparse.unquote
    _pns.urlencode = _urlparse.urlencode
    _pns.parse_qs = _parse_qs_fn
    _pns.urljoin = _urljoin_fn
    _urlparse = _pns

try:
    _urljoin = _urlparse.urljoin
except Exception:
    def _urljoin(base, url):
        return url

try:
    import html as _html_mod

    def _unesc(s):
        try:
            return _html_mod.unescape(s)
        except Exception:
            return s
except ImportError:
    try:
        from HTMLParser import HTMLParser as _HP

        def _unesc(s):
            try:
                return _HP().unescape(s)
            except Exception:
                return s
    except ImportError:
        def _unesc(s):
            return s

try:
    import requests as _requests
except Exception:
    _requests = None

# ---------------------------------------------------------------------------
# 文本助手: Jython 2.7 里 json/网络返回多为 unicode, isinstance(x, str) 恒 False,
# 裸 str() 遇中文会 UnicodeEncodeError, 一律走 _STR/_txt/_to_bytes
# ---------------------------------------------------------------------------
try:
    _STR = basestring  # noqa: F821
except NameError:
    _STR = str

try:
    _BYTES = bytes
except NameError:
    _BYTES = str  # py2: bytes 即 str


def _to_bytes(s):
    if s is None:
        return b""
    if isinstance(s, _BYTES):
        return s
    try:
        return s.encode("utf-8", "ignore")
    except Exception:
        return b""


def _txt(s):
    if s is None:
        return u""
    if isinstance(s, _BYTES):
        try:
            return s.decode("utf-8", "ignore")
        except Exception:
            return u""
    if isinstance(s, _STR):
        return s
    try:
        return u"%s" % (s,)
    except Exception:
        return u""


def _clean(s):
    """去标签 + 反转义 + 折叠空白"""
    t = _txt(s)
    t = re.sub(r"<[^>]+>", u" ", t)
    t = _unesc(t)
    t = re.sub(r"\s+", u" ", t)
    return t.strip()


def _tag_link(name):
    """可点击搜索小标签 [a=cr:{...}/]名[/a]"""
    n = _clean(name)
    if not n:
        return u""
    esc = n.replace(u"\\", u"\\\\").replace(u'"', u'\\"')
    return u'[a=cr:{"name":"%s"}/]%s[/a]' % (esc, n)


# ---------------------------------------------------------------------------
# 基类: 四级兜底 (base.spider -> t4.base.spider -> spider -> 内置占位)
# ---------------------------------------------------------------------------
try:
    from base.spider import Spider as SpiderBase
except ImportError:
    try:
        from t4.base.spider import Spider as SpiderBase
    except ImportError:
        try:
            from spider import Spider as SpiderBase
        except ImportError:
            class SpiderBase(object):
                """脱离影视壳独立运行时的占位基类，便于本地自检"""

                def getProxyUrl(self):
                    return ""


class _Resp(object):
    """统一的响应小对象 (替代 requests.Response 的 status_code/text/url)"""
    __slots__ = ("status_code", "text", "url")

    def __init__(self, status_code, text, url):
        self.status_code = status_code
        self.text = text
        self.url = url


class Spider(SpiderBase):
    name = u"1234影视"
    base_url = "https://www.1234sp.cc"
    host = "https://www.1234sp.cc"
    site_url = "https://www.1234sp.cc"
    timeout = 12
    UA_MOBILE = (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 "
        "Mobile/15E148 Safari/604.1"
    )
    page_size = 36
    search_size = 24

    # 分类树: (顶级名, 顶级 token, [(子分类名, 子分类 token), ...])
    # 2026-10-24 实站逐页核对 (导航 5 类 + 各分类页 pixel-filter-row 子分类全量)
    CATS = [
        (u"连续剧", "A2xeflx0UY1tu", [
            (u"国产剧", "A1zZRjN083yIX"), (u"港台剧", "A1vocTi262A4n"),
            (u"欧美剧", "A1d2UDP06Kv5I"), (u"韩国剧", "A1ZHexk0TsGRb"),
            (u"日本剧", "A1kY8ij34a2CF"), (u"泰国剧", "A1gnJT41Wl9SP"),
            (u"其他剧", "A1O1BCl3sXwad"),
        ]),
        (u"电影", "A2mOC0y4HbZ3l", [
            (u"喜剧", "A2idMlJ49C2tX"), (u"动作", "A2esXVe1UdisF"),
            (u"爱情", "A2M6PFL1tYL3U"), (u"恐怖", "A2Tc3kf1UUB3F"),
            (u"犯罪", "A2PrEV01jrfYy"), (u"剧情", "A2756Eh1WkGKD"),
            (u"奇幻", "A23KGz24Mz907"), (u"战争", "A2Eakk12GoKEK"),
            (u"悬疑", "A2ApvUM3iOu01"), (u"动画", "A1s3nE31yzGaQ"),
            (u"科幻", "A2ILZzg2dr1WD"), (u"其他片", "A1oIxyO4EmwKm"),
        ]),
        (u"动漫", "A2ttqWI1YGgTu", [
            (u"国漫", "A1KGLx64BWy5k"), (u"日漫", "A1VWpi53ICCKJ"),
            (u"其他动漫", "A1Rm0SQ3lvlSz"),
        ]),
        (u"综艺", "A2b7iFz0ozYru", [
            (u"国产综艺", "A0xjOR80zha71"), (u"港澳综艺", "A15F2wS3VQMBM"),
            (u"日韩综艺", "A18zsC70g5g96"), (u"其他综艺", "A1GVWhR1ONhYa"),
        ]),
        (u"伦理", "A2XMt0K0jbHHd", [
            (u"日韩", "A1CkhRm4TdHmP"), (u"港台", "A0tyZBT1UNFDf"),
            (u"欧美", "A0qDjvo2APjcL"), (u"其他伦理", "A11UDgn1IdxK6"),
        ]),
    ]

    def __init__(self):
        self._extend = ""
        self._session = None
        self._opener = None
        self._jar = None
        self._permit = None
        self._ssl_ctx = None
        self._cookie_domain = ".1234sp.cc"

    # -- 基础 ---------------------------------------------------------------

    def getName(self):
        return self.name

    def init(self, extend=""):
        self._extend = extend or ""
        self._ensure_state()

    def _ensure_state(self):
        """壳子可能跳过 init, 每个接口入口都要能自恢复状态"""
        if self._ssl_ctx is None:
            self._ssl_ctx = self._make_ssl_ctx()
        if self._opener is None:
            self._jar = _cookiejar.CookieJar()
            handlers = [_urlreq.HTTPCookieProcessor(self._jar)]
            if self._ssl_ctx is not None:
                try:
                    handlers.append(_urlreq.HTTPSHandler(context=self._ssl_ctx))
                except Exception:
                    pass
            self._opener = _urlreq.build_opener(*handlers)
        if self._session is None and _requests is not None:
            try:
                s = _requests.Session()
                s.headers.clear()
                s.headers.update({
                    "User-Agent": self.UA_MOBILE,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.9",
                    "Accept-Encoding": "identity",
                    "Referer": self.base_url + "/",
                })
                self._session = s
                if self._permit:
                    try:
                        s.cookies.set("maccms_human_permit", self._permit["cookie"],
                                      domain=self._cookie_domain, path="/")
                    except Exception:
                        pass
            except Exception:
                self._session = None

    @staticmethod
    def _make_ssl_ctx():
        try:
            return ssl._create_unverified_context()
        except Exception:
            pass
        try:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            return ctx
        except Exception:
            return None

    def isVideoFormat(self, url):
        u = _txt(url).lower().split("?")[0]
        return u.endswith((".m3u8", ".mp4", ".mkv", ".avi", ".mov", ".flv",
                           ".wmv", ".mpg", ".mpeg", ".m4v", ".ts", ".webm"))

    def manualVideoCheck(self):
        return 0

    def destroy(self):
        if self._session is not None:
            try:
                self._session.close()
            except Exception:
                pass
            self._session = None

    # -- localProxy: 代理线路取流 ------------------------------------------
    # douyinvod 系 CDN 实测铁律: 请求带任何 Referer 一律 403, 不带才 200。
    # 壳子播放栈若给直连地址补 Referer, 直连线必挂; 代理线由脚本会话亲自
    # 取流 (永不带 Referer), 壳子只跟 127.0.0.1 说话, 绕开该限制。

    @staticmethod
    def _b64e(s):
        return base64.urlsafe_b64encode(_to_bytes(s)).decode("ascii").rstrip("=")

    @staticmethod
    def _b64d(s):
        t = _txt(s).strip()
        if not t:
            return u""
        t += "=" * (-len(t) % 4)
        try:
            return _txt(base64.urlsafe_b64decode(_to_bytes(t)))
        except Exception:
            return u""

    def _proxy_base(self):
        try:
            base = self.getProxyUrl()
        except Exception:
            base = ""
        return _txt(base)

    def _proxy_wrap(self, action, target):
        base = self._proxy_base()
        if not base or not target:
            return ""
        sep = "&" if "?" in base else "?"
        return "%s%sdo=%s&u=%s" % (base, sep, action, self._b64e(target))

    def localProxy(self, param):
        self._ensure_state()
        p = {}
        if isinstance(param, dict):
            p = param
        elif isinstance(param, _STR):
            q = param.split("?", 1)[-1]
            try:
                qs = _urlparse.parse_qs(q)
                for k in qs:
                    if qs[k]:
                        p[k] = qs[k][0]
            except Exception:
                p = {}
        # 动作识别多路兜底: getProxyUrl 的 base 自带 do=py, 追加的 do=play/seg
        # 在壳子的参数表里可能被先到先得顶掉, 故 do/type/task 任一命中即可;
        # 都对不上但带了本源专属的 u 参数 (b64 媒体地址) 也照常出流 ——
        # play 与 seg 共用同一处理 (按内容判 m3u8 重写, 否则字节透传)
        do = _txt(p.get("do") or "")
        if do not in ("play", "seg"):
            do = _txt(p.get("type") or p.get("task") or "")
        target = self._b64d(p.get("u") or "")
        if not target:
            return [404, "text/plain", ""]
        if do not in ("play", "seg") and not target.lower().startswith("http"):
            return [404, "text/plain", ""]
        res = self._fetch_raw(target)
        if res is None:
            return [404, "text/plain", ""]
        status, ctype, body = res
        head = body[:64].lstrip(b"\xef\xbb\xbf").lstrip()
        if head.startswith(b"#EXTM3U"):
            text = _txt(body)
            rewritten = self._rewrite_playlist(text, target)
            return [200, "application/vnd.apple.mpegurl", _to_bytes(rewritten)]
        return [status or 200, ctype or "application/octet-stream", body]

    def _rewrite_playlist(self, text, base_url):
        """m3u8 重写: 媒体行与 URI="..." 一律 absolutize 后包 do=seg 代理"""
        out = []
        for ln in (text or "").splitlines():
            s = ln.strip()
            if not s:
                out.append(ln)
                continue
            if s.startswith("#"):
                def _sub(m):
                    absu = _urljoin(base_url, m.group(2))
                    wrapped = self._proxy_wrap("seg", absu)
                    return m.group(1) + (wrapped or absu) + m.group(3)
                out.append(re.sub(r'(URI=")([^"]+)(\")', _sub, ln))
            else:
                absu = _urljoin(base_url, s)
                out.append(self._proxy_wrap("seg", absu) or absu)
        return "\n".join(out)

    @staticmethod
    def _ctype_of(resp):
        try:
            h = resp.headers
        except Exception:
            h = None
        if h is not None:
            try:
                v = h.get("Content-Type")
                if v:
                    return v
            except Exception:
                pass
        try:
            info = resp.info()
            v = info.get("Content-Type")
            if v:
                return v
        except Exception:
            pass
        return None

    def _fetch_raw(self, url, timeout=None):
        """取原始字节 (代理透传专用): 只带 UA + Accept */*, 永不带 Referer
        (douyinvod 见 Referer 即 403); 统一走 urllib opener, 与盒端同路径,
        cookie 罐共享。返回 (status, content_type, bytes) 或 None。"""
        self._ensure_state()
        timeout = timeout or self.timeout
        hd = {
            "User-Agent": self.UA_MOBILE,
            "Accept": "*/*",
            "Accept-Encoding": "identity",
        }
        req = _urlreq.Request(url, headers=hd)
        try:
            resp = self._opener.open(req, timeout=timeout)
            try:
                data = resp.read()
            except Exception as e:
                data = getattr(e, "partial", None)
                if not data:
                    raise
            try:
                code = resp.getcode() or 200
            except Exception:
                code = 200
            return code, self._ctype_of(resp), _to_bytes(data)
        except _urlerr.HTTPError as e:
            try:
                data = e.read()
            except Exception:
                data = b""
            return e.code, self._ctype_of(e), _to_bytes(data)
        except Exception as e:
            self._log(u"RAW 异常 %s: %s" % (url, e))
            return None

    def getHeaders(self):
        return {
            "User-Agent": self.UA_MOBILE,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": self.base_url + "/",
        }

    # -- 传输层 --------------------------------------------------------------

    def _get(self, url, referer=None, headers=None, timeout=None):
        """统一 GET: 有 requests 用 requests, 否则 urllib (盒端走 urllib)。
        返回 _Resp 或 None (网络异常); HTTP 错误码以 _Resp 形式返回。
        429 时退避 3 秒重试一次 (站方限流实测)。"""
        self._ensure_state()
        timeout = timeout or self.timeout
        resp = self._get_once(url, referer, headers, timeout)
        if resp is None:
            # 站方连接偶发抖动 (TLS 握手超时/提前断开实测), 短退避重试一次
            time.sleep(1.5)
            resp = self._get_once(url, referer, headers, timeout)
        if resp is not None and resp.status_code == 429:
            time.sleep(3)
            resp = self._get_once(url, referer, headers, timeout)
        return resp

    def _get_once(self, url, referer, headers, timeout):
        hd = {
            "User-Agent": self.UA_MOBILE,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept-Encoding": "identity",
            "Referer": referer or (self.base_url + "/"),
        }
        if headers:
            hd.update(headers)
        if self._session is not None:
            try:
                r = self._session.get(url, headers=hd, timeout=timeout,
                                      allow_redirects=True, verify=False)
                try:
                    r.encoding = "utf-8"
                except Exception:
                    pass
                return _Resp(r.status_code, _txt(r.text), _txt(r.url))
            except Exception as e:
                self._log(u"GET 异常 %s: %s" % (url, e))
                return None
        # urllib 路径 (Jython 盒端)
        req = _urlreq.Request(url, headers=hd)
        try:
            resp = self._opener.open(req, timeout=timeout)
            body = self._read_body(resp)
            return _Resp(resp.getcode(), body, resp.geturl())
        except _urlerr.HTTPError as e:
            try:
                body = self._read_body(e)
            except Exception:
                body = u""
            try:
                eurl = e.geturl()
            except Exception:
                eurl = url
            return _Resp(e.code, body, eurl)
        except Exception as e:
            self._log(u"GET 异常 %s: %s" % (url, e))
            return None

    @staticmethod
    def _read_body(resp):
        try:
            data = resp.read()
        except Exception as e:
            # IncompleteRead: 用已读到的部分正文 (站方连接偶发提前断开)
            data = getattr(e, "partial", None)
            if not data:
                raise
        return _txt(data)

    def _log(self, msg):
        try:
            print(u"[%s] %s" % (self.name, msg))
        except Exception:
            pass

    # -- 人形验证 (搜索门控, 原生成器逻辑, 改走共享 urllib opener) --------------

    def _solve_human_check(self, return_path):
        """通过站点滑块人形验证，刷新 maccms_human_permit cookie"""
        self._ensure_state()
        base_headers = {
            "User-Agent": self.UA_MOBILE,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }

        def uget(u, ref=None, data=None, extra=None):
            h = dict(base_headers)
            if ref:
                h["Referer"] = ref
            if extra:
                h.update(extra)
            if data is not None and not isinstance(data, _BYTES):
                data = _to_bytes(data)
            req = _urlreq.Request(u, data=data, headers=h)
            resp = self._opener.open(req, timeout=self.timeout)
            return self._read_body(resp)

        ch_url = self.base_url + "/human-check?" + _urlparse.urlencode({"return": return_path})
        try:
            ch_html = uget(ch_url, ref=self.base_url + return_path)
        except Exception as e:
            self._log(u"拉取人形验证页失败: %s" % (e,))
            return False

        m1 = re.search(r'name="challenge" value="([^"]+)"', ch_html)
        m2 = re.search(r'name="return" value="([^"]+)"', ch_html)
        if not m1 or not m2:
            self._log(u"人形验证页未找到 challenge 表单")
            return False

        data = _urlparse.urlencode({
            "challenge": m1.group(1),
            "return": m2.group(1),
            "duration_ms": "850",
            "move_points": "47",
            "final_percent": "100",
            "pressed": "true",
            "released": "true",
        })
        try:
            uget(self.base_url + "/human-check/verify",
                 ref=ch_url, data=data, extra={
                     "Content-Type": "application/x-www-form-urlencoded",
                     "Origin": self.base_url,
                     "Sec-Fetch-Site": "same-origin",
                     "Sec-Fetch-Mode": "navigate",
                     "Sec-Fetch-Dest": "document",
                     "Sec-Fetch-User": "?1",
                     "Upgrade-Insecure-Requests": "1",
                 })
        except Exception as e:
            # POST 响应读取异常时 permit 可能已随响应头下发, 继续查 cookie 罐
            self._log(u"人形验证 POST 异常(继续查 permit): %s" % (e,))

        permit = None
        permit_exp = None
        try:
            for c in self._jar:
                if c.name == "maccms_human_permit":
                    permit = c.value
                    permit_exp = c.expires or (int(time.time()) + 7200)
                    break
        except Exception:
            pass

        if not permit:
            self._log(u"人形验证未通过（无 permit cookie 下发）")
            return False

        self._permit = {"cookie": permit, "exp": int(permit_exp)}
        if self._session is not None:
            try:
                self._session.cookies.set(
                    "maccms_human_permit", permit,
                    domain=self._cookie_domain, path="/", expires=int(permit_exp))
            except Exception:
                pass
        self._log(u"人形验证通过，permit 缓存至 %s" % time.ctime(self._permit["exp"]))
        return True

    def _ensure_permit(self, return_path):
        now = int(time.time())
        if self._permit and self._permit.get("exp", 0) - 60 > now:
            return True
        return self._solve_human_check(return_path)

    # -- 列表解析 (原 CARD_RE 语义, 改逐卡块解析更稳, remark 可缺省) -------------

    _CARD_BLOCK_RE = re.compile(r'<article class="pixel-card">(.*?)</article>', re.S)
    _CARD_LINK_RE = re.compile(
        r'<a class="pixel-card__link" href="/v/([A-Za-z0-9]+)\.html"[^>]*?title="([^"]*)"')
    _CARD_PIC_RE = re.compile(r'<img[^>]*?\ssrc="(https?://[^"]+)"')
    _CARD_REMARK_RE = re.compile(r'<span class="pixel-card__remark">([^<]*)</span>')
    _CARD_TITLE_RE = re.compile(r'pixel-card__title">([^<]+)<')

    def _parse_card_grid(self, html):
        items = []
        for m in self._CARD_BLOCK_RE.finditer(html or ""):
            block = m.group(1)
            lm = self._CARD_LINK_RE.search(block)
            if not lm:
                continue
            pm = self._CARD_PIC_RE.search(block)
            rm = self._CARD_REMARK_RE.search(block)
            title = _clean(lm.group(2))
            if not title:
                tm = self._CARD_TITLE_RE.search(block)
                title = _clean(tm.group(1)) if tm else u""
            items.append({
                "vod_id": lm.group(1),
                "vod_name": title,
                "vod_pic": _unesc(pm.group(1)) if pm else "",
                "vod_remarks": _clean(rm.group(1)) if rm else u"",
            })
        return items

    @staticmethod
    def _parse_total(html):
        """列表页头部 '共 N 部' -> 真实总数, 取不到返回 0"""
        if not html:
            return 0
        m = re.search(u"共\\s*([\\d,]+)\\s*部", html)
        if not m:
            return 0
        try:
            return int(m.group(1).replace(",", ""))
        except Exception:
            return 0

    def _pagecount(self, total, count, page, size):
        if total > 0:
            pc = (total + size - 1) // size
            return max(pc, page)
        # 无总数兜底: 满页则后面至少还有一页, 不满/空页即当前页收尾
        if count >= size:
            return page + 1
        return page

    def _list_result(self, tid, page):
        url = "%s/list/%s/%d.html" % (self.base_url, tid, page)
        r = self._get(url, referer=self.base_url + "/")
        result = {"list": [], "page": page, "pagecount": page,
                  "limit": self.page_size, "total": 0}
        if r is None or r.status_code != 200:
            return result
        cards = self._parse_card_grid(r.text)
        total = self._parse_total(r.text)
        result["list"] = cards
        result["total"] = total if total > 0 else len(cards)
        result["pagecount"] = self._pagecount(total, len(cards), page, self.page_size)
        self._log(u"分类 %s 第 %d/%d 页：%d 条"
                  % (tid, page, result["pagecount"], len(cards)))
        return result

    def _top_map(self):
        return dict((tok, (nm, subs)) for nm, tok, subs in self.CATS)

    def _folder_page(self, top_name, top_token, subs):
        """顶级分类 -> 文件夹目录: [全部 + 各子分类], 入口排首位"""
        items = [{
            "vod_id": "L@" + top_token,
            "vod_name": u"全部" + top_name,
            "vod_pic": "",
            "vod_remarks": u"全部内容",
            "vod_tag": "folder",
        }]
        for sub_name, sub_token in subs:
            items.append({
                "vod_id": sub_token,
                "vod_name": sub_name,
                "vod_pic": "",
                "vod_remarks": u"",
                "vod_tag": "folder",
            })
        return {"list": items, "page": 1, "pagecount": 1,
                "limit": len(items), "total": len(items)}

    # -- 六接口 ----------------------------------------------------------------

    def homeContent(self, filter=True):
        self._ensure_state()
        result = {"list": [], "class": [], "filters": {}}
        result["class"] = [
            {"type_id": tok, "type_name": nm} for nm, tok, subs in self.CATS
        ]
        result["filters"] = {}
        try:
            r = self._get(self.base_url + "/")
            if r is not None and r.status_code == 200:
                result["list"] = self._home_cards(r.text)
        except Exception as e:
            self._log(u"首页异常: %s" % (e,))
        self._log(u"首页加载：%d 条推荐，%d 个分类"
                  % (len(result["list"]), len(result["class"])))
        return result

    def _home_cards(self, html):
        hero = re.search(r'<div class="pixel-home__lead">(.*?)</div>\s*</section>',
                         html or "", re.S)
        seed = hero.group(1) if hero else html
        cards = self._parse_card_grid(seed)[:30]
        if not cards and hero:
            cards = self._parse_card_grid(html)[:30]
        return cards

    def homeVideoContent(self):
        self._ensure_state()
        try:
            r = self._get(self.base_url + "/")
            if r is not None and r.status_code == 200:
                return {"list": self._home_cards(r.text)}
        except Exception as e:
            self._log(u"首页推荐异常: %s" % (e,))
        return {"list": []}

    def categoryContent(self, tid, pg, filter=True, extend=None):
        self._ensure_state()
        try:
            page = int(pg)
        except Exception:
            page = 1
        tid = _txt(tid)
        top = self._top_map()
        if tid in top:
            if page <= 1:
                nm, subs = top[tid]
                return self._folder_page(nm, tid, subs)
            return {"list": [], "page": page, "pagecount": 1,
                    "limit": self.page_size, "total": 0}
        if tid.startswith("L@"):
            return self._list_result(tid[2:], page)
        return self._list_result(tid, page)

    def detailContent(self, ids):
        self._ensure_state()
        try:
            vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        except Exception:
            vid = ids
        vid = _txt(vid)
        url = "%s/v/%s.html" % (self.base_url, vid)
        r = self._get(url, referer=self.base_url + "/")
        if r is None or r.status_code != 200:
            return {"list": []}
        html = r.text or ""

        vod = {
            "vod_id": vid, "vod_name": "", "vod_pic": "", "vod_year": "",
            "vod_area": "", "vod_class": "", "vod_remarks": "", "vod_director": "",
            "vod_actor": "", "vod_content": "", "vod_play_from": "", "vod_play_url": "",
        }

        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
        if h1:
            vod["vod_name"] = _clean(h1.group(1))

        poster = re.search(r'pixel-detail__poster.*?<img[^>]*?\ssrc="(https?://[^"]+)"',
                           html, re.S)
        if poster:
            vod["vod_pic"] = _unesc(poster.group(1))
        if not vod["vod_pic"]:
            og = re.search(r'property="og:image" content="([^"]+)"', html)
            if og:
                vod["vod_pic"] = _unesc(og.group(1))

        meta = re.search(r'<dl class="pixel-meta"[^>]*>(.*?)</dl>', html, re.S)
        meta_body = meta.group(1) if meta else html
        actors = []
        for row in re.finditer(r"<div>\s*<dt>(.*?)</dt>\s*<dd>(.*?)</dd>",
                               meta_body, re.S):
            k = _clean(row.group(1))
            v = _clean(row.group(2))
            if k == u"主演":
                actors = [a.strip() for a in re.split(u"[,，、/]", v) if a.strip()]
            elif k == u"导演":
                vod["vod_director"] = v
            elif k == u"类型":
                vod["vod_class"] = v
            elif k in (u"地区 / 年份", u"地区/年份"):
                parts = [p.strip() for p in v.split("/") if p.strip()]
                if parts:
                    vod["vod_area"] = parts[0]
                if len(parts) > 1:
                    vod["vod_year"] = parts[-1]
            elif k == u"状态":
                vod["vod_remarks"] = v
        if actors:
            tags = []
            for a in actors[:40]:
                t = _tag_link(a)
                if t:
                    tags.append(t)
            vod["vod_actor"] = u"  ".join(tags)

        intro = re.search(r"data-vod-intro[^>]*>(.*?)</div>", html, re.S)
        intro_text = _clean(intro.group(1)) if intro else u""
        content = intro_text
        if vod["vod_class"]:
            cls_tags = []
            for cn in re.split(u"[,，、]", vod["vod_class"]):
                t = _tag_link(cn)
                if t:
                    cls_tags.append(t)
            if cls_tags:
                tagline = u"标签：" + u"  ".join(cls_tags)
                content = (content + u"\n" + tagline) if content else tagline
        vod["vod_content"] = content

        from_names, url_groups = self._parse_playlist(html)
        vod["vod_play_from"] = "$$$".join(from_names)
        vod["vod_play_url"] = "$$$".join(url_groups)
        self._log(u"详情 %s：%s | 线路 %d"
                  % (vid, vod["vod_name"], len(from_names)))
        return {"list": [vod]}

    def _parse_playlist(self, html):
        """原 bs4 tab/panel 语义的正则版; 长线路按 vod_play_url 字节预算分段
        (壳子对每段约 2048 字节截断, 每段压到 <=1900 字节, 线名重复)"""
        tabs = {}
        for m in re.finditer(r'data-playlist-tab="([^"]+)"[^>]*>([^<]*)<', html):
            tabs[m.group(1)] = _clean(m.group(2)) or (u"线路" + _txt(m.group(1)))

        panel_starts = [m for m in re.finditer(r'data-playlist-panel="([^"]+)"', html)]
        panels = {}
        for i, m in enumerate(panel_starts):
            start = m.end()
            end = panel_starts[i + 1].start() if i + 1 < len(panel_starts) else len(html)
            panels[m.group(1)] = html[start:end]

        from_names, url_groups = [], []
        for line_no in sorted(tabs.keys(), key=lambda x: (len(x), x)):
            panel = panels.get(line_no)
            if panel is None:
                continue
            seg = re.search(r'pixel-playlist__episodes">(.*?)</div>', panel, re.S)
            if not seg:
                continue
            eps = []
            for a in re.finditer(
                    r'<a href="/p/([A-Za-z0-9]+)/(\d+)/(\d+)\.html"[^>]*>([^<]*)</a>',
                    seg.group(1)):
                ep_name = _clean(a.group(4)) or (u"第" + a.group(3) + u"集")
                pid = "%s|%s|%s" % (a.group(1), a.group(2), a.group(3))
                eps.append("%s$%s" % (ep_name, pid))
            if not eps:
                continue
            label = tabs[line_no]
            # 每条站内线路成对出两线: 直连 (原 pid) + 代理 (pid 前缀 P|,
            # 走 localProxy 脚本会话取流), 线名带 ·代理 区分, 集数一一对应
            eps_proxy = []
            for ep in eps:
                nm, _, pd = ep.partition("$")
                eps_proxy.append("%s$P|%s" % (nm, pd))

            def _emit(lbl, ep_strs):
                chunk, chunk_bytes = [], 0
                for ep in ep_strs:
                    b = len(_to_bytes(ep)) + 1  # '#' 分隔符
                    if chunk and chunk_bytes + b > 1900:
                        from_names.append(lbl)
                        url_groups.append("#".join(chunk))
                        chunk, chunk_bytes = [], 0
                    chunk.append(ep)
                    chunk_bytes += b
                if chunk:
                    from_names.append(lbl)
                    url_groups.append("#".join(chunk))

            _emit(label, eps)
            _emit(label + u"·代理", eps_proxy)
        return from_names, url_groups

    def searchContent(self, key, quick=None, pg="1"):
        self._ensure_state()
        try:
            page = int(pg)
        except Exception:
            page = 1
        result = {"list": [], "page": page, "pagecount": page,
                  "limit": self.search_size, "total": 0}
        bkey = base64.urlsafe_b64encode(_to_bytes(key or u"")) \
            .decode("ascii").rstrip("=")
        ret_path = "/search/%s/%d.html" % (bkey, page)
        search_url = self.base_url + ret_path
        self._ensure_permit(ret_path)
        r = self._get(search_url, referer=self.base_url + "/")
        if r is None:
            return result
        if r.status_code in (301, 302, 303, 307) or "/human-check" in (r.url or "") \
                or u"<title>访问验证" in (r.text or ""):
            if self._solve_human_check(ret_path):
                r = self._get(search_url, referer=self.base_url + "/")
                if r is None:
                    return result
        if r.status_code != 200:
            return result
        cards = self._parse_card_grid(r.text)
        result["list"] = cards
        result["total"] = len(cards)
        result["pagecount"] = self._pagecount(0, len(cards), page, self.search_size)
        self._log(u"搜索 %s 第 %d 页：%d 条" % (_txt(key), page, len(cards)))
        return result

    # -- 播放 -------------------------------------------------------------------

    def _fetch_play_iframe(self, vid, line, nid):
        url = "%s/p/%s/%s/%s.html" % (self.base_url, vid, line, nid)
        r = self._get(url, referer="%s/v/%s.html" % (self.base_url, vid))
        if r is None or r.status_code != 200:
            return None
        m = re.search(r'<iframe[^>]+src="([^"]+)"', r.text or "")
        if not m:
            return None
        src = _unesc(m.group(1)).strip()
        if src.startswith("//"):
            src = "https:" + src
        elif not src.lower().startswith("http"):
            src = _urljoin(url, src)
        return src or None

    @staticmethod
    def _extract_query_url(iframe_src):
        try:
            qs = _urlparse.urlparse(iframe_src).query
            params = _urlparse.parse_qs(qs)
            for k in ("url", "URL", "src"):
                if k in params and params[k]:
                    return params[k][0]
        except Exception:
            pass
        return None

    def _pattern_a_url(self, host, vkey, iframe):
        """Pattern A: 播放器同域 /proxy/<v> 换最终地址 (走统一传输层,
        与盒端 Jython+urllib 同路径, cookie 罐共享)"""
        proxy_url = host.rstrip("/") + "/proxy/" + vkey
        pr = self._get(proxy_url, referer=iframe,
                       headers={"Accept": "application/json"})
        if pr is None or pr.status_code != 200:
            return None
        try:
            data = json.loads(pr.text)
        except Exception:
            data = None
        if isinstance(data, dict) and data.get("code") == 200 \
                and isinstance(data.get("url"), _STR) and data.get("url"):
            play_url = data["url"].strip()
            self._log(u"Pattern A 解析成功：%s" % play_url[:80])
            return play_url
        self._log(u"Pattern A /proxy 返回异常：%s" % (pr.text or "")[:120])
        return None

    def _resolve_media(self, vid, line, nid):
        """pid -> (最终媒体地址, iframe 地址); 顺序: Pattern A (严格正则 ->
        宽松 host+v 参数) -> Pattern B (iframe query 直出) -> 都无则 (None, iframe)"""
        iframe = self._fetch_play_iframe(vid, line, nid)
        if not iframe:
            self._log(u"未找到播放 iframe：vid=%s line=%s nid=%s" % (vid, line, nid))
            return None, None
        m_a = re.search(r"(https?://[^/\"']+)/(?:[a-z0-9]+/)?player\.html\?v=([a-f0-9]{16,64})",
                        iframe)
        if m_a:
            url = self._pattern_a_url(m_a.group(1), m_a.group(2), iframe)
            if url:
                return url, iframe
        else:
            try:
                pu = _urlparse.urlparse(iframe)
                qs = _urlparse.parse_qs(pu.query)
                vkey = (qs.get("v") or [None])[0]
                if vkey and re.match(r"^[a-f0-9]{16,64}$", vkey) \
                        and pu.scheme and pu.netloc:
                    url = self._pattern_a_url(
                        "%s://%s" % (pu.scheme, pu.netloc), vkey, iframe)
                    if url:
                        return url, iframe
            except Exception:
                pass
        m3u8 = self._extract_query_url(iframe)
        if m3u8:
            self._log(u"Pattern B 直出：%s" % m3u8[:80])
            return m3u8, iframe
        return None, iframe

    def playerContent(self, flag, id, vipFlags=None):
        self._ensure_state()
        raw = _txt(id)
        # 代理线 pid 带 P| 前缀 (detail 代理线路生成), 其余为直连线
        proxy_mode = raw.startswith("P|")
        if proxy_mode:
            raw = raw[2:]
        parts = raw.split("|")
        if len(parts) != 3:
            return {"parse": 0, "url": _txt(id), "header": {}}
        vid, line, nid = parts
        # 返回头只给 UA, 绝不带 Referer: douyinvod 系 CDN 见 Referer 即 403
        header = {"User-Agent": self.UA_MOBILE}
        media, iframe = self._resolve_media(vid, line, nid)
        if media:
            if proxy_mode:
                wrapped = self._proxy_wrap("play", media)
                if wrapped:
                    self._log(u"代理线出流：%s" % media[:80])
                    return {"parse": 0, "url": wrapped, "header": header}
            return {"parse": 0, "url": media, "header": header}
        if iframe:
            return {"parse": 1, "url": iframe, "header": header}
        return {"parse": 0, "url": "", "header": {}}
