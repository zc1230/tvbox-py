#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""次元城动画 (cycani.org) T4 Python Spider.

Catalog, category filters, search, details, and episode metadata use the
site's public JSON API. The site's actual play-url endpoint requires a signed-in
web session; playerContent therefore returns the official episode page as a
web fallback and does not claim that a direct media URL was obtained.
"""

import base64
import json
import math
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

try:
    from base.spider import Spider as BaseSpider
except ImportError:  # Allows local syntax and mapping checks outside T4.
    class BaseSpider:  # type: ignore[no-redef]
        pass


SITE = "https://www.cycani.org"
API = SITE + "/api"
PAGE_SIZE = 24
SECTION_PAGE_SIZE = 100


def _as_int(value, default=1):
    try:
        number = int(value)
        return number if number > 0 else default
    except (TypeError, ValueError):
        return default


def _as_dict(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            result = json.loads(value)
            return result if isinstance(result, dict) else {}
        except (TypeError, ValueError):
            return {}
    return {}


def _items(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("list", "items", "videos", "sections"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
    return []


def _title(value, fallback=""):
    return str(value or fallback).replace("$", "＄").replace("#", "＃").strip()


def _vod_id(video):
    value = video.get("id") or video.get("video_id")
    return str(value) if value is not None else ""


def _to_vod(video):
    video_id = _vod_id(video)
    return {
        "vod_id": video_id,
        "vod_name": _title(video.get("title"), "未命名番剧"),
        "vod_pic": str(video.get("cover_url") or ""),
        "vod_remarks": str(video.get("remarks") or ""),
        "vod_year": str(video.get("year") or ""),
        "vod_area": str(video.get("area") or ""),
        "vod_content": str(video.get("description") or ""),
    }


def _encode_play_id(video_id, player_code, section_id):
    raw = json.dumps(
        [str(video_id), str(player_code), str(section_id)],
        ensure_ascii=False, separators=(",", ":"),
    ).encode("utf-8")
    return "cyc1." + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_play_id(value):
    token = str(value or "")
    if not token.startswith("cyc1."):
        return None
    payload = token[5:]
    payload += "=" * (-len(payload) % 4)
    try:
        decoded = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
    except (ValueError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(decoded, list) or len(decoded) != 3 or not all(decoded):
        return None
    return tuple(str(part) for part in decoded)


class Spider(BaseSpider):
    def __init__(self):
        try:
            super().__init__()
        except TypeError:
            # Some T4 builds use a base class without a no-argument constructor.
            pass
        self.site = SITE
        self.api = API
        self.timeout = 15
        self.last_error = ""

    def init(self, extend=""):
        config = _as_dict(extend)
        site = str(config.get("site") or SITE).strip().rstrip("/")
        self.site = site if site.startswith(("https://", "http://")) else SITE
        self.api = self.site + "/api"
        self.timeout = min(max(_as_int(config.get("timeout"), 15), 5), 30)
        self.last_error = ""

    def getName(self):
        return "次元城动画"

    def _get_json(self, path, params=None):
        query = [(key, value) for key, value in (params or {}).items() if value is not None and value != ""]
        url = self.api.rstrip("/") + "/" + str(path).lstrip("/")
        if query:
            url += "?" + urlencode(query)
        request = Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
                "X-App-Name": "cyc_web",
                "X-App-Version": "cycweb",
            },
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8", "replace")
        except HTTPError as exc:
            raise RuntimeError("站点接口返回 HTTP %s" % exc.code) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError("站点接口请求失败：%s" % exc) from exc
        try:
            result = json.loads(raw)
        except (TypeError, ValueError) as exc:
            raise RuntimeError("站点接口未返回有效 JSON") from exc
        if isinstance(result, dict) and "code" in result:
            if result.get("code") != 0:
                raise RuntimeError(str(result.get("msg") or "站点接口业务错误"))
            return result.get("data")
        return result

    def _zones(self):
        return _items(self._get_json("video-zones"))

    @staticmethod
    def _options(values):
        output = [{"n": "全部", "v": ""}]
        seen = set()
        for value in values or []:
            text = str(value or "").strip()
            if text and text not in seen:
                seen.add(text)
                output.append({"n": text, "v": text})
        return output

    def _zone_filters(self, zone):
        source = zone.get("filters") or {}
        definitions = (
            ("tag", "题材", "categories"),
            ("area", "地区", "areas"),
            ("language", "语言", "languages"),
            ("year", "年份", "years"),
        )
        result = []
        for key, name, source_key in definitions:
            values = source.get(source_key) or []
            if values:
                result.append({"key": key, "name": name, "value": self._options(values)})
        result.append(
            {
                "key": "order_by",
                "name": "排序",
                "value": [
                    {"n": "更新时间", "v": "update_time"},
                    {"n": "热度", "v": "hits"},
                    {"n": "评分", "v": "score"},
                ],
            }
        )
        return result

    def homeContent(self, filter=False):
        try:
            zones = self._zones()
            classes = []
            filters = {}
            for zone in zones:
                zone_id = zone.get("id")
                if zone_id is None:
                    continue
                classes.append({"type_id": str(zone_id), "type_name": str(zone.get("name") or zone_id)})
                filters[str(zone_id)] = self._zone_filters(zone)
            self.last_error = ""
            return {"class": classes, "filters": filters}
        except Exception as exc:
            self.last_error = str(exc)
            return {"class": [], "filters": {}}

    def homeVideoContent(self):
        try:
            groups = _items(self._get_json("index/recommend"))
            result = []
            seen = set()
            for group in groups:
                for video in _items(group):
                    item = _to_vod(video)
                    if item["vod_id"] and item["vod_id"] not in seen:
                        seen.add(item["vod_id"])
                        result.append(item)
            self.last_error = ""
            return {"list": result}
        except Exception as exc:
            self.last_error = str(exc)
            return {"list": []}

    @staticmethod
    def _filter_values(filter_value, extend):
        result = {}
        for candidate in (filter_value, extend):
            if isinstance(candidate, str):
                candidate = _as_dict(candidate)
            if isinstance(candidate, dict):
                result.update(candidate)
        aliases = {
            "category": "tag", "class": "tag", "tag": "tag",
            "area": "area", "language": "language", "lang": "language",
            "year": "year", "order": "order_by", "order_by": "order_by",
        }
        normalized = {}
        for key, value in result.items():
            target = aliases.get(str(key).lower())
            if target and value not in (None, "", "全部", "all"):
                normalized[target] = value
        return normalized

    def categoryContent(self, tid, pg, filter, extend):
        page = _as_int(pg, 1)
        zone_id = _as_int(tid, 0)
        if zone_id <= 0:
            self.last_error = "无效的分类 ID"
            return {"page": page, "pagecount": 0, "limit": PAGE_SIZE, "total": 0, "list": []}
        params = {"zone_id": zone_id, "page": page, "page_size": PAGE_SIZE}
        params.update(self._filter_values(filter, extend))
        try:
            data = self._get_json("videos", params)
            items = [_to_vod(item) for item in _items(data)]
            pager = data.get("pager", {}) if isinstance(data, dict) else {}
            total = _as_int(pager.get("total"), len(items)) if isinstance(pager, dict) else len(items)
            actual_page = _as_int(pager.get("page"), page) if isinstance(pager, dict) else page
            limit = _as_int(pager.get("page_size"), PAGE_SIZE) if isinstance(pager, dict) else PAGE_SIZE
            self.last_error = ""
            return {
                "page": actual_page,
                "pagecount": int(math.ceil(float(total) / limit)) if limit else 0,
                "limit": limit,
                "total": total,
                "list": items,
            }
        except Exception as exc:
            self.last_error = str(exc)
            return {"page": page, "pagecount": 0, "limit": PAGE_SIZE, "total": 0, "list": []}

    def searchContent(self, key, quick=False, pg="1"):
        page = _as_int(pg, 1)
        keyword = str(key or "").strip()
        if not keyword:
            return {"page": page, "pagecount": 0, "limit": PAGE_SIZE, "total": 0, "list": []}
        try:
            data = self._get_json(
                "videos/search",
                {"q": keyword, "page": page, "page_size": PAGE_SIZE},
            )
            items = [_to_vod(item) for item in _items(data)]
            pager = data.get("pager", {}) if isinstance(data, dict) else {}
            total = _as_int(pager.get("total"), len(items)) if isinstance(pager, dict) else len(items)
            actual_page = _as_int(pager.get("page"), page) if isinstance(pager, dict) else page
            limit = _as_int(pager.get("page_size"), PAGE_SIZE) if isinstance(pager, dict) else PAGE_SIZE
            self.last_error = ""
            return {
                "page": actual_page,
                "pagecount": int(math.ceil(float(total) / limit)) if limit else 0,
                "limit": limit,
                "total": total,
                "list": items,
            }
        except Exception as exc:
            self.last_error = str(exc)
            return {"page": page, "pagecount": 0, "limit": PAGE_SIZE, "total": 0, "list": []}

    def _sections(self, video_id, player_code):
        output = []
        page = 1
        for _ in range(100):
            data = self._get_json(
                "videos/%s/sections" % quote(str(video_id), safe=""),
                {
                    "player_code": player_code,
                    "page": page,
                    "page_size": SECTION_PAGE_SIZE,
                },
            )
            batch = _items(data)
            output.extend(batch)
            pager = data.get("pager", {}) if isinstance(data, dict) else {}
            if not batch or not isinstance(pager, dict):
                break
            actual_page = _as_int(pager.get("page"), page)
            page_size = _as_int(pager.get("page_size"), SECTION_PAGE_SIZE)
            total = _as_int(pager.get("total"), len(output))
            if actual_page * page_size >= total:
                break
            page = actual_page + 1
        return output

    def detailContent(self, ids):
        if isinstance(ids, str):
            requested = [part for part in ids.split(",") if part.strip()]
        elif isinstance(ids, (list, tuple)):
            requested = [str(part) for part in ids if str(part).strip()]
        else:
            requested = []
        result = []
        for video_id in requested:
            try:
                data = self._get_json("videos/%s" % quote(video_id, safe=""))
                if not isinstance(data, dict):
                    continue
                vod = _to_vod(data)
                vod.update(
                    {
                        "vod_director": str(data.get("director") or ""),
                        "vod_actor": str(data.get("actor") or ""),
                        "vod_play_from": "",
                        "vod_play_url": "",
                    }
                )
                sources = data.get("play_from") or []
                line_names = []
                line_episodes = []
                for index, source in enumerate(sources):
                    if not isinstance(source, dict):
                        continue
                    code = str(source.get("code") or "").strip()
                    if not code:
                        continue
                    episodes = []
                    for episode in self._sections(video_id, code):
                        section_id = episode.get("id")
                        if section_id is None:
                            continue
                        episode_title = _title(episode.get("title"), "第 %d 集" % (len(episodes) + 1))
                        episodes.append(
                            episode_title + "$" + _encode_play_id(video_id, code, section_id)
                        )
                    if episodes:
                        line_names.append(_title(source.get("title"), "线路 %d" % (index + 1)))
                        line_episodes.append("#".join(episodes))
                vod["vod_play_from"] = "$$$".join(line_names)
                vod["vod_play_url"] = "$$$".join(line_episodes)
                result.append(vod)
            except Exception as exc:
                self.last_error = str(exc)
        if result:
            self.last_error = ""
        return {"list": result}

    def playerContent(self, flag, id, vipFlags=None):
        decoded = _decode_play_id(id)
        if not decoded:
            return {
                "parse": 1,
                "url": "",
                "header": {},
                "msg": "分集播放标识无效",
            }
        video_id, _player_code, section_id = decoded
        # The official frontend obtains a media URL through its authenticated
        # play-url API. Do not guess or scrape a protected media address here.
        watch_url = "%s/anime/%s/play/%s" % (
            self.site, quote(video_id, safe=""), quote(section_id, safe="")
        )
        return {
            "parse": 1,
            "url": watch_url,
            "header": {"Referer": self.site + "/"},
            "msg": "站点播放地址依赖登录会话；此处返回官方网页播放页，未验证为 T4 可播放媒体",
        }
