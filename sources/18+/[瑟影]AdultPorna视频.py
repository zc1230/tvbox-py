import re
import sys
import json
from urllib.parse import urljoin, quote
from pyquery import PyQuery as pq

sys.path.append('..')
from base.spider import Spider


class Spider(Spider):
    host = "https://nrat-vegu-gqok.adultporna-av106.com"

    def getName(self):
        return "AdultPornaAV"

    def init(self, extend=""):
        pass

    # ==================== 工具 ====================
    def _extract_id(self, url):
        m = re.search(r'/(?:voddetail|v)/(\d+)', url or '')
        return m.group(1) if m else (url or '')

    def _parse_videos(self, doc):
        videos = []
        items = doc('li .item-box')
        if len(items) == 0:
            items = doc('.item-box')
        for item in items.items():
            a = item.find('a.img-box')
            if not a or not a.attr('href'):
                continue
            href = a.attr('href')
            title = a.attr('title') or ''
            if not title:
                h2a = item.find('h2 a')
                title = h2a.attr('title') or h2a.text().strip()
            img_tag = a.find('img')
            img = ''
            if img_tag:
                img = img_tag.attr('src') or img_tag.attr('data-original') or ''
            vod_id = self._extract_id(href)
            if href:
                href = urljoin(self.host, href)
            if img:
                img = urljoin(self.host, img)
            if not title or not vod_id:
                continue
            remarks = ''
            aux = item.find('.item-auxiliary small')
            if len(aux):
                remarks = aux.eq(0).text().strip()
            if not remarks:
                remarks = '视频'
            videos.append({
                'vod_id': vod_id,
                'vod_name': title,
                'vod_pic': img,
                'vod_remarks': remarks
            })
        return videos

    def _parse_player(self, html):
        if not html:
            return None
        m = re.search(r'player_[a-zA-Z0-9_]+\s*=\s*\{', html)
        if not m:
            return None
        s = html.find('{', m.start())
        if s == -1:
            return None
        try:
            data, _ = json.JSONDecoder().raw_decode(html[s:])
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    # ==================== 首页 ====================
    def homeContent(self, filter=False):
        result = {'class': []}
        try:
            rsp = self.fetch(self.host + "/topic/")
            if not rsp or not getattr(rsp, 'text', ''):
                return result
            doc = pq(rsp.text)
            classes = []
            seen = set()
            for a in doc('a').items():
                href = a.attr('href') or ''
                name = a.text().strip()
                m = re.search(r'/t/(\d+)/?$', href)
                if m and name:
                    tid = m.group(1)
                    if tid not in seen:
                        seen.add(tid)
                        classes.append({'type_id': tid, 'type_name': name})
            result['class'] = classes
        except Exception as e:
            print(f"[91] homeContent error: {e}")
        return result

    def homeVideoContent(self):
        result = {'list': []}
        try:
            rsp = self.fetch(self.host + "/topic/")
            if rsp and getattr(rsp, 'text', ''):
                doc = pq(rsp.text)
                result['list'] = self._parse_videos(doc)
        except Exception as e:
            print(f"[91] homeVideoContent error: {e}")
        return result

    # ==================== 分类 ====================
    def categoryContent(self, tid, pg, filter, extend):
        result = {'list': [], 'page': pg, 'pagecount': 9999, 'limit': 50, 'total': 999999}
        try:
            page = int(pg or 1)
            url = f"{self.host}/t/{tid}-{page}/" if page > 1 else f"{self.host}/t/{tid}/"
            rsp = self.fetch(url)
            if not rsp or not getattr(rsp, 'text', ''):
                return result
            doc = pq(rsp.text)
            result['list'] = self._parse_videos(doc)
        except Exception as e:
            print(f"[91] categoryContent error: {e}")
        return result

    # ==================== 详情（多线路 + 多剧集） ====================
    def detailContent(self, array):
        result = {}
        if not array or not array[0]:
            return result
        try:
            aid = str(array[0])
            if aid.isdigit():
                detail_url = f"{self.host}/voddetail/{aid}/"
            elif aid.startswith('/'):
                detail_url = urljoin(self.host, aid)
            else:
                detail_url = aid

            rsp = self.fetch(detail_url)
            if not rsp or not getattr(rsp, 'text', ''):
                print(f"[91] detailContent: 获取详情页失败")
                return result
            doc = pq(rsp.text)

            title = doc('h1').eq(0).text().strip()
            if not title:
                title = doc('title').text().strip()
                title = re.sub(r'\s*\|\s*.*$', '', title)

            img = ''
            img_tag = doc('.detail-image-wrapper img').eq(0)
            if len(img_tag) == 0:
                img_tag = doc('.img-box img').eq(0)
            if len(img_tag):
                img = img_tag.attr('src') or img_tag.attr('data-original') or ''
            if img:
                img = urljoin(self.host, img)

            content = ''
            c = doc('.tx-text').eq(0)
            if len(c):
                content = c.text().strip()
            else:
                c = doc('.content, .detail, .desc, .summary, .info').eq(0)
                if len(c):
                    content = c.text().strip()

            type_name = ''
            cat_a = doc('a[href^="/t/"]').eq(0)
            if len(cat_a):
                type_name = cat_a.text().strip()

            vod_year = ''
            h6 = doc('h6').eq(0).text().strip()
            m = re.search(r'(\d{4})-\d{2}-\d{2}', h6)
            if m:
                vod_year = m.group(1)

            # ===== 多线路、多剧集 =====
            froms, urls = [], []
            for idx, block in enumerate(doc('section.vod-episodes').items()):
                source = block.find('.vod-episodes-source').text().strip()
                source = re.sub(r'^播放[線线]路[：:]\s*', '', source).strip()
                if not source:
                    source = f"线路{idx + 1}"

                eps = []
                for a in block.find('a.vod-episode-link').items():
                    href = a.attr('href') or ''
                    name = a.text().strip()
                    if not href:
                        continue
                    if not name:
                        name = f"第{len(eps) + 1}集"
                    full = urljoin(self.host, href)
                    eps.append(f"{name}${full}")

                if eps:
                    base_name = source
                    n = 1
                    while source in froms:
                        n += 1
                        source = f"{base_name}{n}"
                    froms.append(source)
                    urls.append("#".join(eps))

            if not urls:
                vid = aid if aid.isdigit() else self._extract_id(aid)
                play_link = f"{self.host}/v/{vid}/"
                froms = ['视频']
                urls = [f"正片${play_link}"]

            remarks = ''
            if urls:
                remarks = f"共{len(urls[0].split('#'))}集"

            vod_id = aid if aid.isdigit() else self._extract_id(aid)
            vod = {
                'vod_id': vod_id,
                'vod_name': title,
                'vod_pic': img,
                'type_name': type_name,
                'vod_year': vod_year,
                'vod_area': '',
                'vod_remarks': remarks,
                'vod_actor': '',
                'vod_director': '',
                'vod_content': content,
                'vod_play_from': "$$$".join(froms),
                'vod_play_url': "$$$".join(urls),
            }
            print(f"[91] detailContent: {title[:30]} | 线路={froms} | 首线路集数={len(urls[0].split('#'))}")
            result['list'] = [vod]
        except Exception as e:
            print(f"[91] detailContent error: {e}")
            import traceback
            traceback.print_exc()
        return result

    # ==================== 播放 ====================
    def playerContent(self, flag, id, vipFlags):
        result = {}
        try:
            if not id:
                return result

            if id.isdigit():
                play_url = f"{self.host}/v/{id}/"
            elif id.startswith('http'):
                play_url = id
            elif id.startswith('/'):
                play_url = urljoin(self.host, id)
            else:
                play_url = id

            rsp = self.fetch(play_url)
            html = getattr(rsp, 'text', '') if rsp else ''

            data = self._parse_player(html)
            if data:
                url = data.get('url') or ''
                if isinstance(url, str) and url:
                    if url.startswith('//'):
                        url = 'https:' + url
                    elif url.startswith('/'):
                        url = urljoin(self.host, url)
                    low = url.lower()
                    if url.startswith('http') and (
                        '.m3u8' in low or '.mp4' in low or 'm3u8?' in low
                    ):
                        print(f"[91] playerContent: 直链 {url[:90]}")
                        result["parse"] = 0
                        result["playUrl"] = ''
                        result["url"] = url
                        result["header"] = {
                            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                                          'AppleWebKit/537.36 (KHTML, like Gecko) '
                                          'Chrome/120.0.0.0 Safari/537.36',
                            'Referer': play_url,
                            'Origin': self.host,
                        }
                        return result

            print(f"[91] playerContent: 未解析到直链，回退播放页")
            result["parse"] = 1
            result["playUrl"] = ''
            result["url"] = play_url
            result["header"] = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                              'AppleWebKit/537.36 (KHTML, like Gecko) '
                              'Chrome/120.0.0.0 Safari/537.36',
                'Referer': self.host + '/',
            }
        except Exception as e:
            print(f"[91] playerContent error: {e}")
            import traceback
            traceback.print_exc()
        return result

    # ==================== 搜索 ====================
    def searchContent(self, key, quick, page='1'):
        result = {'list': [], 'page': page, 'pagecount': 9999, 'limit': 50, 'total': 999999}
        try:
            p = int(page or 1)
            q = quote(key)
            if p > 1:
                url = f"{self.host}/s/wd/{q}/{p}"
            else:
                url = f"{self.host}/s/wd/{q}"
            rsp = self.fetch(url)
            if not rsp or not getattr(rsp, 'text', ''):
                url = f"{self.host}/s/?wd={q}"
                rsp = self.fetch(url)
            if rsp and getattr(rsp, 'text', ''):
                doc = pq(rsp.text)
                result['list'] = self._parse_videos(doc)
        except Exception as e:
            print(f"[91] searchContent error: {e}")
        return result

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return {}