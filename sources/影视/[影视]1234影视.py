# coding=utf-8
import sys, re, json, ssl, gzip
import urllib.request as ur
from urllib.parse import unquote, quote

sys.path.append('..')
try:
    from base.spider import Spider
except ImportError:
    class Spider:
        def __init__(self, extend=''):
            pass

        def fetch(self, url, headers=None, timeout=10):
            return ''

CTX = ssl._create_unverified_context()


class Spider(Spider):
    name = '1234影视'
    host = 'https://www.1234sp.cc'
    ua = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36')
    proxy = 'https://ttss.langfeng888.com'
    lunli_cdn = 'https://imgcdn.u8-jj1dth16b1n1aay.xyz'

    CATEGORIES = {
        'A2xeflx0UY1tu': '连续剧',
        'A2mOC0y4HbZ3l': '电影',
        'A2ttqWI1YGgTu': '动漫',
        'A2b7iFz0ozYru': '综艺',
        'A2XMt0K0jbHHd': '伦理',
    }

    _filter_cache = {}
    _ep_name_cache = {}      # 未删减线路剧集名缓存

    def __init__(self, extend=''):
        self.extend = extend

    def init(self, extend=''):
        if extend:
            self.extend = extend
        return True

    def getName(self):
        return self.name

    # ---------------- 基础请求 ----------------
    def _get(self, url, referer='', retry=2):
        for _ in range(retry):
            try:
                h = {
                    'User-Agent': self.ua,
                    'Accept': 'text/html,application/xhtml+xml,*/*',
                    'Accept-Encoding': 'gzip'
                }
                if referer:
                    h['Referer'] = referer
                r = ur.urlopen(ur.Request(url, headers=h), timeout=15, context=CTX)
                b = r.read()
                if str(r.headers.get('Content-Encoding', '')).lower() == 'gzip':
                    try:
                        b = gzip.decompress(b)
                    except Exception:
                        pass
                return b.decode('utf-8', 'ignore')
            except Exception:
                continue
        return ''

    def _jget(self, url, referer=''):
        try:
            h = {'User-Agent': self.ua, 'Accept': 'application/json'}
            if referer:
                h['Referer'] = referer
            r = ur.urlopen(ur.Request(url, headers=h), timeout=15, context=CTX)
            return json.loads(r.read().decode('utf-8', 'ignore'))
        except Exception:
            return {}

    def _fix(self, u):
        return (u or '').replace('&amp;', '&').strip()

    def _clean_text(self, s):
        """去掉 HTML 标签和多余空白，得到纯文本"""
        return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', s or '')).strip()

    # ---------------- 剧集命名（通用） ----------------
    def _ep_default_name(self, ep_no):
        """占位集数的兜底命名：第01集"""
        try:
            n = int(ep_no)
        except Exception:
            return str(ep_no)
        return '第%02d集' % n

    def _is_ep_placeholder(self, name, ep_no=None):
        """判断剧集名是否为无意义的占位文本"""
        n = re.sub(r'\s+', '', name or '')
        if not n:
            return True
        if n in ('立即播放', '播放', '点击播放', '在线播放', '观看', '详情'):
            return True
        if re.fullmatch(r'\d+', n):
            return True
        if re.fullmatch(r'第?[\d零一二三四五六七八九十百千]+[集话期]', n):
            return True
        if re.fullmatch(r'(?i)ep\s*\d+', n):
            return True
        return False

    def _clean_ep_name(self, name):
        """
        清洗剧集名：
          『下一集 粤语中字 →』  →  『粤语中字』
        去掉：上一集/下一集/上集/下集/播放/详情 等导航文本，
              以及首尾的箭头、标点、符号。
        """
        s = self._clean_text(name)
        # 去掉导航词（替换为空格，避免粘连相邻文字）
        s = re.sub(
            r'(上一集|下一集|上集|下集|上一页|下一页|上一部|下一部|'
            r'播放|详情|点击播放|在线播放|立即播放)',
            ' ', s)
        # 去掉首尾的箭头和各类标点符号
        edge = r'[\s\-_·•:：/\\|、,，.。;；!！?？~～→←↑↓⇒⇐»«>＞<＜《》【】\[\]()（）"\']+'
        s = re.sub(r'^%s' % edge, '', s)
        s = re.sub(r'%s$' % edge, '', s)
        # 合并中间多余空白
        s = re.sub(r'\s+', ' ', s).strip()
        return s

    # ---------------- 未删减线路（线路1）剧集命名 ----------------
    def _parse_line_episodes(self, html, vid, line_no):
        """从播放页 HTML 里解析 {集号: 剧集名}（导航名清洗后为空则跳过）"""
        out = {}
        if not html:
            return out
        v = re.escape(str(vid))
        l = re.escape(str(line_no))
        pats = [
            # 标准剧集链接：/p/{vid}/{line}/{ep}.html
            r'<a\b[^>]*href=["\'](?:https?://[^"\']+)?/p/%s/%s/(\d+)\.html[^"\']*["\'][^>]*>(.*?)</a>'
            % (v, l),
            # 相对链接兜底：href="2.html"
            r'<a\b[^>]*href=["\'](?:\./)?(\d+)\.html[^"\']*["\'][^>]*>(.*?)</a>',
        ]
        for pat in pats:
            for m in re.finditer(pat, html, re.S | re.I):
                try:
                    ep = int(m.group(1))
                except Exception:
                    continue
                name = self._clean_ep_name(m.group(2))
                # 清洗后为空说明是纯导航链接，跳过
                if not name:
                    continue
                if ep not in out:
                    out[ep] = name
            if out:
                break
        return out

    def _fetch_line_names(self, vid, line_no):
        """进该线路播放页，一次性抓取该线路全部剧集的真实名称"""
        key = '%s|%s' % (vid, line_no)
        cache = Spider._ep_name_cache
        if key in cache:
            return cache[key]
        names = {}
        ref = '%s/v/%s.html' % (self.host, vid)
        # 任意一集的播放页都带有整条线路的剧集列表，逐集尝试直到拿到
        for ep in (1, 2, 3):
            page = '%s/p/%s/%s/%d.html' % (self.host, vid, line_no, ep)
            html = self._get(page, referer=ref)
            if not html:
                continue
            names = self._parse_line_episodes(html, vid, line_no)
            if names:
                break
        cache[key] = names
        return names

    # ---------------- 视频嗅探 ----------------
    def _sniff_video(self, text):
        if not text:
            return ''
        patterns = [
            r'<video[^>]+src=["\']([^"\']+)["\']',
            r'<source[^>]+src=["\']([^"\']+)["\']',
            r'["\'](https?://[^"\']+\.(?:m3u8|mp4)(?:\?[^"\']*)?)["\']',
            r'(?:file|url|src|video|source|playUrl|play_url|m3u8)\s*[:=]\s*["\'](https?://[^"\']+)["\']',
            r'["\'](https?://[^"\']+/lunli/[^"\']+\.(?:m3u8|mp4)[^"\']*)["\']',
            r'(https?://[^\s"\'<>]+\.(?:m3u8|mp4)[^\s"\'<>]*)',
        ]
        for p in patterns:
            for m in re.finditer(p, text, re.I):
                u = self._fix(m.group(1))
                if u.startswith('http'):
                    return u
        return ''

    def _resolve_lunli(self, vid_param, referer=''):
        """未删减线路：通过 url 参数构造真实视频地址"""
        if not vid_param:
            return ''
        candidates = [
            '%s/lunli/%s' % (self.lunli_cdn, vid_param),
            '%s/playerx/%s' % (self.lunli_cdn, vid_param),
            '%s/player/%s' % (self.lunli_cdn, vid_param),
            '%s/video/%s' % (self.lunli_cdn, vid_param),
        ]
        for api in candidates:
            try:
                content = self._get(api, referer=referer)
            except Exception:
                content = ''
            if not content:
                continue
            head = content.lstrip()[:64].upper()
            if head.startswith('#EXTM3U'):
                return api
            if content.strip().startswith('http') and len(content.strip()) < 500:
                return content.strip().split('\n')[0].strip()
            st = content.strip()
            if st.startswith('{') or st.startswith('['):
                try:
                    d = json.loads(st)
                    if isinstance(d, dict):
                        for k in ('url', 'playUrl', 'play_url', 'src', 'video',
                                  'm3u8', 'data', 'file'):
                            v = d.get(k)
                            if isinstance(v, str) and v.startswith('http'):
                                return self._fix(v)
                            if isinstance(v, dict):
                                for k2 in ('url', 'playUrl', 'src', 'file', 'm3u8'):
                                    vv = v.get(k2)
                                    if isinstance(vv, str) and vv.startswith('http'):
                                        return self._fix(vv)
                    elif isinstance(d, list) and d:
                        for item in d:
                            if isinstance(item, str) and item.startswith('http'):
                                return item
                            if isinstance(item, dict):
                                for k in ('url', 'playUrl', 'src', 'file', 'm3u8'):
                                    if isinstance(item.get(k), str) and item[k].startswith('http'):
                                        return self._fix(item[k])
                except Exception:
                    pass
            vu = self._sniff_video(content)
            if vu:
                return vu
        try:
            player_page = '%s/playerx/?url=%s' % (self.lunli_cdn, vid_param)
            inner = self._get(player_page, referer=referer)
            vu = self._sniff_video(inner)
            if vu:
                return vu
        except Exception:
            pass
        return ''

    # ---------------- 列表解析 ----------------
    def _parse_list(self, html):
        out = []
        seen = set()
        if not html:
            return out
        for m in re.finditer(
                r'<a\s[^<>]*href=["\'](/v/([^"\']+))\.html["\']([^>]*)>',
                html, re.I):
            href = '/v/%s.html' % m.group(2)
            if href in seen:
                continue
            start = m.start()
            end = html.find('</a>', m.end())
            seg = html[start:end + 4] if end > 0 else html[start:m.end() + 600]
            img = re.search(r'<img[^>]*src=["\']([^"\']+)["\']', seg, re.I)
            if not img:
                continue
            pic = self._fix(img.group(1))
            if not pic:
                continue
            name = ''
            nm = re.search(r'alt=["\']([^"\']*)["\']', seg, re.I)
            if nm:
                name = nm.group(1)
            if not name:
                nm2 = re.search(r'title=["\']([^"\']*)["\']', m.group(3), re.I)
                if nm2:
                    name = nm2.group(1)
            rm = re.search(r'(更新至[^<>"\']*|全集|HD中字|TC中字|第\d+集|完结)', seg)
            seen.add(href)
            out.append({
                'vod_id': m.group(2),
                'vod_name': name.strip(),
                'vod_pic': pic,
                'vod_remarks': rm.group(1) if rm else ''
            })
        return out

    # ---------------- 子分类（筛选）抓取 ----------------
    def _subcats(self, tid):
        cache = Spider._filter_cache
        if tid in cache:
            return cache[tid]
        subs = []
        html = self._get('%s/list/%s/1.html' % (self.host, tid))
        if html:
            seen = set(self.CATEGORIES.keys())
            seen.add(tid)
            for m in re.finditer(
                    r'<a[^>]+href=["\']/list/([A-Za-z0-9]+)/1\.html["\'][^>]*>([^<>]+)</a>',
                    html):
                sid = m.group(1)
                name = re.sub(r'\s+', ' ', m.group(2)).strip()
                if not sid or sid in seen or not name:
                    continue
                if len(name) > 12 or re.search(r'[<>{}|\\/]', name):
                    continue
                seen.add(sid)
                subs.append({'n': name, 'v': sid})
        cache[tid] = subs
        return subs

    # ---------------- TVBox 接口 ----------------
    def homeContent(self, filter=False):
        filters = {}
        for tid in self.CATEGORIES:
            try:
                subs = self._subcats(tid)
            except Exception:
                subs = []
            if subs:
                filters[tid] = [{
                    'key': 'sub',
                    'name': '类型',
                    'value': [{'n': '全部', 'v': ''}] + subs
                }]
        return {
            'class': [{'type_id': k, 'type_name': v}
                      for k, v in self.CATEGORIES.items()],
            'filters': filters
        }

    def homeVideoContent(self):
        return {'list': self._parse_list(self._get(self.host + '/'))[:72]}

    def categoryContent(self, tid, pg='1', filter=False, extend=None):
        try:
            page = max(1, int(str(pg)))
        except Exception:
            page = 1
        tid = str(tid or '').strip()
        if tid not in self.CATEGORIES:
            for k, v in self.CATEGORIES.items():
                if v == tid:
                    tid = k
                    break
        if extend:
            sub = ''
            if isinstance(extend, dict):
                sub = str(extend.get('sub', '') or '').strip()
            elif isinstance(extend, str):
                sub = extend.strip()
            if sub:
                tid = sub
        html = self._get('%s/list/%s/%s.html' % (self.host, tid, page))
        items = self._parse_list(html)
        nxt = bool(re.search(
            r'href=["\'][^"\']*/%s/%d\.html["\']' % (re.escape(tid), page + 1),
            html or ''))
        total = 0
        tm = re.search(r'共\s*(\d+)\s*[部条]', html or '')
        if tm:
            try:
                total = int(tm.group(1))
            except Exception:
                total = 0
        return {
            'list': items,
            'page': page,
            'pagecount': page + 1 if (nxt or len(items) >= 20) else page,
            'limit': 36,
            'total': total
        }

    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, list) else ids)
        vod = {
            'vod_id': vid, 'vod_name': '', 'vod_pic': '', 'vod_remarks': '',
            'vod_year': '', 'vod_area': '', 'vod_director': '', 'vod_actor': '',
            'vod_content': '', 'vod_play_from': '', 'vod_play_url': ''
        }
        if not vid:
            return {'list': [vod]}

        html = self._get('%s/v/%s.html' % (self.host, vid))
        if not html:
            return {'list': [vod]}

        # 基础信息
        hm = re.search(r'<h1[^>]*>([^<>]+)</h1>', html, re.I)
        if hm:
            vod['vod_name'] = hm.group(1).strip()
        if not vod['vod_name']:
            tm = re.search(r'<title>([^<>]+?)\s*(?:在线观看|-|\|)', html, re.I)
            if tm:
                vod['vod_name'] = tm.group(1).strip()

        pm = re.search(r'<img[^>]*src=["\']([^"\']+)["\']', html, re.I)
        if pm:
            vod['vod_pic'] = self._fix(pm.group(1))

        for k, pat in [
            ('vod_director', r'<dt>\s*导演\s*</dt>\s*<dd>([^<]*)</dd>'),
            ('vod_actor', r'<dt>\s*主演\s*</dt>\s*<dd>([^<]*)</dd>'),
        ]:
            m = re.search(pat, html)
            if m:
                vod[k] = m.group(1).strip()

        m = re.search(r'<dt>\s*地区\s*/\s*年份\s*</dt>\s*<dd>([^<]*?)\s*/\s*([^<]*)</dd>', html)
        if m:
            vod['vod_area'] = m.group(1).strip()
            vod['vod_year'] = m.group(2).strip()

        m = re.search(r'<dt>\s*状态\s*</dt>\s*<dd>([^<]*)</dd>', html)
        if m:
            vod['vod_remarks'] = m.group(1).strip()

        m = re.search(r'<div[^>]*data-vod-intro[^>]*>(.*?)</div>', html, re.S)
        if m:
            intro = re.sub(r'<[^>]+>', '', m.group(1))
            vod['vod_content'] = re.sub(r'\s+', ' ', intro).strip()

        # 线路名
        line_names = {}
        for tm2 in re.finditer(
                r'data-playlist-tab=["\'](\d+)["\'][^>]*>([^<>]+)</button>', html):
            line_names[tm2.group(1)] = tm2.group(2).strip()

        # 剧集（详情页）
        line_map = {}
        seen_href = set()
        for em in re.finditer(
                r'href=["\'](/p/%s/(\d+)/(\d+)\.html)["\'][^<>]*>([^<>]+)</a>'
                % re.escape(vid), html):
            href = em.group(1)
            ln = em.group(2)
            ep = em.group(3)
            epn = em.group(4).strip()
            if href in seen_href:
                continue
            seen_href.add(href)
            line_map.setdefault(ln, []).append((int(ep), epn, href))

        # ---- 剧集名修正 ----
        for ln in list(line_map.keys()):
            eps = sorted(line_map[ln], key=lambda x: x[0])

            if ln == '1':
                # ===== 未删减线路：一律以播放页真实剧集名为准 =====
                real = self._fetch_line_names(vid, ln)
                new_eps = []
                for e, n, h in eps:
                    name = real.get(e, '')
                    # 播放页没抓到 / 抓到的是占位名，再退回详情页名字
                    if self._is_ep_placeholder(name, e):
                        name = n if not self._is_ep_placeholder(n, e) else ''
                    # 都没有就用默认名
                    if not name:
                        name = self._ep_default_name(e)
                    new_eps.append((e, name, h))
                line_map[ln] = new_eps
            else:
                # ===== 其他线路：占位名统一替换为「第XX集」=====
                new_eps = []
                for e, n, h in eps:
                    if self._is_ep_placeholder(n, e):
                        n = self._ep_default_name(e)
                    new_eps.append((e, n, h))
                line_map[ln] = new_eps

        # 组装
        froms = []
        urls = []
        used_names = {}
        for ln in sorted(line_map.keys(), key=lambda x: int(x)):
            eps = sorted(line_map[ln], key=lambda x: x[0])
            lname = line_names.get(ln) or ('线路%s' % ln)
            if lname in used_names:
                used_names[lname] += 1
                lname = '%s%d' % (lname, used_names[lname])
            else:
                used_names[lname] = 1
            froms.append(lname)
            urls.append('#'.join('%s$%s' % (e[1], e[2]) for e in eps))

        if froms:
            vod['vod_play_from'] = '$$$'.join(froms)
            vod['vod_play_url'] = '$$$'.join(urls)

        return {'list': [vod]}

    def searchContent(self, key, quick=False, pg='1'):
        try:
            page = max(1, int(str(pg)))
        except Exception:
            page = 1
        k = str(key or '').strip()
        if not k:
            return {'list': [], 'page': page}
        html = self._get('%s/?s=%s&page=%d' % (self.host, quote(k), page),
                         referer=self.host + '/')
        items = self._parse_list(html)
        if not items:
            items = self._parse_list(
                self._get('%s/search/%s/%s.html' % (self.host, quote(k), page),
                          referer=self.host + '/'))
        return {'list': items, 'page': page}

    def playerContent(self, flag, id, vipFlags=None):
        h = {'User-Agent': self.ua}
        pid = str(id or '')
        if not pid.startswith('/p/'):
            return {'parse': 0, 'url': pid, 'header': h}
        page = self.host + pid
        html = self._get(page, referer=self.host + '/')
        if not html:
            return {'parse': 1, 'url': page, 'header': h}
        m_line = re.match(r'/p/[^/]+/(\d+)/', pid)
        line_no = m_line.group(1) if m_line else ''
        m = re.search(r'<iframe[^>]*src=["\']([^"\']+)["\']', html, re.I)
        if not m:
            return {'parse': 1, 'url': page, 'header': h}
        src = self._fix(m.group(1))
        if not src.startswith('http'):
            src = 'https:' + src if src.startswith('//') else self.host + src

        # 未删减线路（线路号=1）：独立播放站点
        if line_no == '1':
            um = re.search(r'[?&]url=([^&]+)', src)
            vid_param = um.group(1) if um else ''
            video_url = self._resolve_lunli(vid_param, referer=page)
            if video_url:
                return {'parse': 0, 'url': video_url, 'header': h}
            return {'parse': 1, 'url': src, 'header': h}

        # 普通线路
        vm = re.search(r'[?&]v=([^&]+)', src)
        if vm and 'proxy/' not in src:
            d = self._jget('%s/proxy/%s' % (self.proxy, vm.group(1)))
            u = self._fix(str(d.get('url', '') or ''))
            if u:
                return {'parse': 0, 'url': u, 'header': h}
            return {'parse': 1, 'url': src, 'header': h}
        um = re.search(r'[?&]url=([^&]+)', src)
        if um:
            return {'parse': 0, 'url': unquote(self._fix(um.group(1))), 'header': h}
        return {'parse': 1, 'url': src, 'header': h}

    def isVideoFormat(self, url):
        u = str(url or '').lower()
        return any(u.endswith(x) for x in
                   ['.m3u8', '.mp4', '.ts', '.flv', '.mkv']) or u.endswith('/')

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [404, 'text/plain', '']

    def destroy(self):
        pass