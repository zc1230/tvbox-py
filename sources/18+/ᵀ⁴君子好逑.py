# -*- coding: utf-8 -*-
import re
import json
import time
import threading
import zlib

try:
    import urllib2 as _urlreq
    import urllib as _urlpar
    import urlparse as _urlparse_mod
    _PY2 = True
except ImportError:
    import urllib.request as _urlreq
    import urllib.parse as _urlpar
    import urllib.parse as _urlparse_mod
    _PY2 = False

try:
    from base.spider import Spider as _Base
except ImportError:
    try:
        from base.spider import BaseSpider as _Base
    except ImportError:
        class _Base(object):
            pass

try:
    _STR = basestring
    _UNI = unicode
except NameError:
    _STR = str
    _UNI = str

_UA = u'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'


def _txt(s):
    if s is None:
        return u''
    if isinstance(s, _UNI):
        return s
    if isinstance(s, bytes):
        try:
            return s.decode('utf-8')
        except Exception:
            return s.decode('utf-8', 'replace')
    try:
        return _UNI(s)
    except Exception:
        return u''


def _U(s):
    return _txt(s)


def _q(s, safe=u''):
    try:
        t = _txt(s)
        if _PY2:
            return _urlpar.quote(t.encode('utf-8'), _txt(safe).encode('utf-8'))
        return _urlpar.quote(t, safe=_txt(safe))
    except Exception:
        return _txt(s)


def _unq(s):
    try:
        t = _urlpar.unquote(_txt(s))
    except Exception:
        return _txt(s)
    if _PY2 and isinstance(t, _UNI):
        try:
            return t.encode('latin-1').decode('utf-8')
        except Exception:
            return t
    return t


def _unescape(s):
    s = _txt(s or u'')
    if not s:
        return s
    try:
        s = re.sub(_U(r'&#(x[0-9a-fA-F]+|[0-9]+);'), lambda m: _chr_num(m), s)
    except Exception:
        pass
    for a, b in ((u'&amp;', u'&'), (u'&lt;', u'<'), (u'&gt;', u'>'),
                 (u'&quot;', u'"'), (u'&#39;', u"'"), (u'&apos;', u"'"),
                 (u'&nbsp;', u' ')):
        s = s.replace(a, b)
    return s


def _chr_num(m):
    try:
        v = m.group(1)
        if v[0] in u'xX':
            return _UNI(chr(int(v[1:], 16)))
        return _UNI(chr(int(v)))
    except Exception:
        return m.group(0)


def _strip_tags(s):
    return re.sub(_U(r'<[^>]+>'), u'', _txt(s or u''))


def _gunzip(data):
    if not data or data[:2] != b'\x1f\x8b':
        return data
    try:
        d = zlib.decompressobj(31)
        out = d.decompress(data)
        try:
            out += d.flush()
        except Exception:
            pass
        return out if out else data
    except Exception:
        pass
    try:
        return zlib.decompress(data, 31)
    except Exception:
        return data


def _spawn_thread(fn):
    try:
        t = threading.Thread(target=fn)
    except Exception:
        return None
    try:
        t.daemon = True
    except Exception:
        try:
            t.setDaemon(True)
        except Exception:
            pass
    try:
        t.start()
    except Exception:
        return None
    return t


_BIG = {"type": "rect", "ratio": 1.33}


class Spider(_Base):

    def __init__(self):
        self.host = u'https://aicjjc.cc'
        self.site = u'AI小视频'

    def getName(self):
        return u'AI小视频'

    def init(self, extend):
        try:
            self.extend = extend
        except Exception:
            pass
        return None

    def isVideoFormat(self, url):
        low = _txt(url).lower()
        return (u'.m3u8' in low) or (u'.mp4' in low)

    def manualVideoCheck(self):
        return 0

    def destroy(self):
        return None

    def action(self, action):
        return {u'msg': u'ok'}

    # ---------------- 取流 ----------------
    def _raw_get(self, url, referer=u'', timeout=12, extra_headers=None, deadline=15):
        result = {}

        def _do():
            try:
                u = _txt(url)
                if _PY2:
                    u = u.encode('utf-8')
                req = _urlreq.Request(u)
                req.add_header('User-Agent', _txt(_UA).encode('utf-8') if _PY2 else _txt(_UA))
                if referer:
                    req.add_header('Referer', _txt(referer).encode('utf-8') if _PY2 else _txt(referer))
                req.add_header('Accept', 'text/html,application/json,*/*;q=0.8')
                req.add_header('Accept-Language', 'zh-CN,zh;q=0.9')
                if extra_headers:
                    for k, v in extra_headers.items():
                        req.add_header(_txt(k), _txt(v))
                try:
                    opener = _urlreq.build_opener()
                    resp = opener.open(req, timeout=timeout)
                except Exception as e:
                    if hasattr(e, 'read'):
                        try:
                            body = e.read() or b''
                            code = getattr(e, 'code', 0) or 0
                            result['ok'] = False
                            result['code'] = code
                            result['ctype'] = u''
                            result['data'] = body
                            return
                        except Exception:
                            pass
                    result['ok'] = False
                    result['code'] = 0
                    result['ctype'] = u''
                    result['data'] = b''
                    return
                try:
                    code = resp.getcode()
                except Exception:
                    code = 200
                try:
                    ctype = _txt(resp.headers.get('Content-Type', u''))
                except Exception:
                    try:
                        ctype = _txt(resp.headers.getheader('Content-Type') or u'')
                    except Exception:
                        ctype = u''
                try:
                    data = resp.read() or b''
                except Exception as e:
                    data = getattr(e, 'partial', b'') or b''
                try:
                    resp.close()
                except Exception:
                    pass
                result['ok'] = (code == 200 or code == 206)
                result['code'] = code
                result['ctype'] = ctype
                result['data'] = data
            except Exception:
                result['ok'] = False
                result['code'] = 0
                result['ctype'] = u''
                result['data'] = b''

        t = _spawn_thread(_do)
        if t is None:
            return (False, 0, u'', b'')
        try:
            t.join(deadline)
        except Exception:
            pass
        if t.is_alive():
            return (False, 0, u'', b'')
        data = result.get('data', b'') or b''
        data = _gunzip(data)
        return (result.get('ok', False), result.get('code', 0),
                result.get('ctype', u''), data)

    def _get(self, url, referer=u'', timeout=12, extra_headers=None, deadline=15):
        ok, code, ctype, data = self._raw_get(url, referer, timeout=timeout,
                                              extra_headers=extra_headers, deadline=deadline)
        if not ok or not data:
            return b''
        return data

    def _get_html(self, url, referer=u'', timeout=12, extra_headers=None, deadline=15):
        data = self._get(url, referer, timeout=timeout, extra_headers=extra_headers, deadline=deadline)
        if not data:
            return u''
        return _txt(data)

    # ---------------- 封面 ----------------
    def _pic(self, src):
        u = _txt(src or u'').strip()
        if not u:
            return u''
        if u.startswith(u'//'):
            u = u'https:' + u
        elif u.startswith(u'/'):
            u = self.host.rstrip(u'/') + u
        if u.startswith(u'http://') or u.startswith(u'https://'):
            rest = u.split(u'://', 1)[1]
            return u'https://i0.wp.com/' + rest
        return u

    # ---------------- 列表解析 ----------------
    def _parse_list(self, html):
        cards = []
        if not html:
            return cards
        pat = re.compile(_U(r'<a\s+href="/detail/(\d+)/"[^>]*title="([^"]*)"[^>]*>(.*?)</a>'), re.S)
        for m in pat.finditer(html):
            vid = m.group(1)
            title = _unescape(_strip_tags(m.group(2))).strip()
            block = m.group(3)
            pic = u''
            pm = re.search(_U(r'<img[^>]*?\ssrc="(https?://[^"]+)"'), block)
            if pm:
                pic = self._pic(pm.group(1))
            name = u''
            tm = re.search(_U(r'class="video-title">([^<]*)<'), block)
            if tm:
                name = _unescape(_strip_tags(tm.group(1))).strip()
            if not name:
                name = title
            if not name:
                continue
            remarks = u''
            bm = re.search(_U(r'class="video-badge">([^<]*)<'), block)
            if bm:
                remarks = _unescape(_strip_tags(bm.group(1))).strip()
            if not remarks:
                dm = re.search(_U(r'<span>(\d{4}-\d{2}-\d{2})</span>'), block)
                if dm:
                    remarks = dm.group(1)
            cards.append({
                u'vod_id': _txt(vid),
                u'vod_name': name,
                u'vod_pic': pic,
                u'vod_remarks': remarks,
                u'style': dict(_BIG),
            })
        return cards

    def _pagecount(self, html):
        n = 1
        if html:
            for m in re.finditer(_U(r'/page/(\d+)/'), html):
                try:
                    v = int(m.group(1))
                    if v > n:
                        n = v
                except Exception:
                    pass
        return n

    def _cats(self):
        return [
            (u'/aidj/AIchengrenduanju/', u'AI成人短剧'),
            (u'/aidj/AIchengrenmanju/', u'AI成人漫剧'),
        ]

    def _home_list(self):
        cats = self._cats()
        html = self._get_html(self.host + cats[0][0], self.host + u'/', deadline=12)
        if not html:
            return []
        return self._parse_list(html)


    # ---------------- 六接口 ----------------
    def homeContent(self, filter):
        classes = []
        for path, name in self._cats():
            classes.append({u'type_id': path, u'type_name': name})
        try:
            lst = self._home_list()
        except Exception:
            lst = []
        return {u'class': classes, u'list': lst, u'filters': {}}

    def homeVideoContent(self):
        try:
            lst = self._home_list()
        except Exception:
            lst = []
        return {u'list': lst}

    def categoryContent(self, tid, pg, filter, extend):
        tid = _txt(tid or u'').strip()
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        path = tid
        if not path.startswith(u'/'):
            path = u'/aidj/' + path.strip(u'/') + u'/'
        if not path.endswith(u'/'):
            path = path + u'/'
        url = self.host + path
        if pg > 1:
            url = url + u'page/' + _txt(pg) + u'/'
        html = self._get_html(url, self.host + u'/', deadline=15)
        lst = self._parse_list(html)
        pc = self._pagecount(html)
        return {u'list': lst, u'page': pg, u'pagecount': pc,
                u'limit': 20, u'total': pc * 20}

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = _txt(ids[0]) if ids else u''
        else:
            vid = _txt(ids or u'')
        vid = vid.strip()
        m = re.search(_U(r'(\d+)'), vid)
        vid = m.group(1) if m else vid
        if not vid:
            return {u'list': []}
        html = self._get_html(self.host + u'/detail/' + vid + u'/', self.host + u'/', deadline=15)
        if not html:
            return {u'list': []}
        title = u''
        tm = re.search(_U(r'<h1[^>]*class="detail-title"[^>]*>([^<]+)</h1>'), html)
        if tm:
            title = _unescape(_strip_tags(tm.group(1))).strip()
        if not title:
            tm = re.search(_U(r'<title>([^<]*)</title>'), html)
            if tm:
                title = _unescape(tm.group(1)).split(u'在线观看')[0].strip()
        pic = u''
        pm = re.search(_U(r'<img[^>]*?class="detail-poster"[^>]*?src="([^"]+)"'), html)
        if pm:
            pic = self._pic(pm.group(1))
        if not pic:
            pm = re.search(_U(r'og:image" content="([^"]+)"'), html)
            if pm:
                pic = self._pic(pm.group(1))
        content = u''
        for dm in re.finditer(_U(r'class="detail-desc">([^<]*)<'), html):
            t = _unescape(_strip_tags(dm.group(1))).strip()
            if len(t) > len(content):
                content = t
        year = u''
        remarks = u''
        mm = re.search(_U(r'class="detail-meta">(.*?)</div>'), html, re.S)
        if mm:
            meta = mm.group(1)
            ym = re.search(_U(r'(\d{4})'), meta)
            if ym:
                year = ym.group(1)
            rm = re.search(_U(r'更新至(\d+)集'), meta)
            if rm:
                remarks = u'更新至' + rm.group(1) + u'集'
        play_from = u'在线播放'
        play_url = u''
        phtml = self._get_html(self.host + u'/play/' + vid + u'-1-1/', self.host + u'/detail/' + vid + u'/', deadline=15)
        if phtml:
            pdata = None
            jm = re.search(_U(r'var player_data=(\{.*?\})</script>'), phtml, re.S)
            if jm:
                try:
                    pdata = json.loads(jm.group(1))
                except Exception:
                    pdata = None
            eps = []
            for em in re.finditer(_U(r'/play/') + vid + _U(r'-1-(\d+)/'), phtml):
                try:
                    eps.append(int(em.group(1)))
                except Exception:
                    pass
            if not eps:
                eps = [1]
            if pdata and isinstance(pdata, dict):
                frm = _txt(pdata.get('from') or u'').strip().lower()
                raw = _txt(pdata.get('url') or u'').strip()
                um = re.match(_U(r'^(\d+)\|(\d+)$'), raw)
                if frm == u'huangguo' and um:
                    mid = um.group(1)
                    parts = []
                    for n in sorted(set(eps)):
                        parts.append(u'第' + _txt(n) + u'集$' + mid + u'|' + _txt(n))
                    play_url = u'#'.join(parts)
                    if not remarks:
                        remarks = u'更新至' + _txt(max(eps)) + u'集'
            if not play_url:
                play_url = u'第1集$' + u'/play/' + vid + u'-1-1/'
        if not play_url:
            play_url = u'第1集$' + u'/play/' + vid + u'-1-1/'
        vod = {
            u'vod_id': vid,
            u'vod_name': title,
            u'vod_pic': pic,
            u'vod_remarks': remarks,
            u'vod_year': year,
            u'vod_actor': u'',
            u'vod_director': u'',
            u'vod_content': content,
            u'vod_play_from': play_from,
            u'vod_play_url': play_url,
            u'style': dict(_BIG),
        }
        return {u'list': [vod]}

    def searchContent(self, key, quick, pg=1):
        wd = _txt(key or u'').strip()
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        if not wd:
            pc = 1
            return {u'list': [], u'page': pg, u'pagecount': pc, u'limit': 20, u'total': 0}
        q = _q(wd)
        url = self.host + u'/search/-------------/?wd=' + q
        if pg > 1:
            url = self.host + u'/search/-------------/page/' + _txt(pg) + u'/?wd=' + q
        html = self._get_html(url, self.host + u'/', deadline=15)
        lst = self._parse_list(html)
        pc = self._pagecount(html)
        return {u'list': lst, u'page': pg, u'pagecount': pc,
                u'limit': 20, u'total': len(lst)}

    # ---------------- 播放 ----------------
    def _resolve_media(self, media_id, ep):
        api = (self.host + u'/huangguo.php?ac=play&id=' + _txt(media_id)
               + u'&ep=' + _txt(ep) + u'&_=' + _txt(int(time.time() * 1000)))
        headers = {u'X-Requested-With': u'XMLHttpRequest'}
        data = self._get(api, self.host + u'/', timeout=12, extra_headers=headers, deadline=15)
        if not data:
            return u''
        try:
            obj = json.loads(_txt(data))
        except Exception:
            return u''
        if not isinstance(obj, dict):
            return u''
        if obj.get('code') != 1:
            return u''
        u = _txt(obj.get('url') or u'').strip()
        if not re.match(_U(r'^/huangguo\.php\?ac=media&t=[A-Za-z0-9_-]+$'), u):
            return u''
        return self.host + u

    def playerContent(self, flag, id, vipFlags=None, *args, **kwargs):
        pid = _txt(id or u'').strip()
        play_page = u''
        media_id = u''
        ep = u'1'
        if pid.startswith(u'http://') or pid.startswith(u'https://'):
            return {u'parse': 1, u'url': pid}
        if pid.startswith(u'/play/'):
            play_page = self.host + pid
            html = self._get_html(play_page, self.host + u'/', deadline=15)
            if html:
                jm = re.search(_U(r'var player_data=(\{.*?\})</script>'), html, re.S)
                if jm:
                    try:
                        pdata = json.loads(jm.group(1))
                    except Exception:
                        pdata = None
                    if isinstance(pdata, dict):
                        frm = _txt(pdata.get('from') or u'').strip().lower()
                        raw = _txt(pdata.get('url') or u'').strip()
                        um = re.match(_U(r'^(\d+)\|(\d+)$'), raw)
                        if frm == u'huangguo' and um:
                            media_id = um.group(1)
                            ep = um.group(2)
            if not media_id:
                return {u'parse': 1, u'url': play_page}
        else:
            um = re.match(_U(r'^(\d+)\|(\d+)$'), pid)
            if um:
                media_id = um.group(1)
                ep = um.group(2)
            else:
                return {u'parse': 1, u'url': self.host + u'/'}
        media = self._resolve_media(media_id, ep)
        if media:
            ok, code, ctype, data = self._raw_get(
                media, self.host + u'/', timeout=8,
                extra_headers={u'Range': u'bytes=0-2047'}, deadline=12)
            if ok and data and data[:7] == b'#EXTM3U':
                return {u'parse': 0, u'url': media,
                        u'header': {u'User-Agent': _UA}}
        fallback = (self.host + u'/static/player/huangguo.html?url='
                    + _q(media_id + u'|' + ep))
        return {u'parse': 1, u'url': fallback}

    # ---------------- localProxy ----------------
    def getProxyUrl(self):
        try:
            from com.github.catvod import Proxy as _JProxy
            u = _JProxy.getUrl(True)
            if u:
                return _txt(u).strip()
        except:
            pass
        return u'http://127.0.0.1:9978/proxy'

    def _proxy_base(self):
        cached = self.__dict__.get('_proxy_base_url')
        if cached:
            return cached
        base = u''
        try:
            fn = getattr(self, 'getProxyUrl', None)
            if callable(fn):
                base = _txt(fn() or u'').strip()
        except Exception:
            base = u''
        if not base:
            try:
                fn = globals().get('getProxyUrl')
                if callable(fn):
                    base = _txt(fn() or u'').strip()
            except Exception:
                base = u''
        if not base:
            base = u'http://127.0.0.1:9978/proxy'
        base = base.rstrip(u'/')
        if u'/proxy?' in base:
            base = base.split(u'/proxy?', 1)[0] + u'/proxy'
        if not base.endswith(u'/proxy'):
            base = base + u'/proxy'
        self.__dict__['_proxy_base_url'] = base
        return base

    def _parse_param(self, param):
        do = u''
        url = u''
        try:
            if isinstance(param, dict):
                do = _txt(param.get('do') or param.get('type') or u'').strip().lower()
                url = _txt(param.get('url') or param.get('src') or u'').strip()
            elif param is not None:
                s = _txt(param).strip()
                if not s:
                    return (u'', u'')
                if s.startswith(u'{'):
                    try:
                        obj = json.loads(s)
                        if isinstance(obj, dict):
                            do = _txt(obj.get('do') or obj.get('type') or u'').strip().lower()
                            url = _txt(obj.get('url') or obj.get('src') or u'').strip()
                    except Exception:
                        pass
                elif s.startswith((u'http://', u'https://')):
                    if (u'url=' in s and (u'do=' in s or u'type=' in s)
                            and u'?' in s):
                        qs = s.split(u'?', 1)[1]
                        for k, v in _urlparse_mod.parse_qsl(qs):
                            kk = _txt(k).strip().lower()
                            vv = _txt(v).strip()
                            if kk == 'do' or kk == 'type':
                                do = vv.lower()
                            elif kk in ('url', 'src'):
                                url = vv
                    if not url:
                        do = u'img'
                        url = s
                else:
                    for k, v in _urlparse_mod.parse_qsl(s):
                        kk = _txt(k).strip().lower()
                        vv = _txt(v).strip()
                        if kk == 'do' or kk == 'type':
                            do = vv.lower()
                        elif kk in ('url', 'src'):
                            url = vv
        except Exception:
            pass
        return (do, url)

    def _img_mime(self, data, ctype):
        if data[:3] == b'\xff\xd8\xff':
            return u'image/jpeg'
        if data[:8] == b'\x89PNG\r\n\x1a\n':
            return u'image/png'
        if data[:4] == b'GIF8':
            return u'image/gif'
        if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
            return u'image/webp'
        if ctype and u'image' in ctype:
            return ctype.split(u';')[0].strip()
        return u'image/jpeg'

    def localProxy(self, param=None, *args, **kwargs):
        try:
            do, target = self._parse_param(param)
            if not target or not re.match(_U(r'^https?://'), target, re.I):
                return [404, 'text/plain', b'invalid url', {}]
            if do in (u'img', u'', u'image'):
                ok, code, ctype, data = self._raw_get(target, self.host + u'/', timeout=15)
                if not ok or not data:
                    return [502, 'text/plain', b'fetch failed', {}]
                head = data.lstrip()[:10]
                if head.startswith(b'#EXTM3U') or head.startswith(b'<html') or head.startswith(b'<!DOCTYPE'):
                    return [502, 'text/plain', b'not an image', {}]
                return [200, self._img_mime(data, ctype), data, {}]
            return [404, 'text/plain', b'unsupported do', {}]
        except Exception as e:
            try:
                msg = ('localProxy error: ' + _txt(e)).encode('utf-8')
            except Exception:
                msg = b'localProxy error'
            return [500, 'text/plain', msg, {}]
