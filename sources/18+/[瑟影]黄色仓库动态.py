# -*- coding: utf-8 -*-
import sys, re, json, base64, threading, time, random
import requests, urllib3
from requests.adapters import HTTPAdapter
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from urllib.parse import unquote, quote, urljoin, urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError as FuturesTimeout

urllib3.disable_warnings()
sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except ImportError:
    class BaseSpider: pass

# ===== 图片代理 =====
_proxy_port = 0; _proxy_started = False
_proxy_session = requests.Session()
_proxy_session.verify = False
_adapter = HTTPAdapter(pool_connections=20, pool_maxsize=50)
_proxy_session.mount('http://', _adapter)
_proxy_session.mount('https://', _adapter)

class _ThreadedHTTPServer(ThreadingMixIn, HTTPServer): daemon_threads = True
class _ProxyHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            real_url = unquote(self.path[1:])
            if not real_url or not real_url.startswith('http'): self.send_response(404); self.end_headers(); return
            r = _proxy_session.get(real_url, headers={'User-Agent':'Mozilla/5.0','Referer':'http://hsck.tv/'}, timeout=15, verify=False)
            ct = r.headers.get('Content-Type','image/jpeg')
            self.send_response(200); self.send_header('Content-Type',ct)
            self.send_header('Content-Length',len(r.content)); self.send_header('Access-Control-Allow-Origin','*')
            self.end_headers(); self.wfile.write(r.content)
        except: self.send_response(404); self.end_headers()
    def log_message(self, format, *args): pass
def _start_proxy():
    global _proxy_port, _proxy_started
    if _proxy_started: return
    import socket
    sk = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sk.bind(('127.0.0.1',0)); _proxy_port = sk.getsockname()[1]; sk.close()
    server = _ThreadedHTTPServer(('127.0.0.1',_proxy_port), _ProxyHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    _proxy_started = True

# ===== 预编译正则 =====
_RE_LI        = re.compile(r'<li[^>]*>(.*?)</li>', re.S)
_RE_H4_TITLE  = re.compile(r'<h4[^>]*class="title"[^>]*>\s*<a[^>]*>(.*?)</a>', re.S)
_RE_PIC_TEXT  = re.compile(r'<span[^>]*class="[^"]*pic-text[^"]*">(.*?)</span>', re.S)
_RE_TITLE_ATTR= re.compile(r'title="([^"]+)"')
_RE_INNER_A   = re.compile(r'<a[^>]*>(.*?)</a>', re.S)
_RE_DATA_ORIG = re.compile(r'data-original="([^"]+)"')
_RE_V5_VID    = re.compile(r'/(?:v5|vodplay)/(\d+)')

# ===== Spider =====
class Spider(BaseSpider):
    session = requests.Session()
    HOSTS = [
        'https://hscangku.com',
        'https://456260.xyz',
        'https://567955.xyz',
        'http://hsck.net',
        'http://hsck.us',
        'http://6590ck.cc',
    ]
    DEFAULT_CATEGORIES = [
        {'type_id':'1','type_name':'日韩AV'},{'type_id':'2','type_name':'国产系列'},
        {'type_id':'3','type_name':'欧美'},{'type_id':'4','type_name':'成人动漫'},
        {'type_id':'8','type_name':'无码中文字幕'},{'type_id':'9','type_name':'有码中文字幕'},
        {'type_id':'10','type_name':'日本无码'},{'type_id':'7','type_name':'日本有码'},
        {'type_id':'26','type_name':'骑兵破解'},{'type_id':'15','type_name':'国产视频'},
        {'type_id':'21','type_name':'欧美高清'},{'type_id':'22','type_name':'动漫剧情'}
    ]

    def __init__(self):
        super().__init__()
        self._debug = True
        self._categories_cache = list(self.DEFAULT_CATEGORIES)
        self._home_html = ''
        self._home_time = 0
        self._list_cache = {}
        ad = HTTPAdapter(pool_connections=20, pool_maxsize=50)
        self.session.mount('http://', ad)
        self.session.mount('https://', ad)
        t0 = time.time()
        self.host = self._detect_working_host()
        self._log(f'当前域名: {self.host} (探测耗时 {time.time()-t0:.2f}s)')

    def _log(self, msg):
        if self._debug: print(f'[hsck] {msg}')

    # ===== 并发探测 =====
    def _detect_working_host(self):
        def probe(host):
            s = requests.Session()
            s.verify = False
            s.mount('http://', HTTPAdapter(pool_connections=5, pool_maxsize=10))
            s.mount('https://', HTTPAdapter(pool_connections=5, pool_maxsize=10))
            s.headers.update(self._get_headers(host + '/'))
            try:
                r = s.get(host, timeout=4, verify=False, allow_redirects=True)
                if r.status_code != 200 or len(r.text) < 2000:
                    return None
                final_host = r.url.rstrip('/')
                home_html = r.text
                r2 = s.get(f'{final_host}/vodtype/1-1.html',
                           timeout=4, verify=False, allow_redirects=True)
                if r2.url.rstrip('/').endswith(('.com','.xyz','.net','.us','.cc','.space')) \
                   and urlparse(r2.url).path in ('', '/'):
                    return None
                if len(r2.text) > 2000:
                    return (final_host, home_html)
            except Exception:
                return None
            finally:
                try: s.close()
                except: pass
            return None

        ex = ThreadPoolExecutor(max_workers=len(self.HOSTS))
        futures = [ex.submit(probe, h) for h in self.HOSTS]
        try:
            for fut in as_completed(futures, timeout=12):
                try:
                    res = fut.result()
                except Exception:
                    continue
                if res:
                    final_host, home_html = res
                    self._home_html = home_html
                    self._home_time = time.time()
                    self._log(f'探测成功: {final_host} (首页:{len(home_html)})')
                    for f in futures: f.cancel()
                    ex.shutdown(wait=False)
                    return final_host
        except FuturesTimeout:
            self._log('探测总超时')
        except Exception as e:
            self._log(f'探测异常: {e}')
        for f in futures: f.cancel()
        ex.shutdown(wait=False)
        self._log(f'全部探测失败，回退 {self.HOSTS[0]}')
        return self.HOSTS[0]

    def getName(self): return 'hsck'
    def isVideoFormat(self, url): return '.m3u8' in url or '.mp4' in url or '.ts' in url or url.startswith('magnet:')
    def manualVideoCheck(self): return False
    def destroy(self): pass
    def localProxy(self, param): return [404, 'text/plain', '']

    def init(self, extend=''):
        self.session.verify = False
        self.session.headers.update(self._get_headers())
        _start_proxy()
        text = self._home_html
        if not text or len(text) < 2000:
            text = self._fetch(self.host + '/')
            self._home_html = text
            self._home_time = time.time()
        if text and len(text) > 2000:
            self._update_categories(text)
        else:
            self._log('首页加载失败，使用默认分类')

    def _get_headers(self, referer=None):
        return {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Referer': referer or (getattr(self, 'host', '') + '/')
        }

    def _proxy_url(self, url):
        if not url: return ''
        if url.startswith('http://127.0.0.1'): return url
        return f'http://127.0.0.1:{_proxy_port}/{quote(url, safe="")}'

    def _fetch(self, url, referer=None, retries=2):
        if not url.startswith('http'): url = urljoin(self.host, url)
        for attempt in range(retries):
            try:
                headers = self._get_headers(referer or self.host + '/')
                r = self.session.get(url, headers=headers, timeout=10, verify=False)
                final_url = r.url
                parsed_final = urlparse(final_url)
                parsed_req = urlparse(url)
                if parsed_final.netloc != parsed_req.netloc:
                    new_host = f'{parsed_final.scheme}://{parsed_final.netloc}'
                    self._log(f'域名跳转: {parsed_req.netloc} -> {parsed_final.netloc}')
                    self.host = new_host
                    if parsed_final.path in ('', '/'):
                        corrected_url = urljoin(new_host, parsed_req.path + ('?' + parsed_req.query if parsed_req.query else ''))
                        r = self.session.get(corrected_url, headers=self._get_headers(referer or new_host + '/'), timeout=10, verify=False)
                        final_url = r.url
                if r.status_code == 200 and len(r.text) > 1000:
                    r.encoding = 'utf-8'
                    self._log(f'请求成功: {url} -> {final_url} ({len(r.text)})')
                    return r.text
            except Exception as e:
                self._log(f'请求失败[{attempt+1}]: {url} - {e}')
            if attempt < retries - 1:
                time.sleep(0.3)
        tried = 0
        for h in self.HOSTS:
            if h == self.host or tried >= 2: continue
            tried += 1
            try:
                new_url = urljoin(h, urlparse(url).path + ('?'+urlparse(url).query if urlparse(url).query else ''))
                r = self.session.get(new_url, headers=self._get_headers(referer or h+'/'), timeout=8)
                if r.status_code == 200 and len(r.text) > 1000:
                    self.host = h
                    r.encoding = 'utf-8'
                    self._log(f'切换域名成功: {h}')
                    return r.text
            except: pass
        return ''

    @staticmethod
    def _decode_b64(s):
        try: return base64.b64decode(s).decode('utf-8')
        except: return s

    # ===== 分类 =====
    def _update_categories(self, text):
        seen_ids = {c['type_id'] for c in self._categories_cache}
        seen_names = {c['type_name'] for c in self._categories_cache}
        def clean_title(raw): return re.sub(r'<[^>]+>', '', raw).strip().replace(' ', '')
        menus = re.findall(r'<ul[^>]*class=["\'][^"\']*(?:pannel__menu|header__menu)[^"\']*["\'][^>]*>(.*?)</ul>', text, re.S)
        scope = '\n'.join(menus) if menus else text
        links = re.findall(r'<a[^>]+href=["\']/vodtype/(\d+)(?:-\d+)?\.html["\'][^>]*>(.*?)</a>', scope, re.S)
        for tid, raw_name in links:
            name = clean_title(re.sub(r'\d+', '', raw_name))
            if not name or name in seen_names or name in ['首页','留言','求片','APP','专题','排行榜','最新']: continue
            if tid not in seen_ids:
                self._categories_cache.append({'type_id': tid, 'type_name': name})
                seen_ids.add(tid); seen_names.add(name)

    def _get_category_name(self, tid):
        for cat in self._categories_cache:
            if cat['type_id'] == str(tid): return cat['type_name']
        return f'分类_{tid}'

    # ===== 列表解析 =====
    def _parse_list(self, html):
        if not html: return []
        items, seen_vids = [], set()
        for card in _RE_LI.findall(html):
            if 'stui-vodlist__box' not in card or 'pa-thumb' in card:
                continue
            a_match = re.search(r'<a[^>]+href="([^"]+)"', card)
            if not a_match: continue
            href = a_match.group(1).strip()
            if not (href.startswith('/v5/') or href.startswith('/vodplay/')):
                continue
            vm = _RE_V5_VID.search(href)
            if not vm: continue
            vid = vm.group(1)
            if vid in seen_vids: continue
            seen_vids.add(vid)
            title = ''
            h4 = _RE_H4_TITLE.search(card)
            if h4:
                title = h4.group(1).strip()
            else:
                t_attr = _RE_TITLE_ATTR.search(card)
                if t_attr:
                    title = t_attr.group(1).strip()
                else:
                    inner = _RE_INNER_A.search(card)
                    if inner:
                        title = re.sub(r'<[^>]+>', '', inner.group(1)).strip()
            if not title: title = vid
            pic = ''
            img = _RE_DATA_ORIG.search(card)
            if img:
                pic = img.group(1)
                if pic.startswith('//'): pic = 'http:' + pic
                elif pic.startswith('/'): pic = self.host + pic
            remarks = ''
            ts = _RE_PIC_TEXT.search(card)
            if ts: remarks = re.sub(r'<[^>]+>', '', ts.group(1)).strip()
            items.append({'vod_id': vid, 'vod_name': title,
                          'vod_pic': self._proxy_url(pic), 'vod_remarks': remarks})
        self._log(f'解析到 {len(items)} 个视频')
        return items

    # ===== 【新增】宽松搜索解析（不依赖 stui-vodlist__box 与 /v5/ 前缀） =====
    def _parse_search_list(self, html):
        if not html: return []
        items, seen_vids = [], set()
        for card in _RE_LI.findall(html):
            if 'pa-thumb' in card: continue
            # 允许 /v5/ /vodplay/ /voddetail/ 三种详情链接
            a_match = re.search(
                r'<a[^>]+href="([^"]*?(?:/v5/|/voddetail/|/vodplay/)\d+[^"]*)"', card)
            if not a_match: continue
            href = a_match.group(1).strip()
            vm = re.search(r'/(?:v5|vodplay|voddetail)/(\d+)', href)
            if not vm: continue
            vid = vm.group(1)
            if vid in seen_vids: continue
            seen_vids.add(vid)

            # 标题多级回退
            title = ''
            t_attr = _RE_TITLE_ATTR.search(card)
            if t_attr: title = t_attr.group(1).strip()
            if not title:
                h4 = re.search(r'<h4[^>]*>\s*<a[^>]*>(.*?)</a>', card, re.S)
                if h4: title = re.sub(r'<[^>]+>', '', h4.group(1)).strip()
            if not title:
                inner = _RE_INNER_A.search(card)
                if inner: title = re.sub(r'<[^>]+>', '', inner.group(1)).strip()
            if not title: title = vid

            # 封面（data-original / data-src / src 都兼容）
            pic = ''
            img = re.search(r'(?:data-original|data-src|src)="([^"]+)"', card)
            if img:
                pic = img.group(1)
                if pic.startswith('//'): pic = 'http:' + pic
                elif pic.startswith('/'): pic = self.host + pic

            # 备注
            remarks = ''
            ts = _RE_PIC_TEXT.search(card)
            if ts: remarks = re.sub(r'<[^>]+>', '', ts.group(1)).strip()

            items.append({'vod_id': vid, 'vod_name': title,
                          'vod_pic': self._proxy_url(pic), 'vod_remarks': remarks})
        return items

    def _get_list(self, tid, page):
        key = (str(tid), str(page))
        now = time.time()
        c = self._list_cache.get(key)
        if c and now - c[0] < 30:
            return c[1]
        url = f'{self.host}/vodtype/{tid}-{page}.html'
        html = self._fetch(url, referer=f'{self.host}/vodtype/{tid}-1.html')
        items = self._parse_list(html) if html else []
        self._list_cache[key] = (now, items)
        return items

    # ===== 首页/分类 =====
    def homeContent(self, filter):
        text = self._home_html
        if not text or len(text) < 2000:
            text = self._fetch(self.host + '/')
            self._home_html = text
            self._home_time = time.time()
        if text and len(text) > 2000:
            self._update_categories(text)
        cats = self._categories_cache
        items = self._parse_list(text) if text else []
        if not items and cats:
            items = self._get_list(cats[0]['type_id'], 1)
        return {'class': cats, 'filters': {}, 'type': '影视',
                'list': items, 'page': 1, 'pagecount': 1,
                'limit': len(items), 'total': len(items)}

    def homeVideoContent(self):
        if self._home_html:
            items = self._parse_list(self._home_html)
            if items:
                return {'list': items}
        if self._categories_cache:
            return {'list': self._get_list(self._categories_cache[0]['type_id'], 1)}
        return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if pg else 1
        items = self._get_list(tid, page)
        return {'list': items, 'page': page, 'pagecount': page + 1,
                'limit': len(items), 'total': page + 1}

    # ===== 详情 =====
    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, list) else ids)
        detail = self._fetch_detail(vid)
        if not detail:
            detail = {'vod_id': vid, 'vod_name': f'视频_{vid}', 'vod_pic': '',
                      'vod_play_from': '在线播放',
                      'vod_play_url': f'线路1${self.host}/v5/{vid}-1-1.html',
                      'vod_content': ''}
        else:
            if not detail.get('vod_name'):
                detail['vod_name'] = f'视频_{vid}'
        return {'list': [detail]}

    def _fetch_detail(self, vid):
        url = f'{self.host}/v5/{vid}-1-1.html'
        html = self._fetch(url, referer=self.host)
        if not html:
            url = f'{self.host}/voddetail/{vid}.html'
            html = self._fetch(url, referer=self.host)
        return self._parse_detail(html, vid) if html else None

    def _parse_detail(self, html, vid):
        title = ''
        m = re.search(r'<title>(.*?)</title>', html, re.S)
        if m:
            full_title = m.group(1).strip()
            parts = full_title.split(' - ')
            title = (' - '.join(parts[:-1]) if len(parts) >= 2 else full_title).strip()
        if not title:
            for h3 in re.findall(r'<h3[^>]*class="title"[^>]*>(.*?)</h3>', html, re.S):
                clean = re.sub(r'<[^>]+>', '', h3).strip()
                if clean and clean not in ('目录', '精选内容', ''):
                    title = clean; break
        if not title:
            m = re.search(r'<h1[^>]*class="title"[^>]*>(.*?)</h1>', html, re.S)
            if m: title = re.sub(r'<[^>]+>', '', m.group(1)).strip()
        if not title: title = f'视频_{vid}'

        cover = ''
        m = _RE_DATA_ORIG.search(html)
        if m: cover = m.group(1)

        aid = asid = anid = ak = ''
        for var in ['AID', 'ASID', 'ANID', 'AK']:
            for p in (rf"var\s+{var}\s*=\s*'([^']+)'", rf"{var}\s*=\s*'([^']+)'",
                      rf'var\s+{var}\s*=\s*"([^"]+)"', rf'{var}\s*=\s*"([^"]+)"'):
                v = re.search(p, html)
                if v:
                    if var == 'AID': aid = v.group(1)
                    elif var == 'ASID': asid = v.group(1)
                    elif var == 'ANID': anid = v.group(1)
                    elif var == 'AK': ak = v.group(1)
                    break

        play_url = f'{self.host}/v5/{vid}-1-1.html'
        if aid and ak:
            play_url += f'?aid={aid}&asid={asid}&anid={anid}&ak={ak}'

        return {
            'vod_id': vid, 'vod_name': title,
            'vod_pic': self._proxy_url(cover) if cover else '',
            'vod_play_from': '在线播放',
            'vod_play_url': f'线路1${play_url}',
            'vod_content': title,
        }

    # ===== 播放器 =====
    def playerContent(self, flag, id, vipFlags=None):
        self._log(f'playerContent: id={id[:120] if len(id) > 120 else id}')
        if '.m3u8' in id or '.mp4' in id:
            return {'parse': 0, 'url': id, 'header': {'User-Agent': 'Mozilla/5.0', 'Referer': self.host}}

        detail_url = id
        html = ''
        if id.startswith(self.host):
            html = self._fetch(id, referer=self.host)
        elif 'aid=' not in id:
            vm = re.search(r'/(\d+)-1-1\.html', id)
            if vm:
                detail_url = f'{self.host}/v5/{vm.group(1)}-1-1.html'
                html = self._fetch(detail_url, referer=self.host)

        if html:
            m = re.search(r'["\'](https?://[^\s"\'<>]+\.(?:m3u8|mp4)[^\s"\'<>]*)["\']', html)
            if m:
                return {'parse': 0, 'url': m.group(1), 'header': {'Referer': self.host}}
            m3u8 = self._extract_player_aaaa(html)
            if m3u8:
                return {'parse': 0, 'url': m3u8, 'header': {'Referer': self.host}}

        aid = asid = anid = ak = ''
        if 'aid=' in id:
            try:
                ps = dict(p.split('=') for p in id.split('?')[1].split('&'))
                aid = ps.get('aid',''); asid = ps.get('asid','1')
                anid = ps.get('anid','1'); ak = ps.get('ak','')
            except: pass
        elif html:
            for var in ['AID', 'ASID', 'ANID', 'AK']:
                for p in (rf"var\s+{var}\s*=\s*'([^']+)'", rf"{var}\s*=\s*'([^']+)'",
                          rf'var\s+{var}\s*=\s*"([^"]+)"', rf'{var}\s*=\s*"([^"]+)"'):
                    v = re.search(p, html)
                    if v:
                        if var == 'AID': aid = v.group(1)
                        elif var == 'ASID': asid = v.group(1)
                        elif var == 'ANID': anid = v.group(1)
                        elif var == 'AK': ak = v.group(1)
                        break

        if aid and ak:
            count_url = self.host + '/static/count.php'
            data = {
                'id': aid, 'sid': asid, 'nid': anid, 'tk': ak, 'g': '1',
                'x': random.randint(100, 800), 'y': random.randint(100, 600),
                'dt': random.randint(2000, 5000),
                'sw': 1920, 'sh': 1080, 'tz': -480, 't': int(time.time()*1000)
            }
            headers = self._get_headers(referer=detail_url)
            headers.update({'X-Requested-With': 'XMLHttpRequest',
                            'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                            'Origin': self.host})
            for retry in range(2):
                try:
                    r = self.session.post(count_url, data=data, headers=headers, timeout=10)
                    if r.status_code == 200:
                        try:
                            resp = r.json()
                        except:
                            t = r.text.strip()
                            if t.startswith('{'): resp = json.loads(t)
                            else:
                                try: resp = json.loads(base64.b64decode(t).decode('utf-8'))
                                except: resp = {'ok': False}
                        if resp.get('ok') and resp.get('u'):
                            real_url = base64.b64decode(resp['u']).decode('utf-8')
                            if real_url.startswith('http'):
                                return {'parse': 0, 'url': real_url, 'header': {'Referer': self.host}}
                except Exception as e:
                    self._log(f'count.php 失败: {e}')
                time.sleep(0.3)

        if html:
            all_urls = re.findall(r'(https?://[^\s"\'<>]+\.(?:m3u8|mp4|ts)[^\s"\'<>]*)', html)
            if all_urls:
                return {'parse': 0, 'url': all_urls[0], 'header': {'Referer': self.host}}

        return {'parse': 1, 'url': detail_url, 'header': {'User-Agent': 'Mozilla/5.0', 'Referer': self.host}}

    def _extract_player_aaaa(self, html):
        m = re.search(r'var\s+player_aaaa\s*=\s*({.*?});', html, re.S)
        if not m: m = re.search(r'player_aaaa\s*=\s*({.*?});', html, re.S)
        if m:
            try:
                cfg = json.loads(m.group(1).replace('\\/', '/'))
                url = cfg.get('url')
                if url and '.m3u8' in url:
                    if not url.startswith('http'): url = urljoin(self.host, url)
                    return url
            except: pass
        return None

    # ===== 【修复】搜索 =====
    def searchContent(self, key, quick, pg='1'):
        page = int(pg) if pg else 1
        if page < 1: page = 1
        qkey = quote(key, safe='')

        # 多模板，10 横杠是苹果CMS v10 标准伪静态格式
        templates = [
            f'{self.host}/vodsearch/{qkey}----------{page}---.html',
            f'{self.host}/index.php/vod/search/page/{page}/wd/{qkey}.html',
            f'{self.host}/index.php/vod/search.html?wd={qkey}&page={page}',
            f'{self.host}/vodsearch/-------------.html?wd={qkey}&page={page}',
        ]

        items = []
        for url in templates:
            self._log(f'搜索尝试: {url}')
            html = self._fetch(url, referer=self.host + '/')
            if not html or len(html) < 1000:
                continue
            # 先严格解析（列表模板），为空则宽松解析（搜索模板可能不同）
            items = self._parse_list(html)
            if not items:
                items = self._parse_search_list(html)
            if items:
                self._log(f'搜索命中 {len(items)} 条: {url}')
                break

        if not items:
            self._log(f'搜索全部模板无结果: {key}')
            return {'list': [], 'page': page, 'pagecount': page, 'limit': 0, 'total': 0}

        return {'list': items, 'page': page, 'pagecount': page + 1,
                'limit': len(items), 'total': len(items)}