#!/usr/bin/env python
# -*- coding: utf-8 -*-
# AOXX69 (ZakaAoxx69Amns 还原) — https://www.aoxx69.app /hk 静态站
# 列表/详情/搜索抓 HTML（jar 正则 1:1）；播放走 jar 的 resolve 链：
#   先探构造地址 /vs.m3u8?avkey=..&site=..&path=<key>/240/<key>.m3u8，
#   探不通再抓详情播放页 /video/video-play 的 var source，最后回退构造地址；
#   成品地址经 localProxy(pl) 输出，列表重写与分片/密钥中转( seg )与 jar AxProxy 1:1。
# ext {"host": "https://..."} 可覆盖主机。

import sys
import os
import re
import json
import base64
import gzip
import ssl
import time

# =====================================================================
# 导入层：Python3 / Jython 2.7 双回退
# =====================================================================
try:
    import urllib.request as _urlreq
    from urllib.parse import quote, unquote, unquote_plus
    import http.cookiejar as _cookiejar
except ImportError:
    import urllib2 as _urlreq
    from urllib import quote, unquote, unquote_plus
    import cookielib as _cookiejar

try:
    from urllib.parse import urljoin
except ImportError:
    from urlparse import urljoin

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


def _gunzip(raw):
    try:
        return gzip.decompress(raw)
    except AttributeError:
        try:
            import io
            return gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
        except Exception:
            return raw
    except Exception:
        return raw


def _inflate(raw):
    """deflate 解压（jar 的 ZakaHttp 对 gzip/deflate 都解）：先按 zlib 包装解，
    失败再按裸 deflate(-MAX_WBITS) 解，都失败原样返回"""
    try:
        import zlib
        try:
            return zlib.decompress(raw)
        except Exception:
            return zlib.decompress(raw, -zlib.MAX_WBITS)
    except Exception:
        return raw


def _try_gunzip(raw):
    """完整 gunzip：成功返回 bytes，流被截断/损坏返回 None（不吞异常装成功）"""
    try:
        return gzip.decompress(raw)
    except AttributeError:
        try:
            import io
            return gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
        except Exception:
            return None
    except Exception:
        return None


def _try_inflate(raw):
    try:
        import zlib
        try:
            return zlib.decompress(raw)
        except Exception:
            return zlib.decompress(raw, -zlib.MAX_WBITS)
    except Exception:
        return None


def _salvage(raw, is_gzip):
    """截断压缩流抢救：zlib 增量解压能出多少算多少（页面残缺也能用大半）"""
    try:
        import zlib
        orders = ((16 + zlib.MAX_WBITS, zlib.MAX_WBITS, -zlib.MAX_WBITS)
                  if is_gzip else
                  (zlib.MAX_WBITS, -zlib.MAX_WBITS, 16 + zlib.MAX_WBITS))
        for wbits in orders:
            try:
                d = zlib.decompressobj(wbits)
                out = d.decompress(raw)
                try:
                    out += d.flush()
                except Exception:
                    pass
                if out:
                    return out
            except Exception:
                continue
    except Exception:
        pass
    return b""


# py2/Jython 与 py3 的字符串差异（本模板在 Jython 上全空的真因）：
# json 解出的文本在 py2/Jython 下是 unicode，isinstance(x, str) 会误判 False、
# str(unicode) 会抛 UnicodeEncodeError。凡外部文本（接口 JSON / 页面提取 /
# 壳子入参）一律走 _txt / _STR，不裸用 str() 强转。
try:
    _STR = basestring
    _UNICODE = unicode
except NameError:
    _STR = str
    _UNICODE = str


def _txt(s):
    """安全转文本：已是字符串就原样返回，绝不对 unicode 做 str() 强转"""
    if s is None:
        return ""
    if isinstance(s, _STR):
        return s
    return str(s)


def _uni(s):
    """字节串文本 -> unicode：py2/Jython 下与 unicode 拼接 / join 前先统一类型"""
    if s is None:
        return u""
    if isinstance(s, _UNICODE):
        return s
    try:
        return s.decode("utf-8")
    except Exception:
        return s


def _to_bytes(s):
    if s is None:
        return b""
    if isinstance(s, _UNICODE):
        try:
            return s.encode("utf-8")
        except Exception:
            return s
    return s


# 展示文字转简体（仅用于 type_name 等展示串，type_id 保持站内原值不动）
_T2S_MAP = {
    u"國": u"国", u"姦": u"奸", u"無": u"无", u"碼": u"码", u"貧": u"贫",
    u"蘿": u"萝", u"學": u"学", u"歐": u"欧", u"翹": u"翘", u"亂": u"乱",
    u"絲": u"丝", u"襪": u"袜", u"長": u"长", u"純": u"纯", u"愛": u"爱",
    u"獨": u"独", u"薦": u"荐", u"專": u"专", u"區": u"区", u"歡": u"欢",
    u"鹹": u"咸", u"戀": u"恋", u"內": u"内", u"視": u"视", u"虛": u"虚",
    u"擬": u"拟", u"實": u"实", u"師": u"师", u"辦": u"办", u"顏": u"颜",
    u"號": u"号", u"職": u"职", u"業": u"业", u"時": u"时", u"間": u"间",
    u"輯": u"辑", u"齋": u"斋", u"夢": u"梦", u"宮": u"宫", u"橋": u"桥",
    u"沢": u"泽", u"藍": u"蓝", u"親": u"亲", u"婦": u"妇", u"護": u"护",
    u"姉": u"姐", u"態": u"态", u"麼": u"么", u"亜": u"亚", u"熱": u"热",
    u"門": u"门", u"動": u"动", u"畫": u"画",
}


def _simp(s):
    t = _uni(s)
    try:
        for k in _T2S_MAP:
            if k in t:
                t = t.replace(k, _T2S_MAP[k])
    except Exception:
        pass
    return t


# 大图样式：单层定义，视频卡用 "style": dict(_BIG)
_BIG = {"type": "rect", "ratio": 1.33}

# =====================================================================
# 基类四级兜底：base.spider → t4.base.spider → spider → 内置基类
# =====================================================================
SpiderBase = None
for _mod_name in ("base.spider", "t4.base.spider", "spider"):
    try:
        _m = __import__(_mod_name, fromlist=["Spider"])
        SpiderBase = _m.Spider
        break
    except Exception:
        SpiderBase = None

if SpiderBase is None:
    class SpiderBase(object):
        def getName(self): return ""
        def init(self, extend=""): return True
        def getCache(self, key): return None
        def setCache(self, key, value): return "fail"
        def delCache(self, key): return "fail"
        def getProxyUrl(self): return ""
        def log(self, msg): pass


# =====================================================================
# jar 正则（ZakaAoxx69Amns 静态块 1:1，Java flag 32 = DOTALL）
# =====================================================================
RE_ITEM = re.compile(r'<a[^>]+href="(/hk/(?:jav|clips|anime)/([^"]+))"[^>]*>(.{0,1200}?)</a>', re.S)
RE_SRC = re.compile(r'(?:data-src|data-original|src)="([^"]+)"')
RE_ALT = re.compile(r'alt="([^"]*)"')
RE_GTMN = re.compile(r'gtm-name="([^"]*)"')
RE_IFRAME = re.compile(r'<iframe[^>]*class="[^"]*video_player[^"]*"[^>]*src="([^"]+)"', re.S)
RE_ALT_IFRAME = re.compile(r'<iframe[^>]*src="(/video/video-play[^"]*)"', re.S)
RE_TITLE = re.compile(r'<title>(.*?)</title>', re.S)
RE_H1 = re.compile(r'<h1[^>]*>(.*?)</h1>', re.S)
RE_DESC = re.compile(r'<p class="moretext[^"]*"[^>]*>(.*?)</p>', re.S)
RE_DATE = re.compile(r'class="view_show_time[^"]*"[^>]*>([^<]+)<')
RE_VIEWS = re.compile(r'class="viewers_count[^"]*"[^>]*>(.*?)</div>', re.S)
RE_ACTOR = re.compile(r'href="/hk/av-stars-view\?origin_id=([^"&]+)"')
RE_TAG = re.compile(r'href="/hk/tag/jav\?tag=([^"&]+)')
RE_COVER = re.compile(r'(https://img\.[a-z0-9.\-]+/(?:data/adult-videos/[^/"\s]+/cover/|imgs/cover/)[^"\s]+)')
RE_URI = re.compile(r'URI="([^"]+)"')
RE_SOURCE = re.compile(r"var\s+source\s*=\s*'([^']+)'")

_PALETTE = [
    ("1e3a8a", "60a5fa"), ("14532d", "4ade80"), ("701a75", "f472b6"),
    ("7c2d12", "fb923c"), ("1f2937", "38bdf8"), ("312e81", "818cf8"),
    ("831843", "fb7185"), ("064e3b", "34d399"), ("3b0764", "c084fc"),
]
CATS = (
    '泰國字幕', '近親相姦', '日本無碼', '貧乳蘿莉', '學生妹', '歐美無碼', '翹臀美尻', '群P亂舞', '巨乳咪咪', '素人系列', '熟女人妻', '絲襪長腿', '清純可愛',
    '獨家推薦', '女性專區', '女歡女愛', '狂野奔放', '重鹹口味', '男同性戀', '野外露出', '角色扮演', '無套內射', '第一視角', '虛擬實境', '女老師', '辦公女郎',
    '自拍偷拍', '口交', '按摩', '手淫自慰', '顏射', '大號美女', '職業', '時間停止', '女同性戀', '多片合輯',
)

STARS = (
    '素人', '無碼素人', '三上悠亜', '安齋らら', '有栖花あか', '安位カヲル', '夢乃あいか', '新名あみん', '架乃ゆら', '奥田咲', '星宮一花', '乙白さやか', '潮美舞',
    '高橋しょう子', '水卜さくら', '七沢みあ', '小野六花', '藍芽みずき', '日下部加奈', '深田えいみ', '桜空もも', '桃乃木かな', '相沢みなみ', '西宮ゆめ',
)

TAGS = (
    '泰國字幕', '母親', '熟女', '素人', '単体作品', '人妻・主婦', '美少女', '痴女', '女子校生', 'お姉さん', '人妻', 'コスプレ', 'キャバ嬢・風俗嬢', 'お母さん',
    '姉・妹', 'アイドル・芸能人', '職業色々', '已婚婦女', '看護婦・ナース', '女子大生', 'メイド', '業餘', '高中女生', 'AV女優', '女教師', '痴漢', '蕩婦',
    'エステ', '花嫁・若妻', '花癡', '義母', '首次亮相', 'M男', '姐姐', '競泳・スクール水着', 'OL', '中出し', 'フェラ', '乱交', '尻フェチ', '潮吹き',
    'パイズリ', 'クンニ', '近親相姦', 'ナンパ', 'その他フェチ', 'イラマチオ', '羞恥', 'キス・接吻', '中出', '寝取り・寝取られ', '顔射', '盗撮・のぞき',
    'フェラチオ', '自慰', '輪姦', '潮吹', 'ごっくん', '口交', '口内発射', '放尿', '偷窥', '乳交', '強姦', '性奴', '出軌', '生ハメ', '手コキ',
    'オナニー', '騎乗位', '拘束', '辱め', '淫語', 'アナル', 'デカチン・巨根', 'アナルセックス', 'バック', '汗だく', '足コキ', 'バイブ', '69', '生ハメ・生姦',
    '多P', '顏射', '電マ', '指マン', '縛り・緊縛', '凌辱', '巨乳フェチ', 'ドラッグ', 'レズキス', '女上位', '脚フェチ', 'ぶっかけ', 'おもちゃ', 'SM',
    '巨乳', 'スレンダー', '美乳', 'パイパン', '貧乳・微乳', '長身', '童貞', '美尻', '美脚', '巨尻', '色白', 'ギャル', '乳房', '苗條', '小柄',
    '女優ベスト・総集編', 'ぽっちゃり', 'ハイビジョン', '簡體中文', '高畫質', '無碼', 'サンプル動画', 'ハメ撮り', '歐美', 'ギリモザ', '數位馬賽克', 'オリジナル動画',
    '成人動畫', '成人卡通', 'H動畫', '中文字幕', '主観', '寝取り・寝取られ・NTR', '淫乱・ハード系', '独占配信', 'ドラマ', '不倫', 'マッサージ', '單體作品',
    'DMM獨家', 'ミニ系', '4時間以上作品', '3P・4P', '企画', '温泉', 'ドキュメンタリー', '野外・露出', '調教・奴隷', 'ベスト・総集編', 'レズ', 'イタズラ',
    '企畫', 'デビュー作品', '单体作品', '4小時以上作品', '纪录片', 'めがね', '戲劇', 'ハーレム', '制服', '学生服', '水着', 'パンチラ', '和服・浴衣',
    'ランジェリー', 'セーラー服', '校服',
)



class Spider(SpiderBase):
    # 站点多域并存且时有换域：首域失效自动落到后续可用镜像，避免整源加载不出来
    # .app 旧域已多次被墙/不可达，放在末尾仅作兜底，首屏优先用实测可用的镜像域
    HOST = "https://www.aoxx69.org"
    HK = "https://www.aoxx69.org/hk/"
    HOSTS = (
        "https://www.aoxx69.org",
        "https://www.aoxx69.online",
        "https://www.aoxx69.vip",
        "https://www.aoxx69.app",
    )
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
    Q = "240"

    def __init__(self, *args, **kwargs):
        # 壳子既有 Spider() 也有 Spider(extend)：两种构造方式都要能吃下，
        # 否则壳构造阶段直接 TypeError，表现就是「加载不出来」
        try:
            super(Spider, self).__init__()
        except Exception:
            try:
                super(Spider, self).__init__(*args, **kwargs)
            except Exception:
                pass
        self._ensure_state()
        ext = kwargs.get("extend", None)
        if ext is None and args:
            ext = args[0]
        if ext:
            try:
                self._apply_extend(ext)
            except Exception:
                pass

    def _ensure_state(self):
        if getattr(self, "_state_ready", False):
            return
        self._state_ready = True
        self.host = self.HOST
        self._host_ts = 0
        try:
            self.ctx = ssl.create_default_context()
            self.ctx.check_hostname = False
            self.ctx.verify_mode = ssl.CERT_NONE
        except Exception:
            self.ctx = None
        try:
            self.cj = _cookiejar.CookieJar()
        except Exception:
            self.cj = None
        self._build_opener()

    def _build_opener(self):
        # 任何一步失败都退回默认 opener，保证 self.opener 永远存在
        try:
            handlers = []
            if self.cj is not None:
                try:
                    handlers.append(_urlreq.HTTPCookieProcessor(self.cj))
                except Exception:
                    pass
            if self.ctx is not None:
                try:
                    handlers.append(_urlreq.HTTPSHandler(context=self.ctx))
                except Exception:
                    pass
            self.opener = _urlreq.build_opener(*handlers)
        except Exception:
            try:
                self.opener = _urlreq.build_opener()
            except Exception:
                self.opener = None
        # code() 专用：不跟随重定向的 opener（jar code() 关跟随只取状态码）
        try:
            class _NoRedir(_urlreq.HTTPRedirectHandler):
                def redirect_request(self, req, fp, code, msg, headers, newurl):
                    return None
            self._noredir = _urlreq.build_opener(_NoRedir())
        except Exception:
            self._noredir = None

    def getName(self):
        return u"AOXX69┃亚洲综合"

    def getDependence(self):
        return []

    def _domain(self):
        d = re.sub(r"^https?://", "", _txt(self.host or "").strip())
        d = d.split("/")[0].strip()
        return d or "www.aoxx69.org"

    def _img_base(self):
        # 封面域跟随主域后缀：换域时 img./rs. 同步换，避免写死旧域导致封面全空
        d = self._domain()
        parts = d.split(".")
        if parts and parts[0] in ("www", "m", "app"):
            d = ".".join(parts[1:])
        return "https://img." + d

    def _apply_extend(self, extend):
        """extend 既可能是 JSON 串，也可能是壳直接传入的 dict"""
        d = {}
        try:
            if isinstance(extend, dict):
                d = extend
            else:
                t = _txt(extend or "").strip()
                if len(t) <= 4:
                    return
                d = json.loads(t)
        except Exception:
            return
        if not isinstance(d, dict):
            return
        host = _txt(d.get("host") or d.get("url") or d.get("site") or "").strip()
        if len(host) > 8:
            if not host.startswith("http"):
                host = "https://" + host
            self.host = host.rstrip("/")
            self._host_ts = 0

    @staticmethod
    def _host_alive(html):
        if not html or len(html) < 2000:
            return False
        return ("/hk/jav" in html) or ("/hk/clips" in html) or ("video-play" in html)

    def _probe_host(self):
        """HOSTS 保序探活：当前域优先，首个页面正常的域胜出"""
        cands = []
        cur = _txt(self.host or "").strip().rstrip("/")
        if cur and "aoxx69" in cur:
            cands.append(cur)
        for h in self.HOSTS:
            if h not in cands:
                cands.append(h)
        for h in cands:
            # 探活只做单次读取：不可达域立即换下一个，不叠加 _fetch 的三次重试
            html = ""
            try:
                raw, _complete, enc, _ct = self._read_all(
                    h + "/hk/", self._hd(), 5)
                if raw:
                    data, _ok = self._decode_body(raw, enc)
                    html = data.decode("utf-8", "ignore") if data else ""
            except Exception:
                html = ""
            if self._host_alive(html):
                self.host = h
                return h
        return ""

    def _ensure_host(self):
        """探活结果缓存 10 分钟；失败只缓存 60 秒，避免一次抖动锁死整源"""
        try:
            now = time.time()
        except Exception:
            now = 0
        ts = getattr(self, "_host_ts", 0) or 0
        if ts and (now - ts) < 600:
            return self.host
        ok = False
        try:
            ok = bool(self._probe_host())
        except Exception:
            ok = False
        self._host_ts = now if ok else (now - 540)
        return self.host

    def init(self, extend=""):
        self._ensure_state()
        try:
            self._apply_extend(extend)
        except Exception:
            pass
        try:
            self._ensure_host()
        except Exception:
            pass
        return True

    def isVideoFormat(self, url):
        try:
            u = _txt(url).lower()
            return (".m3u8" in u) or ("/vs.m3u8" in u) or ("/proxy?type=" in u)
        except Exception:
            return False

    def manualVideoCheck(self):
        return False

    # -----------------------------------------------------------------
    # 网络层（净头照 jar hd() + 连接层 Accept-Encoding: gzip, deflate）
    # -----------------------------------------------------------------
    def _hd(self, referer=None):
        h = {
            "User-Agent": self.UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-HK,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
        }
        if referer:
            h["Referer"] = referer
        return h

    def _read_all(self, url, headers, timeout):
        """单次读取：返回 (raw_bytes, read_complete, content_encoding, content_type)。
        某些 CDN/代理会把 gzip 响应中途截断（IncompleteRead 只剩 partial），
        completeness 由上层结合解压校验判断，单次读取不自作主张。"""
        req = _urlreq.Request(url, headers=headers)
        resp = None
        try:
            if self.opener is None:
                return (b"", False, "", "")
            resp = self.opener.open(req, timeout=timeout)
            enc = ""
            ctype = ""
            try:
                enc = resp.headers.get("Content-Encoding") or ""
                ctype = resp.headers.get("Content-Type") or ""
            except Exception:
                pass
            try:
                raw = resp.read()
                complete = True
            except Exception as e:
                raw = getattr(e, "partial", b"") or b""
                complete = False
            if isinstance(raw, _UNICODE):
                raw = raw.encode("utf-8", "ignore")
            return (raw or b"", complete, enc, ctype)
        except Exception:
            return (b"", False, "", "")
        finally:
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    pass

    @staticmethod
    def _decode_body(raw, enc):
        """按 Content-Encoding 解码：返回 (bytes, ok)。
        ok=False 表示压缩流被截断（解压失败），此时返回抢救出的残缺内容。"""
        if not raw:
            return (b"", True)
        is_gz = raw[:2] == b"\x1f\x8b" or "gzip" in (enc or "")
        if is_gz:
            out = _try_gunzip(raw)
            if out is not None:
                return (out, True)
            return (_salvage(raw, True), False)
        if "deflate" in (enc or ""):
            out = _try_inflate(raw)
            if out is not None:
                return (out, True)
            return (_salvage(raw, False), False)
        return (raw, True)

    def _fetch(self, url, headers, timeout=12):
        # 最多 3 次：解压校验通过（或明文读完）立即返回；只有截断残缺时才重试，
        # 慢但完整的响应在第一次就返回，不叠加等待
        best = ""
        for _attempt in range(3):
            raw, complete, enc, _ct = self._read_all(url, headers, timeout)
            if not raw:
                continue
            data, ok = self._decode_body(raw, enc)
            if not data:
                continue
            try:
                text = data.decode("utf-8", "ignore")
            except Exception:
                text = ""
            if ok:
                return text
            if len(text) > len(best):
                best = text
        return best

    def _fetch_bytes(self, url, headers, timeout=20):
        best = b""
        best_ct = ""
        for _attempt in range(3):
            raw, complete, enc, ctype = self._read_all(url, headers, timeout)
            if ctype:
                best_ct = ctype
            if not raw:
                continue
            data, ok = self._decode_body(raw, enc)
            if ok and complete:
                return (data, ctype)
            if len(data) > len(best):
                best = data
            if ok:
                return (data, ctype)
        return (best, best_ct)

    def _page(self, url, referer=None):
        """jar page()：取全文，长度 <=200 视为失败返回空"""
        try:
            self._ensure_host()
            text = self._fetch(url, self._hd(referer or (self.host + "/hk/")))
            if not text or len(text) <= 200:
                return ""
            return text
        except Exception:
            return ""

    def _code(self, url):
        """jar code()：不跟随重定向取 HTTP 状态码，异常 -1"""
        req = None
        resp = None
        try:
            self._ensure_host()
            req = _urlreq.Request(url, headers=self._hd(self.host + "/hk/"))
            op = self._noredir or self.opener
            if op is None:
                return -1
            resp = op.open(req, timeout=12)
            try:
                return int(resp.getcode() or 0)
            except Exception:
                return -1
        except Exception as e:
            try:
                return int(e.code)
            except Exception:
                return -1
        finally:
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    pass

    # -----------------------------------------------------------------
    # 工具层（jar 静态方法 1:1）
    # -----------------------------------------------------------------
    @staticmethod
    def _enc(s):
        try:
            return quote(_to_bytes(_txt(s)), safe="-.*_")
        except Exception:
            return _txt(s)

    @staticmethod
    def _dec(s):
        # py2 的 unquote_plus 吃 bytes、py3.12 吃 str（给 bytes 抛 TypeError），两边都试
        t = _txt(s)
        try:
            try:
                r = unquote_plus(_to_bytes(t))
            except Exception:
                r = unquote_plus(t)
            return _uni(r)
        except Exception:
            return t

    @staticmethod
    def _unb64(s):
        try:
            t = _txt(s).replace("-", "+").replace("_", "/")
            pad = len(t) % 4
            if pad:
                t += "=" * (4 - pad)
            raw = base64.b64decode(t)
            if isinstance(raw, _UNICODE):
                return raw
            return raw.decode("utf-8")
        except Exception:
            return ""

    def _avkey(self, s):
        if not s:
            return ""
        v = _txt(s).strip()
        try:
            if "%" in v:
                v = self._dec(v)
                if "%" in v:
                    v = self._dec(v)
        except Exception:
            pass
        had_pipe = False
        if v.endswith("|"):
            v = v[:-1]
            had_pipe = True
        if v.endswith("=") or (had_pipe and ("-" not in v) and ("_" not in v)
                               and len(v) > 8 and ("=" in v)):
            d = self._unb64(v)
            if len(d) >= 3 and ("/" not in d) and ("?" not in d):
                return d
        if had_pipe:
            d = self._unb64(v)
            if len(d) >= 3 and ("/" not in d) and ("?" not in d):
                return d
        return v

    @staticmethod
    def _strip(s):
        if not s:
            return ""
        try:
            t = _txt(s)
            t = re.sub(r"(?is)<script.*?</script>", " ", t)
            t = re.sub(r"(?i)<br\s*/?>", "\n", t)
            t = re.sub(r"(?i)</p>", "\n", t)
            t = re.sub(r"<[^>]+>", " ", t)
            t = _unescape(t)
            t = t.replace(u" ", " ")
            t = re.sub(r"[ \t\x0b\f\r]+", " ", t)
            t = re.sub(r"\n\s*\n+", "\n", t)
            return t.strip()
        except Exception:
            return _txt(s)

    @staticmethod
    def _safe_name(s):
        if not s:
            return ""
        try:
            return _txt(s).replace("$", " ").replace("#", " ").replace("|", " ").strip()
        except Exception:
            return ""

    def _title(self, html):
        t = ""
        if html:
            m = RE_TITLE.search(html)
            if m:
                t = self._strip(m.group(1))
            idx = t.rfind("-AOXX69")
            if idx >= 0:
                t = t[:idx].strip()
            if not t:
                m = RE_H1.search(html)
                if m:
                    t = self._strip(m.group(1))
                    t = re.sub(u"^หนังโป๊\\s*", "", t)
                    t = re.sub(u"^คลิปโป๊\\s*", "", t)
                    t = re.sub(u"^การ์ตูนผู้ใหญ่\\s*", "", t)
                    t = t.strip()
            # 站点 title 常把番号与标题黏连（如 DFE-031一条みお）：番号后补空格便于阅读
            t = re.sub(r"^([A-Za-z0-9]{2,12}[\-_][A-Za-z0-9]{1,8})"
                       r"(?=[^\sA-Za-z0-9\-_])", r"\1 ", t)
        return t

    def _cover(self, html, key):
        if html:
            m = RE_COVER.search(html)
            if m:
                return m.group(1)
        if key and len(key) > 3:
            return (self._img_base() + "/data/adult-videos/" + _txt(key)
                    + "/cover/" + _txt(key) + ".jpg")
        return ""

    @staticmethod
    def _pic(src):
        if not src:
            return ""
        t = _txt(src).strip().replace("&amp;", "&")
        if len(t) < 8:
            return ""
        if t.startswith("//"):
            t = "https:" + t
        if t.startswith("/") or t.startswith("data:image"):
            return ""
        return t

    @staticmethod
    def _type_of(href):
        if not href:
            return 0
        if "/jav/" in href:
            return 1
        if "/clips/" in href:
            return 2
        if "/anime/" in href:
            return 3
        return 0

    @staticmethod
    def _site_of(t):
        if t == "2":
            return "short_video_url"
        if t == "3":
            return "animate_video_url"
        return "long_video_url"

    def _detail_url(self, t, key):
        if t == "2":
            seg = "clips"
        elif t == "3":
            seg = "anime"
        else:
            seg = "jav"
        return self.host + "/hk/" + seg + "/" + self._enc(key)

    def _qv(self, url, name):
        if not url or not name:
            return ""
        try:
            i = url.find(name + "=")
            if i < 0:
                return ""
            rest = url[i + len(name) + 1:]
            j = rest.find("&")
            if j >= 0:
                rest = rest[:j]
            return self._dec(rest)
        except Exception:
            return ""

    # -----------------------------------------------------------------
    # 解析层
    # -----------------------------------------------------------------
    def _parse_list(self, html):
        out = []
        if not html or len(html) < 200:
            return out
        seen = []
        for m in RE_ITEM.finditer(html):
            href = m.group(1)
            raw_key = m.group(2)
            inner = m.group(3) or ""
            t = self._type_of(href)
            if t == 0:
                continue
            key = self._avkey(raw_key)
            if len(key) < 3:
                continue
            vid = "%d|%s" % (t, key)
            if vid in seen:
                continue
            sm = RE_SRC.search(inner)
            src = sm.group(1) if sm else ""
            if len(src) < 8:
                continue
            low = src.lower()
            if ("banner" in low or "/image/header" in low or "/image/teach" in low
                    or "/image/game" in low or "/image/activity" in low):
                continue
            am = RE_ALT.search(inner)
            name = am.group(1) if am else ""
            if not name.strip():
                gm = RE_GTMN.search(inner)
                name = gm.group(1) if gm else ""
            st = self._strip(name)
            if st:
                name = st
            if not name:
                name = key
            seen.append(vid)
            remarks = ""
            if t == 2:
                remarks = u"短片"
            elif t == 3:
                remarks = u"动画"
            out.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": self._pic(src),
                "vod_remarks": remarks,
                "style": dict(_BIG),
            })
        return out

    def _folder_card(self, vid, name, idx):
        bg, fg = _PALETTE[idx % len(_PALETTE)]
        first = name[:1] if name else "A"
        pic = ("https://dummyimage.com/640x360/%s/%s.png&text=%s"
               % (bg, fg, quote(_to_bytes(first), safe="")))
        return {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": "",
            "vod_tag": "folder",
        }

    def _classes(self):
        cls = [
            {"type_id": "h:home", "type_name": u"★最新"},
            {"type_id": "j:new", "type_name": u"长片·最新"},
            {"type_id": "p:hot", "type_name": u"🔥热门"},
            {"type_id": "cl:new", "type_name": u"短片·Short"},
            {"type_id": "an:new", "type_name": u"动画·Anime"},
            {"type_id": "dir:stars", "type_name": u"女优目录"},
            {"type_id": "dir:tags", "type_name": u"标签目录"},
        ]
        for c in CATS:
            cls.append({"type_id": "c:" + _txt(c), "type_name": _simp(c)})
        return cls

    # -----------------------------------------------------------------
    # 六接口
    # -----------------------------------------------------------------
    def homeContent(self, filter):
        self._ensure_state()
        try:
            classes = self._classes()
        except Exception:
            classes = []
        recs = []
        try:
            recs = self._parse_list(self._page(self.host + "/hk/jav"))
        except Exception:
            recs = []
        return {"class": classes, "filters": {}, "list": recs}

    def homeVideoContent(self):
        self._ensure_state()
        try:
            return {"list": self._parse_list(self._page(self.host + "/hk/jav"))}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        self._ensure_state()
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        tid = _txt(tid or "").strip()
        # 目录层：女优 / 标签文件夹卡
        if tid == "dir:stars" or tid == "dir:tags":
            cards = []
            try:
                if tid == "dir:stars":
                    for i, s in enumerate(STARS):
                        cards.append(self._folder_card(
                            "st:" + _txt(s), u"女优·" + _simp(s), i))
                else:
                    seen = []
                    for i, s in enumerate(TAGS):
                        vid = "t:" + _txt(s)
                        if vid in seen:
                            continue
                        seen.append(vid)
                        cards.append(self._folder_card(
                            vid, u"标签·" + _simp(s), i))
            except Exception:
                cards = []
            return {"page": 1, "pagecount": 1, "limit": len(cards),
                    "total": len(cards), "list": cards}
        url = ""
        paged = True
        try:
            if tid.startswith("p:"):
                url = self.host + "/hk/popular"
                paged = False
            elif tid.startswith("cl:"):
                url = self.host + "/hk/clips?page=" + str(page)
            elif tid.startswith("an:"):
                url = self.host + "/hk/anime?page=" + str(page)
            elif tid.startswith("st:"):
                url = (self.host + "/hk/av-stars-view?origin_id="
                       + self._enc(tid[3:]))
                paged = False
            elif tid.startswith("t:"):
                v = tid[2:]
                url = (self.host + "/hk/tag/jav?tag=" + self._enc(v)
                       + "&origin_id=" + self._enc(v) + "&page=" + str(page))
            elif tid.startswith("c:"):
                v = tid[2:]
                url = (self.host + "/hk/jav?category=" + self._enc(v)
                       + "&origin_id=" + self._enc(v) + "&page=" + str(page))
            else:
                url = self.host + "/hk/jav?page=" + str(page)
        except Exception:
            url = ""
        lst = []
        try:
            if url:
                lst = self._parse_list(self._page(url))
        except Exception:
            lst = []
        if paged:
            pagecount = page + 1 if len(lst) >= 15 else page
        else:
            pagecount = 1
        return {"page": page, "pagecount": pagecount, "limit": len(lst),
                "total": len(lst), "list": lst}

    def detailContent(self, ids):
        self._ensure_state()
        try:
            raw = ids[0] if isinstance(ids, (list, tuple)) else ids
        except Exception:
            raw = ids
        raw = _txt(raw or "").strip()
        if len(raw) < 3:
            return {"list": []}
        parts = raw.split("|", 1)
        if len(parts) > 1:
            t, key = parts[0], parts[1]
        else:
            t, key = "1", raw
        if t not in ("1", "2", "3"):
            t, key = "1", raw
        html = ""
        try:
            html = self._page(self._detail_url(t, key))
        except Exception:
            html = ""
        if not html or len(html) < 300:
            return {"list": []}
        try:
            name = self._title(html) or key
            pic = self._cover(html, key)
            desc = ""
            dm = RE_DESC.search(html)
            if dm:
                desc = self._strip(dm.group(1))
            date = ""
            ym = RE_DATE.search(html)
            if ym:
                date = ym.group(1).strip()
            views = ""
            vm = RE_VIEWS.search(html)
            if vm:
                views = self._strip(vm.group(1))
            remarks = date
            if views:
                remarks = (date + u" · " + views) if date else views
            # 演员：站内 av-stars-view 链接，写成可点击小标签
            actors = []
            for am in RE_ACTOR.finditer(html):
                a = self._dec(am.group(1))
                if a and a not in actors:
                    actors.append(a)
            actor_tags = []
            for a in actors:
                esc = a.replace("\\", "\\\\").replace('"', '\\"')
                actor_tags.append(u'[a=cr:{"name":"' + esc + u'"}/]' + a + u'[/a]')
            # 类型标签：可点击格式放简介头部（jar 上限 12 个）
            tags = []
            for tm in RE_TAG.finditer(html):
                tg = self._dec(tm.group(1))
                if tg and tg not in tags:
                    tags.append(tg)
            tag_links = []
            for tg in tags[:12]:
                esc = tg.replace("\\", "\\\\").replace('"', '\\"')
                tag_links.append(u'[a=cr:{"name":"' + esc + u'"}/]' + tg + u'[/a]')
            content = u"  ".join(tag_links)
            if desc:
                content = (content + u"\n\n" + desc) if content else desc
            # 播放参数：详情页播放器 iframe
            src = ""
            im = RE_IFRAME.search(html)
            if im:
                src = im.group(1)
            if not src:
                im2 = RE_ALT_IFRAME.search(html)
                if im2:
                    src = im2.group(1)
            publish_time = ""
            video_lock = "N"
            poster = ""
            if src:
                publish_time = self._qv(src, "publish_time")
                vl = self._qv(src, "video_lock")
                if vl:
                    video_lock = vl
                poster = self._qv(src, "poster")
                idv = self._qv(src, "id")
                if idv and len(key) < 3:
                    key = idv
            if not poster:
                poster = pic
            play_id = (t + "|" + key + "|" + self._enc(publish_time)
                       + "|" + video_lock + "|" + self._enc(poster))
            item = {
                "vod_id": raw,
                "vod_name": name,
                "vod_pic": pic,
                "vod_remarks": remarks,
                "vod_actor": u"  ".join(actor_tags),
                "vod_director": "",
                "vod_content": content,
                "type_name": u" ".join(tags[:12]),
                "vod_area": (u"JAV" if t == "1" else (u"短片" if t == "2" else u"动画")),
                "vod_play_from": "AOXX69",
                "vod_play_url": self._safe_name(name) + "$" + play_id,
                "style": dict(_BIG),
            }
            if len(date) >= 4:
                item["vod_year"] = date[:4]
            return {"list": [item]}
        except Exception:
            return {"list": []}

    def searchContent(self, key, quick, pg="1"):
        self._ensure_state()
        kw = _txt(key or "").strip()
        out = []
        if not kw:
            return {"page": 1, "pagecount": 1, "limit": 0, "total": 0, "list": out}
        seen = []
        try:
            for t, frag in (("1", "/jav/"), ("2", "/clips/"), ("3", "/anime/")):
                u = self.host + "/hk" + frag + self._enc(kw)
                if self._code(u) == 200:
                    h = self._page(u)
                    if len(h) >= 300:
                        cname = self._title(h) or kw
                        card = {
                            "vod_id": t + "|" + kw,
                            "vod_name": self._safe_name(cname),
                            "vod_pic": self._cover(h, kw),
                            "vod_remarks": "",
                            "style": dict(_BIG),
                        }
                        if card["vod_id"] not in seen:
                            seen.append(card["vod_id"])
                            out.append(card)
                    break
        except Exception:
            pass
        try:
            if len(out) < 20:
                h = self._page(self.host + "/hk/tag/jav?tag=" + self._enc(kw)
                               + "&origin_id=" + self._enc(kw))
                for c in self._parse_list(h):
                    if len(out) >= 60:
                        break
                    if c["vod_id"] not in seen:
                        seen.append(c["vod_id"])
                        out.append(c)
        except Exception:
            pass
        try:
            if len(out) < 20:
                # 关键词是女优名时 tag 页为空：用 jar 既有的女优页端点兜底
                h = self._page(self.host + "/hk/av-stars-view?origin_id="
                               + self._enc(kw))
                for c in self._parse_list(h):
                    if len(out) >= 60:
                        break
                    if c["vod_id"] not in seen:
                        seen.append(c["vod_id"])
                        out.append(c)
        except Exception:
            pass
        return {"page": 1, "pagecount": 1, "limit": len(out),
                "total": len(out), "list": out}

    # -----------------------------------------------------------------
    # 播放链（jar resolve 1:1）
    # -----------------------------------------------------------------
    def _probe(self, url):
        try:
            text = self._fetch(url, self._hd(self.host + "/hk/"))
            return bool(text) and ("#EXTM3U" in text)
        except Exception:
            return False

    def _real_source(self, t, key, publish_time, video_lock, poster):
        try:
            u = (self.host + "/video/video-play?id=" + self._enc(key)
                 + "&type=" + _txt(t) + "&autoplay=0&publish_time="
                 + self._enc(publish_time) + "&video_lock=" + _txt(video_lock))
            if poster:
                u += "&poster=" + self._enc(poster)
            html = self._page(u, self._detail_url(t, key))
            if not html:
                return ""
            m = RE_SOURCE.search(html)
            if not m:
                return ""
            src = m.group(1).strip()
            if "/vs.m3u8" not in src:
                return ""
            return src
        except Exception:
            return ""

    def _resolve(self, t, key, publish_time, video_lock, poster):
        if not key or len(key) < 3:
            return ""
        try:
            built = (self.host + "/vs.m3u8?avkey=" + self._enc(key)
                     + "&site=" + self._site_of(t) + "&path="
                     + self._enc(key + "/" + self.Q + "/" + key + ".m3u8"))
            if self._probe(built):
                return built
            rs = self._real_source(t, key, publish_time, video_lock, poster)
            if rs:
                if rs.startswith("//"):
                    rs = "https:" + rs
                elif rs.startswith("/"):
                    rs = self.host + rs
                if self._probe(rs):
                    return rs
            return built
        except Exception:
            return ""

    def _proxy_base(self):
        try:
            return self.getProxyUrl() or ""
        except Exception:
            return ""

    def _local_url(self, typ, u, r=None):
        base = self._proxy_base()
        if not base or not u:
            return ""
        qs = "do=" + typ + "&type=" + typ + "&u=" + quote(_to_bytes(u), safe="")
        if r:
            qs += "&r=" + quote(_to_bytes(r), safe="")
        sep = "&" if "?" in base else "?"
        return base + sep + qs

    def playerContent(self, flag, id, vipFlags=None):
        self._ensure_state()
        try:
            pid = _txt(id or "").strip()
            parts = pid.split("|", 4)
            t = parts[0] if parts and parts[0] else "1"
            key = parts[1] if len(parts) > 1 else pid
            publish_time = self._dec(parts[2]) if len(parts) > 2 else ""
            video_lock = parts[3] if len(parts) > 3 else "N"
            poster = self._dec(parts[4]) if len(parts) > 4 else ""
            url = self._resolve(t, key, publish_time, video_lock, poster)
            if not url:
                return {"parse": 0, "jx": 0, "url": ""}
            final = self._local_url("pl", url, self.host + "/hk/") or url
            return {
                "parse": 0,
                "jx": 0,
                "url": final,
                "header": {
                    "User-Agent": self.UA,
                    "Referer": self.host + "/hk/",
                },
            }
        except Exception:
            return {"parse": 0, "jx": 0, "url": ""}

    # -----------------------------------------------------------------
    # localProxy（jar AxProxy 1:1：pl 重写列表 / seg 中转分片与密钥）
    # -----------------------------------------------------------------
    def _pq(self, params, name):
        v = ""
        try:
            if isinstance(params, dict):
                v = params.get(name, "")
                if isinstance(v, (list, tuple)):
                    v = v[0] if v else ""
                if v is None:
                    v = ""
            elif params:
                m = re.search(r"(?:^|[?&])" + re.escape(name) + r"=([^&]*)",
                              _txt(params))
                if m:
                    v = m.group(1)
        except Exception:
            v = ""
        return _txt(v)

    @staticmethod
    def _unq(v):
        # 壳子通常已解码一层；值里还带 % 时再解一层，防双重编码取不到真实地址
        try:
            if v and "%" in v:
                return unquote(v)
        except Exception:
            pass
        return v or ""

    def _seg_url(self, absu):
        return self._local_url("seg", absu, self.host + "/hk/")

    def _rewrite_playlist(self, text, base_url):
        out = []
        try:
            for ln in text.replace("\r", "").split("\n"):
                t = ln.strip()
                if not t:
                    continue
                if t.startswith("#"):
                    if t.startswith("#EXT-X-KEY") or t.startswith("#EXT-X-MAP"):
                        m = RE_URI.search(t)
                        if m:
                            su = self._seg_url(urljoin(base_url, m.group(1)))
                            if su:
                                t = t[:m.start(1)] + su + t[m.end(1):]
                    out.append(t)
                else:
                    a = urljoin(base_url, t)
                    su = self._seg_url(a)
                    out.append(su if su else a)
        except Exception:
            return ""
        return "\n".join(out) + "\n"

    def _proxy_pl(self, u):
        if not u:
            return [400, "text/plain", "no url"]
        try:
            text = self._fetch(u, self._hd(self.host + "/hk/"))
            if not text or ("#EXTM3U" not in text):
                return [502, "text/plain", "playlist fail"]
            body = self._rewrite_playlist(text, u)
            if not body:
                return [502, "text/plain", "playlist fail"]
            return [200, "application/vnd.apple.mpegurl", body]
        except Exception:
            return [502, "text/plain", "playlist fail"]

    def _proxy_seg(self, u):
        if not u:
            return [400, "text/plain", "no url"]
        try:
            data, _ctype = self._fetch_bytes(u, self._hd(self.host + "/hk/"),
                                             timeout=20)
            if not data:
                return [502, "text/plain", "seg fail"]
            if data[:7] == b"#EXTM3U":
                body = self._rewrite_playlist(
                    data.decode("utf-8", "ignore"), u)
                if body:
                    return [200, "application/vnd.apple.mpegurl", body]
                return [502, "text/plain", "seg fail"]
            if len(data) <= 64:
                mime = "application/octet-stream"
            elif data[:3] == b"\xff\xd8\xff":
                mime = "image/jpeg"
            elif data[:4] == b"\x89PNG":
                mime = "image/png"
            elif data[:4] == b"GIF8":
                mime = "image/gif"
            else:
                mime = "video/mp2t"
            return [200, mime, data]
        except Exception:
            return [502, "text/plain", "seg fail"]

    def localProxy(self, params, *args):
        try:
            self._ensure_state()
            act = self._pq(params, "type") or self._pq(params, "do")
            if not act:
                act = self._pq(params, "t")
            u = self._unq(self._pq(params, "u"))
            if act == "pl":
                return self._proxy_pl(u)
            if act == "seg":
                return self._proxy_seg(u)
            return [404, "text/plain", "bad type"]
        except Exception:
            return [404, "text/plain", "bad type"]

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self):
        return {"class": [], "list": []}

    def destroy(self):
        pass
