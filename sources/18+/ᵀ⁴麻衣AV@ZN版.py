# -*- coding: utf-8 -*-
"""
麻衣AV (myavi) - TVBox / 影视仓 / OK影视 网络 py 源
来源配置: csp_XBPQ (jar: ./jar/xyqxbpq.jar), key: 麻衣AV

添加方式: type=3 网络 py 源
api 必须填本文件公网 http(s) 直链, Loader 用 URL 末段作文件名
例如: api = csp_myavi , 即公网直链形如 https://你的域名/myavi.py

模板字段落地方案:
  站名       麻衣AV
  主页url    搜索"站街女"的结果页, 作为首页列表数据源
  二次截取   class=block_app_item_title .. class=bottom> (站点无此区块, 自动回落全文)
  数组       ex1" .. </div>            -> 视频卡片分片
  标题       alt=".."                   -> 卡片 img alt (HTML 实体需解码)
  图片       data-src=".."              -> 封面
  副标题     span 文本优先时长          -> vod_remarks 角标
  链接       href=".."                  -> /index.php/vod/play/id/{id}.html 播放页
  直接播放   1                           -> vod_id 直接给播放页, 详情页取源直出
  跳转播放   var player_* "url"         -> 兼容 const source= 的 Plyr 模板
  搜索url    /index.php/vod/search/page/{pg}/wd/{wd}.html
  分类url    /index.php/vod/type/id/{cateId}/page/{catePg}.html
  分类       国产分类$43 # 日韩分类$52 # 欧美分类$59
  类型(下拉) 并入 homeContent class 分类输出
"""
import re
import json
try:
    import html as _html_mod
except ImportError:
    _html_mod = None
try:
    from urllib.parse import urljoin, quote
except ImportError:
    from urlparse import urljoin
    from urllib import quote

import requests

MOBILE_UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) "
             "AppleWebKit/537.36 (KHTML, like Gecko) "
             "Chrome/122.0.0.0 Mobile Safari/537.36")

HOST = "https://myav13.cc"  # 站点会 301 跳到 myav2x.cc, 跟随即可
HOME_URL = HOST + "/index.php/vod/search.html?wd=%E7%AB%99%E8%A1%97%E5%A5%B3"
CATE_URL = HOST + "/index.php/vod/type/id/{cateId}/page/{catePg}.html"
SEARCH_URL = HOST + "/index.php/vod/search/page/{pg}/wd/{wd}.html"

REMARK = "麻衣AV"

# 大分类 (配置"分类"字段)
CATES = [
    ("43", "国产分类"),
    ("52", "日韩分类"),
    ("59", "欧美分类"),
]
# 类型(筛选下拉框)子分类, 按 || 分组; 用户要求并入分类输出
TYPE_GROUPS = [
    [("44", "国产精品"), ("46", "乱伦系列"), ("47", "探花约炮"), ("48", "主播福利"), ("49", "吃瓜福利")],
    [("53", "日本无码"), ("54", "日本有码"), ("55", "中文字幕"), ("74", "骑兵破解"), ("56", "日韩自拍")],
    [("60", "欧美精品"), ("61", "欧美自拍"), ("62", "色情动漫"), ("63", "换脸明星"), ("64", "AV解说")],
]
# 分类输出 = 大分类 + 全部子分类
ALL_CATES = CATES + [c for g in TYPE_GROUPS for c in g]


def _get(url, referer=None):
    headers = {
        "User-Agent": MOBILE_UA,
        "Referer": referer or (HOST + "/"),
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    resp = requests.get(url, headers=headers, timeout=15)
    resp.raise_for_status()
    resp.encoding = "utf-8"
    return resp.text


def _ab(text, a, b=None):
    """模板二次截取语义: 取 a 之后、b 之前的内容; 找不到返回 ''"""
    if not text or a is None:
        return text or ""
    i = text.find(a)
    if i < 0:
        return ""
    text = text[i + len(a):]
    if not b:
        return text
    j = text.find(b)
    return text[:j] if j >= 0 else ""


def _rule1(text, a, b):
    """模板分片语义: split(a)[1] 再 split(b)[0], 取不到返回 ''"""
    parts = text.split(a)
    if len(parts) < 2:
        return ""
    t = parts[1]
    if b:
        t = t.split(b)[0]
    return t


def _attr(item, name):
    """取 item 中 name=".." 属性值; 标题等需 html.unescape 的由调用方处理"""
    m = re.search(name + r'="([^"]*)"', item)
    return m.group(1) if m else ""


def _clean(text):
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _duration(item):
    """副标题: 优先取时长 span (00:13:54), 回退第一个 span 文本"""
    m = re.search(r'<span[^>]*class="[^"]*duration_format[^"]*"[^>]*>\s*([^<]+)', item)
    if m:
        return m.group(1).strip()
    m = re.search(r'<span[^>]*>([^<]+)</span>', item)
    return m.group(1).strip() if m else ""


def _vod_list(html_text):
    """列表卡片: 二次截取(无则全文) -> ex1\" 数组 -> 字段提取
    真实卡片: <div class="cell video-listing avdata ex1"> 内含 img alt / data-src / 时长span / 播放页href"""
    sec = _ab(html_text, 'class="block_app_item_title', 'class="bottom">')
    if not sec.strip():
        sec = html_text
    vods = []
    for piece in sec.split('ex1"')[1:]:
        item = piece.split("</div>")[0]
        if not item.strip():
            continue
        href = _attr(item, "href")
        if not href:
            continue
        title = _unescape(_attr(item, "alt")).strip()
        if not title:
            continue
        pic = _attr(item, "data-src")
        if not pic:
            pic = _attr(item, "src")
        vods.append({
            "vod_id": urljoin(HOST, href),
            "vod_name": title,
            "vod_pic": urljoin(HOST, pic) if pic else "",
            "vod_remarks": _unescape(_duration(item)),
            "vod_play_from": "",
            "vod_play_url": "",
            "style": {"type": "rect", "ratio": 1.33},
        })
    return vods


def _plays(html_text, base=None):
    """播放页取源, 多级:
    1) var player_* = {...} 里的 "url" (配置"跳转播放链接"形态)
    2) const source = '...' (Plyr 模板)
    3) video/source 标签直链
    4) m3u8/mp4 直链"""
    base = base or HOST
    raw = []
    # 播放器库 demo/占位资源, 不是真实片源, 跳过
    DEMO_HOSTS = ("artplayer.org", "cdnjs.cloudflare.com", "www.gstatic.com")

    def add(u):
        u = (u or "").strip()
        if not u:
            return
        if u.startswith("//"):
            u = "https:" + u
        if not (u.startswith("http") or u.startswith("/")):
            return
        if any(h in u for h in DEMO_HOSTS):
            return
        raw.append(u)

    # 1) player_* 变量 (JSON {...,"url":"...",...})
    for m in re.finditer(r"var\s+player_\w+\s*=\s*(\{[^{}]*?\})\s*;?\s*(?:</script|$)", html_text, re.S):
        try:
            obj = json.loads(m.group(1))
            add(obj.get("url") or "")
        except Exception:
            continue
    # 2) const source = '...' (Plyr 模板)
    for m in re.finditer(r"(?:const|let|var)\s+source\s*=\s*['\"]([^'\"]+)['\"]", html_text):
        add(m.group(1))
    for m in re.finditer(r'source\s*[:=]\s*[\'"]([^\'"]+)[\'"]', html_text):
        add(m.group(1))
    # 3) video/source 标签
    for m in re.finditer(r'<(?:video|source)[^>]+src=["\']([^"\']+)["\']', html_text, re.I):
        add(m.group(1))
    # 4) m3u8/mp4/flv 直链
    for m in re.finditer(r'(https?://[^\s"\'<>]+?\.(?:m3u8|mp4)(?:[^\s"\'<>]*))', html_text, re.I):
        add(m.group(1))

    out, seen = [], set()
    for u in raw:
        u = urljoin(base, u)
        if u in seen:
            continue
        seen.add(u)
        out.append(u)
    return out[:3]


def _first_id(ids):
    """detailContent 兼容 list 与 str 两种形态 (含 str(['id']) 形态)"""
    if isinstance(ids, (list, tuple)):
        return ids[0] if ids else ""
    s = str(ids).strip()
    if s.startswith("[") and s.endswith("]"):
        m = re.search(r"['\"](.*?)['\"]", s)
        if m:
            return m.group(1)
    return s


def _pagecount(html_text):
    """分页: 找 page/{n}.html 最大页码; 找不到回 9999"""
    nums = [int(x) for x in re.findall(r"/page/(\d+)\.html", html_text)]
    return max(nums) if nums else 9999


try:
    from base.spider import BaseSpider
except Exception:
    try:
        from base.spider import Spider as BaseSpider
    except Exception:
        try:
            from t4.base.spider import BaseSpider
        except Exception:
            try:
                from t4.base.spider import Spider as BaseSpider
            except Exception:
                BaseSpider = object


def _unescape(s):
    if not s:
        return s
    if _html_mod is not None:
        try:
            return _html_mod.unescape(s)
        except Exception:
            pass
    try:
        from HTMLParser import HTMLParser
        return HTMLParser().unescape(s)
    except Exception:
        return s


class Spider(BaseSpider):

    def manualVideoCheck(self):
        return 0

    def isVideoFormat(self, url):
        u = (url or "").lower()
        return u.endswith(".m3u8") or u.endswith(".mp4")
    def __init__(self):
        self.siteName = "麻衣AV"
        self.homeUrl = HOME_URL

    def getName(self):
        return self.siteName

    def getDependence(self):
        return []

    def init(self, cfg=None):
        pass

    def homeContent(self, filter):
        # 分类 = 大分类 + 类型(筛选下拉框)子分类, 全部并入 class
        result = {
            "class": [{"type_id": cid, "type_name": name} for cid, name in ALL_CATES],
            "list": [],
        }
        try:
            result["list"] = _vod_list(_get(HOME_URL))
        except Exception:
            result["list"] = []
        return result

    def homeVideoContent(self):
        try:
            return {"list": _vod_list(_get(HOME_URL))}
        except Exception:
            return {"list": []}

    def categoryContent(self, cid, pg, filter, ext):
        try:
            url = CATE_URL.format(cateId=cid, catePg=pg)
            html_text = _get(url)
        except Exception:
            return {"list": [], "page": int(pg) + 1, "pagecount": 9999, "limit": 1}
        vods = _vod_list(html_text)
        return {
            "list": vods,
            "page": int(pg) + 1,
            "pagecount": _pagecount(html_text),
            "limit": len(vods) or 1,
        }

    def detailContent(self, ids):
        vid = _first_id(ids)
        if not vid:
            return {"list": []}
        url = urljoin(HOST, vid)
        plays = []
        try:
            plays = _plays(_get(url, referer=url), base=url)
        except Exception:
            plays = []
        # 播放页无源时尝试详情页 (若 id 为详情形态)
        if not plays:
            alt = url.replace("/vod/play/", "/vod/detail/")
            if alt != url:
                try:
                    plays = _plays(_get(alt, referer=alt), base=alt)
                except Exception:
                    plays = []
        name = "麻衣AV"
        m = re.search(r"/vod/play/id/(\d+)", url)
        vod_name = name
        if m:
            vid_no = m.group(1)
        else:
            m = re.search(r"/(\d+)\.html", url)
            vid_no = m.group(1) if m else ""
        if vid_no:
            vod_name = "%s %s" % (name, vid_no)
        vod = {
            "vod_id": url,
            "vod_name": vod_name,
            "vod_pic": "",
            "vod_remarks": REMARK,
            "vod_play_from": "$$$".join("线路%d" % (i + 1) for i in range(len(plays))),
            "vod_play_url": "$$$".join("线路%d$%s" % (i + 1, u) for i, u in enumerate(plays)),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick):
        try:
            url = SEARCH_URL.format(pg=1, wd=quote(str(key)))
            return {"list": _vod_list(_get(url))}
        except Exception:
            return {"list": []}

    def playerContent(self, flag, id, vipFlags):
        u = str(id)
        if "$" in u:
            u = u.split("$", 1)[1]
        return {
            "parse": 0,
            "playUrl": "",
            "url": u,
            "header": {"User-Agent": MOBILE_UA, "Referer": HOST + "/"},
        }

    def liveContent(self, cateId, pg, filter, ext):
        return {"list": []}

    def localProxy(self, param):
        return []

    def action(self, action, do, param, referer, baseUrl):
        return {}

    def destroy(self):
        pass