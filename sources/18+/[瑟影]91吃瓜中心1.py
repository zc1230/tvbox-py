import json
import re
import sys
import hashlib
from base64 import b64decode, b64encode
from urllib.parse import urlparse

import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
from pyquery import PyQuery as pq
sys.path.append('..')
from base.spider import Spider as BaseSpider

img_cache = {}


class Spider(BaseSpider):

    def init(self, extend=""):
        try:
            self.proxies = json.loads(extend)
        except:
            self.proxies = {}
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Connection': 'keep-alive',
            'Cache-Control': 'no-cache',
        }
        self.host = self.get_working_host()
        self.headers.update({'Origin': self.host, 'Referer': f"{self.host}/"})
        print(f"使用站点: {self.host}")

    def getName(self):
        return "🌈 91吃瓜中心|终极完美版"

    def isVideoFormat(self, url):
        return any(ext in (url or '') for ext in ['.m3u8', '.mp4', '.ts'])

    def manualVideoCheck(self):
        return False

    def destroy(self):
        global img_cache
        img_cache.clear()

    def get_working_host(self):
        dynamic_urls = [
            'https://bank.pjimweia.cc/'
        ]
        for url in dynamic_urls:
            try:
                response = requests.get(url, headers=self.headers, proxies=self.proxies, timeout=10)
                if response.status_code == 200:
                    return url
            except Exception:
                continue
        return dynamic_urls[0]

    # ---------------- 分类 ----------------

    def homeContent(self, filter):
        try:
            response = requests.get(self.host, headers=self.headers, proxies=self.proxies, timeout=15)
            if response.status_code != 200:
                return {'class': [], 'list': []}
            data = self.getpq(response.text)

            classes = []
            seen = set()
            # 该站分类统一在 /category/ 下
            for a in data('a[href*="/category/"]').items():
                href = (a.attr('href') or '').strip()
                name = (a.text() or '').strip()
                if not href or not name or href in seen:
                    continue
                m = re.search(r'/category/([^/]+)/?$', href)
                if not m:
                    continue
                if name in ('首页', 'Home', '分类', 'Category', '更多'):
                    continue
                seen.add(href)
                classes.append({'type_name': name, 'type_id': href})

            if not classes:
                classes = [
                    {'type_name': '今日吃瓜', 'type_id': '/category/zxcghl/'},
                    {'type_name': '最新', 'type_id': '/category/latest/'},
                    {'type_name': '热门', 'type_id': '/category/hot/'},
                ]

            return {'class': classes, 'list': self.getlist(data('#index article, article'))}
        except Exception:
            return {'class': [], 'list': []}

    def homeVideoContent(self):
        try:
            response = requests.get(self.host, headers=self.headers, proxies=self.proxies, timeout=15)
            if response.status_code != 200:
                return {'list': []}
            data = self.getpq(response.text)
            return {'list': self.getlist(data('#index article, article'))}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            if '@folder' in tid:
                v = self.getfod(tid.replace('@folder', ''))
                return {'list': v, 'page': 1, 'pagecount': 1, 'limit': 90, 'total': len(v)}

            pg = int(pg) if pg else 1

            if tid.startswith('http'):
                base_url = tid.rstrip('/')
            else:
                path = tid if tid.startswith('/') else f"/{tid}"
                base_url = f"{self.host}{path}".rstrip('/')

            # 该站分页：/category/xxx/2/ （纯数字后缀）
            if pg == 1:
                url = f"{base_url}/"
            else:
                url = f"{base_url}/{pg}/"

            response = requests.get(url, headers=self.headers, proxies=self.proxies, timeout=15)
            if response.status_code == 404:
                return {'list': [], 'page': pg, 'pagecount': pg - 1, 'limit': 90, 'total': 0}
            if response.status_code != 200:
                return {'list': [], 'page': pg, 'pagecount': 9999, 'limit': 90, 'total': 0}

            html = response.text
            data = self.getpq(html)
            videos = self.getlist(data('#index article, #archive article, article'), tid)

            # 用 <link rel="next"> 精确判断是否还有下一页
            has_next = bool(re.search(r'<link[^>]+rel=["\']next["\']', html, re.I))
            pagecount = 9999 if has_next else pg

            return {'list': videos, 'page': pg, 'pagecount': pagecount,
                    'limit': 90, 'total': 999999}
        except Exception:
            return {'list': [], 'page': pg, 'pagecount': 9999, 'limit': 90, 'total': 0}

    # ---------------- 详情 ----------------

    def detailContent(self, ids):
        try:
            url = ids[0] if ids[0].startswith('http') else f"{self.host}{ids[0]}"
            response = requests.get(url, headers=self.headers, proxies=self.proxies, timeout=15)
            data = self.getpq(response.text)

            plist = []
            used_names = set()
            if data('.dplayer'):
                for c, k in enumerate(data('.dplayer').items(), start=1):
                    try:
                        config_attr = k.attr('data-config')
                        if config_attr:
                            config = json.loads(config_attr)
                            video_url = config.get('video', {}).get('url', '')

                            if video_url:
                                ep_name = ''
                                parent = k.parents().eq(0)
                                for _ in range(4):
                                    if not parent:
                                        break
                                    heading = parent.find('h2, h3, h4').eq(0).text().strip()
                                    if heading:
                                        ep_name = heading
                                        break
                                    parent = parent.parents().eq(0)

                                base_name = ep_name if ep_name else f"视频{c}"
                                name = base_name
                                count = 2
                                while name in used_names:
                                    name = f"{base_name} {count}"
                                    count += 1
                                used_names.add(name)

                                plist.append(f"{name}${video_url}")
                    except:
                        continue

            if not plist:
                content_area = data('.post-content, article')
                for i, link in enumerate(content_area('a').items(), start=1):
                    link_text = link.text().strip()
                    link_href = link.attr('href')

                    if link_href and any(kw in link_text for kw in
                                         ['点击观看', '观看', '播放', '视频',
                                          '第一弹', '第二弹', '第三弹', '第四弹', '第五弹',
                                          '第六弹', '第七弹', '第八弹', '第九弹', '第十弹']):
                        ep_name = link_text.replace('点击观看：', '').replace('点击观看', '').strip()
                        if not ep_name:
                            ep_name = f"视频{i}"

                        if not link_href.startswith('http'):
                            link_href = f"{self.host}{link_href}" if link_href.startswith('/') else f"{self.host}/{link_href}"

                        plist.append(f"{ep_name}${link_href}")

            play_url = '#'.join(plist) if plist else f"未找到视频源${url}"

            # ---- 标签与筛选（按真实源码优化） ----
            vod_content = ''
            try:
                NOISE_TAGS = {
                    '首页', '最新', '热门', '推荐', '专题', '分类', '更多',
                    '91吃瓜网', '91吃瓜中心', '吃瓜中心', '91cg1', '91cg',
                    '今日吃瓜', '91今日吃瓜', '今日大瓜', '91今日大瓜',
                    '今日吃瓜91', '今日大瓜91', '51今日吃瓜', '51今日大瓜',
                    '激情绯闻', '热辣现场', '无马赛克', '今日吃瓜av',
                    'RSS', '登录', '注册', '关于', '联系',
                }

                raw_tags = []
                for sel in ['.tags a', '.post-tags a', '.keywords a', '.entry-tags a']:
                    for k in data(sel).items():
                        name = (k.text() or '').strip()
                        href = (k.attr('href') or '').strip()
                        if name and href:
                            raw_tags.append({'name': name, 'href': href})

                # 兜底：从 meta keywords 提取
                if not raw_tags:
                    kw = data('meta[name="keywords"]').attr('content') or ''
                    for name in [x.strip() for x in kw.split(',') if x.strip()]:
                        raw_tags.append({'name': name, 'href': f'/search/{name}/'})

                seen_names, seen_ids, valid = set(), set(), []
                for t in raw_tags:
                    n, h = t['name'], t['href']
                    if h in seen_ids or n in NOISE_TAGS or len(n) <= 1:
                        continue
                    if any(brand in n for brand in ('91吃瓜', '吃瓜中心', '91cg')):
                        continue
                    if any(n in s for s in seen_names):
                        continue
                    valid.append(t)
                    seen_names.add(n)
                    seen_ids.add(h)

                valid.sort(key=lambda x: len(x['name']), reverse=True)

                # 分类筛选（从分类链接提取）
                cat_parts = []
                for k in data('a[href*="/category/"]').items():
                    n = (k.text() or '').strip()
                    h = (k.attr('href') or '').strip()
                    if n and h and n not in NOISE_TAGS and len(n) > 1:
                        target = json.dumps({'id': h, 'name': n})
                        cat_parts.append(f'[a=cr:{target}/]{n}[/a]')
                        if len(cat_parts) >= 3:
                            break

                tag_parts = []
                for t in valid[:12]:
                    target = json.dumps({'id': t['href'], 'name': t['name']})
                    tag_parts.append(f'[a=cr:{target}/]{t["name"]}[/a]')

                lines = []
                if cat_parts:
                    lines.append('[b]分类：[/b]' + ' '.join(cat_parts))
                if tag_parts:
                    lines.append('[b]标签：[/b]' + ' '.join(tag_parts))
                vod_content = '\n'.join(lines) if lines else (data('.post-title').text() or '91吃瓜中心')
            except Exception:
                vod_content = '获取标签失败'

            if not vod_content:
                vod_content = data('h1').text() or '91吃瓜中心'

            return {'list': [{'vod_play_from': '91吃瓜中心', 'vod_play_url': play_url, 'vod_content': vod_content}]}
        except:
            return {'list': [{'vod_play_from': '91吃瓜中心', 'vod_play_url': '获取失败'}]}

    # ---------------- 搜索 ----------------

    def searchContent(self, key, quick, pg="1"):
        try:
            pg = int(pg) if pg else 1

            if pg == 1:
                url = f"{self.host}/search/{key}/"
            else:
                url = f"{self.host}/search/{key}/{pg}/"

            response = requests.get(url, headers=self.headers, proxies=self.proxies, timeout=15)
            data = self.getpq(response.text)
            videos = self.getlist(data('article'))
            has_next = bool(re.search(r'<link[^>]+rel=["\']next["\']', response.text, re.I))
            return {'list': videos, 'page': pg, 'pagecount': 9999 if has_next else pg}
        except:
            return {'list': [], 'page': pg, 'pagecount': 9999}

    # ---------------- 播放 ----------------

    def playerContent(self, flag, id, vipFlags):
        parse = 0 if self.isVideoFormat(id) else 1
        url = self.proxy(id) if '.m3u8' in id else id
        return {'parse': parse, 'url': url, 'header': self.headers}

    def localProxy(self, param):
        try:
            type_ = param.get('type')
            url = param.get('url')
            if type_ == 'cache':
                key = param.get('key')
                if content := img_cache.get(key):
                    return [200, 'image/jpeg', content]
                return [404, 'text/plain', b'Expired']
            elif type_ == 'img':
                real_url = self.d64(url) if not url.startswith('http') else url
                res = requests.get(real_url, headers=self.headers, proxies=self.proxies, timeout=10)
                content = self.aesimg(res.content)
                return [200, 'image/jpeg', content]
            elif type_ == 'm3u8':
                return self.m3Proxy(url)
            else:
                return self.tsProxy(url)
        except:
            return [404, 'text/plain', b'']

    def proxy(self, data, type='m3u8'):
        if data and self.proxies:
            return f"{self.getProxyUrl()}&url={self.e64(data)}&type={type}"
        return data

    def m3Proxy(self, url):
        url = self.d64(url)
        res = requests.get(url, headers=self.headers, proxies=self.proxies)
        data = res.text
        base = res.url.rsplit('/', 1)[0]
        lines = []
        for line in data.split('\n'):
            if '#EXT' not in line and line.strip():
                if not line.startswith('http'):
                    line = f"{base}/{line}"
                lines.append(self.proxy(line, 'ts'))
            else:
                lines.append(line)
        return [200, "application/vnd.apple.mpegurl", '\n'.join(lines)]

    def tsProxy(self, url):
        return [200, 'video/mp2t', requests.get(self.d64(url), headers=self.headers, proxies=self.proxies).content]

    def e64(self, text):
        return b64encode(str(text).encode()).decode()

    def d64(self, text):
        return b64decode(str(text).encode()).decode()

    def aesimg(self, data):
        if len(data) < 16:
            return data
        keys = [(b'f5d965df75336270', b'97b60394abc2fbe1'), (b'75336270f5d965df', b'abc2fbe197b60394')]
        for k, v in keys:
            try:
                dec = unpad(AES.new(k, AES.MODE_CBC, v).decrypt(data), 16)
                if dec.startswith(b'\xff\xd8') or dec.startswith(b'\x89PNG'):
                    return dec
            except:
                pass
            try:
                dec = unpad(AES.new(k, AES.MODE_ECB).decrypt(data), 16)
                if dec.startswith(b'\xff\xd8'):
                    return dec
            except:
                pass
        return data

    # ---------------- 列表解析 ----------------

    def getlist(self, data, tid=''):
        videos = []
        for k in data.items():
            card_html = k.outer_html() if hasattr(k, 'outer_html') else str(k)
            a = k if k.is_('a') else k('a').eq(0)
            href = a.attr('href')
            title = k('h2').text() or k('.entry-title').text() or k('.post-title').text()
            if not title and k.is_('a'):
                title = k.text()

            if href and title:
                img = self.getimg(k('script').text(), k, card_html)
                is_folder = '/mrdg' in href
                videos.append({
                    'vod_id': f"{href}{'@folder' if is_folder else ''}",
                    'vod_name': title.strip(),
                    'vod_pic': img,
                    'vod_remarks': k('time').text() or '',
                    'vod_tag': 'folder' if is_folder else '',
                    'style': {"type": "rect", "ratio": 1.33}
                })
        return videos

    def getfod(self, id):
        url = f"{self.host}{id}"
        data = self.getpq(requests.get(url, headers=self.headers, proxies=self.proxies).text)
        videos = []

        for h2 in data('.post-content h2').items():
            h2_el = h2[0]
            title = h2.text().strip()
            a = h2('a').eq(0)
            href = a.attr('href') or ''

            pic = ''
            link = href
            node = h2_el.getnext()
            while node is not None and node.tag != 'h2':
                if node.tag in ('p', 'div', 'figure'):
                    node_pq = pq(node)
                    if not pic:
                        p_html = node_pq.outer_html()
                        pic = self.getimg('', None, p_html)
                    if not link:
                        node_link = node_pq.find('a').eq(0)
                        if node_link:
                            link = node_link.attr('href') or ''
                node = node.getnext()

            if link:
                videos.append({
                    'vod_id': link,
                    'vod_name': title,
                    'vod_pic': pic,
                    'vod_remarks': title
                })
        return videos

    # ---------------- 图片处理 ----------------

    def getimg(self, text, elem=None, html_content=None):
        if m := re.search(r"loadBannerDirect\('([^']+)'", text or ''):
            return self._proc_url(m.group(1))

        if html_content is None and elem is not None:
            html_content = elem.outer_html() if hasattr(elem, 'outer_html') else str(elem)
        if not html_content:
            return ''

        html_content = html_content.replace('&quot;', '"').replace('&apos;', "'").replace('&amp;', '&')

        if 'data:image' in html_content:
            m = re.search(r'(data:image/[a-zA-Z0-9+/=;,]+)', html_content)
            if m:
                return self._proc_url(m.group(1))

        m = re.search(r'(https?://[^"\'\s)]+\.(?:jpg|png|jpeg|webp))', html_content, re.I)
        if m:
            return self._proc_url(m.group(1))

        if 'url(' in html_content:
            m = re.search(r'url\s*\(\s*[\'"]?([^"\'\)]+)[\'"]?\s*\)', html_content, re.I)
            if m:
                return self._proc_url(m.group(1))

        return ''

    def _proc_url(self, url):
        if not url:
            return ''
        url = url.strip('\'" ')
        if url.startswith('data:'):
            try:
                _, b64_str = url.split(',', 1)
                raw = b64decode(b64_str)
                if not (raw.startswith(b'\xff\xd8') or raw.startswith(b'\x89PNG') or raw.startswith(b'GIF8')):
                    raw = self.aesimg(raw)
                key = hashlib.md5(raw).hexdigest()
                img_cache[key] = raw
                return f"{self.getProxyUrl()}&type=cache&key={key}"
            except:
                return ""
        if not url.startswith('http'):
            url = f"{self.host}{url}" if url.startswith('/') else f"{self.host}/{url}"
        return f"{self.getProxyUrl()}&url={self.e64(url)}&type=img"

    def getpq(self, data):
        try:
            return pq(data)
        except:
            return pq(data.encode('utf-8'))