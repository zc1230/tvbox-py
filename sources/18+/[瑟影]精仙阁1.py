# -*- coding: utf-8 -*-
"""
精仙阁 TVBox Spider
站点: https://fuwtrv.jxg2.buzz/ (首页 /jxg/)
形态: macCMS 风格模板站 · 服务端直渲染 · 无反爬 · 11 分类 · 单集直链
详情页即播放页: 媒体地址在内联 JS `const rawUrl = '...m3u8'`
详情页规律 /{vid}.html · 分类页 /vodtype/{tid}.html 翻页 /vodtype/{tid}-{pg}.html
搜索 /s/index.html?wd={key}
广告深度清洗: 播放流含片头/片中/片尾广告分片(异目录 Zse0Tpg8/9641kb + METHOD=NONE +
  DISCONTINUITY 标记, 另有亚秒级广告过渡帧); playerContent 经 _proxy_url 生成本地代理地址
  (统一走壳契约 do=py&type=stream&url=<b64> 协议, 基址取自壳注入 getProxyUrl/Proxy.getPort),
  壳回调 localProxy 实时清洗后以 [200, mime, bytes] 返回
  双线路: 线路1 去广告(本地代理全链路: m3u8 清洗 + 分片/KEY 二级代理透传) · 线路2 原画直链
精修: 去广线路分片/KEY/MAP 全部改走 do=py&type=seg 本地代理, 由 _serve_seg 带 Referer
  拉取二进制透传, 解决 HLS 分片不带 Referer 被 403; 主列表按 BANDWIDTH 选最高码率;
  清洗空结果回退 _fallback_clean; 清理 DISCONTINUITY-SEQUENCE/EXT-X-MAP
契约: class Spider 无继承 · 14 壳方法全实现 · 位置参数契约 · $/#/$$$ 分隔
      Python 层不调用 setCache/getCache
"""
import re
import json
import base64
import html as _html
import urllib.request
import urllib.parse
import urllib.error


class Spider:
    def __init__(self):
        self.host = 'https://fuwtrv.jxg2.buzz'
        self.home_url = self.host + '/jxg/'
        self.ua = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                   '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
        self.headers = {
            'User-Agent': self.ua,
            'Referer': self.host + '/',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Accept': '*/*',
        }
        self.pic_referer = '@Referer=' + self.host + '/'
        self._proxy_port = 9978
        self.classes = [
            ('熟母少妇', '20'), ('网红直播', '21'), ('自拍偷拍', '22'),
            ('强奸乱伦', '23'), ('高清国产', '24'), ('韩国专区', '25'),
            ('日本有码', '26'), ('日本无码', '27'), ('欧美情色', '28'),
            ('动漫卡通', '29'), ('三级伦理', '30'),
        ]

    # ================= 内部工具 =================
    def _fetch(self, url, timeout=20):
        req = urllib.request.Request(url, headers=self.headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
        for enc in ('utf-8', 'gbk', 'gb18030'):
            try:
                return data.decode(enc)
            except Exception:
                continue
        return data.decode('utf-8', 'ignore')

    def _clean(self, s):
        if not s:
            return ''
        s = _html.unescape(s)
        s = re.sub(r'<[^>]+>', '', s)
        return s.strip()

    def _parse_cards(self, html):
        items = []
        chunks = re.split(r'<div class="feature-post', html)
        for ch in chunks[1:]:
            ch = ch[:6000]
            m = re.search(r'<a href="/(\d+)\.html"[^>]*title="([^"]*)"', ch)
            if m:
                vid, title = m.group(1), m.group(2)
            else:
                m2 = re.search(r'<a href="/(\d+)\.html"', ch)
                if not m2:
                    continue
                vid = m2.group(1)
                t = re.search(r'class="post-title"[^>]*>([^<]+)<', ch)
                title = t.group(1) if t else ''
            title = self._clean(title)
            pic = ''
            pm = re.search(r'data-original="([^"]+)"', ch)
            if pm:
                pic = pm.group(1)
            else:
                sm = re.search(r'src="(https?://[^"]+)"', ch)
                if sm and not sm.group(1).startswith('data:'):
                    pic = sm.group(1)
            remark = ''
            rm = re.search(r'class="btn-l"[^>]*>\s*(?:<a[^>]*>)?([^<]+)', ch)
            if rm:
                remark = self._clean(rm.group(1))[:16]
            if vid and title:
                if pic and not pic.startswith('data:') and '@Referer=' not in pic:
                    pic = pic + self.pic_referer
                items.append({
                    'vod_id': vid,
                    'vod_name': title,
                    'vod_pic': pic,
                    'vod_remarks': remark,
                })
        seen, out = set(), []
        for it in items:
            if it['vod_id'] not in seen:
                seen.add(it['vod_id'])
                out.append(it)
        return out

    def _parse_pagecount(self, html):
        m = re.search(r'>(\d+)\s*/\s*(\d+)<', html)
        if m:
            return m.group(1), m.group(2)
        return '1', '1'

    # ================= 壳接口 =================
    def getName(self):
        return '精仙阁'

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        u = (url or '').lower()
        if '/proxy?' in u or 'key=hls/' in u or '127.0.0.1' in u:
            return True
        return u.endswith('.m3u8') or u.endswith('.mp4') or '.m3u8?' in u or '.mp4?' in u

    def manualVideoCheck(self):
        return {'code': 200, 'msg': 'ok'}

    def init(self, extend):
        return None

    def destroy(self):
        return None

    def homeContent(self, filter):
        html = self._fetch(self.home_url)
        classes = [{'type_id': tid, 'type_name': name} for name, tid in self.classes]
        items = self._parse_cards(html)
        return {'class': classes, 'list': items[:72], 'filters': {}}

    def homeVideoContent(self):
        return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg)
        if pg <= 1:
            url = '{0}/vodtype/{1}.html'.format(self.host, tid)
        else:
            url = '{0}/vodtype/{1}-{2}.html'.format(self.host, tid, pg)
        html = self._fetch(url)
        items = self._parse_cards(html)
        page, pagecount = self._parse_pagecount(html)
        return {
            'list': items,
            'page': page,
            'pagecount': pagecount,
            'limit': 90,
            'total': 999999,
        }

    def detailContent(self, ids):
        vid = ids[0]
        url = '{0}/{1}.html'.format(self.host, vid)
        html = self._fetch(url)
        title = ''
        m = re.search(r'<h1 class="heading-1"[^>]*>([^<]+)<', html)
        if m:
            title = self._clean(m.group(1))
        if not title:
            m2 = re.search(r'<title>([^-<]+)', html)
            title = self._clean(m2.group(1)) if m2 else vid
        pic = ''
        pm = re.search(r'(https?://[^"\']+/upload/vod/[^"\']+\.(?:jpg|jpeg|png|webp))', html)
        if pm:
            pic = pm.group(1) + self.pic_referer
        play_url = ''
        rm = re.search(r"const rawUrl = '([^']+\.m3u8[^']*)'", html)
        if rm:
            play_url = rm.group(1)
        else:
            fm = re.search(r'(https?://[^\s"\'$#]+\.m3u8(?:\?[^\s"\']*)?)', html)
            if fm:
                play_url = fm.group(1)
        vod = {
            'vod_id': vid,
            'vod_name': title,
            'vod_pic': pic,
            'vod_content': '',
            'vod_play_from': '精仙阁·去广告$$$精仙阁·原画',
            'vod_play_url': ('正片$%s$$$正片$%s' % (
                self._proxy_url(play_url, 'stream'), play_url)) if play_url else '',
        }
        return {'list': [vod]}

    def searchContent(self, key, quick, pg):
        q = urllib.parse.quote(key)
        url = '{0}/s/index.html?wd={1}'.format(self.host, q)
        html = self._fetch(url)
        items = self._parse_cards(html)
        page, pagecount = self._parse_pagecount(html)
        return {
            'list': items,
            'page': page,
            'pagecount': pagecount,
            'limit': 90,
            'total': 999999,
        }

    def _proxy_base(self):
        _fn = getattr(self, 'getProxyUrl', None)
        if callable(_fn):
            try:
                _u = _fn(True)
                if _u:
                    return str(_u).split('?')[0].rstrip('/')
            except Exception:
                pass
        try:
            from base.spider import Spider as _BaseSpider
            _u = _BaseSpider.getProxyUrl(self, True)
            if _u:
                return str(_u).split('?')[0].rstrip('/')
        except Exception:
            pass
        try:
            from java.lang import Class
            _port = Class.forName('com.github.catvod.Proxy').getMethod('getPort', []).invoke(None, [])
            if _port:
                return 'http://127.0.0.1:%s/proxy' % int(_port)
        except Exception:
            pass
        return 'http://127.0.0.1:%s/proxy' % self._proxy_port

    def _proxy_url(self, url, typ='stream'):
        """生成壳统一契约的本地代理地址。
        typ=stream → m3u8 清洗入口; typ=seg → 分片/KEY 二进制透传入口。
        已是本地代理地址则原样返回, 防止二次包装。"""
        u = (url or '').strip()
        if not u:
            return ''
        if '/proxy?' in u or u.startswith('http://127.0.0.1') or u.startswith('https://127.0.0.1'):
            return u
        _enc = base64.urlsafe_b64encode(u.encode('utf-8')).decode('ascii')
        return self._proxy_base() + '?do=py&type=' + typ + '&url=' + urllib.parse.quote(_enc, safe='-_=')

    def playerContent(self, flag, id, vipFlags):
        """按线路分流:
        - 已是本地代理地址 → 原样返回
        - 精仙阁·原画 → 原 m3u8 直链, 壳不支持 py 代理也能播
        - 精仙阁·去广告 → do=py&type=stream 本地清洗代理
        """
        _id = id or ''
        _flag = flag or ''
        _is_proxy = ('/proxy?' in _id) or _id.startswith('http://127.0.0.1') \
                    or _id.startswith('https://127.0.0.1')
        if _is_proxy:
            _u = _id
        elif '原画' in _flag:
            _u = _id
        elif '去广告' in _flag:
            _u = self._proxy_url(_id, 'stream')
        else:
            _u = self._proxy_url(_id, 'stream') if '.m3u8' in _id.lower() else _id
        return {
            'parse': 0,
            'url': _u,
            'header': {
                'User-Agent': self.ua,
                'Referer': self.host + '/',
            },
        }

    def _b64_decode(self, s):
        if not s:
            return ''
        s = str(s).strip().replace(' ', '+')
        pad = '=' * (-len(s) % 4)
        for fn in (base64.urlsafe_b64decode, base64.b64decode):
            try:
                return fn(s + pad).decode('utf-8')
            except Exception:
                continue
        return ''

    def _serve_seg(self, url):
        """分片/KEY 二级代理: 带 Referer 拉取原始二进制透传, 解决 HLS 分片 403。"""
        try:
            req = urllib.request.Request(url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = resp.read()
                ctype = (resp.headers.get('Content-Type') or '').split(';')[0].strip()
        except Exception:
            return [502, 'text/plain', b'fetch failed']
        if not ctype or ctype in ('text/plain', 'application/octet-stream', 'binary/octet-stream'):
            low = url.lower().split('?')[0]
            if low.endswith('.ts'):
                ctype = 'video/mp2t'
            elif low.endswith('.m4s'):
                ctype = 'video/iso.segment'
            elif low.endswith('.mp4'):
                ctype = 'video/mp4'
            elif low.endswith('.aac'):
                ctype = 'audio/aac'
            elif low.endswith('.key'):
                ctype = 'application/octet-stream'
            else:
                ctype = ctype or 'application/octet-stream'
        return [200, ctype, data]

    def _serve_clean_m3u8(self, url):
        try:
            body = self._hls_clean(url)
        except Exception:
            try:
                raw = self._fetch(url)
                body = self._fallback_clean(raw, url)
            except Exception:
                return [502, 'text/plain', b'fetch failed']
        if not body or not body.strip():
            return [502, 'text/plain', b'empty playlist']
        return [200, 'application/vnd.apple.mpegurl', body.encode('utf-8')]

    def _param_dict(self, param):
        if isinstance(param, dict):
            return dict(param)
        if isinstance(param, str):
            s = param.strip()
            if not s:
                return {}
            try:
                d = json.loads(s)
                if isinstance(d, dict):
                    return d
            except Exception:
                pass
            try:
                return dict(urllib.parse.parse_qsl(s.lstrip('?')))
            except Exception:
                return {}
        return {}

    def _pick_param(self, p, *keys):
        for k in keys:
            v = p.get(k)
            if isinstance(v, (list, tuple)):
                v = v[0] if v else ''
            if v not in (None, ''):
                return str(v)
        return ''

    def localProxy(self, param):
        _p = self._param_dict(param)
        _do = str(_p.get('do') or '')

        # do=local 协议（影视仓/OK影视无继承源标准）: key=hls/<b64>
        if _do == 'local':
            _key = urllib.parse.unquote(self._pick_param(_p, 'key', 'url', 'path'))
            if _key.startswith('hls/'):
                _b64 = _key[4:].split('/')[0]
                _url = self._b64_decode(_b64)
                if _url.startswith(('http://', 'https://')):
                    return self._serve_clean_m3u8(_url)
                return [400, 'text/plain', b'bad key']
            return [404, 'text/plain', b'bad key']

        _type = self._pick_param(_p, 'type').lower()
        _url = urllib.parse.unquote(self._pick_param(_p, 'url', 'path', 'key'))
        if _url and not _url.startswith(('http://', 'https://')):
            _dec = self._b64_decode(_url)
            if _dec.startswith(('http://', 'https://')):
                _url = _dec
        if not _url.startswith(('http://', 'https://')):
            return [404, 'text/plain', b'not found']

        # 分片/密钥: 二进制透传(带 Referer)
        if _type in ('seg', 'key', 'ts', 'm4s', 'segment'):
            return self._serve_seg(_url)
        # m3u8: 广告清洗
        if _type == 'stream' or '.m3u8' in _url.lower().split('?')[0]:
            return self._serve_clean_m3u8(_url)
        # 未标注类型: 按扩展名判断
        low = _url.lower().split('?')[0]
        if low.endswith(('.ts', '.m4s', '.mp4', '.aac', '.key')):
            return self._serve_seg(_url)
        return [404, 'text/plain', b'not found']

    # ============ HLS 广告深度清洗 ============
    def _hls_clean(self, url):
        """拉取 m3u8 并深度清洗广告分片。
        主列表: 按 BANDWIDTH 选最高码率 variant 递归。
        媒体列表: 异目录广告组 + 亚秒过渡帧剔除; 分片/KEY/MAP 改走 type=seg 二级代理;
        清理 DISCONTINUITY / DISCONTINUITY-SEQUENCE / METHOD=NONE; 序列归零。
        """
        raw = self._fetch(url)
        # 主列表 → 选最高码率 variant
        if '#EXT-X-STREAM-INF' in raw:
            _lines = raw.splitlines()
            variants = []
            for _i, _l in enumerate(_lines):
                _s = _l.strip()
                if _s.startswith('#EXT-X-STREAM-INF'):
                    _bw = re.search(r'BANDWIDTH=(\d+)', _s)
                    _j = _i + 1
                    while _j < len(_lines) and not _lines[_j].strip():
                        _j += 1
                    if _j < len(_lines):
                        _vu = urllib.parse.urljoin(url, _lines[_j].strip())
                        variants.append((int(_bw.group(1)) if _bw else 0, _vu))
            if variants:
                variants.sort(key=lambda x: x[0], reverse=True)
                return self._hls_clean(variants[0][1])

        base = url.rsplit('/', 1)[0] + '/'
        lines = raw.splitlines()
        seg_idx = []
        for i, l in enumerate(lines):
            s = l.strip()
            if s and not s.startswith('#'):
                seg_idx.append((i, s))

        # 多数表决确定正片目录
        dirs = {}
        for _, s in seg_idx:
            d = urllib.parse.urljoin(base, s).rsplit('/', 1)[0]
            dirs[d] = dirs.get(d, 0) + 1
        main_dir = max(dirs, key=dirs.get) if dirs else ''

        # 记录每个分片的 EXTINF 时长
        dur = {}
        last_inf = None
        for i, l in enumerate(lines):
            s = l.strip()
            if s.startswith('#EXTINF'):
                m = re.match(r'#EXTINF:([\d.]+)', s)
                last_inf = float(m.group(1)) if m else None
            elif s and not s.startswith('#'):
                if last_inf is not None:
                    dur[i] = last_inf
                last_inf = None

        keep = set()
        for i, s in seg_idx:
            if urllib.parse.urljoin(base, s).rsplit('/', 1)[0] != main_dir:
                continue
            if dur.get(i, 999) < 1.0:
                continue
            keep.add(i)

        # 清洗异常兜底: 全部被删时不做目录过滤
        if not keep:
            return self._fallback_clean(raw, url)

        out = []
        i = 0
        n = len(lines)
        while i < n:
            l = lines[i]
            s = l.strip()
            if s.startswith('#EXT-X-DISCONTINUITY-SEQUENCE'):
                i += 1
                continue
            if s.startswith('#EXT-X-DISCONTINUITY'):
                i += 1
                continue
            if s.startswith('#EXT-X-MEDIA-SEQUENCE'):
                out.append('#EXT-X-MEDIA-SEQUENCE:0')
                i += 1
                continue
            if s.startswith('#EXT-X-KEY'):
                if 'METHOD=NONE' in s:
                    i += 1
                    continue
                l = re.sub(
                    r'URI="([^"]+)"',
                    lambda m: 'URI="' + self._proxy_url(
                        urllib.parse.urljoin(base, m.group(1)), 'seg') + '"',
                    l)
                out.append(l)
                i += 1
                continue
            if s.startswith('#EXT-X-MAP'):
                l = re.sub(
                    r'URI="([^"]+)"',
                    lambda m: 'URI="' + self._proxy_url(
                        urllib.parse.urljoin(base, m.group(1)), 'seg') + '"',
                    l)
                out.append(l)
                i += 1
                continue
            if s.startswith('#EXTINF'):
                j = i + 1
                while j < n and not lines[j].strip():
                    j += 1
                if j < n and j in keep:
                    out.append(l)
                i += 1
                continue
            if s and not s.startswith('#'):
                if i in keep:
                    out.append(self._proxy_url(urllib.parse.urljoin(base, s), 'seg'))
                i += 1
                continue
            out.append(l)
            i += 1
        return '\n'.join(out) + '\n'

    def _fallback_clean(self, raw, url):
        """清洗兜底: 不做目录/时长过滤, 只绝对化并全部分片/KEY/MAP 走二级代理,
        清理 DISCONTINUITY 系列与 METHOD=NONE, 序列归零。"""
        base = url.rsplit('/', 1)[0] + '/'
        out = []
        for l in raw.splitlines():
            s = l.strip()
            if s.startswith('#EXT-X-DISCONTINUITY-SEQUENCE'):
                continue
            if s.startswith('#EXT-X-DISCONTINUITY'):
                continue
            if s.startswith('#EXT-X-MEDIA-SEQUENCE'):
                out.append('#EXT-X-MEDIA-SEQUENCE:0')
                continue
            if s.startswith('#EXT-X-KEY'):
                if 'METHOD=NONE' in s:
                    continue
                l = re.sub(
                    r'URI="([^"]+)"',
                    lambda m: 'URI="' + self._proxy_url(
                        urllib.parse.urljoin(base, m.group(1)), 'seg') + '"',
                    l)
                out.append(l)
                continue
            if s.startswith('#EXT-X-MAP'):
                l = re.sub(
                    r'URI="([^"]+)"',
                    lambda m: 'URI="' + self._proxy_url(
                        urllib.parse.urljoin(base, m.group(1)), 'seg') + '"',
                    l)
                out.append(l)
                continue
            if s and not s.startswith('#'):
                out.append(self._proxy_url(urllib.parse.urljoin(base, s), 'seg'))
                continue
            out.append(l)
        return '\n'.join(out) + '\n'

    def action(self, action):
        return None