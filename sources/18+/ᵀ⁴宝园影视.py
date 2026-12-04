#!/usr/bin/env python
# -*- coding: utf-8 -*-
# 宝园影视 (https://www.cnbaoyuan.com) — T4 检修版
# 原稿为 T3/T4 混合"极速优化版"（requests + urllib.parse 顶层导入，盒端 Jython 必崩；
# homeContent 无 list；详情正则已跟不上现行 myui 模板；搜索缺 searchtype=5 致结果只剩 2 条；
# 语言筛选参数名写错 lang（站方为 yuyan）、排序评分值写错 score（站方为 commend）；
# 短剧分类 id 写错 5（实测为 30，5 与 30 内容零重合）；详情页点播前多余预解析）。
# 本版转 T4 契约并就地修复，站点结构与缓存/解析逻辑沿用原稿实测有效的部分：
#   - 列表走 search.php?searchtype=5（tid/page/jq/area/year/yuyan/order），每页 36 条
#   - 卡片正则（href+title+data-original 同标签前瞻）实测 36/36 对齐
#   - 详情多线路 playlist + /cnbplayer/{vid}-{源}-{集}.html，播放页 var now 首命中 m3u8
#   - 分类补全：导航 5 大类 + 首页按钮区实测有内容的隐藏分类（恐怖片/喜剧片/纪录片/
#     综艺与动漫系子分类/爽文短剧），各子分类均实测 36 条（54 为 35 条）
#   - 筛选保留 filters 形式（2026-10-24 新规，不做文件夹）
#   - 播放直连优先 parse=0；长剧集 vod_play_url 按 ≤1900B 分段（防 2048 截断）
#   - 详情演员/类型写可点击小标签，简介用站内自带（#desc 全文，meta 兜底）

import sys
import json
import re
import time
import hashlib

# ============================================================
# py2/py3 双回退导入（Jython 2.7 无 urllib.parse/requests，顶层绝不单写 py3）
# ============================================================
try:
    from urllib.parse import quote as _quote_py
    from urllib.parse import unquote_plus as _unq_py
    from urllib.parse import parse_qs as _pqs
    from urllib.parse import urlparse as _urlparse
    from urllib.request import Request as _Request
    from urllib.request import urlopen as _urlopen
    from urllib.error import URLError as _URLError
except ImportError:
    from urllib import quote as _quote_py
    from urllib import unquote_plus as _unq_py
    from urlparse import parse_qs as _pqs
    from urlparse import urlparse as _urlparse
    from urllib2 import Request as _Request
    from urllib2 import urlopen as _urlopen
    from urllib2 import URLError as _URLError
try:
    import gzip as _gzip
except Exception:
    _gzip = None
try:
    from io import BytesIO as _BytesIO
except ImportError:
    from StringIO import StringIO as _BytesIO
try:
    import zlib as _zlib
except Exception:
    _zlib = None

try:
    _STR = basestring
except NameError:
    _STR = str


def _txt(v):
    """任意值 → unicode 文本（json 出 unicode、py2 str 字节一律安全处理）"""
    if v is None:
        return u""
    try:
        if isinstance(v, unicode):
            return v
    except NameError:
        pass
    try:
        if isinstance(v, bytes):
            return v.decode("utf-8", "ignore")
    except Exception:
        pass
    try:
        return unicode(v)
    except Exception:
        pass
    try:
        return str(v)
    except Exception:
        return u""


def _quote(s):
    """py2 安全 quote：中文先转 utf-8 字节再编码（裸 quote(str(unicode)) 会抛错）"""
    try:
        t = _txt(s)
        try:
            b = t.encode("utf-8")
        except Exception:
            b = t
        return _quote_py(b, safe="")
    except Exception:
        return u""


def _unq(s):
    try:
        r = _unq_py(_txt(s))
        return _txt(r)
    except Exception:
        return _txt(s)


def _parse_extend(s):
    """extend 解析：dict 直用；字符串支持 JSON 或 k=v&k=v"""
    out = {}
    if isinstance(s, dict):
        try:
            for k in s:
                out[_txt(k)] = _txt(s[k])
        except Exception:
            pass
        return out
    t = _txt(s or u"").strip()
    if not t:
        return out
    try:
        if t.startswith(u"{"):
            obj = json.loads(t)
            if isinstance(obj, dict):
                for k in obj:
                    out[_txt(k)] = _txt(obj[k])
            return out
        for part in re.split(r"[&;]", t):
            i = part.find(u"=")
            if i > 0:
                out[part[:i].strip()] = _unq(part[i + 1:].strip())
    except Exception:
        pass
    return out


def _tag(name):
    """可点击小标签 [a=cr:{"name":"名"}/]名[/a]"""
    n = _txt(name).strip()
    if not n:
        return u""
    esc = n.replace(u"\\", u"\\\\").replace(u'"', u'\\"')
    return u'[a=cr:{"name":"' + esc + u'"}]' + n + u'[/a]'


# ============================================================
# 基类四级兜底：base.spider → t4.base.spider → spider → 内置基类
# ============================================================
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
        def getName(self):
            return ""
        def init(self, extend=""):
            return True
        def getCache(self, key):
            return None
        def setCache(self, key, value):
            return "fail"
        def delCache(self, key):
            return "fail"
        def getProxyUrl(self):
            return ""
        def log(self, msg):
            pass


# ============================================================
# 常量
# ============================================================

HOST = "https://www.cnbaoyuan.com"
UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"

# ---- 卡片提取：单一正则，命名分组，单次扫描（实测 36/36 对齐） ----
_RE_CARD_ITEM = re.compile(
    r'href="/cnbvod/(?P<vid>\d+)\.html"'
    r'(?=[^>]*\btitle="(?P<name>[^"]+)")'
    r'(?=[^>]*\b(?:data-original|data-src)="(?P<pic>[^"]+)")'
    r'[^>]*>',
    re.I
)
_RE_REMARK = re.compile(r'pic-text[^>]*>([^<]+)</span>')

# ---- 详情页（新 myui 模板为主，旧模板正则作兜底） ----
_RE_H1 = re.compile(r'<h1[^>]*>([^<]+)</h1>')
_RE_TITLE_TAG = re.compile(_txt(r'<title>.*?《([^》]+)》'))
_RE_PIC = re.compile(r'(?:data-original|data-src)="([^"]+)"')
# 新：分类/地区/年份（<span>分类：</span><a>喜剧片</a> 形式）
_RE_INFO2 = re.compile(_txt(
    r'分类：</span><a[^>]*>([^<]+)</a>'
    r'.*?地区：</span><a[^>]*>([^<]+)</a>'
    r'.*?年份：</span><a[^>]*>([^<]+?)</a>'), re.S)
# 旧：分类：</b></span><a> 形式（兜底）
_RE_INFO = re.compile(_txt(r'分类：</b></span><a[^>]*>([^<]+)</a>.*?地区：</b></span>([^<]+).*?年份：</b></span>(\d+)'), re.S)
_RE_ACTOR2 = re.compile(_txt(r'主演：</span>(.*?)</p>'), re.S)
_RE_DIRECTOR2 = re.compile(_txt(r'导演：</span>(.*?)</p>'), re.S)
_RE_ACTOR = re.compile(_txt(r'主演：</b></span>(.*?)</p>'), re.S)
_RE_DIRECTOR = re.compile(_txt(r'导演：</b></span>(.*?)</p>'), re.S)
_RE_ANCHOR_NAME = re.compile(r'<a[^>]*>([^<]+)</a>')
_RE_DESC = re.compile(r'id="desc".*?<span class="sketch content">(.*?)</span>', re.S)
_RE_META_DESC = re.compile(r'<meta\s+name="description"\s+content="([^"]+)"')
_RE_UPDATE2 = re.compile(_txt(r'更新：</span>([^<]+)</p>'))
_RE_UPDATE = re.compile(_txt(r'更新：</b></span>.*?-\s*([^<]+)</span>'), re.S)
_RE_TABS = re.compile(r'<a[^>]*href="#(playlist\d+)"[^>]*data-toggle="tab"[^>]*>([^<]+)</a>')
_RE_PAGES = re.compile(r'page=(\d+)')
_RE_TOTAL = re.compile(_txt(r'共\s*(\d+)\s*页'))
_RE_TAG = re.compile(r'<[^>]+>')
_RE_SPACE = re.compile(r'\s+')
_RE_IFRAME = re.compile(r'<iframe[^>]*src="([^"]+)"')
_RE_EP_NUM = re.compile(r'(\d+)')

# ---- m3u8/mp4 提取（按命中率从高到低排序，最快路径优先） ----
_RE_M3U8_PATTERNS = [
    re.compile(r'var\s+now\s*=\s*"([^"]+)"'),           # 本站最常见
    re.compile(r'"url"\s*:\s*"([^"]+\.m3u8[^"]*)"', re.I),  # JSON 格式
    re.compile(r'var\s+url\s*=\s*"([^"]+)"'),
    re.compile(r'file\s*:\s*"([^"]+\.m3u8[^"]*)"', re.I),
    re.compile(r'src\s*=\s*"([^"]+\.m3u8[^"]*)"', re.I),
    re.compile(r'video_url\s*=\s*"([^"]+)"', re.I),
]
# 终极回退：裸 URL 匹配（放最后，因为最慢）
_RE_M3U8_BARE = re.compile(r'(https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*)', re.I)
_RE_MP4_BARE = re.compile(r'(https?://[^\s"\'<>]+\.mp4[^\s"\'<>]*)', re.I)


# 主分类（导航 5 大类 + 精选 + 实测有内容的隐藏分类）
CLASSES = [
    {"type_name": u"精选", "type_id": "0"},
    {"type_name": u"电影", "type_id": "1"},
    {"type_name": u"电视剧", "type_id": "2"},
    {"type_name": u"综艺", "type_id": "3"},
    {"type_name": u"动漫", "type_id": "4"},
    {"type_name": u"短剧", "type_id": "30"},
    {"type_name": u"恐怖片", "type_id": "8"},
    {"type_name": u"喜剧片", "type_id": "10"},
    {"type_name": u"纪录片", "type_id": "11"},
    {"type_name": u"国产综艺", "type_id": "45"},
    {"type_name": u"日韩综艺", "type_id": "46"},
    {"type_name": u"港台综艺", "type_id": "47"},
    {"type_name": u"欧美综艺", "type_id": "48"},
    {"type_name": u"国产动漫", "type_id": "49"},
    {"type_name": u"日韩动漫", "type_id": "50"},
    {"type_name": u"欧美动漫", "type_id": "51"},
    {"type_name": u"动漫电影", "type_id": "52"},
    {"type_name": u"港台动漫", "type_id": "53"},
    {"type_name": u"海外动漫", "type_id": "54"},
    {"type_name": u"有声动漫", "type_id": "61"},
    {"type_name": u"爽文短剧", "type_id": "69"},
]

# 各分类的类型筛选（子分类沿用父类选项）
_TYPE_FILTERS = {
    "0": [{"n": u"全部", "v": ""},
          {"n": u"动作", "v": u"动作"}, {"n": u"喜剧", "v": u"喜剧"}, {"n": u"爱情", "v": u"爱情"},
          {"n": u"科幻", "v": u"科幻"}, {"n": u"恐怖", "v": u"恐怖"}, {"n": u"剧情", "v": u"剧情"},
          {"n": u"古装", "v": u"古装"}, {"n": u"都市", "v": u"都市"}, {"n": u"悬疑", "v": u"悬疑"},
          {"n": u"犯罪", "v": u"犯罪"}, {"n": u"奇幻", "v": u"奇幻"}, {"n": u"家庭", "v": u"家庭"},
          {"n": u"热血", "v": u"热血"}, {"n": u"搞笑", "v": u"搞笑"}, {"n": u"甜宠", "v": u"甜宠"}],
    "1": [{"n": u"全部", "v": ""},
          {"n": u"动作", "v": u"动作"}, {"n": u"喜剧", "v": u"喜剧"}, {"n": u"爱情", "v": u"爱情"},
          {"n": u"科幻", "v": u"科幻"}, {"n": u"恐怖", "v": u"恐怖"}, {"n": u"剧情", "v": u"剧情"},
          {"n": u"战争", "v": u"战争"}, {"n": u"悬疑", "v": u"悬疑"}, {"n": u"犯罪", "v": u"犯罪"},
          {"n": u"纪录片", "v": u"纪录片"}, {"n": u"灾难", "v": u"灾难"}, {"n": u"冒险", "v": u"冒险"},
          {"n": u"惊悚", "v": u"惊悚"}, {"n": u"传记", "v": u"传记"}, {"n": u"历史", "v": u"历史"},
          {"n": u"家庭", "v": u"家庭"}],
    "2": [{"n": u"全部", "v": ""},
          {"n": u"古装", "v": u"古装"}, {"n": u"都市", "v": u"都市"}, {"n": u"言情", "v": u"言情"},
          {"n": u"悬疑", "v": u"悬疑"}, {"n": u"战争", "v": u"战争"}, {"n": u"犯罪", "v": u"犯罪"},
          {"n": u"民国", "v": u"民国"}, {"n": u"穿越", "v": u"穿越"}, {"n": u"奇幻", "v": u"奇幻"},
          {"n": u"家庭", "v": u"家庭"}, {"n": u"网剧", "v": u"网剧"}, {"n": u"剧情", "v": u"剧情"},
          {"n": u"甜宠", "v": u"甜宠"}, {"n": u"逆袭", "v": u"逆袭"}, {"n": u"反转", "v": u"反转"},
          {"n": u"热血", "v": u"热血"}, {"n": u"搞笑", "v": u"搞笑"}],
    "3": [{"n": u"全部", "v": ""},
          {"n": u"真人秀", "v": u"真人秀"}, {"n": u"脱口秀", "v": u"脱口秀"},
          {"n": u"竞技", "v": u"竞技"}, {"n": u"访谈", "v": u"访谈"},
          {"n": u"选秀", "v": u"选秀"}, {"n": u"美食", "v": u"美食"},
          {"n": u"旅游", "v": u"旅游"}, {"n": u"音乐", "v": u"音乐"},
          {"n": u"搞笑", "v": u"搞笑"}, {"n": u"生活", "v": u"生活"}],
    "4": [{"n": u"全部", "v": ""},
          {"n": u"热血", "v": u"热血"}, {"n": u"搞笑", "v": u"搞笑"}, {"n": u"恋爱", "v": u"恋爱"},
          {"n": u"奇幻", "v": u"奇幻"}, {"n": u"冒险", "v": u"冒险"}, {"n": u"古装", "v": u"古装"},
          {"n": u"都市", "v": u"都市"}, {"n": u"玄幻", "v": u"玄幻"}, {"n": u"治愈", "v": u"治愈"},
          {"n": u"日常", "v": u"日常"}, {"n": u"励志", "v": u"励志"}, {"n": u"美食", "v": u"美食"},
          {"n": u"系统", "v": u"系统"}, {"n": u"脑洞", "v": u"脑洞"}, {"n": u"逆袭", "v": u"逆袭"},
          {"n": u"反转", "v": u"反转"}, {"n": u"异能", "v": u"异能"}],
    "5": [{"n": u"全部", "v": ""},
          {"n": u"都市", "v": u"都市"}, {"n": u"古装", "v": u"古装"}, {"n": u"言情", "v": u"言情"},
          {"n": u"穿越", "v": u"穿越"}, {"n": u"逆袭", "v": u"逆袭"}, {"n": u"反转", "v": u"反转"},
          {"n": u"甜宠", "v": u"甜宠"}, {"n": u"霸总", "v": u"霸总"}, {"n": u"战神", "v": u"战神"},
          {"n": u"神医", "v": u"神医"}, {"n": u"赘婿", "v": u"赘婿"}, {"n": u"复仇", "v": u"复仇"},
          {"n": u"重生", "v": u"重生"}, {"n": u"玄幻", "v": u"玄幻"}, {"n": u"搞笑", "v": u"搞笑"},
          {"n": u"热血", "v": u"热血"}, {"n": u"家庭", "v": u"家庭"}],
}
# 子分类 → 父类类型选项映射（短剧走原 5 号选项表）
_PARENT_TYPE = {}
for _t in ("8", "10", "11"):
    _PARENT_TYPE[_t] = "1"
for _t in ("45", "46", "47", "48"):
    _PARENT_TYPE[_t] = "3"
for _t in ("49", "50", "51", "52", "53", "54", "61"):
    _PARENT_TYPE[_t] = "4"
_PARENT_TYPE["30"] = "5"
_PARENT_TYPE["69"] = "5"

# 地区筛选
_AREA_FILTER = {"key": "area", "name": u"地区", "value": [
    {"n": u"全部", "v": ""},
    {"n": u"大陆", "v": u"大陆"}, {"n": u"香港", "v": u"香港"}, {"n": u"台湾", "v": u"台湾"},
    {"n": u"日本", "v": u"日本"}, {"n": u"韩国", "v": u"韩国"}, {"n": u"欧美", "v": u"欧美"},
    {"n": u"泰国", "v": u"泰国"}, {"n": u"其他", "v": u"其他"},
]}

# 年份筛选
_YEAR_FILTER = {"key": "year", "name": u"年份", "value": [
    {"n": u"全部", "v": ""},
    {"n": u"2026", "v": "2026"}, {"n": u"2025", "v": "2025"}, {"n": u"2024", "v": "2024"},
    {"n": u"2023", "v": "2023"}, {"n": u"2022", "v": "2022"}, {"n": u"2021", "v": "2021"},
    {"n": u"2020", "v": "2020"}, {"n": u"2019", "v": "2019"}, {"n": u"2018", "v": "2018"},
    {"n": u"2017", "v": "2017"}, {"n": u"2016", "v": "2016"}, {"n": u"2015", "v": "2015"},
    {"n": u"2014", "v": "2014"}, {"n": u"2013", "v": "2013"},
]}

# 语言筛选（站方参数名为 yuyan，见 categoryContent 映射）
_LANG_FILTER = {"key": "lang", "name": u"语言", "value": [
    {"n": u"全部", "v": ""},
    {"n": u"国语", "v": u"国语"}, {"n": u"英语", "v": u"英语"}, {"n": u"粤语", "v": u"粤语"},
    {"n": u"日语", "v": u"日语"}, {"n": u"韩语", "v": u"韩语"}, {"n": u"法语", "v": u"法语"},
    {"n": u"德语", "v": u"德语"}, {"n": u"其他", "v": u"其他"},
]}

# 排序筛选（站方：time 最新 / hit 最热 / commend 评分）
_BY_FILTER = {"key": "by", "name": u"排序", "value": [
    {"n": u"最新", "v": "time"},
    {"n": u"最热", "v": "hit"},
    {"n": u"评分", "v": "commend"},
]}

# 构建各分类的筛选器（5类: 类型/地区/年份/语言/排序）
FILTERS = {}
for c in CLASSES:
    tid = c["type_id"]
    src = _PARENT_TYPE.get(tid, tid)
    tf = {"key": "class", "name": u"类型",
          "value": _TYPE_FILTERS.get(src, [{"n": u"全部", "v": ""}])}
    FILTERS[tid] = [tf, _AREA_FILTER, _YEAR_FILTER, _LANG_FILTER, _BY_FILTER]


# ============================================================
# 工具函数
# ============================================================

def _strip(s):
    """去 HTML 标签 + 空白压缩"""
    return _RE_SPACE.sub(" ", _RE_TAG.sub("", _txt(s or u"")).strip())


def _fix_pic(url):
    """修复图片 URL"""
    url = _txt(url).strip()
    if not url:
        return u""
    if url.startswith(u"//"):
        return u"https:" + url
    if not url.startswith(u"http"):
        url = HOST + url if url.startswith(u"/") else HOST + u"/" + url
    return url


def _proxy_img(url):
    """图片直链 + @Referer 防盗链（壳子图片加载器语法，不走本地代理）"""
    if not url:
        return u""
    return _fix_pic(url) + u"@Referer=" + HOST + u"/"


def _cache_key(*parts):
    """生成缓存 key（短 MD5 节省内存）"""
    raw = u"|".join(_txt(p) for p in parts)
    try:
        return hashlib.md5(raw.encode("utf-8")).hexdigest()[:16]
    except Exception:
        return hashlib.md5(raw.encode()).hexdigest()[:16]


# ============================================================
# Spider 主类
# ============================================================

class Spider(SpiderBase):

    def getName(self):
        return u"宝园影视"

    def manualVideoCheck(self):
        return 0

    # ===== 初始化 =====
    def init(self, extend=""):
        self.extend = u"" if isinstance(extend, list) else _txt(extend or u"")

        self.header = {
            "User-Agent": UA,
            "Referer": HOST + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
        }

        # 首页缓存（5 分钟）
        self._home_cache = []
        self._home_cache_time = 0

        # 分类/搜索页缓存（2 分钟）
        self._list_cache = {}       # key -> (vods, pagecount)
        self._list_cache_time = {}  # key -> timestamp
        self._LIST_CACHE_TTL = 120  # 2分钟

        # 详情页缓存（10 分钟）
        self._detail_cache = {}
        self._detail_cache_time = {}

        # 播放结果缓存（5 分钟）
        self._player_cache = {}
        self._player_cache_time = {}

        # 缓存上限（防止内存膨胀）
        self._MAX_LIST_CACHE = 50
        self._MAX_DETAIL_CACHE = 30
        self._MAX_PLAYER_CACHE = 50
        self._state_ok = True

    def _ensure_state(self):
        """壳子若未调 init 就进接口，在此懒初始化（防 header/缓存属性缺失）"""
        try:
            if not getattr(self, "_state_ok", False):
                self.init("")
        except Exception:
            pass

    # ===== 缓存清理 =====
    def _trim_cache(self, cache_dict, time_dict, max_size):
        """缓存超限时清理最旧的一半"""
        if len(cache_dict) > max_size:
            sorted_keys = sorted(cache_dict.keys(), key=lambda k: time_dict.get(k, 0))
            remove_count = max_size // 2
            for k in sorted_keys[:remove_count]:
                cache_dict.pop(k, None)
                time_dict.pop(k, None)

    # ===== 网络工具（urllib 双栈，不依赖 requests/fetch） =====
    def _http(self, url, headers=None, timeout=12):
        """GET 文本：gzip/deflate 双解，异常返回空"""
        try:
            req = _Request(_txt(url), headers=headers or self.header)
            resp = _urlopen(req, timeout=timeout)
            raw = resp.read()
            try:
                enc = _txt(resp.headers.get("Content-Encoding") or u"").lower()
            except Exception:
                enc = u""
            try:
                resp.close()
            except Exception:
                pass
            if raw and enc and u"gzip" in enc and _gzip is not None:
                try:
                    raw = _gzip.GzipFile(fileobj=_BytesIO(raw)).read()
                except Exception:
                    pass
            if raw and enc and u"deflate" in enc and _zlib is not None:
                try:
                    raw = _zlib.decompress(raw)
                except Exception:
                    try:
                        raw = _zlib.decompress(raw, -15)
                    except Exception:
                        pass
            return _txt(raw)
        except Exception:
            return u""

    def _http_bytes(self, url, headers=None, timeout=12):
        """GET 原始字节（localProxy 图片用）"""
        try:
            req = _Request(_txt(url), headers=headers or self.header)
            resp = _urlopen(req, timeout=timeout)
            raw = resp.read()
            try:
                resp.close()
            except Exception:
                pass
            return raw
        except Exception:
            return b""

    def _get_page(self, url, timeout=12):
        return self._http(url, headers=self.header, timeout=timeout)

    def _match(self, pattern, text, flags=0):
        if isinstance(pattern, _STR):
            m = re.search(pattern, text, flags)
        else:
            m = pattern.search(text)
        return m.group(1) if m else u""

    def _findall(self, pattern, text, flags=0):
        if isinstance(pattern, _STR):
            return re.findall(pattern, text, flags)
        return pattern.findall(text)

    def _origin(self, url):
        """提取 URL 的 origin"""
        try:
            parsed = _urlparse(url)
            return parsed.scheme + "://" + parsed.hostname + "/"
        except Exception:
            return HOST + "/"

    def _ep_num(self, ep_name):
        """从集数名称提取数字序号，用于排序。失败返回 99999"""
        if not ep_name:
            return 99999
        m = _RE_EP_NUM.search(_txt(ep_name))
        if m:
            try:
                return int(m.group(1))
            except Exception:
                pass
        return 99999

    def _extract_m3u8(self, html):
        """
        从 HTML 提取 m3u8/mp4 直链
        按命中率从高到低尝试，命中即返回
        """
        html = _txt(html)
        for pat in _RE_M3U8_PATTERNS:
            m = pat.search(html)
            if m:
                url = m.group(1)
                url = url.replace("\\/", "/")
                if url.startswith(u"//"):
                    url = u"https:" + url
                if u".m3u8" in url or u".mp4" in url:
                    return url
        # 回退：裸 URL 匹配
        for pat in (_RE_M3U8_BARE, _RE_MP4_BARE):
            m = pat.search(html)
            if m:
                return m.group(1)
        return u""

    # ===== 卡片提取（单次扫描版）=====
    def _parse_cards(self, html):
        """用命名分组正则单次扫描提取所有卡片"""
        cards = []
        remarks = _RE_REMARK.findall(_txt(html))

        for i, m in enumerate(_RE_CARD_ITEM.finditer(_txt(html))):
            vid = m.group("vid")
            name = m.group("name").strip()
            pic = m.group("pic")
            if not name or not pic:
                continue
            remark = u"HD"
            if i < len(remarks):
                r = remarks[i].strip()
                if r:
                    remark = r
            cards.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": _proxy_img(pic),
                "vod_remarks": remark,
            })
        return cards

    def _pagecount_of(self, html):
        """总页数：共N页优先，否则取页面最大 page= 参数（尾页）"""
        pc = self._match(_RE_TOTAL, html)
        if pc:
            try:
                return int(pc)
            except Exception:
                pass
        try:
            max_page = self._findall(_RE_PAGES, html)
            if max_page:
                return max(int(p) for p in max_page)
        except Exception:
            pass
        return 1

    # ============================================================
    # 首页
    # ============================================================

    def homeContent(self, filter):
        self._ensure_state()
        recs = []
        try:
            recs = self.homeVideoContent().get("list", [])
        except Exception:
            recs = []
        if not recs:
            # 首页取不到时用首个分类第一页补（壳子首页渲染要求 list 非空）
            try:
                recs = self.categoryContent("1", "1", filter, {}).get("list", [])
            except Exception:
                recs = []
        return {
            "class": CLASSES,
            "filters": FILTERS,
            "list": recs,
        }

    def homeVideoContent(self):
        """首页推荐：5分钟缓存"""
        self._ensure_state()
        now = int(time.time())
        if self._home_cache and now - self._home_cache_time < 300:
            return {"list": self._home_cache[:72]}

        html = self._get_page(HOST + "/")
        videos = self._parse_cards(html) if html else []

        self._home_cache = videos[:72]
        self._home_cache_time = now
        return {"list": self._home_cache}

    # ============================================================
    # 分类列表（带缓存）
    # ============================================================

    def categoryContent(self, tid, pg, filter, extend):
        self._ensure_state()
        try:
            page = int(pg or 1)
            if page < 1:
                page = 1

            ext = _parse_extend(extend)
            tid_str = _txt(tid).strip()

            # 精选（tid=0）无筛选 + 第1页 → 直接用首页缓存
            if tid_str == "0":
                has_filter = any(ext.get(k, u"") for k in ("class", "area", "year", "lang", "by"))
                if not has_filter and page <= 1:
                    vods = self.homeVideoContent().get("list", [])
                    return {
                        "list": vods,
                        "page": 1,
                        "pagecount": 1,
                        "limit": len(vods) or 36,
                        "total": len(vods) or 0,
                    }

            # ---- 分类页缓存检查 ----
            ck = _cache_key(tid_str, page,
                            ext.get("class", u""), ext.get("area", u""),
                            ext.get("year", u""), ext.get("lang", u""),
                            ext.get("by", u""))
            now = int(time.time())
            cached = self._list_cache.get(ck)
            if cached and now - self._list_cache_time.get(ck, 0) < self._LIST_CACHE_TTL:
                vods, pagecount = cached
                return {
                    "list": vods,
                    "page": page,
                    "pagecount": pagecount,
                    "limit": 36,
                    "total": pagecount * 36,
                }

            # 构建 URL（站方参数：jq=类型 area=地区 year=年份 yuyan=语言 order=排序）
            if tid_str == "0":
                params = ["searchtype=5", "page=" + str(page)]
            else:
                params = ["searchtype=5", "tid=" + tid_str, "page=" + str(page)]

            jq = ext.get("class", u"")
            if jq:
                params.append("jq=" + _quote(jq))
            area = ext.get("area", u"")
            if area:
                params.append("area=" + _quote(area))
            year = ext.get("year", u"")
            if year:
                params.append("year=" + _quote(year))
            lang = ext.get("lang", u"")
            if lang:
                params.append("yuyan=" + _quote(lang))
            order = ext.get("by", u"")
            if order:
                params.append("order=" + _quote(order))

            url = HOST + "/search.php?" + "&".join(params)
            html = self._get_page(url)

            if not html:
                return {"page": page, "pagecount": 1, "limit": 36, "total": 0, "list": []}

            vods = self._parse_cards(html)
            pagecount = self._pagecount_of(html)

            # 写入缓存
            self._list_cache[ck] = (vods, pagecount)
            self._list_cache_time[ck] = now
            self._trim_cache(self._list_cache, self._list_cache_time, self._MAX_LIST_CACHE)

            return {
                "list": vods,
                "page": page,
                "pagecount": pagecount,
                "limit": 36,
                "total": pagecount * 36,
            }
        except Exception:
            return {"page": 1, "pagecount": 1, "limit": 36, "total": 0, "list": []}

    # ============================================================
    # 详情页（带缓存）
    # ============================================================

    def _get_detail_html(self, vod_id):
        """获取详情页 HTML，10分钟缓存"""
        self._ensure_state()
        now = int(time.time())
        cached = self._detail_cache.get(vod_id)
        cached_time = self._detail_cache_time.get(vod_id, 0)
        if cached and now - cached_time < 600:
            return cached

        url = HOST + "/cnbvod/" + vod_id + ".html"
        html = self._get_page(url)
        if not html or len(html) < 1000:
            # 重试一次
            html = self._get_page(url)

        if html and len(html) > 1000:
            self._detail_cache[vod_id] = html
            self._detail_cache_time[vod_id] = now
            self._trim_cache(self._detail_cache, self._detail_cache_time, self._MAX_DETAIL_CACHE)

        return html

    def _names_from_block(self, block):
        """从主演/导演 <p> 块提取人名列表（去重保序）"""
        names = []
        try:
            for n in _RE_ANCHOR_NAME.findall(_txt(block)):
                n = _txt(n).strip()
                if n and n not in names:
                    names.append(n)
        except Exception:
            pass
        return names

    def _seg_lines(self, name, ep_strs):
        """单条线路按 ≤1900B（utf-8 字节）分段，同名重复出多条（防壳子 2048 截断）"""
        out = []
        cur = []
        cur_bytes = 0
        for s in ep_strs:
            try:
                blen = len(_txt(s).encode("utf-8"))
            except Exception:
                blen = len(s)
            add = blen + (1 if cur else 0)
            if cur and cur_bytes + add > 1900:
                out.append((name, u"#".join(cur)))
                cur = [s]
                cur_bytes = blen
            else:
                cur.append(s)
                cur_bytes += add
        if cur:
            out.append((name, u"#".join(cur)))
        return out

    def detailContent(self, ids):
        self._ensure_state()
        if isinstance(ids, _STR):
            ids = [ids]
        try:
            vod_id = _txt(ids[0]).strip()
        except Exception:
            vod_id = u""
        if not vod_id:
            return {"list": []}

        html = self._get_detail_html(vod_id)
        if not html:
            return {"list": []}

        # 基本信息
        name = self._match(_RE_H1, html)
        if not name:
            name = self._match(_RE_TITLE_TAG, html)
        name = _txt(name)

        pic = _proxy_img(self._match(_RE_PIC, html))

        # 分类/地区/年份（新模板优先，旧模板兜底）
        type_name = area = year = u""
        m = _RE_INFO2.search(html)
        if m:
            type_name = _txt(m.group(1)).strip()
            area = _txt(m.group(2)).strip()
            year = _txt(m.group(3)).strip()
        else:
            m = _RE_INFO.search(html)
            if m:
                type_name = _txt(m.group(1)).strip()
                area = _txt(m.group(2)).strip()
                year = _txt(m.group(3)).strip()

        # 主演/导演（站内自带，写成可点击小标签）
        m = _RE_ACTOR2.search(html)
        if not m:
            m = _RE_ACTOR.search(html)
        actors = self._names_from_block(m.group(1)) if m else []
        m = _RE_DIRECTOR2.search(html)
        if not m:
            m = _RE_DIRECTOR.search(html)
        directors = self._names_from_block(m.group(1)) if m else []
        actor_tags = u" ".join(_tag(a) for a in actors)
        director_tags = u" ".join(_tag(d) for d in directors)

        # 简介（站内自带：#desc 全文优先，meta 兜底并去掉"片名年份剧情介绍："前缀）
        content = u""
        m = _RE_DESC.search(html)
        if m:
            content = _strip(m.group(1))
        if not content:
            desc = self._match(_RE_META_DESC, html)
            if desc:
                idx = desc.find(u"剧情介绍：")
                if idx >= 0:
                    desc = desc[idx + 5:]
                content = _strip(desc)[:500]

        # 更新状态
        remark = self._match(_RE_UPDATE2, html).strip()
        if not remark:
            remark = self._match(_RE_UPDATE, html).strip()
        if not remark:
            remark = self._match(_RE_REMARK, html).strip()
        if not remark:
            remark = u"HD"

        # 播放列表
        play_from_list = []
        play_url_list = []

        source_tabs = _RE_TABS.findall(html)
        if not source_tabs:
            source_tabs = [("playlist1", u"秒播")]

        for tab_id, tab_name in source_tabs:
            tab_pattern = r'id="' + tab_id + r'"[^>]*>(.*?)</div>'
            tab_html = self._match(tab_pattern, html, re.S)
            if not tab_html:
                tab_html = html

            episodes = re.findall(
                r'href="(/cnbplayer/' + vod_id + r'-(\d+)-(\d+)\.html)"[^>]*(?:title="([^"]*)")?[^>]*>([^<]+)</a>',
                tab_html
            )

            ep_list = []
            for ep in episodes:
                link, from_idx, part_idx, title, text = ep
                ep_name = title.strip() if title else text.strip()
                ep_name = _txt(ep_name).replace(u"$", u" ").replace(u"#", u"")
                if not ep_name or u"APP秒播" in ep_name:
                    continue
                try:
                    pidx = int(part_idx)
                except Exception:
                    pidx = 99999
                ep_list.append({
                    "name": ep_name,
                    "link": HOST + link,
                    "part_idx": pidx,
                })

            if ep_list:
                # 按 part_idx 从小到大排序（第1集在前）
                ep_list.sort(key=lambda x: (x["part_idx"], self._ep_num(x["name"])))
                ep_strs = [u"%s$%s" % (ep["name"], ep["link"]) for ep in ep_list]
                for seg_name, seg_eps in self._seg_lines(_txt(tab_name).strip(), ep_strs):
                    play_from_list.append(seg_name)
                    play_url_list.append(seg_eps)

        if not play_url_list:
            return {"list": []}

        # 简介头部放类型可点击标签（站内自带分类），其余为站内简介原文
        if type_name:
            content = _tag(type_name) + u"\n" + content if content else _tag(type_name)

        vod = {
            "vod_id": vod_id,
            "vod_name": name or u"",
            "vod_pic": pic,
            "type_name": type_name,
            "vod_year": year,
            "vod_area": area,
            "vod_remarks": remark,
            "vod_actor": actor_tags,
            "vod_director": director_tags,
            "vod_content": content or u"",
            "vod_play_from": "$$$".join(play_from_list),
            "vod_play_url": "$$$".join(play_url_list),
        }
        return {"list": [vod]}

    # ============================================================
    # 搜索（带缓存；站方搜索须带 searchtype=5，否则只剩零星结果）
    # ============================================================

    def searchContent(self, key, quick, pg="1"):
        self._ensure_state()
        try:
            page = int(pg or 1)
            if page < 1:
                page = 1

            kw = _txt(key or u"").strip()
            if not kw:
                return {"list": []}

            # 搜索缓存
            ck = _cache_key("search", kw, page)
            now = int(time.time())
            cached = self._list_cache.get(ck)
            if cached and now - self._list_cache_time.get(ck, 0) < self._LIST_CACHE_TTL:
                vods, pagecount = cached
                return {"list": vods, "page": page, "pagecount": pagecount,
                        "limit": len(vods) or 36, "total": pagecount * 36}

            url = HOST + "/search.php?searchtype=5&searchword=" + _quote(kw)
            if page > 1:
                url += "&page=" + str(page)

            html = self._get_page(url)
            if not html:
                return {"list": []}

            vods = self._parse_cards(html)
            pagecount = self._pagecount_of(html)

            # 第 1 页额外取站内精确匹配（searchkey）：searchtype=5 的网格按时间排，
            # 精确标题可能沉底；站内无 searchtype 的搜索页会把精确命中置顶为 searchkey
            if page <= 1:
                try:
                    plain = self._get_page(HOST + "/search.php?searchword=" + _quote(kw))
                    if plain:
                        seen = set(v["vod_id"] for v in vods)
                        head = []
                        for vid, nm in re.findall(
                                r'<a href="/cnbvod/(\d+)\.html" class="searchkey">([^<]+)</a>',
                                plain):
                            if vid not in seen:
                                head.append({"vod_id": vid, "vod_name": _txt(nm),
                                             "vod_pic": u"", "vod_remarks": u""})
                                seen.add(vid)
                        vods = head + vods
                except Exception:
                    pass

            # 写入缓存
            self._list_cache[ck] = (vods, pagecount)
            self._list_cache_time[ck] = now
            self._trim_cache(self._list_cache, self._list_cache_time, self._MAX_LIST_CACHE)

            return {"list": vods, "page": page, "pagecount": pagecount,
                    "limit": len(vods) or 36, "total": pagecount * 36}
        except Exception:
            return {"list": []}

    # ============================================================
    # 播放解析（带缓存，直连优先）
    # ============================================================

    def playerContent(self, flag, id, vipFlags):
        self._ensure_state()
        if not id:
            return {"parse": 0, "playUrl": "", "url": ""}

        play_url = _txt(id).strip()

        # 播放缓存（5 分钟）
        now = int(time.time())
        cached = self._player_cache.get(play_url)
        if cached and now - self._player_cache_time.get(play_url, 0) < 300:
            return cached

        result = None

        # 本站播放器页面 → 提取 m3u8 直链
        if u"/cnbplayer/" in play_url:
            html = self._get_page(play_url)
            if html:
                # 方式1：直接提取（命中率最高的正则优先）
                direct_url = self._extract_m3u8(html)
                if direct_url:
                    result = self._build_play_result(direct_url)

                # 方式2：iframe 解析
                if not result:
                    iframe_url = self._match(_RE_IFRAME, html)
                    if iframe_url:
                        if not iframe_url.startswith(u"http"):
                            iframe_url = HOST + iframe_url
                        resolved = self._resolve_iframe(iframe_url)
                        if resolved:
                            result = self._build_play_result(resolved)

            # 解析失败 → 壳子嗅探
            if not result:
                result = {
                    "parse": 1,
                    "playUrl": "",
                    "url": play_url,
                    "header": {"User-Agent": UA, "Referer": HOST + "/"},
                }

        # 直接 m3u8/mp4
        elif u".m3u8" in play_url.lower() or u".mp4" in play_url.lower():
            result = self._build_play_result(play_url)

        # 其他 → 壳子
        else:
            result = {
                "parse": 1,
                "playUrl": "",
                "url": play_url,
                "header": {"User-Agent": UA, "Referer": HOST + "/"},
            }

        # 缓存结果
        self._player_cache[play_url] = result
        self._player_cache_time[play_url] = now
        self._trim_cache(self._player_cache, self._player_cache_time, self._MAX_PLAYER_CACHE)
        return result

    def _build_play_result(self, url):
        """构建播放结果（直连 parse=0）"""
        is_m3u8 = u".m3u8" in url.lower()
        return {
            "parse": 0,
            "playUrl": "",
            "url": url,
            "header": {
                "User-Agent": UA,
                "Referer": self._origin(url),
            },
            "format": "application/x-mpegURL" if is_m3u8 else "",
            "contentType": "application/x-mpegURL" if is_m3u8 else "",
        }

    def _resolve_iframe(self, iframe_url, _depth=0):
        """解析 iframe 播放页（限制 2 层嵌套，避免递归拖慢）"""
        if _depth > 1:
            return u""
        try:
            referer = self._origin(iframe_url)
            headers = dict(self.header)
            headers["Referer"] = referer
            html = self._http(iframe_url, headers=headers)
            if not html:
                return u""

            url = self._extract_m3u8(html)
            if url:
                return url

            # 嵌套 iframe（最多1层）
            nested = self._match(_RE_IFRAME, html)
            if nested and nested != iframe_url:
                if not nested.startswith(u"http"):
                    parsed = _urlparse(iframe_url)
                    nested = parsed.scheme + "://" + parsed.netloc + nested
                return self._resolve_iframe(nested, _depth + 1)

        except Exception:
            pass
        return u""

    # ===== 本地代理（图片回退用，返回归一 3 元组 bytes）=====
    def localProxy(self, param):
        self._ensure_state()
        try:
            ptype = u""
            img_url = u""
            if isinstance(param, dict):
                ptype = _txt(param.get("type", u""))
                img_url = _txt(param.get("url", u""))
            elif isinstance(param, _STR):
                try:
                    qs = _pqs(_txt(param))
                    v = qs.get("type", [u""])
                    ptype = _txt(v[0]) if v else u""
                    v = qs.get("url", [u""])
                    img_url = _txt(v[0]) if v else u""
                except Exception:
                    return [404, "text/plain", b""]
            else:
                return [404, "text/plain", b""]

            if ptype == "img" and img_url:
                try:
                    headers = {
                        "User-Agent": UA,
                        "Referer": self._origin(img_url),
                    }
                    data = self._http_bytes(img_url, headers=headers, timeout=12)
                    if not data:
                        return [404, "text/plain", b""]
                    content_type = "image/jpeg"
                    if data[:3] == b'\xff\xd8\xff':
                        content_type = "image/jpeg"
                    elif data[:8] == b'\x89PNG\r\n\x1a\n':
                        content_type = "image/png"
                    elif data[:4] == b'GIF8':
                        content_type = "image/gif"
                    elif data[:4] == b'RIFF' and data[8:12] == b'WEBP':
                        content_type = "image/webp"
                    return [200, content_type, data]
                except Exception:
                    return [404, "text/plain", b""]

            return [404, "text/plain", b""]
        except Exception:
            return [404, "text/plain", b""]

    # ===== 清理 =====
    def destroy(self):
        try:
            self._detail_cache.clear()
            self._detail_cache_time.clear()
            self._player_cache.clear()
            self._player_cache_time.clear()
            self._list_cache.clear()
            self._list_cache_time.clear()
            self._home_cache = []
            self._home_cache_time = 0
        except Exception:
            pass

    def close(self):
        self.destroy()
