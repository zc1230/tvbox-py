#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import re
import json
import base64
import html as html_lib
import urllib.request
import urllib.parse
from urllib.parse import quote
import http.cookiejar
import gzip
import zlib
import ssl

try:
    from base.spider import Spider as SpiderBase
except ImportError:
    class SpiderBase(object):
        def getCache(self, key): return None
        def setCache(self, key, value): return "fail"
        def delCache(self, key): return "fail"


BRAND_NAME = "快感研究所"


def format_remarks(meta=""):
    clean_meta = re.sub(r"[\r\n\t]+", " ", str(meta or "")).strip()
    if clean_meta:
        return "%s | %s" % (BRAND_NAME, clean_meta)
    return BRAND_NAME


class Spider(SpiderBase):

    # ==================================================================
    # 【网站配置区（前置）】
    # ==================================================================
    SITE_NAME  = BRAND_NAME
    SITE_URL   = "https://www.kuaigan47.top"
    USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/128.0.0.0 Safari/537.36")

    CAT_ID_MAP = {
        "chuanmei": "454",
    }

    NON_CATEGORY_SLUGS = {"shuashipin"}

    def __init__(self):
        super(Spider, self).__init__()
        self.siteName = self.SITE_NAME
        self.siteUrl = self.SITE_URL
        self._ua = self.USER_AGENT
        self.options = {}
        self.catIdMap = dict(self.CAT_ID_MAP)

        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE

        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj),
            urllib.request.HTTPSHandler(context=self.ctx)
        )

    def init(self, extend=""):
        if isinstance(extend, dict):
            self.options = extend
        elif extend:
            try:
                self.options = json.loads(extend)
            except Exception:
                self.options = {}
        return True

    def getName(self):
        return self.SITE_NAME

    def isVideoFormat(self, url):
        if not url:
            return False
        low = url.lower()
        if any(bad in low for bad in (
            "preview.mp4", "sample.mp4", "trailer.mp4",
            "top_banner", "55287.mp4", "native-ad", "stat.php"
        )):
            return False
        return any(k in low for k in (".m3u8", ".mp4", "streamhls", "master.m3u8", ".flv", ".ts"))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        self.options = {}

    # ------------------------------------------------------------------
    # 网络请求
    # ------------------------------------------------------------------
    def _fetch(self, target_url, referer=""):
        if not target_url:
            return {"code": 0, "text": "", "bytes": b"", "err": "", "final_url": ""}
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
            "Connection": "keep-alive"
        }

        last_err = ""
        for attempt in range(2):
            try:
                req = urllib.request.Request(target_url, headers=headers)
                with self.opener.open(req, timeout=8) as resp:
                    code = resp.getcode()
                    final_url = resp.geturl()
                    raw = resp.read()
                    enc = getattr(resp, "headers", {}).get("Content-Encoding", "")
                    if raw.startswith(b"\x1f\x8b") or enc == "gzip":
                        raw = gzip.decompress(raw)
                    elif enc == "deflate":
                        try:
                            raw = zlib.decompress(raw)
                        except Exception:
                            raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    try:
                        text = raw.decode("utf-8")
                    except Exception:
                        text = raw.decode("latin1", errors="ignore")
                    return {"code": code, "text": text, "bytes": raw, "err": "", "final_url": final_url}
            except urllib.error.HTTPError as e:
                last_err = "HTTP %s" % e.code
                if e.code in (451, 403, 429) and attempt == 0:
                    continue
                err_raw = ""
                try:
                    err_raw = e.read().decode("utf-8", errors="ignore")
                except Exception:
                    pass
                return {"code": e.code, "text": err_raw, "bytes": b"", "err": str(e), "final_url": target_url}
            except Exception as e:
                last_err = str(e)
                if attempt == 0:
                    continue
                return {"code": -1, "text": "", "bytes": b"", "err": str(e), "final_url": target_url}

        return {"code": -1, "text": "", "bytes": b"", "err": last_err, "final_url": target_url}

    def _get_category_id(self, slug):
        if slug in self.catIdMap:
            return self.catIdMap[slug]
        if slug in self.NON_CATEGORY_SLUGS:
            urls = [self.siteUrl + "/" + slug + "/"]
        else:
            urls = [
                self.siteUrl + "/category/" + slug + "/",
                self.siteUrl + "/" + slug + "/",
            ]
        for cat_page_url in urls:
            try:
                res = self._fetch(cat_page_url)
                html_text = res.get("text", "")
                m = re.search(r'data-category-id=["\'](\d+)["\']', html_text)
                if m:
                    cat_id = m.group(1).strip()
                    self.catIdMap[slug] = cat_id
                    return cat_id
            except Exception:
                continue
        return ""

    def _build_filter_group(self, key_name, label_name, tags_list):
        opts = [{"n": "全部", "v": ""}]
        for t in tags_list:
            opts.append({"n": t, "v": t})
        return {
            "key": key_name,
            "name": label_name,
            "init": "",
            "value": opts
        }

    # ------------------------------------------------------------------
    # 首页
    # ------------------------------------------------------------------
    def homeContent(self, filter):
        classes = [
            # 国产视频
            {"type_name": "国产传媒", "type_id": "chuanmei"},
            {"type_name": "探花交友", "type_id": "tanhua"},
            {"type_name": "网曝黑料", "type_id": "heiliao"},
            {"type_name": "绿帽出轨", "type_id": "lvmao"},
            {"type_name": "国产乱伦", "type_id": "gcluanlun"},
            {"type_name": "主播自拍", "type_id": "zhubo"},
            {"type_name": "户外露出", "type_id": "huwai"},
            {"type_name": "福利姬", "type_id": "fuliji"},
            # 番号视频
            {"type_name": "中文字幕", "type_id": "zhongwen"},
            {"type_name": "无码破解", "type_id": "wuma"},
            {"type_name": "熟女人妻", "type_id": "renqi"},
            {"type_name": "巨乳美乳", "type_id": "juru"},
            {"type_name": "少女萝莉", "type_id": "luoli"},
            {"type_name": "强奸乱伦", "type_id": "qiangjian"},
            {"type_name": "SM调教", "type_id": "smtiaojiao"},
            {"type_name": "VR视角", "type_id": "vr"},
            # 特色专区
            {"type_name": "剧情演绎", "type_id": "juqing"},
            {"type_name": "制服诱惑", "type_id": "zhifu"},
            {"type_name": "欧美视频", "type_id": "oumei"},
            {"type_name": "成人动漫", "type_id": "dongman"},
            {"type_name": "三级伦理", "type_id": "lunli"},
            {"type_name": "AI换脸", "type_id": "huanlian"},
            {"type_name": "AV解说", "type_id": "jieshuo"},
            {"type_name": "女同性恋", "type_id": "nvtong"},
            # 资源库
            {"type_name": "AI短剧", "type_id": "ai-duanju"},
            {"type_name": "成人小说", "type_id": "xiaoshuo"},
            {"type_name": "刷视频", "type_id": "shuashipin"},
            {"type_name": "动图专区", "type_id": "dongtu"},
            {"type_name": "美图写真", "type_id": "meitu"},
            {"type_name": "成人漫画", "type_id": "manhua"},
            {"type_name": "番号磁力", "type_id": "cili"},
            {"type_name": "国产磁力", "type_id": "guochan-cili"},
            # 全网资源线路
            {"type_name": "奥斯卡资源", "type_id": "source-aosika"},
            {"type_name": "奶昔资源", "type_id": "source-naixi"},
            {"type_name": "森林资源", "type_id": "source-senlin"},
            {"type_name": "仓库资源", "type_id": "source-cangku"},
            {"type_name": "大地资源", "type_id": "source-dadi"},
            {"type_name": "幸资源", "type_id": "source-xing"},
            {"type_name": "番号资源", "type_id": "source-fanhao"},
            {"type_name": "香蕉资源", "type_id": "source-xiangjiao"},
            {"type_name": "乐播资源", "type_id": "source-lebo"},
            {"type_name": "X资源", "type_id": "source-x"},
            {"type_name": "杏吧资源", "type_id": "source-xingba"},
            {"type_name": "细胞资源", "type_id": "source-xibao"},
            {"type_name": "老色逼资源", "type_id": "source-laosebi"},
            {"type_name": "百万资源", "type_id": "source-baiwan"},
            {"type_name": "玉兔资源", "type_id": "source-yutu"},
            {"type_name": "JKUN资源", "type_id": "source-jkun"},
            {"type_name": "鲨鱼资源", "type_id": "source-shayu"},
            {"type_name": "滴滴资源", "type_id": "source-didi"},
            {"type_name": "辣椒资源", "type_id": "source-lajiao"},
            {"type_name": "桃花资源", "type_id": "source-taohua"},
            {"type_name": "155资源", "type_id": "source-155"},
            {"type_name": "草比资源", "type_id": "source-caobi"},
            {"type_name": "黑料资源", "type_id": "source-heiliao"},
            {"type_name": "番茄资源", "type_id": "source-fanqie"},
            {"type_name": "丝袜资源", "type_id": "source-siwa"},
        ]

        filters = {}
        if filter:
            hot_tags = [
                "乱伦国产", "内射高潮", "妹妹", "颜值主播", "训练", "内射",
                "母狗调教", "学生", "黑逼", "地雷", "白目", "自慰",
            ]
            role_tags = [
                "学生", "少妇", "熟女", "阿姨", "人妻", "护士", "空姐", "老师",
                "姐姐", "女友", "主播", "技师", "妈妈", "闺蜜", "老婆", "同事",
                "探花", "学妹", "足浴店", "按摩师", "女神", "秘书", "兔女郎",
                "外围", "楼凤", "绿茶", "厂妹", "模特", "嫩模", "保姆",
                "母子", "兄妹", "父女", "女上司", "丈母娘", "儿媳", "女仆",
            ]
            action_tags = [
                "乳交", "内射", "颜射", "口爆", "双飞", "强推", "吞精", "出轨",
                "多p", "深喉", "自慰", "打飞机", "嫖娼", "失禁", "足交", "露出",
                "乱伦", "调教", "绿帽", "偷情", "勾引", "户外", "偷拍", "野战",
                "约炮", "面试", "潜规则", "强制", "按摩", "骑乘", "3p", "口交",
                "淫语", "凌辱", "跳蛋", "轮奸", "潮吹", "羞耻", "迷奸", "下药",
                "灌醉", "仙人跳", "绿奴", "字母圈", "冰火", "毒龙",
            ]
            body_tags = [
                "丰满", "长腿", "大屁股", "蜜桃臀", "娇小", "翘臀", "苗条",
                "肥臀", "微胖", "美腿", "高挑", "e奶",
                "巨乳", "美乳", "大奶", "白嫩", "粉嫩", "紧致", "爆乳",
                "美臀", "巨臀", "孕妇", "无毛", "一线天", "名器", "极品",
                "骨感", "水多", "黑木耳", "蝴蝶唇", "白虎", "反差",
            ]
            cloth_tags = [
                "黑丝", "JK", "眼镜", "丝袜", "蕾丝", "女仆", "白丝", "双马尾",
                "肉丝", "高跟", "瑜伽裤", "短裙", "兔女郎", "紧身裤", "包臀裙", "开档",
                "免脱", "吊带袜", "丁字裤", "情趣内衣", "校服", "内裤", "紧身裙",
                "泳装", "迷你裙", "长靴", "制服", "旗袍", "运动服", "汉服",
                "厂服", "护士服", "空姐服", "吊带", "网袜", "渔网袜", "职业装",
                "睡衣", "肚兜",
            ]
            scene_tags = [
                "酒店", "浴室", "车载", "教室", "办公室", "厕所", "电梯", "公园",
                "电影院", "宿舍", "医院", "阳台", "公交车", "地铁", "更衣室",
                "出租屋", "宾馆", "民宿", "车震", "野外", "楼梯间", "KTV",
                "会所", "洗浴中心", "按摩店", "试衣间", "网吧", "厂房", "库房", "厨房",
            ]

            filter_template = [
                {
                    "key": "sort",
                    "name": "排序",
                    "init": "latest",
                    "value": [{"n": "最新", "v": "latest"}, {"n": "热门", "v": "daily"}]
                },
                self._build_filter_group("hot", "站点热搜", hot_tags),
                self._build_filter_group("role", "角色", role_tags),
                self._build_filter_group("action", "行为", action_tags),
                self._build_filter_group("body", "身材", body_tags),
                self._build_filter_group("cloth", "服饰", cloth_tags),
                self._build_filter_group("scene", "场景", scene_tags),
            ]

            for c in classes:
                filters[c["type_id"]] = filter_template

        result = {"class": classes}
        if filter:
            result["filters"] = filters
        return result

    def homeVideoContent(self):
        """首页：标签推荐卡片（精选主题 + 独家推荐）+ 热门排行榜"""
        try:
            res = self._fetch(self.siteUrl + "/")
            html_text = res.get("text", "") or ""
            if not html_text:
                return {"list": []}

            tag_items = self._parse_home_tags(html_text)
            ranking_items = self._parse_ranking(html_text)
            items = tag_items + ranking_items

            print('[首页] 标签推荐 %d 个 + 热门排行 %d 条' % (len(tag_items), len(ranking_items)))
            return {"list": items}
        except Exception as e:
            print('[首页] 抓取失败: %s' % e)
            return {"list": []}

    def _parse_home_tags(self, html_text):
        """解析首页 精选主题 .topic-item + 独家推荐 .gallery-item 为文件夹卡片"""
        items = []
        seen_q = set()

        for cls in ("topic-item", "gallery-item"):
            # 匹配 <a class="xxx" ...>...</a>，class 可能在 href 前后
            for m in re.finditer(
                r'<a\b[^>]*\bclass=["\'][^"\']*\b' + cls + r'\b[^"\']*["\'][^>]*>([\s\S]*?)</a>',
                html_text, re.I
            ):
                block_inner = m.group(1) or ""
                # 从整段 <a> 里找 href（class 可能在 href 后）
                whole = m.group(0) or ""
                href_m = re.search(r'\bhref=["\']([^"\']+)["\']', whole)
                if not href_m:
                    continue
                href = href_m.group(1)
                q_m = re.search(r'[?&]q=([^"\'&]+)', href)
                if not q_m:
                    continue
                q_raw = q_m.group(1)
                try:
                    q_text = urllib.parse.unquote(q_raw)
                except Exception:
                    q_text = q_raw
                if not q_text or q_text in seen_q:
                    continue

                # 图片
                pic = ""
                for attr in ("data-smart-src", "data-src", "data-original", "src"):
                    pm = re.search(r'<img\b[^>]*\b' + attr + r'=["\']([^"\']+)', block_inner, re.I)
                    if not pm:
                        continue
                    cand = pm.group(1).strip()
                    if cand and not cand.startswith("data:") and "jiazai.gif" not in cand:
                        pic = cand
                        break
                if pic:
                    if pic.startswith("//"):
                        pic = "https:" + pic
                    elif pic.startswith("/"):
                        pic = self.siteUrl + pic

                # 标题：<span> 优先，其次 alt
                title = ""
                tm = re.search(r'<span[^>]*>([^<]+)</span>', block_inner)
                if tm:
                    title = html_lib.unescape(tm.group(1).strip())
                if not title:
                    am = re.search(r'\balt=["\']([^"\']+)["\']', block_inner)
                    if am:
                        title = html_lib.unescape(am.group(1).strip())
                if not title:
                    title = q_text

                seen_q.add(q_text)
                group_name = "精选主题" if cls == "topic-item" else "独家推荐"
                items.append({
                    "vod_id": "folder$hot:" + q_text,
                    "vod_name": "# " + title,
                    "vod_pic": pic,
                    "vod_remarks": "标签·" + group_name,
                    "vod_tag": "folder",
                    "style": {"type": "rect", "ratio": 1.78},
                })

        return items

    def _parse_ranking(self, html_text):
        """解析首页热门排行榜的所有 .ranking-item（涵盖两个 tab）"""
        items = []
        seen = set()

        for m in re.finditer(
            r'<div[^>]+class=["\'][^"\']*\branking-item\b[^"\']*["\'][^>]*>'
            r'[\s\S]*?<a[^>]+href=["\']([^"\']+)["\'][^>]*>([\s\S]*?)</a>',
            html_text, re.I
        ):
            href = (m.group(1) or "").strip()
            inner = m.group(2) or ""
            if not href:
                continue
            vid = urllib.parse.urljoin(self.siteUrl, href)
            if vid in seen:
                continue

            title_m = re.search(
                r'<h3[^>]+class=["\'][^"\']*ranking-item-title[^"\']*["\'][^>]*>([\s\S]*?)</h3>',
                inner, re.I
            )
            if not title_m:
                title_m = re.search(r'<h3[^>]*>([\s\S]*?)</h3>', inner, re.I)
            if not title_m:
                continue
            title = html_lib.unescape(re.sub(r'<[^>]+>', '', title_m.group(1)).strip())
            if not title:
                continue

            pic = ""
            for attr in ("data-smart-src", "data-src", "data-original", "src"):
                pm = re.search(r'<img\b[^>]*\b' + attr + r'=["\']([^"\']+)', inner, re.I)
                if not pm:
                    continue
                cand = pm.group(1).strip()
                if not cand or cand.startswith("data:") or "jiazai.gif" in cand:
                    continue
                pic = cand
                break
            if pic:
                if pic.startswith("//"):
                    pic = "https:" + pic
                elif pic.startswith("/"):
                    pic = self.siteUrl + pic

            seen.add(vid)
            items.append({
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": format_remarks("热门排行"),
                "style": {"type": "rect", "ratio": 1.78},
            })

        return items

    # ------------------------------------------------------------------
    # 分类列表（识别 folder$hot: 标签入口 + hot 筛选 + 正常分类）
    # ------------------------------------------------------------------
    def categoryContent(self, tid, pg, filter, extend):
        del filter
        slug = str(tid).strip("/")
        page = 1
        try:
            page = int(pg)
        except Exception:
            page = 1

        # 首页标签推荐卡片：folder$hot:关键词
        if slug.startswith("folder$hot:"):
            hot_word = slug[len("folder$hot:"):]
            result = self.searchContent(hot_word, False, str(page))
            if result.get("list"):
                for c in result["list"]:
                    base = c.get("vod_remarks") or BRAND_NAME
                    c["vod_remarks"] = "标签·%s | %s" % (hot_word, base)
            return result

        ext = extend or {}

        # 分类筛选器里的"站点热搜"
        hot = str(ext.get("hot") or "").strip()
        if hot:
            result = self.searchContent(hot, False, str(page))
            if result.get("list"):
                for c in result["list"]:
                    base = c.get("vod_remarks") or BRAND_NAME
                    c["vod_remarks"] = "热搜·%s | %s" % (hot, base)
            return result

        sort = ext.get("sort", "latest")
        if not sort:
            sort = "latest"

        active_tags = []
        for tag_key in ("role", "action", "body", "cloth", "scene"):
            v = ext.get(tag_key, "").strip()
            if v:
                active_tags.append(v)

        cat_id = self._get_category_id(slug)
        if not cat_id:
            return {"page": page, "pagecount": page, "limit": 20, "total": 0, "list": []}

        api_url = "%s/factory/api/category.php?id=%s&field=category_id&sort=%s&page=%s" % (
            self.siteUrl, cat_id, quote(sort), page
        )
        for t in active_tags:
            api_url += "&tags[]=" + quote(t)

        if slug in self.NON_CATEGORY_SLUGS:
            referer = "%s/%s/" % (self.siteUrl, slug)
        else:
            referer = "%s/category/%s/" % (self.siteUrl, slug)

        res = self._fetch(api_url, referer=referer)

        cards = []
        pagecount = page
        total = 0

        try:
            data_json = json.loads(res.get("text", ""))
            if data_json.get("status") == "success":
                raw_list = data_json.get("data", [])
                pagination = data_json.get("pagination", {})
                total = int(pagination.get("totalHits", 0))
                limit = int(pagination.get("limit", 20))
                pagecount = (total + limit - 1) // limit if limit > 0 else 1

                for item in raw_list:
                    raw_url = item.get("url", "")
                    title = item.get("title", "")
                    cover = item.get("cover_image_url", "")
                    if cover and cover.startswith("//"):
                        cover = "https:" + cover
                    elif cover and cover.startswith("/"):
                        cover = self.siteUrl + cover

                    cards.append({
                        "vod_id": raw_url,
                        "vod_name": html_lib.unescape(title),
                        "vod_pic": cover,
                        "vod_remarks": format_remarks("正片"),
                        "style": {"type": "rect", "ratio": 1.78}
                    })
        except Exception:
            pass

        return {
            "page": page,
            "pagecount": max(1, pagecount),
            "limit": 20,
            "total": total,
            "list": cards
        }

    # ------------------------------------------------------------------
    # 详情页
    # ------------------------------------------------------------------
    def detailContent(self, ids):
        raw_id = ids[0] if isinstance(ids, (list, tuple)) else str(ids)
        detail_url = raw_id
        if not detail_url.startswith("http"):
            detail_url = self.siteUrl + ("" if detail_url.startswith("/") else "/") + detail_url

        res = self._fetch(detail_url)
        detail_html = res.get("text", "")

        t_m = re.search(r"<title>(.*?)</title>", detail_html, re.I | re.S)
        title = t_m.group(1).strip() if t_m else "超清正片"
        if (" - " + self.siteName) in title:
            title = title.replace(" - " + self.siteName, "").strip()
        title = html_lib.unescape(title).strip() or "超清正片"

        pic = ""
        og_img = re.search(
            r'<meta\s+(?:property|name)=["\']og:image["\']\s+content=["\']([^"\']+)',
            detail_html, re.I
        )
        if og_img:
            pic = og_img.group(1).strip()
            if pic.startswith("//"):
                pic = "https:" + pic
            elif pic.startswith("/"):
                pic = self.siteUrl + pic
        if not pic:
            img_m = re.search(
                r'<img[^>]+src=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']',
                detail_html, re.I
            )
            if img_m:
                pic = img_m.group(1).strip()
                if pic.startswith("//"):
                    pic = "https:" + pic
                elif pic.startswith("/"):
                    pic = self.siteUrl + pic

        type_name = ""
        kw_m = re.search(
            r'<meta\s+name=["\']keywords["\']\s+content=["\']([^"\']*)["\']',
            detail_html, re.I
        )
        if kw_m:
            kw_text = html_lib.unescape(kw_m.group(1)).strip()
            if kw_text:
                type_name = re.split(r"[,，]", kw_text)[0].strip()

        desc = ""
        desc_m = re.search(
            r'<meta\s+(?:property|name)=["\'](?:og:description|description)["\']\s+content=["\']([^"\']*)["\']',
            detail_html, re.I
        )
        if desc_m:
            desc = html_lib.unescape(desc_m.group(1)).strip()

        if not desc or len(desc) < 8:
            ld_m = re.search(
                r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
                detail_html, re.I | re.S
            )
            if ld_m:
                try:
                    ld = json.loads(ld_m.group(1))
                    if isinstance(ld, dict):
                        cand = str(ld.get("description") or ld.get("name") or "").strip()
                        if cand and len(cand) >= 8:
                            desc = cand
                except Exception:
                    pass

        if not desc or len(desc) < 8:
            if kw_m:
                kw_text = html_lib.unescape(kw_m.group(1)).strip()
                if kw_text:
                    desc = "标签: " + re.sub(r"[,，]+", " / ", kw_text)

        area = ""
        for a in ("日本", "韩国", "中国", "台湾", "香港", "欧美", "国产"):
            if a in detail_html:
                area = a if a != "国产" else "中国"
                break

        content_parts = []
        if type_name:
            content_parts.append("分类: " + type_name)
        if area:
            content_parts.append("地区: " + area)
        if desc and desc != title:
            content_parts.append(desc)
        if not content_parts:
            content_parts.append(title)
        vod_content = " | ".join(content_parts) if content_parts else "暂无简介"

        m3u8_links = re.findall(
            r'https?://(?:(?!localhost|127\.0\.0\.1)[^\s"\'\$<>])+\.m3u8[^\s"\'\$<>]*',
            detail_html
        )
        mp4_links = re.findall(
            r'https?://(?:(?!localhost|127\.0\.0\.1)[^\s"\'<>])+\.mp4[^\s"\'<>]*',
            detail_html
        )

        play_url = ""
        if m3u8_links:
            real_m3u8 = m3u8_links[0].replace("\\u002F", "/").replace("\\/", "/")
            if ".m3u8" not in real_m3u8.lower():
                sep = "&" if "?" in real_m3u8 else "?"
                real_m3u8 = real_m3u8 + sep + "format=.m3u8"
            play_url = "超清正片$%s" % real_m3u8
        elif mp4_links:
            play_url = "超清正片$%s" % mp4_links[0]
        else:
            iframe_m = re.search(r'<iframe[^>]+src=["\']([^"\']+)["\']', detail_html, re.I)
            if iframe_m:
                cand = iframe_m.group(1).strip()
                if cand.startswith("//"):
                    cand = "https:" + cand
                elif not cand.startswith("http"):
                    cand = urllib.parse.urljoin(self.siteUrl, cand)
                play_url = "解析播放$%s" % cand
            else:
                play_url = "直链直出$%s" % detail_url

        return {
            "list": [{
                "vod_id": raw_id,
                "vod_name": title,
                "vod_pic": pic,
                "vod_type_name": type_name,
                "vod_year": "",
                "vod_area": area,
                "vod_actor": "",
                "vod_director": "",
                "vod_remarks": format_remarks("正片"),
                "vod_content": vod_content,
                "vod_play_from": self.siteName,
                "vod_play_url": play_url
            }]
        }

    # ------------------------------------------------------------------
    # 播放器
    # ------------------------------------------------------------------
    def playerContent(self, flag, id, vipFlags):
        url = str(id).strip()
        headers = {
            "User-Agent": self._ua,
            "Referer": self.siteUrl + "/"
        }
        return {
            "parse": 0 if (".m3u8" in url or ".mp4" in url) else 1,
            "playUrl": "",
            "url": url,
            "header": headers
        }

    # ------------------------------------------------------------------
    # 搜索
    # ------------------------------------------------------------------
    @staticmethod
    def _to_int(v, default=0):
        try:
            return int(v)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _type_text(label=""):
        low = str(label or "").lower()
        if "domestic_magnet" in low or "domestic" in low:
            return "国产磁力"
        if "magnet" in low:
            return "番号磁力"
        if "video" in low:
            return "视频"
        if "novel" in low:
            return "小说"
        if "gallery" in low or "image" in low or "photo" in low:
            return "写真漫画"
        return ""

    def searchContent(self, key, quick, pg="1"):
        page = max(1, self._to_int(pg, 1))
        kw = str(key or "").strip()
        empty = {"page": page, "pagecount": 1, "limit": 12, "total": 0, "list": []}
        if not kw:
            return empty

        q = quote(kw)
        ext = self.options if isinstance(self.options, dict) else {}
        search_type = str(ext.get("search_type") or "all")
        search_sort = str(ext.get("search_sort") or "latest")
        if search_type not in ("all", "video", "magnet", "domestic_magnet", "novel", "gallery"):
            search_type = "all"
        if search_sort not in ("latest", "daily"):
            search_sort = "latest"

        api_url = (
            "%s/factory/api/search.php?q=%s&type=%s&sort=%s&page=%d"
            % (self.siteUrl, q, quote(search_type), quote(search_sort), page)
        )
        referer = (
            "%s/search.php?q=%s&type=%s&sort=%s&page=%d"
            % (self.siteUrl, q, search_type, search_sort, page)
        )

        try:
            api_res = self._fetch(api_url, referer=referer)
            data_json = json.loads(api_res.get("text", "") or "{}")
        except Exception:
            return empty

        if not isinstance(data_json, dict) or data_json.get("status") != "success":
            return empty

        raw_list = data_json.get("data") or []
        if not isinstance(raw_list, list):
            raw_list = []

        pagination = data_json.get("pagination") or {}
        total = self._to_int(pagination.get("totalHits"), 0)
        limit = self._to_int(pagination.get("limit"), 12) or 12

        cards = []
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            raw_url = item.get("url", "")
            title = html_lib.unescape(item.get("title", "") or "")
            if not raw_url or not title:
                continue

            if raw_url.startswith("//"):
                raw_url = "https:" + raw_url
            elif raw_url.startswith("/"):
                raw_url = self.siteUrl + raw_url

            cover = item.get("cover_image_url", "") or ""
            if cover.startswith("//"):
                cover = "https:" + cover
            elif cover.startswith("/"):
                cover = self.siteUrl + cover

            content_type = str(item.get("content_type") or "").lower()
            category = item.get("category") or self._type_text(content_type) or "内容"

            cards.append({
                "vod_id": raw_url,
                "vod_name": title,
                "vod_pic": cover,
                "vod_remarks": format_remarks(str(category)),
                "style": {"type": "rect", "ratio": 1.78},
            })

        if not cards:
            pagecount = max(1, (total + limit - 1) // limit) if total > 0 else page
            return {"page": page, "pagecount": pagecount,
                    "limit": limit, "total": total, "list": []}

        if total > 0 and limit > 0:
            pagecount = (total + limit - 1) // limit
        else:
            pagecount = page + 1 if len(cards) >= limit else page

        return {
            "page": page,
            "pagecount": max(1, pagecount),
            "limit": limit,
            "total": total or len(cards),
            "list": cards,
        }

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self):
        return ""

    def localProxy(self, params):
        return [404, "text/plain; charset=utf-8", "Proxy not configured"]