# coding=utf-8
# !/python
import sys
import json
import re
import time
import base64
import threading
from collections import OrderedDict
from urllib.parse import unquote, quote, urljoin, urlparse

import requests
from base.spider import Spider

sys.path.append("..")

# ---------- 站点配置 ----------
xurl = "https://bkpk82.baokuanpk.cc"
api_url = xurl + "/api.php/provide/vod/"

headerx = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    'Connection': 'keep-alive'
}

# ---------- 广告关键词（用于 m3u8 清洗） ----------
AD_KEYWORDS = [
    "新葡京", "澳门新葡京", "新葡京娱乐城", "新葡京娱乐场",
    "澳门赌场", "澳门威尼斯人", "永利皇宫", "美高梅", "金沙娱乐场",
    "金沙赌场", "葡京娱乐场", "葡京赌场", "新濠天地", "新濠影汇",
    "银河娱乐", "星际娱乐", "英皇娱乐", "永利澳门", "美高梅中国",
    "老虎机", "pg电子", "cq9", "cq9电子", "跳高高", "麻将胡了",
    "赏金女王", "寻宝黄金城", "水果机", "糖果派对",
    "棋牌", "开元棋牌", "真人视讯", "百家乐", "体育下注",
    "外围投注", "足彩", "滚球", "六合彩", "时时彩",
    "赌场", "casino", "娱乐城", "博彩", "彩票", "投注",
    "充值送", "首存", "返水", "vip通道", "快速提现",
    "注册即送", "高赔率", "资金安全", "百万提款",
    "澳门威尼斯", "澳门金沙", "澳门银河", "永利娱乐",
]

# 预编译广告关键词正则（一次扫描，替代 100+ 次子串查找）
_RE_ADKW = re.compile('|'.join(re.escape(k) for k in AD_KEYWORDS), re.I)
_AD_PATHS = (
    'ad', 'ads', 'advert', 'sponsor', 'preroll',
    '/gg/', '_gg', 'gg_', '/adv/', '/ad/', '/ads/',
    'banner', 'promo',
)

# ---------- 热门搜索标签 ----------
HOT_TAGS = [
    "网袜", "导师", "纤细", "美腿", "清纯", "小姐", "菊花", "爆菊",
    "求饶", "短裙", "浴场", "迷晕", "嫖妓", "旅馆", "正妹", "紧身",
    "白皙", "老婆", "中出", "女模", "按摩", "阴道", "淫荡", "手机",
    "开档", "拍摄", "海滩", "沙滩", "奴隶", "惩罚", "精液", "午睡",
    "嫂子", "上位", "秘书", "上班", "强迫", "男友", "甜蜜", "温柔",
    "暴力", "撕烂", "日逼", "女星", "卖淫", "夜班", "尾随", "色狼",
    "痴汉", "偶遇", "巨乳", "调教", "萝莉", "自慰", "妈妈", "母子",
    "黑人", "强奸", "熟女", "偷拍", "人妖", "迷奸", "足交", "伪娘",
    "女儿", "幼女", "黑丝", "内射", "破处", "丝袜", "抖音", "国产",
    "绳子", "美臀", "哥哥", "禽兽", "灌倒", "做客", "狗链", "主妇",
    "美鲍", "偷约", "技师", "美人", "处女", "清秀", "新娘", "跳蛋",
    "诱奸", "学生", "日本", "空姐", "丝足",
]

# ---------- 性能参数 ----------
T_MAIN = 8           # 主请求超时
T_PROBE = 3          # API 探测超时
T_PIC = 8            # 图片超时
T_PLAY = 6           # 播放页超时
T_M3U8 = 6           # m3u8 超时
API_TTL = 120        # API 状态缓存秒数
CACHE_TTL_HOME = 300
CACHE_TTL_CAT = 300
CACHE_TTL_DETAIL = 600
CACHE_TTL_SEARCH = 180
CACHE_TTL_PLAYURL = 300   # 播放地址缓存
CACHE_TTL_M3U8 = 120      # 清洗后 m3u8 缓存
PIC_CACHE_MAX = 200
PIC_VIA_PROXY = True

# ---------- 预编译正则 ----------
_RE_CARD = re.compile(
    r'<div[^>]*class=["\'][^"\']*vod[^"\']*["\'][^>]*>.*?'
    r'<div[^>]*class=["\'][^"\']*vod-img[^"\']*["\'][^>]*>.*?'
    r'<a[^>]*href=["\']([^"\']+)["\'][^>]*>.*?'
    r'<img[^>]*data-original=["\']([^"\']+)["\'][^>]*>.*?'
    r'</a>.*?'
    r'<div[^>]*class=["\'][^"\']*vod-txt[^"\']*["\'][^>]*>.*?'
    r'<a[^>]*>(.*?)</a>.*?'
    r'</div>.*?</div>',
    re.S | re.I
)
_RE_HREF = re.compile(
    r'<a[^>]*href=["\']([^"\']*(?:/detail/id/)[^"\']*)["\'][^>]*>(.*?)</a>',
    re.S | re.I
)
_RE_IMG_LAZY = re.compile(r'data-original=["\']([^"\']+)["\']', re.I)
_RE_TAG = re.compile(r'<[^>]+>')


class Spider(Spider):
    def getName(self):
        return "爆款片库"

    def init(self, extend):
        self.host = xurl
        self.session = requests.Session()
        self.session.headers.update(headerx)
        try:
            adapter = requests.adapters.HTTPAdapter(
                pool_connections=10, pool_maxsize=20,
                max_retries=0, pool_block=False
            )
            self.session.mount("http://", adapter)
            self.session.mount("https://", adapter)
        except Exception:
            pass

        self.use_api = None
        self._api_checked_at = 0.0

        self._cache = {}
        self._cache_lock = threading.Lock()

        self._pic_cache = OrderedDict()
        self._pic_lock = threading.Lock()

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    # ========== 懒检测 API ==========
    def _ensure_api(self):
        now = time.time()
        if self.use_api is not None and now - self._api_checked_at < API_TTL:
            return self.use_api
        self._api_checked_at = now
        try:
            test_url = api_url + "?ac=list&t=1&pg=1"
            res = self.session.get(test_url, timeout=T_PROBE)
            if res.status_code == 200:
                data = res.json()
                if data.get('code') == 1 and data.get('list'):
                    self.use_api = True
                    return True
        except Exception:
            pass
        self.use_api = False
        return False

    def _check_api_available(self):
        self._ensure_api()

    # ========== 通用缓存 ==========
    def _cache_get(self, key, ttl):
        with self._cache_lock:
            item = self._cache.get(key)
            if item and time.time() - item[0] < ttl:
                return item[1]
        return None

    def _cache_set(self, key, data):
        with self._cache_lock:
            self._cache[key] = (time.time(), data)
            if len(self._cache) > 300:
                now = time.time()
                old = [k for k, (t, _) in self._cache.items() if now - t > 900]
                for k in old:
                    self._cache.pop(k, None)

    # ========== URL 快路径 ==========
    @staticmethod
    def _fast_join(prep, uri):
        """基于预解析 base (scheme, netloc, dirpath) 的快速 urljoin。"""
        if not uri:
            return ''
        if uri.startswith('http://') or uri.startswith('https://'):
            return uri
        if uri.startswith('//'):
            return prep[0] + ':' + uri
        if uri.startswith('/'):
            return prep[0] + '://' + prep[1] + uri
        if '..' in uri:
            return urljoin(prep[0] + '://' + prep[1] + prep[2], uri)
        return prep[0] + '://' + prep[1] + prep[2] + uri

    @staticmethod
    def _fast_key(full, prep):
        """基于完整 URL 快速提取 (host, 目录) 作为分片主路径 key。"""
        if not full:
            return (prep[1], prep[2].lower())
        prefix = prep[0] + '://' + prep[1]
        if full.startswith(prefix):
            host = prep[1]
            path = full[len(prefix):]
        else:
            try:
                p = urlparse(full)
                host = p.netloc.lower()
                path = p.path
            except Exception:
                host = prep[1]
                path = full
        d = path.rsplit('/', 1)[0] + '/'
        return (host, d.lower())

    # ========== 图片代理 URL ==========
    def _proxy_base(self):
        try:
            if hasattr(self, 'getProxyUrl'):
                return self.getProxyUrl()
        except Exception:
            pass
        return "http://127.0.0.1:9978/proxy?do=py"

    def _pic_url(self, url):
        if not url:
            return ""
        if url.startswith("//"):
            url = "https:" + url
        elif not url.startswith("http"):
            url = urljoin(xurl, url)
        if not PIC_VIA_PROXY:
            return url
        base = self._proxy_base()
        if not base:
            return url
        sep = '&' if '?' in base else '?'
        return "%s%stype=pic&url=%s" % (base, sep, quote(url, safe=''))

    def _proxy_pic(self, params):
        url = params.get('url', '')
        if not url:
            return [404, "text/plain", b"", ""]
        url = unquote(url)

        with self._pic_lock:
            if url in self._pic_cache:
                self._pic_cache.move_to_end(url)
                ctype, data = self._pic_cache[url]
                return [200, ctype, data, ""]

        try:
            headers = {
                "User-Agent": headerx['User-Agent'],
                "Referer": xurl + '/',
            }
            res = self.session.get(url, headers=headers, timeout=T_PIC)
            if res.status_code == 200 and res.content:
                ctype = res.headers.get('Content-Type', 'image/jpeg')
                data = res.content
                with self._pic_lock:
                    self._pic_cache[url] = (ctype, data)
                    self._pic_cache.move_to_end(url)
                    while len(self._pic_cache) > PIC_CACHE_MAX:
                        self._pic_cache.popitem(last=False)
                return [200, ctype, data, ""]
        except Exception:
            pass
        return [404, "text/plain", b"", ""]

    # ========== 首页视频 ==========
    def homeVideoContent(self):
        ck = "home_video"
        hit = self._cache_get(ck, CACHE_TTL_HOME)
        if hit is not None:
            return hit
        if self._ensure_api():
            result = self._api_home_video()
        else:
            result = self._html_home_video()
        self._cache_set(ck, result)
        return result

    def _api_home_video(self):
        videos = []
        try:
            res = self.session.get(api_url + "?ac=list&pg=1", timeout=T_MAIN)
            data = res.json()
            if data.get('code') == 1:
                for item in data.get('list', [])[:30]:
                    videos.append({
                        "vod_id": str(item.get('vod_id', '')),
                        "vod_name": item.get('vod_name', ''),
                        "vod_pic": self._pic_url(item.get('vod_pic', '')),
                        "vod_remarks": item.get('vod_remarks', '')
                    })
        except Exception as e:
            print(f"[_api_home] API错误: {e}")
        return {'list': videos}

    def _html_home_video(self):
        videos = []
        try:
            res = self.session.get(xurl + '/bb/', headers=headerx, timeout=T_MAIN)
            res.encoding = "utf-8"
            html = res.text
            if len(html) < 500:
                return {'list': []}
            videos = self._extract_videos_from_html(html)
        except Exception as e:
            print(f"[_html_home] HTML错误: {e}")
        return {'list': videos[:30]}

    # ========== 通用视频卡片提取器 ==========
    def _extract_videos_from_html(self, html):
        videos = []
        if not html or len(html) < 500:
            return videos

        matches = _RE_CARD.findall(html)
        for href, img, title in matches:
            title = _RE_TAG.sub('', title).strip()
            if not title or len(title) < 2:
                continue
            if img.startswith('//'):
                img = 'http:' + img
            elif not img.startswith('http'):
                img = urljoin(xurl, img)
            pic = self._pic_url(img)
            if not any(v['vod_id'] == href for v in videos):
                videos.append({
                    "vod_id": href,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": ""
                })

        if not videos:
            for link in _RE_HREF.finditer(html):
                href = link.group(1)
                inner = link.group(2)
                start = max(link.start() - 1000, 0)
                end = min(link.end() + 1000, len(html))
                context = html[start:end]
                img_match = _RE_IMG_LAZY.search(context)
                img = img_match.group(1) if img_match else ''
                title = _RE_TAG.sub('', inner).strip()
                if not title:
                    continue
                if img.startswith('//'):
                    img = 'http:' + img
                elif img and not img.startswith('http'):
                    img = urljoin(xurl, img)
                pic = self._pic_url(img)
                if not any(v['vod_id'] == href for v in videos):
                    videos.append({
                        "vod_id": href,
                        "vod_name": title,
                        "vod_pic": pic,
                        "vod_remarks": ""
                    })
        return videos

    # ========== 分类列表 ==========
    def homeContent(self, filter):
        result = {'class': [], 'filters': {}}
        class_list = [
            {'type_id': '/bb/index.php/vod/type/id/29.html', 'type_name': '国产自拍'},
            {'type_id': '/bb/index.php/vod/type/id/30.html', 'type_name': '国产偷拍'},
            {'type_id': '/bb/index.php/vod/type/id/33.html', 'type_name': '短视频'},
            {'type_id': '/bb/index.php/vod/type/id/35.html', 'type_name': '国产主播'},
            {'type_id': '/bb/index.php/vod/type/id/80.html', 'type_name': '国产女王'},
            {'type_id': '/bb/index.php/vod/type/id/81.html', 'type_name': '国产女奴'},
            {'type_id': '/bb/index.php/vod/type/id/83.html', 'type_name': '福利姬'},
            {'type_id': '/bb/index.php/vod/type/id/84.html', 'type_name': '抖阴视频'},
            {'type_id': '/bb/index.php/vod/type/id/85.html', 'type_name': '国模私拍'},
            {'type_id': '/bb/index.php/vod/type/id/88.html', 'type_name': '国产乱伦'},
            {'type_id': '/bb/index.php/vod/type/id/91.html', 'type_name': '网曝系列'},
            {'type_id': '/bb/index.php/vod/type/id/107.html', 'type_name': '台湾辣妹'},
            {'type_id': '/bb/index.php/vod/type/id/108.html', 'type_name': '唯美港姐'},
            {'type_id': '/bb/index.php/vod/type/id/109.html', 'type_name': '国产探花'},
            {'type_id': '/bb/index.php/vod/type/id/110.html', 'type_name': '野外露出'},
            {'type_id': '/bb/index.php/vod/type/id/26.html', 'type_name': '国产精品'},
            {'type_id': '/bb/index.php/vod/type/id/27.html', 'type_name': '国产传媒'},
            {'type_id': '/bb/index.php/vod/type/id/101.html', 'type_name': '有码精品'},
            {'type_id': '/bb/index.php/vod/type/id/116.html', 'type_name': '欺辱凌辱'},
            {'type_id': '/bb/index.php/vod/type/id/117.html', 'type_name': 'AV解说'},
            {'type_id': '/bb/index.php/vod/type/id/118.html', 'type_name': '有码VR'},
            {'type_id': '/bb/index.php/vod/type/id/48.html', 'type_name': '美乳巨乳'},
            {'type_id': '/bb/index.php/vod/type/id/59.html', 'type_name': '丝袜美腿'},
            {'type_id': '/bb/index.php/vod/type/id/46.html', 'type_name': '口爆颜射'},
            {'type_id': '/bb/index.php/vod/type/id/50.html', 'type_name': '强奸乱伦'},
            {'type_id': '/bb/index.php/vod/type/id/93.html', 'type_name': '多人运动'},
            {'type_id': '/bb/index.php/vod/type/id/52.html', 'type_name': '制服诱惑'},
            {'type_id': '/bb/index.php/vod/type/id/43.html', 'type_name': '女仆'},
            {'type_id': '/bb/index.php/vod/type/id/31.html', 'type_name': '人妻熟女'},
            {'type_id': '/bb/index.php/vod/type/id/58.html', 'type_name': 'cosplay'},
            {'type_id': '/bb/index.php/vod/type/id/34.html', 'type_name': '潮吹喷射'},
            {'type_id': '/bb/index.php/vod/type/id/47.html', 'type_name': '萝莉少女'},
            {'type_id': '/bb/index.php/vod/type/id/44.html', 'type_name': '素人'},
            {'type_id': '/bb/index.php/vod/type/id/53.html', 'type_name': '女同性恋'},
            {'type_id': '/bb/index.php/vod/type/id/32.html', 'type_name': 'SM重口味'},
            {'type_id': '/bb/index.php/vod/type/id/45.html', 'type_name': '熟女'},
            {'type_id': '/bb/index.php/vod/type/id/55.html', 'type_name': '教师'},
            {'type_id': '/bb/index.php/vod/type/id/62.html', 'type_name': '无码VR'},
            {'type_id': '/bb/index.php/vod/type/id/76.html', 'type_name': '制服无码'},
            {'type_id': '/bb/index.php/vod/type/id/86.html', 'type_name': '女优明星'},
            {'type_id': '/bb/index.php/vod/type/id/102.html', 'type_name': '无码精品'},
            {'type_id': '/bb/index.php/vod/type/id/51.html', 'type_name': '日本中字'},
            {'type_id': '/bb/index.php/vod/type/id/104.html', 'type_name': '欧美精品'},
            {'type_id': '/bb/index.php/vod/type/id/103.html', 'type_name': '动漫精品'},
            {'type_id': '/bb/index.php/vod/type/id/39.html', 'type_name': '综合三级'},
            {'type_id': '/bb/index.php/vod/type/id/82.html', 'type_name': '韩国精品'},
            {'type_id': '/bb/index.php/vod/type/id/42.html', 'type_name': '恐怖色情'},
            {'type_id': '/bb/index.php/vod/type/id/54.html', 'type_name': '人兽性交'},
            {'type_id': '/bb/index.php/vod/type/id/61.html', 'type_name': 'AI换脸'},
        ]
        result['class'] = class_list
        if filter and HOT_TAGS:
            result['filters'] = {
                "tags": [{"n": t, "v": t} for t in HOT_TAGS[:50]]
            }
        return result

    # ========== 分类列表 ==========
    def categoryContent(self, cid, pg, filter, ext):
        ck = "cat_%s_%s" % (cid, pg)
        hit = self._cache_get(ck, CACHE_TTL_CAT)
        if hit is not None:
            return hit

        if self._ensure_api():
            result = self._api_category_content(cid, pg, filter, ext)
        else:
            result = self._html_category_content(cid, pg, filter, ext)

        if result.get('list'):
            self._cache_set(ck, result)
        return result

    def _api_category_content(self, cid, pg, filter, ext):
        result = {}
        videos = []
        try:
            pg = int(pg) if pg else 1
            tid = cid
            m = re.search(r'id/(\d+)', cid)
            if m:
                tid = m.group(1)
            url = api_url + f"?ac=list&t={tid}&pg={pg}"
            res = self.session.get(url, timeout=T_MAIN)
            data = res.json()
            if data.get('code') == 1:
                for item in data.get('list', []):
                    videos.append({
                        "vod_id": str(item.get('vod_id', '')),
                        "vod_name": item.get('vod_name', ''),
                        "vod_pic": self._pic_url(item.get('vod_pic', '')),
                        "vod_remarks": item.get('vod_remarks', '')
                    })
                result['page'] = data.get('page', pg)
                result['pagecount'] = data.get('pagecount', 9999)
                result['limit'] = data.get('limit', 20)
                result['total'] = data.get('total', 999999)
        except Exception as e:
            print(f"[_api_category] 错误: {e}")
            result['page'] = pg
            result['pagecount'] = 9999
            result['limit'] = 20
            result['total'] = 999999
        result['list'] = videos
        return result

    def _html_category_content(self, cid, pg, filter, ext):
        result = {}
        videos = []
        if cid and cid.isdigit():
            cid = f'/bb/index.php/vod/type/id/{cid}.html'
        url = self._build_page_url(cid, pg)
        try:
            res = self.session.get(url=url, timeout=T_MAIN)
            res.encoding = "utf-8"
            html = res.text
            if len(html) >= 500:
                videos = self._extract_videos_from_html(html)
        except Exception as e:
            print(f"[_html_category] 错误: {e}")
        result['list'] = videos
        result['page'] = pg
        result['pagecount'] = 9999
        result['limit'] = 90
        result['total'] = 999999
        return result

    def _build_page_url(self, cid, pg):
        if not cid:
            return xurl + '/bb/'
        if cid.startswith('http'):
            base = cid
        else:
            if not cid.startswith('/'):
                cid = '/' + cid
            base = xurl + cid
        if pg == "" or int(pg) <= 1:
            return base
        pg = int(pg)
        if base.endswith('.html'):
            return base[:-5] + '-' + str(pg) + '.html'
        sep = '&' if '?' in base else '?'
        return base + sep + 'page=' + str(pg)

    # ========== 视频详情 ==========
    def detailContent(self, ids):
        did = ids[0]
        ck = "detail_%s" % did
        hit = self._cache_get(ck, CACHE_TTL_DETAIL)
        if hit is not None:
            return hit

        if self._ensure_api() and did.isdigit():
            result = self._api_detail_content(did)
        else:
            result = self._html_detail_content(did)

        if result.get('list'):
            self._cache_set(ck, result)
        return result

    def _api_detail_content(self, did):
        videos = []
        result = {}
        try:
            url = api_url + f"?ac=detail&ids={did}"
            res = self.session.get(url, timeout=T_MAIN)
            data = res.json()
            if data.get('code') == 1 and data.get('list'):
                item = data['list'][0]
                play_url = item.get('vod_play_url', '')
                videos.append({
                    "vod_id": str(item.get('vod_id', '')),
                    "vod_name": item.get('vod_name', ''),
                    "vod_pic": self._pic_url(item.get('vod_pic', '')),
                    "type_name": item.get('type_name', ''),
                    "vod_year": str(item.get('vod_year', '')),
                    "vod_area": item.get('vod_area', ''),
                    "vod_remarks": item.get('vod_remarks', ''),
                    "vod_actor": item.get('vod_actor', ''),
                    "vod_director": item.get('vod_director', ''),
                    "vod_content": item.get('vod_content', ''),
                    'vod_play_from': item.get('vod_play_from', '直链播放'),
                    "vod_play_url": play_url
                })
        except Exception as e:
            print(f"[_api_detail] 错误: {e}")
        result['list'] = videos
        return result

    def _html_detail_content(self, did):
        videos = []
        result = {}
        try:
            if did.isdigit():
                did = f'/bb/index.php/vod/detail/id/{did}.html'
            elif not did.startswith('/'):
                did = '/' + did
            detail_url = xurl + did if not did.startswith('http') else did

            res = self.session.get(url=detail_url, timeout=T_MAIN)
            res.encoding = "utf-8"
            html = res.text
            if len(html) < 500:
                return result

            title = ""
            title_match = re.search(r'<h3[^>]*class=["\'][^"\']*title[^"\']*["\'][^>]*>(.*?)</h3>', html, re.S | re.I)
            if title_match:
                title = _RE_TAG.sub('', title_match.group(1)).strip()
            if not title:
                title_match = re.search(r'<title>(.*?)</title>', html, re.I)
                if title_match:
                    title = title_match.group(1).split('-')[0].strip()

            pic = ""
            pic_match = re.search(r'<img[^>]*class=["\'][^"\']*lazy[^"\']*["\'][^>]*data-original=["\']([^"\']+)["\']', html, re.I)
            if pic_match:
                pic = pic_match.group(1)
            if not pic:
                pic_match = re.search(r'<meta[^>]*property=["\']og:image["\'][^>]*content=["\']([^"\']+)["\']', html, re.I)
                if pic_match:
                    pic = pic_match.group(1)
            if pic:
                if pic.startswith('//'):
                    pic = 'http:' + pic
                elif not pic.startswith('http'):
                    pic = urljoin(detail_url, pic)

            vod_play_url = ""
            play_from = "naixx"

            playlist_html = ""
            match_playlist = re.search(r'<ul[^>]*class=["\'][^"\']*(?:playlist|play.list|play.url)[^"\']*["\'][^>]*>(.*?)</ul>', html, re.S | re.I)
            if match_playlist:
                playlist_html = match_playlist.group(1)

            episodes = []
            if playlist_html:
                items = re.findall(r'<a[^>]*href=["\']([^"\']*vod/play/[^"\']*)["\'][^>]*>(.*?)</a>', playlist_html, re.S | re.I)
                for href, name in items:
                    name = _RE_TAG.sub('', name).strip()
                    if not name:
                        name = "正片"
                    episodes.append((name, href))
            else:
                all_plays = re.findall(r'href=["\']([^"\']*/vod/play/id/\d+/sid/\d+/nid/\d+\.html)["\'][^>]*>(.*?)</a>', html, re.S | re.I)
                seen = set()
                for href, name in all_plays:
                    if href in seen:
                        continue
                    seen.add(href)
                    name = _RE_TAG.sub('', name).strip()
                    if not name:
                        name = "第{}集".format(len(episodes) + 1)
                    episodes.append((name, href))

            if not episodes:
                id_match = re.search(r'id/(\d+)', did)
                if id_match:
                    vid = id_match.group(1)
                    default_path = f"/bb/index.php/vod/play/id/{vid}/sid/1/nid/1.html"
                    episodes.append(("正片", default_path))

            if episodes:
                vod_play_url = "#".join([f"{name}${path}" for name, path in episodes])
            else:
                play_match = re.search(r'href=["\']([^"\']*/vod/play/[^"\']*)["\'][^>]*>立即播放', html, re.I)
                if play_match:
                    vod_play_url = "正片$" + play_match.group(1)

            videos.append({
                "vod_id": did,
                "vod_name": title,
                "vod_pic": self._pic_url(pic),
                "type_name": "",
                "vod_year": "",
                "vod_area": "",
                "vod_remarks": "",
                "vod_actor": "",
                "vod_director": "",
                "vod_content": "",
                'vod_play_from': play_from,
                "vod_play_url": vod_play_url
            })
        except Exception as e:
            print(f"[_html_detail] 错误: {e}")
        result['list'] = videos
        return result

    # ================== 强化版 13 层视频地址解析 ==================
    def _get_m3u8_from_play_page(self, play_page_path):
        try:
            play_url_full = xurl + play_page_path if not play_page_path.startswith('http') else play_page_path
            res = self.session.get(play_url_full, timeout=T_PLAY)
            res.encoding = "utf-8"
            html = res.text
            if len(html) < 500:
                return "", "naixx"

            player_vars = re.finditer(
                r'var\s+(player_\w+)\s*=\s*(\{.*?\});(?=\s*</script|\s*$|var\s+)',
                html, re.S
            )
            for m in player_vars:
                start = m.group(2)
                brace_count = 0
                json_str = ''
                for ch in start:
                    json_str += ch
                    if ch == '{':
                        brace_count += 1
                    elif ch == '}':
                        brace_count -= 1
                        if brace_count == 0:
                            break
                if not json_str.endswith('}'):
                    json_str += '}'
                json_str = json_str.replace('\\/', '/')
                try:
                    data = json.loads(json_str)
                    raw_url = data.get('url', '')
                    if raw_url and ('baokuanpk.cc' not in raw_url):
                        url = self._decrypt_obfuscated_url(raw_url)
                        if url.startswith('http'):
                            return url, data.get('from', 'naixx')
                except Exception:
                    pass

            player_positions = [(m.start(), m.end()) for m in re.finditer(r'var\s+player_\w+\s*=', html)]
            if player_positions:
                for start_pos, _ in player_positions:
                    window = html[start_pos:start_pos + 3000]
                    url_match = re.search(r'"url"\s*:\s*"(https?[^"]+)"', window)
                    if url_match:
                        raw_url = url_match.group(1).replace('\\/', '/')
                        if 'baokuanpk.cc' not in raw_url:
                            url = self._decrypt_obfuscated_url(raw_url)
                            if url.startswith('http'):
                                from_match = re.search(r'"from"\s*:\s*"([^"]+)"', window)
                                return url, from_match.group(1) if from_match else 'naixx'

            for url_match in re.finditer(r'"url"\s*:\s*"(https?[^"]+)"', html):
                raw_url = url_match.group(1).replace('\\/', '/')
                if 'baokuanpk.cc' in raw_url:
                    continue
                url = self._decrypt_obfuscated_url(raw_url)
                if url.startswith('http') and ('.m3u8' in url or '.mp4' in url or 'vostrely' in url or 'stream' in url):
                    from_match = re.search(r'"from"\s*:\s*"([^"]+)"', html)
                    return url, from_match.group(1) if from_match else 'naixx'

            for tag in ['video', 'source']:
                m = re.search(rf'<{tag}[^>]*src=["\']([^"\']+)["\']', html, re.I)
                if m:
                    url = self._decrypt_obfuscated_url(m.group(1))
                    if url.startswith('http') and 'baokuanpk.cc' not in url:
                        return url, 'naixx'

            iframe_match = re.search(r'<iframe[^>]*src=["\']([^"\']+)["\']', html, re.I)
            if iframe_match:
                url = self._decrypt_obfuscated_url(iframe_match.group(1))
                if '.m3u8' in url or '.mp4' in url:
                    return url, 'naixx'

            m3u8_list = re.findall(r'(https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*)', html, re.I)
            if m3u8_list:
                url = self._decrypt_obfuscated_url(m3u8_list[0])
                return url, 'naixx'

            mp4_list = re.findall(r'(https?://[^\s"\'<>]+\.mp4[^\s"\'<>]*)', html, re.I)
            if mp4_list:
                url = self._decrypt_obfuscated_url(mp4_list[0])
                return url, 'naixx'

            b64_match = re.search(r'(?:atob|btoa|base64Decode)\s*\(\s*["\']([A-Za-z0-9+/=]+)["\']\s*\)', html)
            if b64_match:
                try:
                    decoded = base64.b64decode(b64_match.group(1)).decode('utf-8')
                    if decoded.startswith('http') and 'baokuanpk.cc' not in decoded:
                        return decoded, 'naixx'
                except Exception:
                    pass

            decrypt_match = re.search(r'(?:decrypt|decodeURI)\s*\(\s*["\']([^"\']+)["\']\s*\)', html)
            if decrypt_match:
                raw = decrypt_match.group(1)
                url = self._decrypt_obfuscated_url(raw)
                if url.startswith('http') and 'baokuanpk.cc' not in url:
                    return url, 'naixx'

            loc_match = re.search(r'window\.location\.href\s*=\s*["\']([^"\']+)["\']', html)
            if loc_match:
                loc = loc_match.group(1)
                if '.m3u8' in loc or '.mp4' in loc:
                    return loc, 'naixx'

            meta_match = re.search(r'<meta[^>]+http-equiv=["\']refresh["\'][^>]+content=["\']\d+;\s*url=([^"\']+)["\']', html, re.I)
            if meta_match:
                meta_url = meta_match.group(1)
                if '.m3u8' in meta_url or '.mp4' in meta_url:
                    return meta_url, 'naixx'

            return "", "naixx"
        except Exception as e:
            print(f"[_get_m3u8] 错误: {e}")
            return "", "naixx"

    # ========== 通用混淆解密 ==========
    def _decrypt_obfuscated_url(self, raw_url):
        if not raw_url:
            return raw_url
        url = raw_url.strip()
        if re.match(r'^[A-Za-z0-9+/=]+$', url) and len(url) % 4 == 0:
            try:
                decoded = base64.b64decode(url).decode('utf-8')
                if decoded.startswith('http'):
                    return decoded
            except Exception:
                pass
        try:
            decoded = unquote(url)
            if decoded != url and decoded.startswith('http'):
                return decoded
        except Exception:
            pass
        cleaned = url.replace('\\/', '/')
        if cleaned != url:
            return cleaned
        return url

    # ========== 搜索 URL 构造 ==========
    def _build_search_urls(self, key, page):
        kw = quote(key.strip(), safe='')
        urls = []
        if page > 1:
            urls.extend([
                xurl + f'/bb/index.php/vod/search.html?wd={kw}&page={page}',
                xurl + f'/bb/index.php/vod/search/wd/{kw}/page/{page}.html',
                xurl + f'/bb/index.php/vod/search/page/{page}/wd/{kw}.html',
                xurl + f'/bb/index.php/vod/search/wd/{kw}-{page}.html',
            ])
        urls.extend([
            xurl + f'/bb/index.php/vod/search.html?wd={kw}',
            xurl + f'/bb/index.php/vod/search/wd/{kw}.html',
            xurl + f'/bb/index.php/vod/search/{kw}.html',
            xurl + f'/bb/index.php/vod/search.html?searchword={kw}',
            xurl + f'/bb/?s={kw}',
        ])
        return urls

    # ========== 搜索 ==========
    def searchContent(self, key, quick, pg="1"):
        return self.searchContentPage(key, quick, pg)

    def searchContentPage(self, key, quick, page):
        empty = {'list': [], 'page': 1, 'pagecount': 1, 'limit': 20, 'total': 0}
        if not key or not str(key).strip():
            return empty

        try:
            page = int(page or 1)
            if page < 1:
                page = 1
        except Exception:
            page = 1

        key = str(key).strip()
        ck = "search_%s_%s" % (key, page)
        hit = self._cache_get(ck, CACHE_TTL_SEARCH)
        if hit is not None:
            return hit

        result = {'list': [], 'page': page, 'pagecount': 1, 'limit': 20, 'total': 0}
        if self._ensure_api():
            result = self._api_search(key, quick, page)
        if not result.get('list'):
            html_result = self._html_search(key, quick, page)
            if html_result.get('list'):
                result = html_result
            elif not result.get('list'):
                result['page'] = page
                result['pagecount'] = max(1, page)

        if result.get('list'):
            self._cache_set(ck, result)
        return result

    def _api_search(self, key, quick, page):
        result = {'list': [], 'page': page, 'pagecount': 1, 'limit': 20, 'total': 0}
        kw = quote(key.strip(), safe='')
        api_candidates = [
            api_url + f"?ac=detail&wd={kw}&pg={page}",
            api_url + f"?ac=list&wd={kw}&pg={page}",
            api_url + f"?wd={kw}&pg={page}",
        ]
        data = None
        for u in api_candidates:
            try:
                res = self.session.get(u, timeout=T_MAIN)
                if res.status_code != 200:
                    continue
                jo = res.json()
                if jo.get('code') == 1 and jo.get('list'):
                    data = jo
                    break
            except Exception:
                continue

        if not data:
            return result

        videos = []
        for item in data.get('list', []):
            videos.append({
                "vod_id": str(item.get('vod_id', '')),
                "vod_name": item.get('vod_name', ''),
                "vod_pic": self._pic_url(item.get('vod_pic', '')),
                "vod_remarks": item.get('vod_remarks', '')
            })

        try:
            result['page'] = int(data.get('page') or page)
            result['pagecount'] = int(data.get('pagecount') or 1)
            result['limit'] = int(data.get('limit') or 20)
            result['total'] = int(data.get('total') or len(videos))
        except Exception:
            result['page'] = page
            result['pagecount'] = 1
            result['limit'] = len(videos) or 20
            result['total'] = len(videos)
        result['list'] = videos
        return result

    def _html_search(self, key, quick, page):
        result = {'list': [], 'page': page, 'pagecount': 1, 'limit': 90, 'total': 0}
        try:
            page = int(page or 1)
        except Exception:
            page = 1

        videos = []
        html = ""
        for url in self._build_search_urls(key, page):
            try:
                res = self.session.get(url, timeout=T_MAIN)
                if res.status_code != 200:
                    continue
                res.encoding = "utf-8"
                cur_html = res.text
                if not cur_html or len(cur_html) < 500:
                    continue
                cur = self._extract_videos_from_html(cur_html)
                if cur:
                    videos = cur
                    html = cur_html
                    break
            except Exception:
                continue

        if videos:
            pc = 1
            try:
                for m in re.finditer(r'search[^"\']*?[-/]page[-/](\d+)|[?&]page=(\d+)', html, re.I):
                    n = m.group(1) or m.group(2)
                    if n and int(n) > pc:
                        pc = int(n)
            except Exception:
                pc = 1
            result['pagecount'] = max(pc, page if pc <= 1 else 1)
            result['limit'] = len(videos)
            result['total'] = len(videos)

        result['list'] = videos
        return result

    # ================= 本地代理 =================
    def localProxy(self, params):
        t = params.get('type')
        if t == "m3u8":
            return self._proxy_m3u8(params)
        elif t == "pic":
            return self._proxy_pic(params)
        elif t == "media":
            return [404, "text/plain", "not supported"]
        elif t == "ts":
            return [404, "text/plain", "not supported"]
        return [404, "text/plain", "unsupported type"]

    def _proxy_m3u8(self, params):
        url = params.get('url', '')
        referer = params.get('referer', xurl)
        if not url:
            return [404, "text/plain", "no url"]
        # 命中缓存直接返回（playerContent 预取 / 上次播放已缓存）
        ck = "m3u8_%s" % url
        cleaned = self._cache_get(ck, CACHE_TTL_M3U8)
        if cleaned is None:
            text = self._get_m3u8_content(url, referer)
            if not text:
                return [404, "text/plain", "m3u8 download failed"]
            cleaned = self._clean_m3u8(text, url, referer)
            self._cache_set(ck, cleaned)
        return [200, "application/vnd.apple.mpegurl", cleaned]

    def _prefetch_m3u8(self, m3u8_url, referer):
        """后台预取 m3u8 内容并清洗缓存, 壳子随后请求代理时直接命中。"""
        if not m3u8_url:
            return
        ck = "m3u8_%s" % m3u8_url
        if self._cache_get(ck, CACHE_TTL_M3U8) is not None:
            return

        def worker():
            try:
                text = self._get_m3u8_content(m3u8_url, referer)
                if not text:
                    return
                if self._cache_get(ck, CACHE_TTL_M3U8) is not None:
                    return
                cleaned = self._clean_m3u8(text, m3u8_url, referer)
                self._cache_set(ck, cleaned)
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _get_m3u8_content(self, url, referer):
        try:
            headers = {
                'User-Agent': headerx['User-Agent'],
                "Referer": referer,
                "Origin": xurl
            }
            resp = self.session.get(url, headers=headers, timeout=T_M3U8)
            if resp.status_code == 200:
                resp.encoding = 'utf-8'
                return resp.text
        except Exception as e:
            print(f"[_get_m3u8] 失败: {e}")
        return None

    def _clean_m3u8(self, m3u8_text, m3u8_url='', referer='', skip_seconds=25):
        """广告清洗: base 只解析一次, 分片 full/key 一次遍历算好, 广告判定用预编译正则。"""
        text = (m3u8_text or '').replace('\r', '')
        p = urlparse(m3u8_url or '')
        prep = (p.scheme or 'https', p.netloc or '',
                (p.path or '/').rsplit('/', 1)[0] + '/')

        # 主播放列表: 只处理 stream 行
        if '#EXT-X-STREAM-INF' in text:
            out = []
            last_stream = False
            for raw in text.splitlines():
                line = raw.strip()
                if not line:
                    continue
                if line.startswith('#'):
                    out.append(line)
                    last_stream = line.startswith('#EXT-X-STREAM-INF')
                else:
                    abs_url = self._fast_join(prep, line)
                    if last_stream or '.m3u8' in line.lower():
                        out.append(self._proxy_m3u8_url(abs_url, referer))
                    else:
                        out.append(abs_url)
                    last_stream = False
            return '\n'.join(out) + '\n'

        header, segments, tail, media_sequence, target_duration = self._parse_m3u8_segments(text)
        if not segments:
            out = []
            for line in text.splitlines():
                s = line.strip()
                if s and not s.startswith('#'):
                    out.append(self._fast_join(prep, s))
                else:
                    out.append(line)
            return '\n'.join(out)

        # 一次遍历: 算 full + key, 供统计和清洗复用
        for seg in segments:
            seg['_full'] = self._fast_join(prep, seg.get('uri') or '')
            seg['_key'] = self._fast_key(seg['_full'], prep)

        marker = self._main_path_marker(m3u8_url)
        stat = {}
        for seg in segments:
            k = seg['_key']
            stat[k] = stat.get(k, 0.0) + float(seg.get('dur') or 0)
        main_key = max(stat.items(), key=lambda x: x[1])[0] if stat else ('', '')
        total_dur = sum(stat.values()) or 0
        main_dur = stat.get(main_key, 0)

        cleaned = []
        removed = 0
        for idx, seg in enumerate(segments):
            key = seg['_key']
            is_front = idx < 12
            abs_uri = seg['_full']
            u_lower = (seg.get('uri') or '').lower()

            is_ad = False
            if u_lower:
                if _RE_ADKW.search(u_lower):
                    is_ad = True
                elif any(p in u_lower for p in _AD_PATHS):
                    is_ad = True
                else:
                    try:
                        d = float(seg.get('dur') or 0)
                        if 0 < d <= 1.2:
                            is_ad = True
                    except Exception:
                        pass
            if not is_ad and marker and marker not in abs_uri.lower():
                is_ad = True
            if not is_ad and is_front and total_dur > 0 and main_dur >= total_dur * 0.6:
                if key != main_key and stat.get(key, 0) <= 90:
                    is_ad = True

            if is_ad:
                removed += 1
                continue
            seg['_idx'] = idx
            cleaned.append(seg)

        if removed == 0 and len(segments) > 4:
            acc = 0.0
            cut = 0
            for idx, seg in enumerate(segments[:12]):
                if seg['_key'] == main_key and acc >= 3:
                    break
                acc += float(seg.get('dur') or target_duration or 3)
                cut = idx + 1
                if acc >= skip_seconds:
                    break
            if cut > 0 and cut < len(segments):
                if segments[0]['_key'] != main_key:
                    cleaned = segments[cut:]
                    removed = cut

        if not cleaned:
            cleaned = segments
            removed = 0

        def _fix_uri(m):
            return 'URI="' + self._fast_join(prep, m.group(1)) + '"'

        new_lines = []
        has_m3u = False
        for line in header:
            if line.startswith('#EXTM3U'):
                has_m3u = True
            if line.startswith('#EXT-X-MEDIA-SEQUENCE') or line.startswith('#EXT-X-START'):
                continue
            if line.startswith('#EXT-X-KEY') and 'METHOD=NONE' in line.upper() and removed > 0:
                continue
            new_lines.append(line)
        if not has_m3u:
            new_lines.insert(0, '#EXTM3U')
        first_idx = cleaned[0].get('_idx', removed) if cleaned else removed
        new_lines.append(f'#EXT-X-MEDIA-SEQUENCE:{media_sequence + first_idx}')

        for seg in cleaned:
            for tag in seg.get('tags') or []:
                if tag.startswith('#EXT-X-KEY') or tag.startswith('#EXT-X-MAP'):
                    tag = re.sub(r'URI="([^"]+)"', _fix_uri, tag)
                new_lines.append(tag)
            new_lines.append(seg['_full'])
        if tail:
            for line in tail:
                if line.startswith('#EXT-X-ENDLIST'):
                    new_lines.append(line)
        elif '#EXT-X-ENDLIST' in text:
            new_lines.append('#EXT-X-ENDLIST')
        return '\n'.join(new_lines) + '\n'

    def _parse_m3u8_segments(self, text):
        lines = [x.strip() for x in text.replace('\r', '').split('\n') if x.strip()]
        header, segments, tail = [], [], []
        pending_tags = []
        media_sequence = 0
        target_duration = 0
        started = False
        i = 0
        while i < len(lines):
            line = lines[i]
            if line.startswith('#EXT-X-MEDIA-SEQUENCE'):
                try:
                    media_sequence = int(line.split(':', 1)[1])
                except Exception:
                    pass
                (pending_tags if started else header).append(line)
            elif line.startswith('#EXT-X-TARGETDURATION'):
                try:
                    target_duration = float(line.split(':', 1)[1])
                except Exception:
                    pass
                (pending_tags if started else header).append(line)
            elif line.startswith('#EXTINF'):
                started = True
                dur = target_duration or 3.0
                m = re.search(r'#EXTINF:\s*([\d.]+)', line)
                if m:
                    try:
                        dur = float(m.group(1))
                    except Exception:
                        pass
                tags = pending_tags + [line]
                pending_tags = []
                uri = ''
                j = i + 1
                while j < len(lines):
                    if lines[j].startswith('#'):
                        tags.append(lines[j])
                        j += 1
                        continue
                    uri = lines[j]
                    break
                if uri:
                    segments.append({'tags': tags, 'uri': uri, 'dur': dur})
                    i = j
                else:
                    tail.extend(tags)
            elif line.startswith('#EXT-X-ENDLIST'):
                tail.append(line)
            elif line.startswith('#'):
                (pending_tags if started else header).append(line)
            else:
                started = True
                dur = target_duration or 3.0
                segments.append({'tags': pending_tags, 'uri': line, 'dur': dur})
                pending_tags = []
            i += 1
        return header, segments, tail, media_sequence, target_duration

    def _segment_host_key(self, uri, base_url):
        try:
            full = urljoin(base_url, uri)
            p = urlparse(full)
            path = re.sub(r'/[^/]*$', '/', p.path or '/')
            return (p.netloc.lower(), path.lower())
        except Exception:
            return ('', '')

    def _main_path_marker(self, m3u8_url):
        try:
            p = urlparse(m3u8_url).path
            m = re.search(r'(/\d{8}/[^/]+/\d+kb/hls/)', p)
            if m:
                return m.group(1).lower()
            m = re.search(r'(/\d{8}/[^/]+/)', p)
            if m:
                return m.group(1).lower()
        except Exception:
            pass
        return ''

    def _is_ad_segment(self, uri, dur=0, prev_tags=None):
        u = (uri or '').strip().lower()
        if not u:
            return False
        if _RE_ADKW.search(u):
            return True
        if any(p in u for p in _AD_PATHS):
            return True
        try:
            if 0 < float(dur) <= 1.2:
                return True
        except Exception:
            pass
        return False

    def _convert_to_absolute_urls(self, m3u8_text, base_url):
        p = urlparse(base_url or '')
        prep = (p.scheme or 'https', p.netloc or '',
                (p.path or '/').rsplit('/', 1)[0] + '/')
        out = []
        for line in m3u8_text.splitlines():
            s = line.strip()
            if s and not s.startswith('#'):
                out.append(self._fast_join(prep, s))
            else:
                out.append(line)
        return '\n'.join(out)

    def _proxy_m3u8_url(self, url, referer=''):
        try:
            base = self._proxy_base()
            if base:
                sep = '&' if '?' in base else '?'
                return "%s%stype=m3u8&url=%s&referer=%s" % (
                    base, sep, quote(url, safe=''), quote(referer or xurl, safe=''))
        except Exception:
            pass
        return url

    # ================= 播放解析 =================
    def playerContent(self, flag, id, vipFlags):
        is_play_page = False
        play_path = id
        if not id.startswith('http'):
            if '/vod/play/' in id or id.startswith('/'):
                is_play_page = True

        if is_play_page:
            ck = "playurl_%s" % play_path
            hit = self._cache_get(ck, CACHE_TTL_PLAYURL)
            if hit is not None:
                m3u8_url = hit
            else:
                m3u8_url, _ = self._get_m3u8_from_play_page(play_path)
                if m3u8_url:
                    self._cache_set(ck, m3u8_url)
            if not m3u8_url:
                return {"parse": 0, "playUrl": "", "url": ""}
        else:
            m3u8_url = id

        m3u8_url = self._decrypt_obfuscated_url(m3u8_url)

        # 后台预取 m3u8 内容, 壳子请求代理时大概率命中缓存
        self._prefetch_m3u8(m3u8_url, xurl + '/')

        proxy_url = self._proxy_m3u8_url(m3u8_url, xurl + '/')
        media_header = {
            "User-Agent": headerx['User-Agent'],
            "Referer": xurl + '/',
            "Origin": xurl
        }
        return {
            "parse": 0,
            "playUrl": "",
            "url": proxy_url,
            "header": json.dumps(media_header, ensure_ascii=False)
        }