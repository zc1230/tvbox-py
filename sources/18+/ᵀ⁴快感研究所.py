# -*- coding: utf-8 -*-
# 快感研究所 (https://www.kuaigan47.top) T4 spider
# 检修版: Jython2.7/py2 双回退、T4 六接口、筛选文件夹化、全卡横版大图
import re
import json
import gzip
import zlib

# ---------- html 反转义双回退 ----------
try:
    import html as _html_mod

    def _unescape(s):
        try:
            return _html_mod.unescape(s or "")
        except Exception:
            return s or ""
except Exception:
    try:
        from HTMLParser import HTMLParser as _HP
        _hp = _HP()

        def _unescape(s):
            try:
                return _hp.unescape(s or "")
            except Exception:
                return s or ""
    except Exception:
        def _unescape(s):
            s = s or ""
            s = s.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
            s = s.replace("&quot;", '"').replace("&#39;", "'").replace("&nbsp;", " ")
            return s

# ---------- urllib 双回退 (py3 / py2) ----------
try:
    import urllib.request as _ureq
    import urllib.error as _uerror
    import http.cookiejar as _cookiejar
    _HTTPError = _uerror.HTTPError
except Exception:
    import urllib2 as _ureq
    import urllib2 as _uerror
    import cookielib as _cookiejar
    _HTTPError = _uerror.HTTPError

try:
    from urllib.parse import quote as _quote, unquote as _unquote, urljoin as _urljoin
except Exception:
    try:
        from urllib import quote as _quote, unquote as _unquote
        from urlparse import urljoin as _urljoin
    except Exception:
        import urllib as _uq

        def _quote(s, safe=""):
            return _uq.quote((s or "").encode("utf-8") if isinstance(s, type(u"")) else (s or ""), safe)

        def _unquote(s):
            return _uq.unquote(s or "")

        def _urljoin(base, url):
            return url if url.startswith("http") else base.rstrip("/") + "/" + url.lstrip("/")

# ---------- BaseSpider 四级兜底 ----------
try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from t4.base.spider import Spider as BaseSpider
    except Exception:
        try:
            from spider import Spider as BaseSpider
        except Exception:
            class BaseSpider(object):
                def getCache(self, key):
                    return None

                def setCache(self, key, value):
                    return "fail"

                def delCache(self, key):
                    return "fail"

                def getProxyUrl(self):
                    return ""

                def init(self, extend=""):
                    return True

                def getName(self):
                    return ""

                def homeContent(self, filter=None):
                    return {}

                def homeVideoContent(self):
                    return {}

                def categoryContent(self, tid, pg, filter=None, extend=None):
                    return {}

                def detailContent(self, ids):
                    return {}

                def searchContent(self, key, quick=False, pg="1"):
                    return {}

                def playerContent(self, flag, id, vipFlags=None):
                    return {}

                def localProxy(self, param):
                    return [404, "text/plain", ""]

                def isVideoFormat(self, url):
                    return False

                def manualVideoCheck(self):
                    return 0

                def destroy(self):
                    pass

try:
    import ssl as _ssl
except Exception:
    _ssl = None

_BIG = {"type": "rect", "ratio": 1.33}
TIMEOUT = 12
PAGE_LIMIT = 12

# 主分类: (slug, 名称, 预置分类ID[可逗号聚合, 空=懒解析])
_MAIN_CATS = [
    ("guochan", "国产视频", "452,454,455,456,457,458,490,460,461"),
    ("chuanmei", "国产传媒", "454"),
    ("tanhua", "探花交友", ""),
    ("heiliao", "网曝黑料", ""),
    ("lvmao", "绿帽出轨", ""),
    ("gcluanlun", "国产乱伦", ""),
    ("zhubo", "主播自拍", "460"),
    ("huwai", "户外露出", ""),
    ("fuliji", "福利姬", ""),
    ("zhongwen", "中文字幕", "462"),
    ("wuma", "无码破解", ""),
    ("renqi", "熟女人妻", ""),
    ("juru", "巨乳美乳", ""),
    ("luoli", "少女萝莉", ""),
    ("qiangjian", "强奸乱伦", ""),
    ("smtiaojiao", "SM调教", ""),
    ("vr", "VR视角", ""),
    ("juqing", "剧情演绎", ""),
    ("zhifu", "制服诱惑", ""),
    ("oumei", "欧美视频", ""),
    ("dongman", "成人动漫", ""),
    ("lunli", "三级伦理", ""),
    ("huanlian", "AI换脸", ""),
    ("jieshuo", "AV解说", ""),
    ("nvtong", "女同性恋", ""),
    ("fanhao", "番号视频", "453,462,463,464,465,466,468,469,489"),
    ("tese", "特色专区", "482,467,483,484,485,486,487,488,459"),
    ("dongtu", "动图专区", "492"),
]

# 资源站分类 (导航 source-* 栏目, 懒解析分类ID)
_SOURCE_CATS = [
    ("source-155", "155资源"),
    ("source-aosika", "奥斯卡资源"),
    ("source-baiwan", "百万资源"),
    ("source-cangku", "仓库资源"),
    ("source-caobi", "草比资源"),
    ("source-dadi", "大地资源"),
    ("source-didi", "滴滴资源"),
    ("source-fanhao", "番号资源"),
    ("source-fanqie", "番茄资源"),
    ("source-heiliao", "黑料资源"),
    ("source-jkun", "JKUN资源"),
    ("source-lajiao", "辣椒资源"),
    ("source-laosebi", "老色逼资源"),
    ("source-lebo", "乐播资源"),
    ("source-naixi", "奶昔资源"),
    ("source-senlin", "森林资源"),
    ("source-shayu", "鲨鱼资源"),
    ("source-siwa", "丝袜资源"),
    ("source-taohua", "桃花资源"),
    ("source-x", "X资源"),
    ("source-xiangjiao", "香蕉资源"),
    ("source-xibao", "细胞资源"),
    ("source-xing", "幸资源"),
    ("source-xingba", "杏吧资源"),
    ("source-yutu", "玉兔资源"),
]

# 筛选维度 (文件夹化): 排序 + 标签分组 (站内标签, 走全站搜索取片)
_SORT_VALUES = [("latest", "最新"), ("daily", "热门")]
_TAG_GROUPS = [
    ("role", "角色", [
        "探花", "学生", "人妻", "老师", "少妇", "阿姨", "学妹", "护士", "空姐", "校花",
        "姐姐", "女友", "主播", "技师", "足浴店", "妈妈", "闺蜜", "老婆", "同事", "处女",
        "母子", "兄妹", "父女", "熟女", "萝莉", "少女", "妹妹", "女上司", "按摩师", "女神",
        "秘书", "美容师", "后妈", "丈母娘", "儿媳", "女仆", "兔女郎", "外围", "楼凤", "绿茶",
        "厂妹", "模特", "嫩模", "保姆", "辅导员", "伴娘",
    ]),
    ("action", "行为", [
        "乱伦", "调教", "绿帽", "偷情", "勾引", "乳交", "内射", "颜射", "口爆", "双飞",
        "强推", "吞精", "出轨", "多p", "深喉", "自慰", "打飞机", "嫖娼", "失禁", "足交",
        "露出", "户外", "偷拍", "野战", "约炮", "面试", "潜规则", "强制", "按摩", "骑乘",
        "3p", "口交", "淫语", "凌辱", "跳蛋", "轮奸", "潮吹", "羞耻", "迷奸", "下药",
        "灌醉", "仙人跳", "绿奴", "字母圈", "冰火", "毒龙", "门事件", "裸贷", "磕炮", "连麦",
    ]),
    ("body", "身材", [
        "巨乳", "长腿", "美乳", "丰满", "大奶", "大屁股", "蜜桃臀", "娇小", "翘臀", "苗条",
        "白嫩", "微胖", "高挑", "粉嫩", "肥臀", "紧致", "平乳", "爆乳", "e奶", "美臀",
        "巨臀", "孕妇", "无毛", "一线天", "名器", "极品", "骨感", "水多", "紧逼", "黑木耳",
        "蝴蝶唇", "白虎", "反差",
    ]),
    ("cloth", "服饰", [
        "黑丝", "JK", "眼镜", "丝袜", "蕾丝", "女仆", "白丝", "双马尾", "肉丝", "高跟",
        "瑜伽裤", "短裙", "免脱", "兔女郎", "紧身裤", "包臀裙", "开档", "吊带袜", "丁字裤", "情趣内衣",
        "校服", "内裤", "紧身裙", "泳装", "迷你裙", "长靴", "制服", "旗袍", "运动服", "汉服",
        "厂服", "护士服", "空姐服", "吊带", "网袜", "渔网袜", "职业装", "睡衣", "肚兜",
    ]),
    ("scene", "场景", [
        "酒店", "浴室", "车载", "教室", "办公室", "厕所", "电梯", "公园", "电影院", "宿舍",
        "医院", "阳台", "公交车", "地铁", "更衣室", "出租屋", "宾馆", "民宿", "车震", "野外",
        "楼梯间", "KTV", "会所", "洗浴中心", "按摩店", "试衣间", "网吧", "厂房", "库房", "厨房",
    ]),
]


def _s(v):
    if v is None:
        return ""
    try:
        return str(v)
    except Exception:
        return ""


def _clean(s):
    s = _unescape(_s(s))
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _gunzip(raw):
    try:
        return gzip.decompress(raw)
    except Exception:
        pass
    try:
        from io import BytesIO
        return gzip.GzipFile(fileobj=BytesIO(raw)).read()
    except Exception:
        pass
    try:
        import StringIO
        return gzip.GzipFile(fileobj=StringIO.StringIO(raw)).read()
    except Exception:
        return raw


class Spider(BaseSpider):
    siteUrl = None
    _ua = None
    _opener = None
    _cj = None
    _catIdMap = None
    _catFieldMap = None
    options = None

    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self._ensure_state()

    def _ensure_state(self):
        # 壳子可能跳过 __init__/init, 状态属性懒初始化 (4k-av 教训)
        try:
            if not getattr(self, "siteUrl", None):
                self.siteUrl = "https://www.kuaigan47.top"
            if not getattr(self, "_ua", None):
                self._ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                            "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36")
            if getattr(self, "_catIdMap", None) is None:
                self._catIdMap = {}
                for slug, _name, cid in _MAIN_CATS:
                    if cid:
                        self._catIdMap[slug] = cid
            if getattr(self, "_catFieldMap", None) is None:
                self._catFieldMap = {}
            if getattr(self, "options", None) is None:
                self.options = {}
            if getattr(self, "_opener", None) is None:
                self._cj = _cookiejar.CookieJar()
                handlers = [_ureq.HTTPCookieProcessor(self._cj)]
                try:
                    ctx = None
                    if _ssl is not None:
                        try:
                            ctx = _ssl.create_default_context()
                            ctx.check_hostname = False
                            ctx.verify_mode = _ssl.CERT_NONE
                        except Exception:
                            ctx = None
                    if ctx is not None:
                        handlers.append(_ureq.HTTPSHandler(context=ctx))
                except Exception:
                    pass
                self._opener = _ureq.build_opener(*handlers)
        except Exception:
            pass

    def init(self, extend=""):
        self._ensure_state()
        try:
            if isinstance(extend, dict):
                self.options = extend
            elif extend:
                try:
                    self.options = json.loads(extend)
                except Exception:
                    self.options = {}
        except Exception:
            pass
        return True

    def getName(self):
        return "快感研究所"

    def isVideoFormat(self, url):
        try:
            if not url:
                return False
            low = _s(url).lower()
            if any(bad in low for bad in ("preview.mp4", "sample.mp4", "trailer.mp4",
                                          "top_banner", "55287.mp4", "native-ad", "stat.php")):
                return False
            return any(k in low for k in (".m3u8", ".mp4", "streamhls", "master.m3u8", ".flv", ".ts"))
        except Exception:
            return False

    def manualVideoCheck(self):
        return 0

    def destroy(self):
        try:
            self.options = {}
        except Exception:
            pass

    # ---------- 网络 ----------
    def _fetch(self, target_url, referer=""):
        empty = {"code": 0, "text": "", "err": "", "final_url": ""}
        try:
            self._ensure_state()
            if not target_url:
                return empty
            if target_url.startswith("//"):
                target_url = "https:" + target_url
            elif target_url.startswith("/"):
                target_url = self.siteUrl + target_url
            headers = {
                "User-Agent": self._ua,
                "Referer": referer if referer else (self.siteUrl + "/"),
                "Accept": "application/json, text/html, */*",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                "Accept-Encoding": "gzip, deflate",
                "Connection": "keep-alive",
            }
            last_err = ""
            for attempt in range(2):
                resp = None
                try:
                    req = _ureq.Request(target_url, headers=headers)
                    resp = self._opener.open(req, timeout=TIMEOUT)
                    try:
                        code = resp.getcode()
                    except Exception:
                        code = getattr(resp, "code", 200) or 200
                    try:
                        final_url = resp.geturl()
                    except Exception:
                        final_url = target_url
                    raw = resp.read()
                    enc = ""
                    try:
                        hdrs = resp.headers
                        enc = hdrs.get("Content-Encoding", "") if hdrs else ""
                    except Exception:
                        try:
                            enc = resp.info().get("Content-Encoding", "")
                        except Exception:
                            enc = ""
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
                        text = raw.decode("latin1", errors="ignore")
                    return {"code": code, "text": text, "err": "", "final_url": final_url}
                except _HTTPError as e:
                    last_err = "HTTP %s" % _s(getattr(e, "code", ""))
                    if getattr(e, "code", 0) in (451, 403, 429) and attempt == 0:
                        continue
                    err_raw = ""
                    try:
                        err_raw = e.read().decode("utf-8", errors="ignore")
                    except Exception:
                        pass
                    return {"code": getattr(e, "code", 0), "text": err_raw,
                            "err": _s(e), "final_url": target_url}
                except Exception as e:
                    last_err = _s(e)
                    if attempt == 0:
                        continue
                    return {"code": -1, "text": "", "err": last_err, "final_url": target_url}
                finally:
                    if resp is not None:
                        try:
                            resp.close()
                        except Exception:
                            pass
            return {"code": -1, "text": "", "err": last_err, "final_url": target_url}
        except Exception as e:
            return {"code": -1, "text": "", "err": _s(e), "final_url": target_url or ""}

    def _get_category_info(self, slug):
        # 返回 (分类ID, API field): 主分类 field=category_id, 资源站 field=source_category_ids
        try:
            self._ensure_state()
            if slug in self._catIdMap:
                return self._catIdMap[slug], self._catFieldMap.get(slug, "category_id")
            res = self._fetch("%s/category/%s/" % (self.siteUrl, slug))
            html = res.get("text", "")
            m = re.search(r'data-category-id=["\']([\d,]+)["\']', html)
            if m:
                cat_id = m.group(1).strip()
                fm = re.search(r'data-category-field=["\']([^"\']+)["\']', html)
                field = fm.group(1).strip() if fm else "category_id"
                self._catIdMap[slug] = cat_id
                self._catFieldMap[slug] = field
                return cat_id, field
        except Exception:
            pass
        return "", "category_id"

    def _get_category_id(self, slug):
        return self._get_category_info(slug)[0]

    def _abs(self, u):
        u = _s(u).strip()
        if not u:
            return ""
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return self.siteUrl + u
        return u

    def _card(self, item):
        cover = self._abs(item.get("cover_image_url", ""))
        clicks = 0
        try:
            clicks = int(item.get("total_clicks", 0) or 0)
        except Exception:
            clicks = 0
        remark = ""
        if clicks > 0:
            remark = "人气 %d" % clicks
        return {
            "vod_id": _s(item.get("url", "")),
            "vod_name": _clean(item.get("title", "")),
            "vod_pic": cover,
            "vod_remarks": remark,
            "style": dict(_BIG),
        }

    def _api_list(self, api_url, referer=""):
        # 拉一页 factory API, 返回 (cards, pagecount, total, limit)
        res = self._fetch(api_url, referer=referer)
        cards = []
        total = 0
        limit = PAGE_LIMIT
        try:
            data = json.loads(res.get("text", "") or "{}")
            if data.get("status") == "success":
                pagination = data.get("pagination", {}) or {}
                try:
                    total = int(pagination.get("totalHits", 0) or 0)
                except Exception:
                    total = 0
                try:
                    limit = int(pagination.get("limit", PAGE_LIMIT) or PAGE_LIMIT)
                except Exception:
                    limit = PAGE_LIMIT
                for item in data.get("data", []) or []:
                    try:
                        if item.get("content_type") and item.get("content_type") != "video":
                            continue
                        if not item.get("url") or not item.get("title"):
                            continue
                        cards.append(self._card(item))
                    except Exception:
                        continue
        except Exception:
            pass
        if limit <= 0:
            limit = PAGE_LIMIT
        pagecount = (total + limit - 1) // limit if total > 0 else 0
        return cards, pagecount, total, limit

    def _cat_api_url(self, cat_id, sort, page, field="category_id"):
        return "%s/factory/api/category.php?id=%s&field=%s&sort=%s&page=%d" % (
            self.siteUrl, _quote(cat_id, safe=","), _quote(field or "category_id"),
            _quote(sort or "latest"), page)

    def _search_api_url(self, keyword, page):
        return "%s/factory/api/search.php?q=%s&page=%d" % (
            self.siteUrl, _quote(keyword or ""), page)

    def _list_result(self, cards, page, pagecount, total, limit):
        if pagecount <= 0:
            pagecount = page + 1 if len(cards) >= limit else page
        return {
            "page": page,
            "pagecount": max(1, pagecount),
            "limit": limit,
            "total": total,
            "list": cards,
        }

    # ---------- 首页 ----------
    def homeContent(self, filter=None):
        try:
            self._ensure_state()
            classes = []
            for slug, name, _cid in _MAIN_CATS:
                classes.append({"type_name": name, "type_id": slug})
            for slug, name in _SOURCE_CATS:
                classes.append({"type_name": name, "type_id": slug})
            classes.append({"type_name": "筛选", "type_id": "flt"})
            result = {"class": classes, "list": []}
            try:
                result["list"] = self.homeVideoContent().get("list", [])
            except Exception:
                result["list"] = []
            return result
        except Exception:
            return {"class": [], "list": []}

    def homeVideoContent(self):
        try:
            self._ensure_state()
            cat_id = self._catIdMap.get("guochan", "")
            if not cat_id:
                return {"list": []}
            cards, _pc, _t, _l = self._api_list(
                self._cat_api_url(cat_id, "latest", 1),
                referer="%s/category/guochan/" % self.siteUrl)
            return {"list": cards}
        except Exception:
            return {"list": []}

    # ---------- 分类 / 筛选文件夹 ----------
    def _folder_card(self, tid, name):
        return {"vod_id": tid, "vod_name": name, "vod_pic": "", "vod_remarks": "", "vod_tag": "folder"}

    def _filter_folders(self, tid):
        # flt -> 维度文件夹; flt@dim -> 值文件夹
        if tid == "flt":
            out = [self._folder_card("flt@sort", "排序")]
            for key, name, _tags in _TAG_GROUPS:
                out.append(self._folder_card("flt@" + key, name))
            return out
        if tid == "flt@sort":
            return [self._folder_card("fltv@sort@" + v, n) for v, n in _SORT_VALUES]
        for key, _name, tags in _TAG_GROUPS:
            if tid == "flt@" + key:
                return [self._folder_card("fltv@tag@" + t, t) for t in tags]
        return []

    def categoryContent(self, tid, pg, filter=None, extend=None):
        try:
            self._ensure_state()
            tid = _s(tid).strip()
            try:
                page = int(pg)
            except Exception:
                page = 1
            if page < 1:
                page = 1

            # 筛选文件夹层级
            if tid == "flt" or tid.startswith("flt@"):
                folders = self._filter_folders(tid)
                return {"page": 1, "pagecount": 1, "limit": len(folders) or 20,
                        "total": len(folders), "list": folders}

            # 筛选值 -> 视频列表
            if tid.startswith("fltv@sort@"):
                sort = tid.split("@")[-1] or "latest"
                cat_id = self._catIdMap.get("guochan", "")
                if not cat_id:
                    return self._list_result([], page, page, 0, PAGE_LIMIT)
                cards, pc, total, limit = self._api_list(
                    self._cat_api_url(cat_id, sort, page),
                    referer="%s/category/guochan/" % self.siteUrl)
                return self._list_result(cards, page, pc, total, limit)
            if tid.startswith("fltv@tag@"):
                tag = tid[len("fltv@tag@"):]
                cards, pc, total, limit = self._api_list(
                    self._search_api_url(tag, page),
                    referer="%s/search.php?q=%s" % (self.siteUrl, _quote(tag)))
                return self._list_result(cards, page, pc, total, limit)

            # 普通分类
            slug = tid.strip("/")
            cat_id, cat_field = self._get_category_info(slug)
            if not cat_id:
                return {"page": page, "pagecount": page, "limit": PAGE_LIMIT, "total": 0, "list": []}
            cards, pc, total, limit = self._api_list(
                self._cat_api_url(cat_id, "latest", page, cat_field),
                referer="%s/category/%s/" % (self.siteUrl, slug))
            return self._list_result(cards, page, pc, total, limit)
        except Exception:
            return {"page": 1, "pagecount": 1, "limit": PAGE_LIMIT, "total": 0, "list": []}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        try:
            self._ensure_state()
            raw_id = ids[0] if isinstance(ids, (list, tuple)) else _s(ids)
            detail_url = _s(raw_id)
            if not detail_url.startswith("http"):
                detail_url = self.siteUrl + ("" if detail_url.startswith("/") else "/") + detail_url
            res = self._fetch(detail_url)
            page_html = res.get("text", "") or ""
            flat = page_html.replace("\\/", "/").replace("\\u002F", "/")

            t_m = re.search(r"<title>(.*?)</title>", page_html, re.I | re.S)
            title = _clean(t_m.group(1)) if t_m else ""
            for suf in (" - 快感研究所 91kuaigan - 中文成人综合站", " - 快感研究所"):
                if title.endswith(suf):
                    title = title[: -len(suf)].strip()
            if not title:
                title = "正片"

            pic = ""
            pm = re.search(r'property=["\']og:image["\'][^>]*content=["\']([^"\']+)["\']', page_html, re.I)
            if not pm:
                pm = re.search(r'content=["\']([^"\']+)["\'][^>]*property=["\']og:image["\']', page_html, re.I)
            if pm:
                pic = self._abs(pm.group(1))

            # 站内标签 (详情页 tag 链接 -> 搜索)
            tags = []
            for t in re.findall(r'href=["\']/search\.php\?q=[^"\']*["\'][^>]*class=["\']tag-color-\d+["\'][^>]*>([^<]+)</a>', page_html):
                t = _clean(t)
                if t and t not in tags:
                    tags.append(t)
            if not tags:
                km = re.search(r'name=["\']keywords["\'][^>]*content=["\']([^"\']+)["\']', page_html, re.I)
                if km:
                    for t in re.split(r"[,，]", km.group(1)):
                        t = _clean(t)
                        if t and t not in tags:
                            tags.append(t)

            desc = ""
            dm = re.search(r'name=["\']description["\'][^>]*content=["\']([^"\']*)["\']', page_html, re.I)
            if dm:
                desc = _clean(dm.group(1))
            content = desc
            if tags:
                links = []
                for tg in tags:
                    try:
                        target = json.dumps({"name": tg}, ensure_ascii=False)
                    except Exception:
                        target = '{"name":"%s"}' % tg
                    links.append("[a=cr:%s/]%s[/a]" % (target, tg))
                tag_line = " ".join(links)
                content = (tag_line + "\n\n" + desc).strip() if desc else tag_line

            play_url = ""
            m3u8_links = []
            for link in re.findall(r'https?://[^\s"\'\$<>]+\.m3u8[^\s"\'\$<>]*', flat):
                if "localhost" in link or "127.0.0.1" in link:
                    continue
                if link not in m3u8_links:
                    m3u8_links.append(link)
            if m3u8_links:
                play_url = "正片$%s" % m3u8_links[0]
            else:
                mp4_links = []
                for link in re.findall(r'https?://[^\s"\'<>]+\.mp4[^\s"\'<>]*', flat):
                    if "localhost" in link or "127.0.0.1" in link:
                        continue
                    if link not in mp4_links:
                        mp4_links.append(link)
                if mp4_links:
                    play_url = "正片$%s" % mp4_links[0]
                else:
                    iframe_m = re.search(r'<iframe[^>]+src=["\']([^"\']+)["\']', page_html, re.I)
                    if iframe_m:
                        cand = iframe_m.group(1).strip()
                        if cand.startswith("//"):
                            cand = "https:" + cand
                        elif not cand.startswith("http"):
                            cand = _urljoin(self.siteUrl + "/", cand)
                        play_url = "正片$%s" % cand
                    else:
                        play_url = "正片$%s" % detail_url

            return {
                "list": [{
                    "vod_id": _s(raw_id),
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_actor": "",
                    "vod_director": "",
                    "vod_remarks": "",
                    "vod_content": content,
                    "vod_play_from": "正片",
                    "vod_play_url": play_url,
                }]
            }
        except Exception:
            return {"list": []}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags=None):
        try:
            self._ensure_state()
            url = _s(id).strip()
            headers = {"User-Agent": self._ua, "Referer": self.siteUrl + "/"}
            return {
                "parse": 0 if self.isVideoFormat(url) else 1,
                "playUrl": "",
                "url": url,
                "header": headers,
            }
        except Exception:
            return {"parse": 1, "playUrl": "", "url": _s(id),
                    "header": {"User-Agent": "", "Referer": ""}}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=False, pg="1"):
        try:
            self._ensure_state()
            try:
                page = int(pg)
            except Exception:
                page = 1
            if page < 1:
                page = 1
            cards, pc, total, limit = self._api_list(
                self._search_api_url(_s(key), page),
                referer="%s/search.php?q=%s" % (self.siteUrl, _quote(_s(key))))
            return self._list_result(cards, page, pc, total, limit)
        except Exception:
            return {"page": 1, "pagecount": 1, "limit": PAGE_LIMIT, "total": 0, "list": []}

    def action(self, action):
        return {"msg": "ok"}

    def localProxy(self, param):
        return [404, "text/plain", ""]
