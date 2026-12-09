# 夜社短剧 FongMi 爬虫 v1.0.0（nl373，2026-12-01）
import base64
import gzip
import json
import re
import urllib.parse
import zlib

TIMEOUT_MS = 8000

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


def format_remarks(brand="影视", meta=""):
    clean_meta = str(meta or "").strip()
    clean_meta = re.sub(r"[\r\n\t]+", " ", clean_meta).strip()
    if clean_meta:
        return "%s | %s" % (brand, clean_meta)
    return brand


class Spider(BaseSpider):
    DEFAULT_HOST = "https://xn--n7j2a4vqep8k-r80u876clm1wa.dongsengames.net"
    SHORT_URL = "https://ysurl.win/755WwN"
    PROBE_PATH = "/type/13.html"
    HOST_CANDIDATES = [
        "https://xn--n7j2a4vqep8k-r80u876clm1wa.dongsengames.net",
        "https://xn--hakufsqpy9tz-gv8u910aekh9k2c.dongsengames.net",
        "https://xn--ztqcr8k4mspv-w60un275akpcnr5e.dongsengames.net",
    ]
    CARD_RE = re.compile(r'<a\s+href="/play/(\d+)/\d+/\d+\.html"\s*title="([^"]*)"[^>]*>([\s\S]*?)</a>')
    PIC_RE1 = re.compile(r'src="(https:\\?/\\?/[^"]*\.(?:webp|avif|png|jpg|jpeg))"')
    PIC_RE2 = re.compile(r'src="(https:[^"]*\.(?:webp|avif|png|jpe?g))"')
    TIME_RE = re.compile(r'<div class="time">([^<]+)</div>')
    B64_RE = re.compile(r'var\s+a\s*=\s*"([A-Za-z0-9+/=]+)"')

    def __init__(self):
        super(Spider, self).__init__()
        self.siteUrl = self.DEFAULT_HOST
        self.siteName = "夜社短剧"
        self.tgGroup = "https://t.me/channel"
        self.brandActor = "TG群: @channel"
        self.brandDirector = "影视"
        self._ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        self.options = {}
        self.extend = ""
        self.custom_host = ""
        self._host_resolved = False
        self._resolving_host = False
        self.cats = [
            ("13", "AI短剧"),
            ("36", "擦边短剧"),
            ("11", "国产视频"),
            ("12", "日本AV"),
            ("14", "欧美无码"),
            ("35", "韩国BJ"),
            ("7", "同人作品"),
            ("8", "动画卡通"),
            ("10", "3D动漫"),
            ("9", "中文动漫"),
            ("32", "里番"),
            ("33", "泡面番"),
            ("15", "有声小说"),
            ("16", "淫词艳曲"),
            ("17", "激情骚麦"),
            ("20", "秀人系列"),
            ("22", "网红COS"),
            ("21", "机构套图"),
            ("23", "内购私拍"),
            ("34", "AI绘图"),
            ("24", "各国套图"),
            ("38", "精彩电影"),
            ("39", "热门网剧"),
            ("40", "热门综艺"),
            ("41", "热血动漫"),
            ("42", "精彩短剧"),
            ("43", "电影解说"),
            ("2", "视频"),
            ("1", "动漫"),
            ("3", "有声"),
            ("5", "写真"),
            ("37", "影视"),
        ]

    def init(self, extend=""):
        self.extend = extend or ""
        options = {}
        if isinstance(extend, dict):
            options = extend
        elif extend:
            try:
                options = json.loads(extend)
            except Exception:
                options = {}
        host = ""
        if isinstance(options, dict):
            host_raw = options.get("host") or options.get("web_url") or ""
            host = str(host_raw).strip()
        if not host and isinstance(extend, str):
            raw = extend.strip()
            if raw.startswith("http://") or raw.startswith("https://"):
                host = raw
        if host:
            host = host.rstrip("/")
            if host.startswith("http://") or host.startswith("https://"):
                self.custom_host = host
                self.siteUrl = host
                self._host_resolved = True
        self.options = options
        return None

    def isVideoFormat(self, url):
        u = (url or "").lower()
        return u.endswith(".m3u8") or ".m3u8?" in u

    def manualVideoCheck(self):
        return False

    def destroy(self):
        self.options = {}
        return None

    def action(self, action):
        return {"msg": "不支持此操作"}

    def liveContent(self, url=""):
        return {"list": []}

    def _to_int(self, v, default=1):
        try:
            return int(v)
        except Exception:
            return default

    def _origin_of(self, url):
        m = re.match(r"^(https?://[^/]+)", str(url or ""), re.I)
        return m.group(1) if m else ""

    def _decode_page(self, text):
        m = self.B64_RE.search(text or "")
        if m:
            try:
                dec = base64.b64decode(m.group(1)).decode("utf-8", "replace")
                if dec and len(dec) > len(text or "") * 0.3:
                    return dec
            except Exception:
                pass
        return text or ""

    def _fetch(self, target_url, referer="", extra=None):
        if not target_url:
            return {
                "code": 0,
                "text": "",
                "bytes": b"",
                "err": "",
                "final_url": "",
                "headers": {},
            }
        if not self._host_resolved and not self._resolving_host:
            self._ensure_host()
        if target_url.startswith("//"):
            target_url = "https:" + target_url
        elif target_url.startswith("/"):
            target_url = self.siteUrl + target_url
        headers = {
            "User-Agent": self._ua,
            "Referer": referer if referer else (self.siteUrl + "/"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
        }
        options = {
            "headers": headers,
            "timeout": TIMEOUT_MS,
            "buffer": 3,
        }
        if isinstance(extra, dict):
            options.update(extra)
        last_err = ""
        for attempt in range(2):
            try:
                resp = self.net.req(target_url, options)
            except Exception as e:
                last_err = str(e)
                if attempt == 0:
                    continue
                return {
                    "code": -1,
                    "text": "",
                    "bytes": b"",
                    "err": last_err,
                    "final_url": target_url,
                    "headers": {},
                }
            if resp.get("error"):
                last_err = str(resp.get("error"))
                if attempt == 0:
                    continue
                return {
                    "code": -1,
                    "text": "",
                    "bytes": b"",
                    "err": last_err,
                    "final_url": target_url,
                    "headers": {},
                }
            code = resp.get("code", 0)
            raw = resp.get("content", b"")
            if isinstance(raw, str):
                raw = raw.encode("utf-8")
            headers_out = resp.get("headers") or {}
            if not 200 <= code < 300:
                if code in (451, 403, 429) and attempt == 0:
                    continue
                try:
                    text = raw.decode("utf-8")
                except Exception:
                    text = raw.decode("latin1", errors="ignore")
                return {
                    "code": code,
                    "text": text,
                    "bytes": b"",
                    "err": "HTTP %s" % code,
                    "final_url": target_url,
                    "headers": headers_out,
                }
            enc = ""
            if isinstance(headers_out, dict):
                enc = headers_out.get("Content-Encoding", "") or ""
                if isinstance(enc, list):
                    enc = enc[0] if enc else ""
            if raw.startswith(b"\x1f\x8b") or enc == "gzip":
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
            elif enc == "deflate":
                try:
                    raw = zlib.decompress(raw)
                except Exception:
                    try:
                        raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    except Exception:
                        pass
            try:
                text = raw.decode("utf-8")
            except Exception:
                text = raw.decode("latin1", errors="ignore")
            return {
                "code": code,
                "text": text,
                "bytes": raw,
                "err": "",
                "final_url": target_url,
                "headers": headers_out,
            }
        return {
            "code": -1,
            "text": "",
            "bytes": b"",
            "err": last_err,
            "final_url": target_url,
            "headers": {},
        }

    def _probe_host(self, origin):
        res = self._fetch(origin + self.PROBE_PATH, origin + "/")
        if not 200 <= res.get("code", 0) < 400:
            return False
        text = self._decode_page(res.get("text", ""))
        if len(text or "") <= 100:
            return False
        return "/play/" in text

    def _ensure_host(self):
        if self._host_resolved:
            return self.siteUrl
        self._resolving_host = True
        try:
            if self.custom_host:
                self.siteUrl = self.custom_host
                return self.siteUrl
            host = self.siteUrl
            short = self._fetch(self.SHORT_URL, "", {"redirect": 0})
            loc = ""
            if short.get("code", 0) in (301, 302, 303, 307, 308):
                headers = short.get("headers") or {}
                loc = headers.get("Location", "") or headers.get("location", "")
                if isinstance(loc, list):
                    loc = loc[0] if loc else ""
            if loc:
                origin = self._origin_of(loc)
                if origin and origin != self._origin_of(self.SHORT_URL):
                    if self._probe_host(origin):
                        host = origin
            if host == self.siteUrl:
                for cand in self.HOST_CANDIDATES:
                    if self._probe_host(cand):
                        host = cand
                        break
            self.siteUrl = host
            return self.siteUrl
        finally:
            self._resolving_host = False
            self._host_resolved = True

    def _abs_url(self, url):
        if not url:
            return ""
        url = url.strip()
        if url.startswith("http"):
            return url
        if url.startswith("//"):
            return "https:" + url
        return urllib.parse.urljoin(self.siteUrl, url)

    def _proxy_pic(self, url):
        url = self._abs_url(url)
        if not url:
            return ""
        try:
            return self.proxyUrl({"type": "img", "url": url})
        except Exception:
            return "%s@Referer=%s@User-Agent=%s" % (
                url,
                self.siteUrl + "/",
                urllib.parse.quote(self._ua, safe="")
            )

    @staticmethod
    def _mime_of(data):
        if data[:3] == b"\xff\xd8\xff":
            return "image/jpeg"
        if data[:4] == b"\x89PNG":
            return "image/png"
        if data[:4] == b"GIF8":
            return "image/gif"
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return "image/webp"
        return ""

    def _parse_cards(self, html):
        items = []
        seen = set()
        for m in self.CARD_RE.finditer(html or ""):
            vid = m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            block = m.group(3)
            cm = self.PIC_RE1.search(block) or self.PIC_RE2.search(block)
            raw_pic = cm.group(1).replace("\\/", "/") if cm else ""
            tm = self.TIME_RE.search(block)
            meta = tm.group(1).strip() if tm else "高清"
            items.append({
                "vod_id": vid,
                "vod_name": m.group(2).strip(),
                "vod_pic": self._proxy_pic(raw_pic),
                "vod_remarks": format_remarks("影视", meta),
                "style": {"type": "rect", "ratio": 0.75},
            })
        return items

    def _page(self, cards, pg, limit=30):
        pg = self._to_int(pg, 1)
        if pg < 1:
            pg = 1
        if not cards:
            return {"list": [], "page": pg, "pagecount": 1, "limit": limit, "total": 0}
        return {
            "list": cards,
            "page": pg,
            "pagecount": pg + 1,
            "limit": limit,
            "total": len(cards),
        }

    def _brand_head(self):
        host = self.siteUrl.replace("https://", "").replace("http://", "")
        host = host.rstrip("/")
        return [
            "影视官方交流群：@channel",
            "当前主站：" + host,
            "━" * 28,
            "━" * 7,
        ]

    def _brand_content(self, title, type_name, vid, rec_names):
        lines = self._brand_head()
        lines.append("片名：" + title)
        if type_name:
            lines.append("分类：" + str(type_name))
        lines.append("片源：影视")
        lines.append("编号：" + str(vid))
        if rec_names:
            lines.append("相关推荐：" + "、".join(rec_names[:6]))
        lines.append("影视 | TG群: @channel")
        return "\n".join(lines)

    def _extract_json(self, text, key):
        idx = (text or "").find(key)
        if idx < 0:
            return None
        start = text.find("{", idx)
        if start < 0:
            return None
        depth = 0
        for i in range(start, len(text)):
            c = text[i]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i + 1])
                    except Exception:
                        return None
        return None

    def homeContent(self, filter):
        classes = []
        for tid, name in self.cats:
            classes.append({"type_id": tid, "type_name": name})
        return {"class": classes}

    def homeVideoContent(self):
        res = self._fetch("/type/13.html", "")
        text = self._decode_page(res.get("text", ""))
        return {"list": self._parse_cards(text)[:30]}

    def categoryContent(self, tid, pg, filter, extend):
        page = self._to_int(pg, 1)
        if page < 1:
            page = 1
        path = "/filter/" + str(tid) + "/page/" + str(page) + ".html"
        res = self._fetch(path, "")
        text = self._decode_page(res.get("text", ""))
        items = self._parse_cards(text)
        return self._page(items, page)

    def searchContent(self, key, quick, pg="1"):
        page = self._to_int(pg, 1)
        if page < 1:
            page = 1
        kw = str(key or "").strip()
        if not kw:
            return self._page([], page)
        encoded = urllib.parse.quote(kw, safe="")
        if page > 1:
            path = "/vod/search/wd/" + encoded + "/page/" + str(page) + ".html"
        else:
            path = "/vod/search/wd/" + encoded + ".html"
        res = self._fetch(path, "")
        text = self._decode_page(res.get("text", ""))
        items = self._parse_cards(text)[:30]
        return self._page(items, page)

    def _detail(self, video_id):
        vid = re.sub(r"\D", "", str(video_id or ""))
        if not vid:
            return {"list": [], "msg": "缺少影片 ID"}
        detail_path = "/play/" + vid + "/1/1.html"
        res = self._fetch(detail_path, "")
        html = self._decode_page(res.get("text", ""))
        if not html:
            return {"list": [], "msg": "详情页拉取失败"}
        config = self._extract_json(html, "player_aaaa")
        if not isinstance(config, dict):
            return {"list": [], "msg": "详情解析失败"}
        vd = config.get("vod_data") if isinstance(config.get("vod_data"), dict) else {}
        ep_count = 1
        em = re.search(r"vod_play_all\s*=\s*(\d+)", html)
        if em:
            ep_count = int(em.group(1))
        else:
            found = set(re.findall(r"/play/" + vid + r"/1/(\d+)\.html", html))
            ep_count = len(found) or 1
        cfg_url = str(config.get("url") or "").replace("\\/", "/")
        tpl = re.match(r"^(.*\/)\d+\/(play\.m3u8.*)$", cfg_url)
        episodes = []
        for i in range(1, ep_count + 1):
            if tpl:
                val = json.dumps(
                    {
                        "directUrl": tpl.group(1) + str(i) + "/" + tpl.group(2),
                    },
                    ensure_ascii=False,
                )
            elif i == 1 and cfg_url:
                val = json.dumps(
                    {"directUrl": cfg_url},
                    ensure_ascii=False,
                )
            else:
                val = json.dumps(
                    {"pagePath": "/play/" + vid + "/1/" + str(i) + ".html"},
                    ensure_ascii=False,
                )
            episodes.append("第" + str(i) + "集$" + val)
        pic = self._proxy_pic(str(vd.get("vod_pic") or ""))
        title = str(vd.get("vod_name") or vid)
        rec_names = []
        rec_items = []
        for item in self._parse_cards(html):
            if str(item.get("vod_id") or "") == vid:
                continue
            name = str(item.get("vod_name") or "").strip()
            rid = str(item.get("vod_id") or "")
            if name and name not in rec_names:
                rec_names.append(name)
                rec_items.append((rid, name))
            if len(rec_names) >= 6:
                break
        for rid, name in rec_items:
            val = json.dumps(
                {"pagePath": "/play/" + rid + "/1/1.html"},
                ensure_ascii=False,
            )
            episodes.append(name + "$" + val)
        content = self._brand_content(
            title,
            str(vd.get("vod_class") or ""),
            vid,
            rec_names,
        )
        vod = {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_bg": pic,
            "vod_background": pic,
            "vod_banner": pic,
            "vod_remarks": format_remarks("影视", "共" + str(ep_count) + "集"),
            "vod_actor": self.brandActor,
            "vod_director": self.brandDirector,
            "vod_content": content,
            "vod_play_from": "默认线路",
            "vod_play_url": "#".join(episodes),
            "style": {"type": "rect", "ratio": 0.75},
        }
        if vd.get("vod_class"):
            vod["vod_class"] = str(vd.get("vod_class"))
        return {"list": [vod]}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        responses = [self._detail(video_id) for video_id in ids]
        for response in responses:
            if not response.get("list"):
                return {"list": [], "msg": response.get("msg", "详情解析失败")}
        return {
            **responses[0],
            "list": [item for response in responses for item in response["list"]],
        }

    def playerContent(self, flag, id, vipFlags):
        if not isinstance(vipFlags, list):
            vipFlags = []
        host = self._ensure_host()
        headers = {
            "User-Agent": self._ua,
            "Referer": host + "/",
            "Origin": host,
        }
        raw_id = str(id or "").strip()
        if raw_id.startswith("http") and self.isVideoFormat(raw_id):
            return {"parse": 0, "url": raw_id, "header": headers}
        direct = ""
        page_path = ""
        try:
            data = json.loads(raw_id)
            if isinstance(data, dict):
                direct = str(data.get("directUrl") or "")
                page_path = str(data.get("pagePath") or "")
        except Exception:
            pass
        if direct:
            result = {"parse": 0, "url": direct, "header": headers}
            if ".m3u8" not in direct.lower():
                result["format"] = "hls"
            return result
        if page_path:
            res = self._fetch(page_path, "")
            text = self._decode_page(res.get("text", ""))
            config = self._extract_json(text, "player_aaaa")
            if isinstance(config, dict) and config.get("url"):
                url = str(config["url"]).replace("\\/", "/")
                result = {"parse": 0, "url": url, "header": headers}
                if ".m3u8" not in url.lower():
                    result["format"] = "hls"
                return result
            return {"parse": 1, "url": host + page_path, "header": headers}
        return {"parse": 0, "msg": "无效的播放 ID"}

    def proxy(self, params):
        if not isinstance(params, dict):
            params = {}
        url = str(params.get("url", "") or "").strip()
        if not url.startswith("http"):
            return [400, "text/plain", b"bad url"]
        try:
            resp = self.net.req(url, {
                "headers": {
                    "User-Agent": self._ua,
                    "Referer": self.siteUrl + "/",
                    "Accept": "*/*",
                },
                "timeout": TIMEOUT_MS,
                "buffer": 3,
            })
        except Exception:
            return [502, "text/plain", b"proxy fetch failed"]
        if resp.get("error"):
            return [502, "text/plain", b"proxy fetch failed"]
        code = resp.get("code", 0)
        if not 200 <= code < 300:
            return [502, "text/plain", b"proxy upstream error"]
        raw = resp.get("content", b"")
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        if len(raw) > 20 * 1024 * 1024:
            return [502, "text/plain", b"body over 20MiB"]
        mime = self._mime_of(raw)
        if mime:
            return [200, mime, raw]
        return [404, "text/plain", b"bad image data"]

