# -*- coding: utf-8 -*-
# 良家视频 https://ljzssf.cc/  T4 spider
# 13 分组 / 173 分类（导航全量 + 首页精充分组 + AI换脸顶层分类）
# 播放：详情页 window.__ARCHIVE_PLAYER__ JSON (cdnLine + rawPath) m3u8 直链 parse=0

try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from t4.base.spider import Spider as BaseSpider
    except Exception:
        try:
            import base.spider as _bs
            BaseSpider = _bs.Spider
        except Exception:
            class BaseSpider(object):
                def getName(self): return ""
                def init(self, extend=""): pass
                def homeContent(self, filter=None): return {}
                def homeVideoContent(self): return {}
                def categoryContent(self, tid, pg, filter=None, extend=None): return {}
                def detailContent(self, ids): return {}
                def searchContent(self, key, quick=False, pg="1"): return {}
                def playerContent(self, flag, id, vipFlags=None): return {}
                def localProxy(self, param): return [404, "text/plain", ""]
                def getDependence(self): return []
                def isVideoFormat(self, url): return False
                def manualVideoCheck(self): return 0
                def destroy(self): pass
                def getProxyUrl(self): return ""

import re
import json
import base64

try:
    from urllib.request import Request, urlopen
    from urllib.parse import quote as _quote, unquote as _unquote, parse_qs as _parse_qs, urlencode
    from urllib.error import HTTPError, URLError
except ImportError:
    from urllib2 import Request, urlopen, HTTPError, URLError
    from urllib import urlencode
    from urlparse import parse_qs as _parse_qs
    from urllib import unquote as _unquote, quote as _quote

try:
    import zlib
    _HAS_ZLIB = True
except Exception:
    _HAS_ZLIB = False

try:
    import ssl
    _SSL_CTX = ssl._create_unverified_context()
except Exception:
    _SSL_CTX = None


HOST = "https://ljzssf.cc"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36")
PAGE_HEADERS = {
    "accept": ("text/html,application/xhtml+xml,application/xml;q=0.9,"
               "image/avif,image/webp,image/apng,*/*;q=0.8"),
    "accept-language": "zh-CN,zh;q=0.9,en;q=0.8",
    "sec-ch-ua": '"Not/A)Brand";v="8", "Chromium";v="134", "Google Chrome";v="134"',
    "sec-ch-ua-platform": '"macOS"',
    "sec-fetch-dest": "document",
    "User-Agent": UA,
    "Referer": HOST + "/",
}
TIMEOUT = 12
PAGE_SIZE = 20

_BIG = {"type": "rect", "ratio": 1.33}


def _s(x):
    try:
        if x is None:
            return ""
        if isinstance(x, bytes):
            return x.decode("utf-8", "ignore")
        return str(x)
    except Exception:
        return ""


def _clean(s):
    s = _s(s)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"')
    s = s.replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">")
    return re.sub(r"\s+", " ", s).strip()


def _quote_u(s):
    try:
        u = _s(s)
        try:
            return _quote(u.encode("utf-8"))
        except Exception:
            return _quote(u)
    except Exception:
        return ""


def _http_get(url, headers=None, timeout=TIMEOUT):
    try:
        req = Request(url, headers=headers or PAGE_HEADERS)
        if _SSL_CTX is not None:
            try:
                resp = urlopen(req, timeout=timeout, context=_SSL_CTX)
            except TypeError:
                resp = urlopen(req, timeout=timeout)
        else:
            resp = urlopen(req, timeout=timeout)
        try:
            raw = resp.read()
        finally:
            try:
                resp.close()
            except Exception:
                pass
        enc = ""
        try:
            enc = _s(resp.headers.get("Content-Encoding", ""))
        except Exception:
            pass
        if _HAS_ZLIB and "gzip" in enc:
            try:
                raw = zlib.decompress(raw, 16 + zlib.MAX_WBITS)
            except Exception:
                pass
        elif _HAS_ZLIB and "deflate" in enc:
            try:
                raw = zlib.decompress(raw)
            except Exception:
                pass
        for cs in ("utf-8", "gbk"):
            try:
                return raw.decode(cs)
            except Exception:
                continue
        return raw.decode("utf-8", "ignore")
    except Exception:
        return ""
GROUPS = [
    ("首页精选", [
        ("cate5", "🍑人间水蜜桃"),
        ("cate6", "🌈 蜜桃心选周榜"),
        ("cate7", "🔞 蜜桃成熟时"),
        ("cate8", "🥂桃之夭夭第三期"),
        ("cate9", "🎆新年特辑 (ps:祝大家马年大吉）"),
        ("cate10", "👑 女神精选"),
        ("cate11", "🌸 日本AV（中文字幕）"),
        ("cate12", "👑 蜜液低语"),
        ("cate13", "🍑 桃色微醺夜"),
        ("cate14", "🎬 三级剧情（港韩经典）"),
        ("cate15", "🔍 探花精选"),
    ]),
    ("AI换脸", [
        ("cate155", "AI换脸"),
    ]),
    ("网黄", [
        ("cate17", "网黄合集"),
        ("cate18", "饼干姐姐"),
        ("cate19", "台北娜娜"),
        ("cate20", "桥本香菜"),
        ("cate21", "玩偶姐姐"),
        ("cate22", "😻黑猫露娜酱（小水水闺蜜）"),
        ("cate23", "kittykum"),
        ("cate24", "kitty"),
        ("cate25", "樱空桃桃"),
        ("cate26", "ONLY FANS"),
        ("cate27", "Naomiii"),
        ("cate28", "👠行简（抖音御姐）"),
        ("cate29", "小水水"),
        ("cate30", "苏畅"),
        ("cate31", "阿朱"),
        ("cate32", "御梦子"),
        ("cate33", "hongkong doll"),
        ("cate34", "柚子猫"),
        ("cate35", "cola酱"),
        ("cate36", "辛尤里"),
        ("cate37", "兔子米菲"),
        ("cate38", "米胡桃"),
        ("cate39", "狐不妖"),
        ("cate40", "鸡教练"),
        ("cate41", "NicoLove"),
        ("cate42", "下面有根棒棒糖"),
    ]),
    ("性癖", [
        ("cate44", "🩱金主调教（精盆之物）"),
        ("cate45", "迷奸/强奸"),
        ("cate46", "骚浪反差婊"),
        ("cate47", "SM调教"),
        ("cate48", "熟女少妇"),
        ("cate49", "绿帽/偷情"),
        ("cate50", "足交"),
        ("cate51", "肛交"),
        ("cate52", "百合女同"),
        ("cate53", "偷拍"),
        ("cate54", "孕妇"),
        ("cate55", "自慰潮吹"),
        ("cate56", "车震/野战"),
        ("cate57", "黑料吃瓜"),
        ("cate58", "口爆吞精"),
        ("cate59", "TS人妖"),
        ("cate60", "男上加男"),
    ]),
    ("乱伦", [
        ("cate62", "乱伦合集"),
        ("cate63", "兄妹乱伦"),
        ("cate64", "父女乱伦"),
        ("cate65", "母子乱伦"),
        ("cate66", "姐弟乱伦"),
        ("cate67", "乱交群P"),
    ]),
    ("少女", [
        ("cate69", "少女精选"),
        ("cate70", "制服诱惑"),
        ("cate71", "女神尤物"),
        ("cate72", "童颜巨乳"),
        ("cate73", "白虎MM"),
        ("cate74", "学妹校花"),
        ("cate75", "清纯萝莉"),
    ]),
    ("直播", [
        ("cate77", "💘主播研究所（播你所愿）"),
        ("cate78", "ASMR精选"),
        ("cate79", "Yoonying"),
        ("cate80", "椰椰拿铁"),
        ("cate81", "璐璐哄睡屋"),
        ("cate82", "yuuu"),
        ("cate83", "ポメ子"),
        ("cate84", "高画質"),
        ("cate85", "阿郁的小黑猫"),
    ]),
    ("日韩", [
        ("cate87", "小编精选"),
        ("cate88", "FC2 无码"),
        ("cate89", "韩国影片"),
        ("cate90", "伦理"),
        ("cate91", "素人"),
        ("cate92", "无码影片"),
        ("cate93", "中文字幕"),
        ("cate94", "轮奸强奸"),
        ("cate95", "巨乳"),
        ("cate96", "人妻少妇"),
        ("cate97", "AV解说"),
        ("cate98", "VR"),
        ("cate99", "无套内射"),
        ("cate100", "重口调教"),
        ("cate101", "波多野结衣"),
        ("cate102", "三上优雅"),
        ("cate103", "深田咏美"),
        ("cate104", "松本一香"),
        ("cate105", "河北彩花"),
        ("cate106", "濑户环奈"),
        ("cate107", "森泽佳奈"),
        ("cate108", "枫可怜 (田中柠檬)"),
    ]),
    ("传媒", [
        ("cate110", "传媒合集"),
        ("cate111", "蜜桃传媒"),
        ("cate112", "麻豆传媒"),
        ("cate113", "台湾swag"),
        ("cate114", "大象传媒"),
        ("cate115", "糖心传媒"),
        ("cate116", "91制片厂"),
        ("cate117", "乌托邦"),
        ("cate118", "爱神传媒"),
        ("cate119", "性世界传媒"),
        ("cate120", "精东传媒"),
        ("cate121", "果冻传媒"),
        ("cate122", "星空无限传媒"),
        ("cate123", "香蕉视频"),
        ("cate124", "爱豆传媒"),
        ("cate125", "天美传媒"),
    ]),
    ("动漫", [
        ("cate127", "里番"),
        ("cate128", "动态日漫"),
        ("cate129", "泡面番"),
        ("cate130", "国产同人"),
        ("cate131", "元神启动"),
        ("cate132", "斗破苍穹"),
        ("cate133", "斗罗大陆"),
        ("cate134", "完美世界"),
        ("cate135", "超清3D动漫"),
        ("cate136", "Cosplay"),
        ("cate137", "其他"),
    ]),
    ("欧美", [
        ("cate139", "欧美精选"),
        ("cate140", "啄木鸟"),
        ("cate141", "黑人巨屌"),
        ("cate142", "洋马品鉴"),
        ("cate143", "萝莉"),
        ("cate144", "调教"),
        ("cate145", "户外"),
        ("cate146", "菲律宾"),
        ("cate147", "泰国"),
        ("cate148", "印度"),
        ("cate149", "肛交"),
        ("cate150", "群交"),
        ("cate151", "老北鼻"),
        ("cate152", "杂交"),
        ("cate153", "69式"),
        ("cate154", "综合"),
    ]),
    ("性爱教学", [
        ("cate157", "SM教学频道"),
        ("cate158", "中指通一下"),
        ("cate159", "小哥哥艾理"),
        ("cate160", "Dr.She许蓝方"),
        ("cate161", "1G.老湿"),
        ("cate162", "系统认知方法论"),
        ("cate163", "挖掘你的聊天天赋"),
        ("cate164", "约会黄金法则"),
        ("cate165", "男生恋商提升课"),
        ("cate166", "男女征信社"),
        ("cate167", "薇傲的性趣"),
        ("cate168", "一三蜜桃说 Dr.Yishan"),
        ("cate169", "Carrie雨千"),
        ("cate170", "全部"),
    ]),
    ("综合", [
        ("cate172", "糖芯女郎"),
        ("cate173", "JVID精选"),
        ("cate174", "抖阴风"),
        ("cate175", "嫩穴动漫"),
        ("cate176", "蜜桃甄选"),
        ("cate177", "花季少女"),
        ("cate178", "熟女淫妻"),
        ("cate179", "独家黑料"),
        ("cate180", "网红直播"),
        ("cate181", "探花专家"),
        ("cate182", "特殊性癖"),
        ("cate183", "监控偷拍"),
        ("cate184", "国产重口"),
        ("cate185", "猎奇人兽"),
        ("cate186", "高潮秘籍"),
        ("cate187", "欧版千人斩"),
    ]),
]


class Spider(BaseSpider):
    def getName(self):
        return "良家视频"

    def init(self, extend=""):
        pass

    def destroy(self):
        pass

    def isVideoFormat(self, url):
        try:
            u = _s(url).lower().split("?")[0]
            return u.endswith(".m3u8") or u.endswith(".mp4") or u.endswith(".flv") \
                or u.endswith(".m4v") or u.endswith(".ts") or u.endswith(".mkv") \
                or u.endswith(".avi")
        except Exception:
            return False

    def manualVideoCheck(self):
        return 0

    def localProxy(self, param):
        try:
            if isinstance(param, dict):
                type_ = param.get("type", "")
                url = param.get("url", "")
            else:
                q = _parse_qs(_s(param or "").lstrip("?"))
                type_ = (q.get("type") or [""])[0]
                url = _unquote((q.get("url") or [""])[0])
            if type_ == "img" and url:
                try:
                    real_url = base64.b64decode(url).decode("utf-8")
                except Exception:
                    real_url = url
                data = self._fetch_bytes(real_url)
                if data:
                    if data[:2] == b"\xff\xd8":
                        mime = "image/jpeg"
                    elif data[:8] == b"\x89PNG\r\n\x1a\n":
                        mime = "image/png"
                    elif data[:6] in (b"GIF87a", b"GIF89a"):
                        mime = "image/gif"
                    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
                        mime = "image/webp"
                    else:
                        mime = "image/jpeg"
                    return [200, mime, data]
        except Exception:
            pass
        return [404, "text/plain", ""]

    def _fetch_bytes(self, url):
        try:
            headers = dict(PAGE_HEADERS)
            headers["Referer"] = HOST + "/"
            req = Request(url, headers=headers)
            if _SSL_CTX is not None:
                try:
                    resp = urlopen(req, timeout=TIMEOUT, context=_SSL_CTX)
                except TypeError:
                    resp = urlopen(req, timeout=TIMEOUT)
            else:
                resp = urlopen(req, timeout=TIMEOUT)
            try:
                return resp.read()
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
        except Exception:
            return None

    def _pic_proxy(self, url):
        url = _s(url)
        if not url:
            return ""
        try:
            base = ""
            try:
                base = self.getProxyUrl()
            except Exception:
                base = ""
            if not base:
                return url
            b64 = base64.b64encode(url.encode("utf-8")).decode("ascii")
            return base + "&url=" + b64 + "&type=img"
        except Exception:
            return url

    def getProxyUrl(self):
        try:
            return super(Spider, self).getProxyUrl()
        except Exception:
            return ""

    # ---------- 解析 ----------

    def _parse_cards(self, html):
        """解析视频卡：返回 [(vid, title, pic, duration, views)]"""
        videos = []
        try:
            blocks = re.findall(
                r'<li class="section-content__item">\s*<a\s+href="/video/(\d+)/"[^>]*aria-label="([^"]*)"',
                html)
        except Exception:
            return videos
        for vid, aria in blocks:
            try:
                title = aria
                if "-" + vid in aria:
                    title = aria[:aria.rfind("-" + vid)]
                title = _clean(title)
                if not title:
                    continue
                # 封面 / 时长 / 播放量（在该卡片后续片段里找）
                pic, dur, views = "", "", ""
                try:
                    seg = html.split('/video/' + vid + '/', 1)
                    seg = seg[1][:4000] if len(seg) > 1 else ""
                    pm = re.search(r'data-src="([^"]+)"', seg)
                    if pm:
                        pic = pm.group(1).strip()
                    dm = re.search(r'<span class="cover-duration">([^<]*)</span>', seg)
                    if dm:
                        dur = _clean(dm.group(1))
                    vm = re.search(r'<span class="eye">([^<]*)</span>', seg)
                    if vm:
                        views = _clean(vm.group(1))
                except Exception:
                    pass
                videos.append((vid, title, pic, dur, views))
            except Exception:
                continue
        return videos

    def _card(self, vid, title, pic, dur, views):
        remark = dur
        if views:
            remark = (dur + " " + views).strip() if dur else views
        return {
            "vod_id": _s(vid),
            "vod_name": _s(title),
            "vod_pic": self._pic_proxy(_s(pic)),
            "vod_remarks": _s(remark),
            "style": dict(_BIG),
        }

    def _max_page(self, html, href):
        try:
            pages = re.findall(r'href="(%s\d+/)"' % re.escape(href), html)
            maxp = 1
            for p in pages:
                try:
                    maxp = max(maxp, int(p.rstrip("/").rsplit("/", 1)[-1]))
                except Exception:
                    pass
            return maxp
        except Exception:
            return 1

    # ---------- 首页 ----------

    def homeContent(self, filter=None):
        result = {"class": [], "list": [], "filters": {}}
        try:
            for gi, (gname, cats) in enumerate(GROUPS):
                result["class"].append({
                    "type_id": "g@%d" % gi,
                    "type_name": _s(gname),
                })
            html = _http_get(HOST + "/")
            cards = self._parse_cards(html)
            for vid, title, pic, dur, views in cards[:24]:
                result["list"].append(self._card(vid, title, pic, dur, views))
        except Exception:
            pass
        return result

    def homeVideoContent(self):
        try:
            html = _http_get(HOST + "/")
            cards = self._parse_cards(html)
            return {"list": [self._card(*c) for c in cards[:24]]}
        except Exception:
            return {"list": []}

    # ---------- 分类 ----------

    def categoryContent(self, tid, pg, filter=None, extend=None):
        try:
            tid = _s(tid)
            page = 1
            try:
                page = max(1, int(pg))
            except Exception:
                page = 1
            # 分组文件夹 -> 子分类卡
            if tid.startswith("g@"):
                try:
                    gi = int(tid[2:])
                    gname, cats = GROUPS[gi]
                except Exception:
                    return {"list": [], "page": page, "pagecount": 1,
                            "limit": PAGE_SIZE, "total": 0}
                videos = []
                for cid, cname in cats:
                    videos.append({
                        "vod_id": "c@" + cid,
                        "vod_name": _s(cname),
                        "vod_pic": "",
                        "vod_remarks": "",
                        "vod_tag": "folder",
                        "style": dict(_BIG),
                    })
                return {"list": videos, "page": 1, "pagecount": 1,
                        "limit": len(videos), "total": len(videos)}
            # 子分类视频列表
            cid = tid[2:] if tid.startswith("c@") else tid
            if page > 1:
                url = "%s/category/%s/%d/" % (HOST, cid, page)
            else:
                url = "%s/category/%s/" % (HOST, cid)
            href = "/category/%s/" % cid
            html = _http_get(url)
            if not html:
                return {"list": [], "page": page, "pagecount": page,
                        "limit": PAGE_SIZE, "total": 0}
            cards = self._parse_cards(html)
            videos = [self._card(*c) for c in cards]
            maxp = self._max_page(html, href)
            pagecount = maxp if maxp > 1 else (page + 1 if len(videos) >= PAGE_SIZE else page)
            return {"list": videos, "page": page, "pagecount": pagecount,
                    "limit": PAGE_SIZE, "total": 0}
        except Exception:
            return {"list": [], "page": 1, "pagecount": 1, "limit": PAGE_SIZE, "total": 0}

    # ---------- 详情 ----------

    def detailContent(self, ids):
        try:
            vid = ids[0] if isinstance(ids, (list, tuple)) else ids
            vid = re.sub(r"\D", "", _s(vid))
            if not vid:
                return {"list": []}
            html = _http_get("%s/video/%s/" % (HOST, vid))
            if not html:
                return {"list": []}
            title = ""
            tm = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
            if tm:
                title = _clean(tm.group(1))
            # 播放地址
            play_url = ""
            pm = re.search(r"window\.__ARCHIVE_PLAYER__\s*=\s*(\{.*?\});", html, re.S)
            if pm:
                try:
                    d = json.loads(pm.group(1).replace("\\/", "/"))
                    cdn = _s(d.get("cdnLine", "")).rstrip("/")
                    raw = _s(d.get("rawPath", ""))
                    if cdn and raw:
                        play_url = cdn + raw
                    pic = _s(d.get("posterImg", ""))
                except Exception:
                    pic = ""
            else:
                pic = ""
            if not pic:
                im = re.search(r'data-src="([^"]+)"', html)
                if im:
                    pic = im.group(1).strip()
            # 标签
            tags = []
            for t in re.findall(r'href="/tag/[^"]*"[^>]*>([^<]+)</a>', html):
                t = _clean(t)
                if t and t not in tags:
                    tags.append(t)
            # 简介
            intro = ""
            dm = re.search(r'<meta name="description" content="([^"]*)"', html)
            if dm:
                intro = _clean(dm.group(1))
                if intro.startswith("简介："):
                    intro = intro[3:].strip()
            content = intro
            if tags:
                links = []
                for tg in tags:
                    try:
                        target = json.dumps({"name": tg}, ensure_ascii=False)
                    except Exception:
                        target = '{"name":"%s"}' % tg
                    links.append("[a=cr:%s/]%s[/a]" % (target, tg))
                tag_line = " ".join(links)
                content = (tag_line + "\n\n" + intro).strip() if intro else tag_line
            vod_obj = {
                "vod_id": vid,
                "vod_name": title or vid,
                "vod_pic": self._pic_proxy(pic),
                "vod_content": content,
                "vod_tag": ", ".join(tags),
                "vod_play_from": "良家视频",
                "vod_play_url": "正片$%s" % play_url if play_url else "",
                "style": dict(_BIG),
            }
            return {"list": [vod_obj]}
        except Exception:
            return {"list": []}

    # ---------- 搜索 ----------

    def searchContent(self, key, quick=False, pg="1"):
        try:
            page = 1
            try:
                page = max(1, int(pg))
            except Exception:
                page = 1
            kw = _quote_u(key)
            if not kw:
                return {"list": [], "page": page, "pagecount": page,
                        "limit": PAGE_SIZE, "total": 0}
            url = "%s/search/%s/" % (HOST, kw)
            if page > 1:
                url = "%s/search/%s/%d/" % (HOST, kw, page)
            html = _http_get(url)
            if not html:
                return {"list": [], "page": page, "pagecount": page,
                        "limit": PAGE_SIZE, "total": 0}
            cards = self._parse_cards(html)
            videos = [self._card(*c) for c in cards]
            return {"list": videos, "page": page,
                    "pagecount": page + 1 if len(videos) >= PAGE_SIZE else page,
                    "limit": PAGE_SIZE, "total": 0}
        except Exception:
            return {"list": [], "page": 1, "pagecount": 1, "limit": PAGE_SIZE, "total": 0}

    # ---------- 播放 ----------

    def playerContent(self, flag, id, vipFlags=None):
        try:
            raw_id = _s(id)
            # id 格式：正片$<m3u8直链> 或 正片$<vid> 或纯 vid
            # 先看 $ 后面是不是已经是直链
            tail = raw_id.split("$", 1)[1] if "$" in raw_id else raw_id
            tail = tail.split("#")[0].strip()
            if self.isVideoFormat(tail):
                # 已经是直链，直接返回（不从 URL 里抠数字当 vid）
                return {"parse": 0, "url": tail,
                        "header": {"User-Agent": UA, "Referer": HOST + "/"}}
            # 否则提取纯数字 vid 回取详情
            vid = re.sub(r"\D", "", tail)
            if not vid:
                return {"parse": 0, "url": "",
                        "header": {"User-Agent": UA, "Referer": HOST + "/"}}
            html = _http_get("%s/video/%s/" % (HOST, vid))
            url = ""
            if html:
                pm = re.search(r"window\.__ARCHIVE_PLAYER__\s*=\s*(\{.*?\});", html, re.S)
                if pm:
                    try:
                        d = json.loads(pm.group(1).replace("\\/", "/"))
                        cdn = _s(d.get("cdnLine", "")).rstrip("/")
                        rawp = _s(d.get("rawPath", ""))
                        if cdn and rawp:
                            url = cdn + rawp
                    except Exception:
                        pass
            if url and self.isVideoFormat(url):
                return {"parse": 0, "url": url,
                        "header": {"User-Agent": UA, "Referer": HOST + "/"}}
            return {"parse": 0, "url": _s(url),
                    "header": {"User-Agent": UA, "Referer": HOST + "/"}}
        except Exception:
            return {"parse": 0, "url": "",
                    "header": {"User-Agent": UA, "Referer": HOST + "/"}}
