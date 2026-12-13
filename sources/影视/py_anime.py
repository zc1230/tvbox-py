# -*- coding: utf-8 -*-
# Anime1 (anime1.ai) / OK影视 (TVBox Python Spider) 源
#
# 站点是 Nuxt SSR, 数据走公开 JSON 接口 (前端 runtime config 的 apiBase,
# 当前 https://api.39dmpxx2.top), 无需登录/签名:
#   GET /api/v1/filters                                   筛选项
#   GET /api/v1/series?genre=&region=&status=&initial=&year=&sort=popular&q=&page=&limit=
#                                                         列表/分类/搜索 -> {total, items}
#   GET /api/v1/series/{series_id}                        详情 + episodes 选集
#   GET /api/v1/series/{series_id}/episodes/{episode_id}/playback
#                                                         -> {url, contentType} mp4/m3u8 直链
# 海报与视频均为 S3 直链, 无防盗链. apiBase 若变更, 本源会从 anime1.ai
# 首页的 runtime config 重新解析一次.
#
# 配置示例 (OK影视/TVBox):
# {"key":"anime1","name":"Anime1","type":3,"api":"py_anime1.py","searchable":1,"quickSearch":1,"filterable":1}
import math
import re
import sys

import requests

sys.path.append('..')
try:
    from base.spider import Spider
except Exception:  # 本地调试时无 base.spider
    class Spider(object):
        pass


class Spider(Spider):
    _SITE = 'https://anime1.ai'
    _API_DEFAULT = 'https://api.39dmpxx2.top'
    _UA = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
           '(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36')
    _LIMIT = 36
    _REGION = {'tw': '台湾', 'jp': '日本', 'cn': '国漫', 'kr': '韩国', 'other': '其他'}
    _STATUS = {'ongoing': '连载中', 'complete': '已完结'}

    # 分类: type_id -> (名称, /api/v1/series 查询条件)
    _CATEGORIES = [
        ('hot', '热门', {'sort': 'popular'}),
        ('latest', '最新', {}),
        ('jp', '日本', {'region': 'jp'}),
        ('cn', '国漫', {'region': 'cn'}),
        ('tw', '台湾', {'region': 'tw'}),
        ('kr', '韩国', {'region': 'kr'}),
        ('ongoing', '连载中', {'status': 'ongoing'}),
        ('complete', '已完结', {'status': 'complete'}),
    ]

    def getName(self):
        return 'Anime1'

    def init(self, extend=''):
        self.session = requests.Session()
        self._api = self._API_DEFAULT
        self._filters_cache = None

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4)(\?|$)', url or ''))

    def manualVideoCheck(self):
        return False

    # ---------------- 接口层 ----------------
    def _headers(self):
        return {'User-Agent': self._UA, 'Referer': self._SITE + '/',
                'Accept': 'application/json, text/plain, */*'}

    def _rediscover_api(self):
        """apiBase 失效时从站点首页 runtime config 重新解析"""
        try:
            resp = self.session.get(self._SITE + '/', headers=self._headers(), timeout=15)
            m = re.search(r'apiBase:"([^"]+)"', resp.text)
            if m and m.group(1).rstrip('/') != self._api:
                self._api = m.group(1).rstrip('/')
                return True
        except Exception:
            pass
        return False

    def _get(self, path, params=None):
        params = {k: v for k, v in (params or {}).items() if v not in (None, '')}
        last_err = None
        for attempt in range(2):
            try:
                resp = self.session.get(self._api + path, params=params,
                                        headers=self._headers(), timeout=15)
                resp.raise_for_status()
                data = resp.json()
                if isinstance(data, dict) and data.get('error'):
                    raise RuntimeError('%s %s' % (path, data['error']))
                return data
            except Exception as e:
                last_err = e
                if attempt == 0 and self._rediscover_api():
                    continue
                break
        raise last_err or RuntimeError('request failed: ' + path)

    def _abs(self, url):
        url = str(url or '')
        if not url or re.match(r'^(https?:)?//', url) or url.startswith('data:'):
            return url
        return self._api + ('/' if not url.startswith('/') else '') + url

    # ---------------- 数据转换 ----------------
    def _vod_item(self, item):
        status = self._STATUS.get(item.get('status'), '')
        updated = str(item.get('updatedOn') or '')
        if item.get('status') == 'ongoing' and updated:
            remarks = '更新至 ' + updated
        else:
            remarks = status
        return {
            'vod_id': str(item.get('series_id') or ''),
            'vod_name': str(item.get('title') or ''),
            'vod_pic': self._abs(item.get('posterUrl')),
            'vod_remarks': remarks,
            'vod_year': str(item.get('releaseYear') or ''),
            'vod_area': self._REGION.get(item.get('region'), ''),
        }

    def _vod_list(self, items):
        seen, out = set(), []
        for item in items or []:
            if not isinstance(item, dict) or not item.get('series_id') or not item.get('title'):
                continue
            if item['series_id'] in seen:
                continue
            seen.add(item['series_id'])
            out.append(self._vod_item(item))
        return out

    def _paged(self, params, pg):
        pg = max(1, int(pg or 1))
        data = self._get('/api/v1/series', dict(params, page=pg, limit=self._LIMIT))
        total = int(data.get('total') or 0)
        return {
            'list': self._vod_list(data.get('items')),
            'page': pg,
            'pagecount': int(math.ceil(total / float(self._LIMIT))) if total else 0,
            'limit': self._LIMIT,
            'total': total,
        }

    # ---------------- 筛选 ----------------
    def _filters(self):
        if self._filters_cache is None:
            try:
                self._filters_cache = self._get('/api/v1/filters') or {}
            except Exception:
                self._filters_cache = {}
        return self._filters_cache

    def _build_filters(self):
        raw = self._filters()
        groups = []
        for key, name, src in (('genre', '类型', 'genres'), ('region', '地区', 'regions'),
                               ('status', '状态', 'statuses'), ('year', '年份', 'years'),
                               ('initial', '首字母', 'initials')):
            values = [{'n': '全部', 'v': ''}]
            for o in raw.get(src) or []:
                slug, label = str(o.get('slug') or ''), str(o.get('label') or '')
                if slug and label:
                    values.append({'n': label, 'v': slug})
            if len(values) > 1:
                groups.append({'key': key, 'name': name, 'value': values})
        groups.append({'key': 'sort', 'name': '排序', 'value': [
            {'n': '最新更新', 'v': ''}, {'n': '人气', 'v': 'popular'}]})
        return {tid: groups for tid, _, _ in self._CATEGORIES}

    # ---------------- TVBox 接口 ----------------
    def homeContent(self, filter):
        result = {'class': [{'type_id': tid, 'type_name': name}
                            for tid, name, _ in self._CATEGORIES]}
        if filter:
            try:
                result['filters'] = self._build_filters()
            except Exception:
                pass
        return result

    def homeVideoContent(self):
        try:
            data = self._get('/api/v1/series', {'sort': 'popular', 'page': 1, 'limit': self._LIMIT})
            return {'list': self._vod_list(data.get('items'))}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        extend = extend or {}
        params = dict(next((q for t, _, q in self._CATEGORIES if t == tid), {}))
        for key in ('genre', 'region', 'status', 'year', 'initial', 'sort'):
            value = str(extend.get(key) or '').strip()
            if value:
                params[key] = value
        try:
            return self._paged(params, pg)
        except Exception:
            return {'list': [], 'page': int(pg or 1), 'pagecount': 0,
                    'limit': self._LIMIT, 'total': 0}

    def detailContent(self, ids):
        series_id = str(ids[0]) if ids else ''
        data = self._get('/api/v1/series/' + series_id)
        episodes = [e for e in (data.get('episodes') or []) if e.get('episode_id')]
        episodes.sort(key=lambda e: e.get('number') or 0)

        def ep_name(ep):
            title = str(ep.get('title') or '').strip().replace('$', '').replace('#', '')
            return title or ('第%s集' % (ep.get('number') or ''))

        vod = self._vod_item(data)
        vod.update({
            'type_name': ' '.join(g.get('label', '') for g in data.get('genres') or []),
            'vod_content': str(data.get('synopsis') or ''),
            'vod_play_from': 'Anime1',
            'vod_play_url': '#'.join(
                '%s$%s|%s' % (ep_name(ep), series_id, ep['episode_id'])
                for ep in episodes),
        })
        return {'list': [vod]}

    def searchContent(self, key, quick, pg='1'):
        keyword = str(key or '').strip()
        if not keyword:
            return {'list': [], 'page': 1, 'pagecount': 0, 'limit': self._LIMIT, 'total': 0}
        try:
            return self._paged({'q': keyword}, pg)
        except Exception:
            return {'list': [], 'page': int(pg or 1), 'pagecount': 0,
                    'limit': self._LIMIT, 'total': 0}

    def playerContent(self, flag, id, vipFlags):
        series_id, _, episode_id = str(id or '').partition('|')
        data = self._get('/api/v1/series/%s/episodes/%s/playback' % (series_id, episode_id))
        url = self._abs(data.get('url'))
        if not url:
            raise RuntimeError('未获取到播放地址')
        return {
            'parse': 0,
            'jx': 0,
            'url': url,
            'header': {'User-Agent': self._UA, 'Referer': self._SITE + '/'},
        }
