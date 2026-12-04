# coding: utf-8
# 站点信息沉淀（法则24）
# 主域名：https://ciw.ddwb8.best（2026-11-05 实测 301 → https://ibv.ddwb3.fit，301 响应体为空）
# 备用域名：https://ibv.ddwb3.fit（当前实际提供服务，脚本优先使用，取网收口内自动主备切换）
# 发布页：https://ciw.ddwb8.best/cn/home/web/
# 内容类型：成人影视
# 最后验证时间：2026-11-05
# 来源：https://ciw.ddwb8.best/cn/home/web/
#
# 播放链路（2026-11-05 实测）：
# - 播放页 player_data.url 指向 CDN 清单；有的是普通清单，有的是多码率主表（子清单为相对地址）
# - 正片分片为 AES-128 加密 TS（KEY 与分片同目录或独立 key 主机，IV 全 0），扩展名可能伪装为 .jpg
# - 清单首尾/中部混入不同日期目录的广告分片（另一套 KEY 或 METHOD=NONE），需过滤
# - CDN 按请求扩展名返回：.ts → video/mp2t，图片扩展名 → image/jpeg；本站实际存储为 TS
# - 分片与 KEY 直连即可（无需 Referer），故只代理 m3u8，分片直连
#
# m3u8 清洗管线（本轮修复）：
# - 正片目录锚点改为「优先与清单自身目录一致的目录，其次分片数最多的目录」
#   （不能再以 KEY URI 目录为锚：本站部分清单的 KEY 落在广告目录下，会把正片整片滤掉，只剩广告分片）
# - 分片图片扩展名统一还原为 .ts；所有相对地址绝对化
# - 命中全部分片时回退为「不过滤、只绝对化」
# - 冗余 DISCONTINUITY / METHOD=NONE 与重复 KEY 清理
#
# 播放下发（本轮修复）：
# - 壳内代理自检：自请求一次本机代理地址，能取回 #EXTM3U 才走清洗代理；否则直出 CDN 原始清单兜底
# - m3u8 一律携带 format=application/x-mpegURL，媒体请求 header 只带 UA

import json
import re
import sys
import time
try:
    from urllib.parse import urljoin as _urljoin, quote as _quote, unquote as _unquote, urlparse as _urlparse, parse_qs as _parse_qs
except ImportError:
    from urlparse import urljoin as _urljoin, urlparse as _urlparse, parse_qs as _parse_qs
    from urllib import quote as _quote, unquote as _unquote
from base.spider import Spider as BaseSpider

try:
    _STR = basestring
except NameError:
    _STR = str
try:
    _UNI = unicode
except NameError:
    _UNI = str
try:
    _PY2 = (sys.version_info[0] == 2)
except Exception:
    _PY2 = False


def _dec(s):
    try:
        return s.decode("utf-8", "ignore")
    except Exception:
        try:
            return _UNI(s)
        except Exception:
            return u""


def _txt(s):
    """任意入参转文本；Jython 2.7 下 str 与 bytes 的 isinstance 行为与 CPython 3 不同，按运行时分别处理"""
    if s is None:
        return u""
    if isinstance(s, _UNI):
        return s
    if _PY2 and isinstance(s, str):
        return _dec(s)
    try:
        if isinstance(s, bytes):
            return _dec(s)
    except NameError:
        pass
    try:
        return _UNI(s)
    except Exception:
        try:
            return _STR(s)
        except Exception:
            return u""


def _blen(s):
    if isinstance(s, bytes):
        return len(s)
    return len(_txt(s).encode("utf-8"))


def _q(s):
    t = _txt(s)
    try:
        b = t.encode("utf-8")
    except Exception:
        b = t
    return _quote(b, safe="")


def _req_str(s):
    """取网入参按运行时归一：Jython 2.7 的 urllib2 不接受 unicode URL，py3 侧必须保持 str"""
    t = _txt(s)
    if _PY2:
        try:
            return t.encode("utf-8")
        except Exception:
            return t
    return t


def _strip_tags(s):
    s = re.sub(u"<[^>]+>", u"", _txt(s))
    for a, b in ((u"&nbsp;", u" "), (u"&amp;", u"&"), (u"&quot;", u'"'), (u"&#39;", u"'"), (u"&lt;", u"<"), (u"&gt;", u">")):
        s = s.replace(a, b)
    return re.sub(u"\\s+", u" ", s).strip()

_BIG = {"type": "rect", "ratio": 1.33}

_IMG_EXT = (".png", ".jpeg", ".jpg", ".webp")
_MP4_EXT = (".mp4", ".flv", ".mov", ".avi", ".mkv")
_HLS_FMT = "application/x-mpegURL"
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
_SITE_PATH = "/cn/home/web"
# 第一个为当前可用域；两个互为兜底（老域名 301 响应体为空，盒端不跟随 301 时只能靠备用域）
_HOSTS = ["https://ibv.ddwb3.fit", "https://ciw.ddwb8.best"]


class Spider(BaseSpider):
    def __init__(self):
        self.extend = ""
        self.host = _HOSTS[0]
        self._cached_host = _HOSTS[0]
        self._proxy_cache = {}

        # 分类硬编码（法则16/17）
        self.classes = [
            {"type_id": "20", "type_name": u"美女写真"},
            {"type_id": "21", "type_name": u"国产精品"},
            {"type_id": "22", "type_name": u"无码专区"},
            {"type_id": "23", "type_name": u"中文字幕"},
            {"type_id": "24", "type_name": u"强奸乱伦"},
            {"type_id": "25", "type_name": u"人妻熟女"},
            {"type_id": "26", "type_name": u"亚洲情色"},
            {"type_id": "27", "type_name": u"制服丝袜"},
            {"type_id": "28", "type_name": u"SM捆绑"},
            {"type_id": "29", "type_name": u"自淫系列"},
            {"type_id": "30", "type_name": u"三级伦理"},
        ]

        # filters 与分类一一对应
        self.filters = {
            "20": [],
            "21": [],
            "22": [],
            "23": [],
            "24": [],
            "25": [],
            "26": [],
            "27": [],
            "28": [],
            "29": [],
            "30": [],
        }

        self.headers = {
            "User-Agent": _UA,
            "Referer": self._cached_host + _SITE_PATH + "/",
        }

    def getName(self):
        return u"弟大勿勃"

    def getDependence(self):
        return []

    def init(self, extend=""):
        self.extend = extend or ""

    def isVideoFormat(self, url):
        return False

    def action(self, action):
        return {}

    def manualVideoCheck(self):
        return 0

    def _log(self, msg):
        """盒端基类未必有 log 方法，这里做无依赖兜底，避免异常打断播放链路"""
        try:
            f = getattr(self, "log", None)
            if f:
                f(msg)
                return
        except Exception:
            pass
        try:
            print(_txt(msg))
        except Exception:
            pass

    def _host(self):
        return self._cached_host or _HOSTS[0]

    def _get(self, path, params=None, timeout=12):
        """取网收口：主备域名依次尝试并缓存可用域名（兼容盒端不跟随 301、跳转响应体为空的情况）"""
        tried = []
        for h in [self._host()] + list(_HOSTS):
            if h and h not in tried:
                tried.append(h)
        last = u""
        for h in tried:
            try:
                resp = self.fetch(_req_str(h + path), headers=self.headers, params=params, timeout=timeout)
                html = _txt(getattr(resp, "text", "") or "")
                if _blen(html) > 200:
                    if h != self._cached_host:
                        self._log(u"站点域名切换为: " + h)
                        self._cached_host = h
                        self.headers["Referer"] = h + _SITE_PATH + "/"
                    return html
                last = html
            except Exception:
                continue
        return last

    def homeContent(self, filter):
        try:
            lst = self.homeVideoContent().get("list", [])
        except Exception:
            lst = []
        return {"class": self.classes, "filters": self.filters if filter else {}, "list": lst}

    def getHomeContent(self, filter):
        return self.homeContent(filter)

    def homeVideoContent(self):
        """首页推荐 - 从首页抓取最近更新列表"""
        try:
            html = self._get(_SITE_PATH + "/")
        except Exception:
            return {"list": []}

        items = []
        # 最近更新区域：.fed-list-info .fed-list-item
        pattern = r'<li class="fed-list-item[^"]*">.*?<a class="fed-list-pics[^"]*" href="([^"]+)"[^>]*data-original="([^"]+)"[^>]*>.*?<span class="fed-list-score[^"]*">([^<]*)</span>.*?</a>.*?<a class="fed-list-title[^"]*" href="[^"]*" target="[^"]*">([^<]*)</a>'
        matches = [m.groups() for m in re.finditer(pattern, html, re.DOTALL)]
        for match in matches[:20]:
            href, pic, score, title = match
            if not href or not title:
                continue
            vod_id = self._extract_vod_id(href)
            items.append({
                "vod_id": str(vod_id),
                "vod_name": title.strip(),
                "vod_pic": pic,
                "vod_remarks": score.strip() + u"分" if score else "",
                "style": dict(_BIG),
            })

        return {"list": items}

    def _extract_vod_id(self, url):
        """从 /vod/play/id/xxx/sid/1/nid/1.html 提取 xxx"""
        m = re.search(r'/id/(\d+)/', url)
        return m.group(1) if m else "0"

    def categoryContent(self, tid, pg, filter, extend):
        page = pg or "1"
        # MacCMS 标准分页 URL
        try:
            html = self._get(_SITE_PATH + "/index.php/vod/type/id/" + str(tid) + "/page/" + str(page) + ".html")
        except Exception:
            return {"list": [], "page": int(page), "pagecount": 1, "limit": 20, "total": 0}

        items = []
        # 按 li.fed-list-item 块提取
        for li in re.findall(r'<li class="fed-list-item[^"]*">.*?</li>', html, re.DOTALL):
            href_m = re.search(r'<a class="fed-list-pics[^"]*" href="([^"]+)"', li)
            pic_m = re.search(r'data-original="([^"]+)"', li)
            score_m = re.search(r'<span class="fed-list-score[^"]*">([^<]+)</span>', li)
            title_m = re.search(r'<a class="fed-list-title[^"]*" href="[^"]*"[^>]*>([^<]+)</a>', li)
            desc_m = re.search(r'<span class="fed-list-desc[^"]*">([^<]+)</span>', li)

            if href_m and title_m:
                href = href_m.group(1)
                pic = pic_m.group(1) if pic_m else ""
                score = score_m.group(1) if score_m else ""
                title = title_m.group(1).strip()
                desc = desc_m.group(1).strip() if desc_m else ""
                vod_id_match = re.search(r'/id/(\d+)/', href)
                vod_id = vod_id_match.group(1) if vod_id_match else "0"
                items.append({
                    "vod_id": str(vod_id),
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": desc or (score + u"分") if score else "",
                    "style": dict(_BIG),
                })

        # 提取分页信息
        total = 0
        total_match = re.search(u'共&nbsp;(\d+)&nbsp;个影片', html)
        if total_match:
            total = int(total_match.group(1))
        else:
            # 备用：从分页栏提取总页数
            page_match = re.search(u'<a[^>]*>(\d+)</a>\s*<a[^>]*>[^<]*尾页', html)
            if page_match:
                total_pages = int(page_match.group(1))
                total = total_pages * 20
            else:
                # 再备用：从分页栏最后数字提取
                nums = [m.group(1) for m in re.finditer(r'<a[^>]*>(\d+)</a>', html)]
                if nums:
                    total = int(nums[-1]) * 20

        pagecount = 1
        if total > 0:
            pagecount = (total + 19) // 20
        # 确保 pagecount 至少为 1
        if pagecount < 1:
            pagecount = 1

        return {
            "list": items,
            "page": int(page),
            "pagecount": pagecount,
            "limit": 20,
            "total": total,
        }

    def detailContent(self, ids):
        """详情页 - 从播放页提取元数据，播放地址在 playerContent 中处理"""
        vod_id = _txt(ids[0]).strip() if isinstance(ids, (list, tuple)) and ids else _txt(ids).strip()
        try:
            html = self._get(_SITE_PATH + "/index.php/vod/play/id/" + str(vod_id) + "/sid/1/nid/1.html")
        except Exception:
            return {"list": []}

        # 提取标题
        title = ""
        title_m = re.search(r'<h3[^>]*>.*?<a[^>]*>([^<]+)</a>', html)
        if title_m:
            title = title_m.group(1).strip()

        # 提取封面
        pic = ""
        pic_m = re.search(r'<a class="fed-list-pics[^"]*" href="[^"]*" data-original="([^"]+)"', html)
        if pic_m:
            pic = pic_m.group(1)

        # 提取分类、年份、演员等
        category = ""
        year = ""
        actor = ""
        director = ""
        remark = ""

        # 分类
        cat_m = re.search(u'<span class="fed-text-muted">分类：</span><a[^>]*>([^<]+)</a>', html)
        if cat_m:
            category = cat_m.group(1).strip()

        # 年份
        year_m = re.search(u'<span class="fed-text-muted">年份：</span><a[^>]*>(\d+)</a>', html)
        if year_m:
            year = year_m.group(1).strip()

        # 评分
        score_m = re.search(r'<span class="fed-list-score[^"]*">([^<]+)</span>', html)
        if score_m:
            remark = score_m.group(1).strip() + u"分"

        # 主演 / 导演 / 简介（与本站已用的 fed-text-muted 标签体例一致，未命中则留空不编造）
        am = re.search(u'<span class="fed-text-muted">主演：</span>(.*?)</li>', html, re.DOTALL)
        if am:
            names = []
            for nm in re.finditer(u'<a[^>]*>([^<]+)</a>', am.group(1)):
                nmv = nm.group(1).strip()
                if nmv and nmv not in names:
                    names.append(nmv)
            actor = u" ".join([u'[a=cr:{"name":"' + n + u'"}/]' + n + u'[/a]' for n in names])
        dm = re.search(u'<span class="fed-text-muted">导演：</span>(.*?)</li>', html, re.DOTALL)
        if dm:
            dnames = [d.group(1).strip() for d in re.finditer(u'<a[^>]*>([^<]+)</a>', dm.group(1))]
            director = dnames[0] if dnames else _strip_tags(dm.group(1))
        content = ""
        cm = re.search(u'<span class="fed-text-muted">简介：</span>(.*?)</li>', html, re.DOTALL)
        if cm:
            content = _strip_tags(cm.group(1))
        if not content:
            mm = re.search(r'<meta name="description" content="([^"]+)"', html)
            if mm:
                content = _strip_tags(mm.group(1))

        # 播放提示（黑屏/转圈的自查方向，本站分片为加密 TS）
        tip = u"【播放提示】本站分片为 AES-128 加密的 TS，壳端需支持 HLS-AES128；若黑屏可在壳端切换 IJK 软解，若一直转圈可换网络或重开一次。"
        content = (content + u"\n" + tip) if content else tip

        # 构造播放数据：播放地址在 playerContent 中按 id 现场解析
        vod_data = {
            "vod_id": vod_id,
            "vod_name": title or u"未知视频",
            "vod_pic": pic,
            "vod_remarks": remark,
            "vod_actor": actor,
            "vod_director": director,
            "vod_content": content,
            "vod_play_from": u"播放",
            "vod_play_url": u"播放$" + vod_id,
        }

        return {"list": [vod_data]}

    def searchContent(self, key, quick, pg="1"):
        """搜索 - GET 方式"""
        page = pg or "1"
        params = {"wd": key, "page": page}
        try:
            html = self._get(_SITE_PATH + "/index.php/vod/search.html", params=params)
        except Exception:
            return {"list": [], "page": int(page), "pagecount": 1, "limit": 30, "total": 0}

        items = []
        seen = set()
        # 先按 fed-list-item 块解析（带封面/评分/简介，与分类页同结构）
        for li in re.findall(r'<li class="fed-list-item[^"]*">.*?</li>', html, re.DOTALL):
            href_m = re.search(r'<a class="fed-list-pics[^"]*" href="([^"]+)"', li)
            pic_m = re.search(r'data-original="([^"]+)"', li)
            score_m = re.search(r'<span class="fed-list-score[^"]*">([^<]+)</span>', li)
            title_m = re.search(r'<a class="fed-list-title[^"]*" href="[^"]*"[^>]*>([^<]+)</a>', li)
            desc_m = re.search(r'<span class="fed-list-desc[^"]*">([^<]+)</span>', li)
            if href_m and title_m:
                href = href_m.group(1)
                vid_m = re.search(r'/id/(\d+)/', href)
                vid = vid_m.group(1) if vid_m else "0"
                if vid in seen or vid == "0":
                    continue
                seen.add(vid)
                score = score_m.group(1) if score_m else ""
                desc = desc_m.group(1).strip() if desc_m else ""
                items.append({
                    "vod_id": str(vid),
                    "vod_name": title_m.group(1).strip(),
                    "vod_pic": pic_m.group(1) if pic_m else "",
                    "vod_remarks": desc or (score + u"分") if score else "",
                    "style": dict(_BIG),
                })
        # 回退：旧的播放链接形态
        if not items:
            pattern = r'<a[^>]*href="(/cn/home/web/index.php/vod/play/id/(\d+)/[^"]*)"[^>]*>([^<]+)</a>'
            for href, vod_id, title in [m.groups() for m in re.finditer(pattern, html)]:
                if vod_id in seen:
                    continue
                seen.add(vod_id)
                title = title.strip()
                if not title or title in (u"立即播放", u"报错", u"刷新", u"分享", u"上一集", u"下一集"):
                    continue
                items.append({
                    "vod_id": str(vod_id),
                    "vod_name": title,
                    "vod_pic": "",
                    "vod_remarks": "",
                    "style": dict(_BIG),
                })

        pagecount = 1
        total = 0
        total_m = re.search(u'共&nbsp;(\d+)&nbsp;个影片', html)
        if total_m:
            total = int(total_m.group(1))
            pagecount = (total + 29) // 30
        elif u"尾页" in html:
            nums = [int(m.group(1)) for m in re.finditer(r'<a[^>]*>(\d+)</a>', html)]
            if nums:
                pagecount = max(nums)
        if pagecount < 1:
            pagecount = 1
        if total <= 0:
            total = pagecount * 30

        return {"list": items[:30], "page": int(page), "pagecount": pagecount, "limit": 30, "total": total}

    def recommendContent(self, ids, pg):
        """相关推荐 - 从播放页提取推荐列表"""
        vod_id = _txt(ids[0]).strip() if isinstance(ids, (list, tuple)) and ids else _txt(ids).strip()
        try:
            html = self._get(_SITE_PATH + "/index.php/vod/play/id/" + str(vod_id) + "/sid/1/nid/1.html")
        except Exception:
            return {"list": []}

        items = []
        # 相关热播区域
        pattern = r'<li class="fed-list-item[^"]*">.*?<a class="fed-list-pics[^"]*" href="([^"]+)"[^>]*data-original="([^"]+)"[^>]*>.*?<span class="fed-list-score[^"]*">([^<]*)</span>.*?</a>.*?<a class="fed-list-title[^"]*" href="[^"]*" target="[^"]*">([^<]*)</a>'
        matches = [m.groups() for m in re.finditer(pattern, html, re.DOTALL)]
        for match in matches[:12]:
            href, pic, score, title = match
            if not href or not title:
                continue
            rid = self._extract_vod_id(href)
            items.append({
                "vod_id": str(rid),
                "vod_name": title.strip(),
                "vod_pic": pic,
                "vod_remarks": score.strip() + u"分" if score else "",
                "style": dict(_BIG),
            })

        return {"list": items}

    def destroy(self):
        pass

    # ==================== 播放 ====================

    def _norm_id(self, id):
        """统一播放入参：dict/list/tuple/str，剥离线路前缀与盒端可能的 URL 编码"""
        if isinstance(id, dict):
            v = id.get("url") or id.get("id") or id.get("playUrl") or id.get("play_url") or ""
        elif isinstance(id, (list, tuple)):
            v = id[0] if id else ""
        else:
            v = id
        v = _txt(v).strip()
        if v and not v.startswith("http") and "$" in v:
            v = v.split("$")[-1].strip()
        if v and not v.startswith("http") and ("%3A" in v.upper() or "%2F" in v.upper()):
            for _ in range(2):
                try:
                    d = _unquote(_txt(v))
                except Exception:
                    break
                if d == v:
                    break
                v = d
        return v

    def _play_result(self, url, parse=0, fmt=None, media=False):
        """统一播放返回结构：parse/jx/playUrl/url/header(/format)；媒体直链只下发 UA"""
        hdr = {"User-Agent": _UA} if media else dict(self.headers)
        d = {
            "parse": parse,
            "jx": 0,
            "playUrl": "",
            "url": _txt(url),
            "header": hdr,
        }
        if fmt:
            d["format"] = fmt
        return d

    def _proxy_ok(self, proxy_url):
        """壳内代理自检：自请求一次本机代理地址，能取回清单才算可用（结果按 URL 缓存 5 分钟）"""
        if not proxy_url:
            return False
        key = _txt(proxy_url)
        now = 0
        try:
            now = time.time()
            hit = self._proxy_cache.get(key)
            if hit and (now - hit[0]) < 300:
                return hit[1]
        except Exception:
            now = 0
        ok = False
        try:
            resp = self.fetch(_req_str(proxy_url), headers=self.headers, timeout=8)
            body = getattr(resp, "content", b"") or b""
            if not body:
                body = _txt(getattr(resp, "text", "")).encode("utf-8", "ignore")
            ok = b"#EXTM3U" in body[:1024]
        except Exception:
            ok = False
        try:
            if now:
                self._proxy_cache[key] = (now, ok)
        except Exception:
            pass
        return ok

    def _play_by_url(self, url):
        if url:
            url = url.replace("\\/", "/")
        low = url.lower()
        if ".m3u8" in low:
            proxy = self._m3u8_proxy_url(url)
            if self._proxy_ok(proxy):
                return self._play_result(proxy, parse=0, fmt=_HLS_FMT, media=True)
            # 兜底：壳内代理不可用/未生效时直出 CDN 原始清单（相对地址按 CDN 解析，仍可播，只是带广告分片）
            self._log(u"壳内代理自检未通过，改为直出 CDN 原始清单")
            return self._play_result(url, parse=0, fmt=_HLS_FMT, media=True)
        if low.split("?")[0].endswith(_MP4_EXT):
            return self._play_result(url, parse=0, fmt="video/mp4", media=True)
        return self._play_result(url, parse=1)

    def _player_json(self, html):
        """提取 player_data / player_aaaa，使用大括号平衡扫描，避免贪婪正则吞页或截断"""
        html = _txt(html or "")
        for key in ("player_data", "player_aaaa"):
            start = 0
            while True:
                pos = html.find(key, start)
                if pos < 0:
                    break
                start = pos + len(key)
                eq = html.find("=", pos + len(key))
                if eq < 0 or eq > pos + len(key) + 8:
                    continue
                bs = html.find("{", eq)
                if bs < 0 or bs > eq + 6:
                    continue
                depth = 0
                end = -1
                i = bs
                n = len(html)
                while i < n:
                    c = html[i]
                    if c == "{":
                        depth += 1
                    elif c == "}":
                        depth -= 1
                        if depth == 0:
                            end = i + 1
                            break
                    i += 1
                if end < 0:
                    continue
                try:
                    data = json.loads(html[bs:end])
                except Exception:
                    continue
                if isinstance(data, dict):
                    return data
        return None

    def _scan_media(self, html):
        """兜底：播放页里直接扫 m3u8/mp4 绝对地址"""
        t = _txt(html or "").replace("\\/", "/")
        m = re.search(r'https?://[^"\'\s<>\\]+?\.(?:m3u8|mp4|flv)(?:\?[^"\'\s<>\\]*)?', t, re.I)
        return m.group(0) if m else ""

    def playerContent(self, flag, id, vipFlags):
        """播放器 - 播放页取 player_data.url；m3u8 优先走壳内代理清洗，代理不可用时直出原始清单"""
        vod_id = self._norm_id(id)
        if not vod_id:
            return self._play_result(self._host() + _SITE_PATH + "/", parse=1)
        if vod_id.startswith("//"):
            vod_id = "https:" + vod_id
        # 已经是直链
        if vod_id.startswith("http"):
            return self._play_by_url(vod_id)

        play_page = self._host() + _SITE_PATH + "/index.php/vod/play/id/" + str(vod_id) + "/sid/1/nid/1.html"
        try:
            html = self._get(_SITE_PATH + "/index.php/vod/play/id/" + str(vod_id) + "/sid/1/nid/1.html")
        except Exception:
            return self._play_result(play_page, parse=1)

        data = self._player_json(html) or {}
        play_url = _txt(data.get("url") or data.get("url_next") or data.get("src") or "").replace("\\/", "/").strip()
        if not play_url:
            play_url = self._scan_media(html)
        if not play_url:
            return self._play_result(self._host() + _SITE_PATH + "/index.php/vod/play/id/" + str(vod_id) + "/sid/1/nid/1.html", parse=1)
        if not play_url.startswith("http"):
            play_url = _urljoin(self._host(), play_url)
        return self._play_by_url(play_url)

    # ==================== m3u8 代理与广告过滤 ====================

    def getProxyUrl(self):
        try:
            u = super(Spider, self).getProxyUrl()
            if u:
                return u
        except Exception:
            pass
        return "http://127.0.0.1:9978/proxy"

    def _m3u8_proxy_url(self, url):
        if url:
            url = url.replace("\\/", "/")
        return self.getProxyUrl() + "?do=py&url=" + _quote(_txt(url or "").encode("utf-8"), safe="")

    def _to_ts(self, url):
        """把图片扩展名伪装的 TS 分片还原为 .ts（保留 query）"""
        if not url:
            return url
        head, sep, tail = url.partition("?")
        low = head.lower()
        for ext in _IMG_EXT:
            if low.endswith(ext):
                return head[:len(head) - len(ext)] + ".ts" + (sep + tail if sep else "")
        return url

    def _abs_media(self, line, source_url, rename=True):
        """分片地址绝对化（相对地址按清单地址补全），必要时还原 .ts 扩展名"""
        url = line if line.startswith(("http://", "https://")) else _urljoin(source_url, line)
        if rename:
            url = self._to_ts(url)
        return url

    def _abs_tag(self, line, source_url):
        """KEY / MAP / MEDIA 标签内的 URI 绝对化"""
        if not line.startswith("#"):
            return line
        if line.startswith("#EXT-X-KEY") or line.startswith("#EXT-X-MAP") or line.startswith("#EXT-X-MEDIA"):
            if "URI=" not in line:
                return line

            def repl(match):
                uri = match.group(1)
                if uri.startswith(("http://", "https://")):
                    return 'URI="' + uri + '"'
                return 'URI="' + _urljoin(source_url, uri) + '"'
            return re.sub(r'URI="([^"]+)"', repl, line)
        return line

    def _media_dir(self, line, source_url):
        """分片所在目录（绝对化后取路径，忽略主机）"""
        import posixpath
        url = line if line.startswith(("http://", "https://")) else _urljoin(source_url, line)
        d = posixpath.dirname(_urlparse(url).path)
        if not d.endswith("/"):
            d += "/"
        return d

    def _resolve_main_dir(self, lines, source_url):
        """正片目录锚点：优先与清单自身目录一致的目录，其次分片数最多的目录。

        注意不能再用 KEY URI 目录做锚：本站部分清单的 KEY 落在广告分片目录下
        （如 hsckey.yzn6b.xyz/20261003/f2Tv0vtv/2000kb/hls/key.key），以它为锚会把正片全部滤掉。
        """
        import posixpath
        base_dir = posixpath.dirname(_urlparse(source_url).path)
        if not base_dir.endswith("/"):
            base_dir += "/"

        counts = {}
        for line in lines:
            if not line or line.startswith("#"):
                continue
            d = self._media_dir(line, source_url)
            counts[d] = counts.get(d, 0) + 1
        if not counts:
            return base_dir

        # 1) 与清单自身目录路径完全一致（主机可不同）
        for d in sorted(counts.keys()):
            if d == base_dir:
                return d
        # 2) 路径互相包含（清单与分片分处同级/父子目录的场景）
        for d in sorted(counts.keys()):
            if not d or d == "/":
                continue
            if d.startswith(base_dir) or base_dir.startswith(d):
                return d
        # 3) 分片数最多的目录（正片通常远多于广告分片）
        best = None
        best_n = -1
        for d in sorted(counts.keys()):
            if counts[d] > best_n:
                best, best_n = d, counts[d]
        return best or base_dir

    def _filter_segments(self, lines, source_url, main_dir, rename=True):
        """分片过滤：main_dir 为空表示不过滤（全量保留，仅绝对化）"""
        segments = []
        pending = []
        removed = 0
        kept = 0

        for line in lines:
            if line.startswith("#EXTINF"):
                pending = [line]
                continue
            if pending and line.startswith("#"):
                pending.append(line)
                continue
            if pending:
                media_url = self._abs_media(line, source_url, rename)
                if main_dir and not (_urlparse(media_url).path.startswith(main_dir)):
                    removed += 1
                else:
                    segments.extend(pending)
                    segments.append(media_url)
                    kept += 1
                pending = []
                continue
            if line.startswith("#"):
                segments.append(line)
            else:
                segments.append(self._abs_media(line, source_url, rename))

        return segments, removed, kept

    def _dedup_tags(self, segments, source_url):
        """冗余标签与重复 KEY 清理，标签 URI 绝对化"""
        NOISE = ("#EXT-X-DISCONTINUITY", "#EXT-X-KEY:METHOD=NONE")
        out = []
        last_key = None
        for line in segments:
            line = self._abs_tag(line, source_url)
            if line.startswith("#EXT-X-KEY"):
                if line == last_key:
                    continue
                last_key = line
            if line in NOISE:
                if not out or out[-1] in NOISE:
                    continue
            out.append(line)
        while len(out) > 1 and out[-1] in NOISE:
            out.pop()
        # 已被后续 KEY 覆盖的 KEY 标签（下一个分片之前又出现新的 KEY）对任何分片都不生效，直接丢弃
        pruned = []
        n = len(out)
        for i, line in enumerate(out):
            if line.startswith("#EXT-X-KEY"):
                j = i + 1
                superseded = False
                while j < n and out[j].startswith("#"):
                    if out[j].startswith("#EXT-X-KEY"):
                        superseded = True
                        break
                    j += 1
                if superseded:
                    continue
            pruned.append(line)
        return pruned

    def _clean_m3u8_multi(self, lines, source_url):
        """多码率主表：子清单改走壳内代理后再清洗，其余标签绝对化"""
        out = []
        for line in lines:
            if line.startswith("#"):
                out.append(self._abs_tag(line, source_url))
                continue
            child = self._abs_media(line, source_url, rename=False)
            if ".m3u8" in child.lower():
                out.append(self._m3u8_proxy_url(child))
            else:
                out.append(child)
        return "\n".join(out) + "\n"

    def _clean_m3u8(self, text, source_url):
        """m3u8 清洗入口"""
        lines = [l.strip() for l in _txt(text or "").replace("\r", "").split("\n") if l.strip()]
        if not lines:
            return "#EXTM3U\n"

        # 第1层：多码率主表
        if any(l.startswith("#EXT-X-STREAM-INF") for l in lines):
            return self._clean_m3u8_multi(lines, source_url)

        # 第2层：正片目录锚点（清单自身目录优先，其次分片数最多；不再用 KEY URI 目录）
        main_dir = self._resolve_main_dir(lines, source_url)

        # 第3层：分片过滤（同时完成绝对化与 .ts 还原）
        segments, removed, kept = self._filter_segments(lines, source_url, main_dir, True)

        # 第4层：全滤兜底 - 锚点失效时不过滤，但必须绝对化，避免播放器解析壳内相对地址
        if removed and kept == 0:
            self._log(u"广告过滤命中全部分片，判定锚点失效，回退为不过滤模式")
            segments, removed, kept = self._filter_segments(lines, source_url, None, False)
        elif removed:
            self._log(u"m3u8已过滤广告分片: %s个，保留正片: %s个" % (removed, kept))

        # 第5层：冗余标签清理
        out = self._dedup_tags(segments, source_url)
        return "\n".join(out) + "\n"

    def _norm_proxy_target(self, param):
        """统一 localProxy 入参：dict / list / JSON 串 / 原始 query 串（url= / do=py&url= / 完整 URL / 编码地址）"""
        if isinstance(param, dict):
            t = param.get("url", "") or param.get("source", "")
        elif isinstance(param, (list, tuple)):
            t = param[0] if param else ""
        else:
            t = _txt(param)
            if t.strip().startswith("{"):
                try:
                    d = json.loads(t)
                    if isinstance(d, dict):
                        t = d.get("url", "") or d.get("source", "") or ""
                except Exception:
                    pass
            t = _txt(t)
            if "url=" in t:
                qs = t[t.find("?") + 1:] if "?" in t else t
                vals = _parse_qs(qs)
                if vals.get("url"):
                    t = vals["url"][0]
                else:
                    t = t.split("url=", 1)[1]
        t = _txt(t).strip()
        if t and not re.match(r"^https?://", t, re.I):
            t = _unquote(t).strip()
        if t and not re.match(r"^https?://", t, re.I) and "%" in t:
            t = _unquote(t).strip()
        return t

    def localProxy(self, param):
        """localProxy 入口 - 只代理 m3u8，分片直连；按规范返回四项"""
        try:
            target = self._norm_proxy_target(param)
            if not target or not re.match(r"^https?://", target, re.I):
                return [400, "text/plain", b"invalid url", {}]

            resp = self.fetch(_req_str(target), headers=self.headers, timeout=12)
            if not resp:
                return [502, "text/plain", b"fetch failed", {}]

            content = getattr(resp, "content", b"") or b""
            if not content and getattr(resp, "text", ""):
                content = _txt(getattr(resp, "text", "")).encode("utf-8", "ignore")
            if not content:
                return [502, "text/plain", b"empty content", {}]

            # 只处理 m3u8，分片直连
            if b"#EXTM3U" in content[:1024]:
                cleaned = self._clean_m3u8(content.decode("utf-8", "ignore"), target)
                return [200, "application/vnd.apple.mpegurl", cleaned.encode("utf-8"), {"Access-Control-Allow-Origin": "*"}]

            # 非 m3u8 直接透传（但正常不会走到这里）
            return [200, "application/octet-stream", content, {"Access-Control-Allow-Origin": "*"}]
        except Exception as e:
            return [500, "text/plain", (u"localProxy error: " + _txt(e)).encode("utf-8", "ignore"), {}]