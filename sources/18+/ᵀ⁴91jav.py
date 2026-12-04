# -*- coding: utf-8 -*-
"""
目标站: 91jav / alcohol.kzjdba.cc
原稿: 91jav_3_owqo.py (md5 a345642ecc83473758fdc61833587559, 341 行), 就地检修, 保留原稿逻辑与结构
T4 契约: class Spider(BaseSpider) 三级兜底、六接口驼峰、纯 dict 返回、header 直传、
         vod_play_from 用 $$$ 分隔、vod_play_url 用 $$$/#/$ 分层、playerContent 直连优先 parse=0
Jython 2.7 兼容: 无顶层 py3 独占导入、无 f-string、中文 u"" 前缀、unicode 走 basestring/_STR 判断、文本走 _txt()
大图: 全部视频卡加 _BIG={"type": "rect", "ratio": 1.33} 单层, 配 "style": dict(_BIG)
实测要点 (2026-10-28 沙箱直连):
- 列表卡图在 z-image-loader-url / data-src 属性里, 原稿只认 src|data-src 会漏 z-image-loader-url 卡的封面;
  且首页首现的 /videos/ 链接在热门榜单区 (无封面), 去重时有封面的卡优先覆盖无封面的卡。
- 分页全是路径式, 原稿 ?page= 翻页恒回第 1 页: theme/detail/N 用 /update/{pg} (已带 /hot 的用 /hot/{pg}),
  new/release 用 /{pg}, actress/hot 用 /{pg}, search 用 /search/{kw}/{pg}?type=video; 首页/popular/recommend 无分页。
- 搜索真实路径是 /search/{kw}?type=video, 原稿 /search?q= 回的是首页榜单, 不是搜索结果。
- 详情流在内联脚本 var hlsUrl 里 (带 sign 的 cloudfront m3u8 直链), 原稿通用 m3u8 正则仍可命中, 本版改为优先 hlsUrl。
- theme/ 与 actress/hot 本身是目录页 (主卡是专题/女优卡, 不是视频), 原稿按页内视频轨出列表;
  本版保留该行为, 真正的专题视频列表走 theme/detail/* 入口。
- 简介: 只取 jav-detail-des 里 "发行日期:" 之前的正文, 先 strip 标签再单次 unescape, 禁止双重解码。
- 封面 (2026-10-28 修复): 列表/详情封面都是 cloudfront 上的 AES-128-CBC 密文 (key/iv 硬编码在
  /assets/js/image.js), 原稿直传原 URL, 壳端图片加载器拿到的永远是密文, 所以封面空白;
  带不带 Referer 返回同一密文 (与防盗链无关), 站点自身域 /upload_01/... 取图 404, 站内也没有
  任何明文图接口 (网页是 XHR 取密文 + crypto-js 现解), 所以只能脚本侧解。
- 盒端性能 (2026-10-28 加固): 首版用 Python int 列表解密 + 16 线程 9s 预热, 盒端 Jython 会为每张图
  造 ~15 万个 Integer 对象 (峰值上百 MB)、响应被拖到十几秒, 真机表现就是列表加载不出来; 现在盒端
  全程走 Java (java.net 下载 -> javax.crypto 解密 -> BitmapFactory 缩到 480 宽 -> Base64 编码),
  不建任何 Python 大列表, 预热硬上限 3.5s 到点即返回 (不再提前截止取号), 封面环节任何异常 (含
  java.lang.Error) 都兜底, 绝不影响列表与详情。
- 封面覆盖复修 (2026-10-28): 真机反馈"有些封面能加载, 有些加载不出来"。旧参数下取号 2.5s + 8 线程 +
  4MB 内嵌总量只够做页首十来张 (实测首页 56 条仅内嵌 10 张), 其余条目保留原 URL 必然不显示; 且失败结果
  (u"") 被永久写进缓存, 站点抖动过的那张当轮不再重试。现在: 取号不再提前截止 (只剩 3.5s 硬上限)、
  单张下载 3s 超时且失败立刻重试 1 次、Java 快路径 16 线程 (纯 Python 回退 6 线程)、内嵌总量 8MB、
  缓存改模块级共享且失败只记次数不写结果, 整页封面一轮排完; 没赶上硬上限的封面下一轮请求自动补上。
"""

import re
import time
import base64
import threading

try:
    from urllib.parse import quote as _quote
except ImportError:
    from urllib import quote as _quote

try:
    from urllib.request import Request as _Request
    from urllib.request import urlopen as _urlopen
except ImportError:
    from urllib2 import Request as _Request
    from urllib2 import urlopen as _urlopen

try:
    _STR = basestring
except NameError:
    _STR = str

_BIG = {"type": "rect", "ratio": 1.33}

# ---------------- 封面解密 (站点封面是 AES-128-CBC 密文, 原 URL 直传壳端只显示空白) ----------------
# 站方把封面 jpeg 加密后放进 cloudfront, 网页侧靠 /assets/js/image.js 里的 crypto-js 解密再渲染;
# 加 UA/Referer 返回的仍是同一密文 (与防盗链无关), 站点自身域 /upload_01/... 取图 404, 所以只能脚本侧解。
_PIC_KEY = (102, 53, 100, 57, 54, 53, 100, 102, 55, 53, 51, 51, 54, 50, 55, 48)
_PIC_IV = (57, 55, 98, 54, 48, 51, 57, 52, 97, 98, 99, 50, 102, 98, 101, 49)
_PIC_RAW_LIMIT = 900 * 1024           # 单张密文上限, 超出不内嵌 (防个别巨图拖垮整页)
_PIC_URI_BUDGET = 8 * 1024 * 1024     # 单次列表内嵌 base64 总量上限 (盒端缩图后约 40KB/张, 8MB 够整页)
_PIC_MAX_ITEMS = 200                  # 单次列表最多内嵌封面数 (页内全部; 真正封口的是时间/总量预算)
_PIC_HARD_CAP = 3.5                   # 预热硬上限: 到点即返回, 绝不拖住列表 (盒端超时会整页加载不出来)
_PIC_WORKERS = 16                     # Java 快路径线程数 (全程 Java 不建 Python 列表, 内存低, 整页封面一轮做完)
_PIC_WORKERS_PY = 8                   # 纯 Python 回退线程数 (每张图要建 int 列表, 8 是在产版本盒端实跑过的安全并发, 再高怕 OOM)
_PIC_DL_TIMEOUT = 3                   # 单张封面下载超时 (秒; 快失败才能把时间留给后面的封面)
_PIC_TRIES = 2                        # 单张封面下载尝试次数 (站点抖动/空响应重试一次通常就恢复)
_PIC_FAIL_MAX = 3                     # 单张封面累计失败上限, 达到才彻底放弃 (失败不进缓存, 下轮还会重试)
_PIC_CACHE_CHARS = 16 * 1024 * 1024   # 封面缓存总字符上限, 超出整块清空 (防盒端内存涨死)
_PIC_SHRINK_W = 480                   # 盒端可把封面缩到 480 宽再内嵌, 缩图失败就用原尺寸
_PIC_SHRINK_Q = 72                    # 缩图 JPEG 质量
_PIC_JAVA_OK = [None]                 # 盒端 Java 快路径是否可用 (None=未测, True/False=已测)
_PIC_JAVA_TRY = [0]                  # Java 快路径尝试次数 (下载/解密都没出图的一次也算)
_PIC_JAVA_HIT = [0]                  # Java 快路径成功出图次数

# ---------------- 封面缓存与失败记账 (模块级共享) ----------------
# 放模块级而不是实例级: 壳子每次请求若新建 Spider, 缓存也不会丢;
# 只把成功结果写进缓存, 失败只累计次数 (达 _PIC_FAIL_MAX 才放弃), 抖动过的封面下一轮请求自动补上。
_PIC_STORE = {}                       # 封面 URL -> data URI (只存成功结果)
_PIC_STORE_CHARS = [0]                # 成功缓存总字符量 (按量整块清理)
_PIC_FAILS = {}                       # 封面 URL -> 累计取图失败次数
_PIC_STORE_LOCK = threading.Lock()    # 模块级缓存锁 (实例锁只管预热取号)


def _pic_store_get(url):
    _PIC_STORE_LOCK.acquire()
    try:
        return _PIC_STORE.get(url)
    finally:
        _PIC_STORE_LOCK.release()


def _pic_store_put(url, uri):
    _PIC_STORE_LOCK.acquire()
    try:
        if _PIC_STORE_CHARS[0] >= _PIC_CACHE_CHARS:   # 按累计字符量整块清理, 防盒端内存涨死
            _PIC_STORE.clear()
            _PIC_STORE_CHARS[0] = 0
        _PIC_STORE[url] = uri
        _PIC_STORE_CHARS[0] = _PIC_STORE_CHARS[0] + len(uri)
    finally:
        _PIC_STORE_LOCK.release()


def _pic_fail_get(url):
    _PIC_STORE_LOCK.acquire()
    try:
        return _PIC_FAILS.get(url, 0)
    finally:
        _PIC_STORE_LOCK.release()


def _pic_fail_bump(url):
    _PIC_STORE_LOCK.acquire()
    try:
        n = _PIC_FAILS.get(url, 0) + 1
        if len(_PIC_FAILS) < 4096:                # 记账表本身也封顶, 防长跑时无限涨
            _PIC_FAILS[url] = n
        return n
    finally:
        _PIC_STORE_LOCK.release()


def _pic_java_ok():
    """盒端 Java 快路径能不能用 (只判一次); 不能用就把预热线程数压到安全值。"""
    if _PIC_JAVA_OK[0] is None:
        try:
            from java.net import URL as _pic_URL0
            from javax.crypto import Cipher as _pic_Cipher0
            _PIC_JAVA_OK[0] = True
        except:
            _PIC_JAVA_OK[0] = False
    return _PIC_JAVA_OK[0]

_PIC_SBOX = (
    99, 124, 119, 123, 242, 107, 111, 197, 48, 1, 103, 43, 254, 215, 171, 118,
    202, 130, 201, 125, 250, 89, 71, 240, 173, 212, 162, 175, 156, 164, 114, 192,
    183, 253, 147, 38, 54, 63, 247, 204, 52, 165, 229, 241, 113, 216, 49, 21,
    4, 199, 35, 195, 24, 150, 5, 154, 7, 18, 128, 226, 235, 39, 178, 117,
    9, 131, 44, 26, 27, 110, 90, 160, 82, 59, 214, 179, 41, 227, 47, 132,
    83, 209, 0, 237, 32, 252, 177, 91, 106, 203, 190, 57, 74, 76, 88, 207,
    208, 239, 170, 251, 67, 77, 51, 133, 69, 249, 2, 127, 80, 60, 159, 168,
    81, 163, 64, 143, 146, 157, 56, 245, 188, 182, 218, 33, 16, 255, 243, 210,
    205, 12, 19, 236, 95, 151, 68, 23, 196, 167, 126, 61, 100, 93, 25, 115,
    96, 129, 79, 220, 34, 42, 144, 136, 70, 238, 184, 20, 222, 94, 11, 219,
    224, 50, 58, 10, 73, 6, 36, 92, 194, 211, 172, 98, 145, 149, 228, 121,
    231, 200, 55, 109, 141, 213, 78, 169, 108, 86, 244, 234, 101, 122, 174, 8,
    186, 120, 37, 46, 28, 166, 180, 198, 232, 221, 116, 31, 75, 189, 139, 138,
    112, 62, 181, 102, 72, 3, 246, 14, 97, 53, 87, 185, 134, 193, 29, 158,
    225, 248, 152, 17, 105, 217, 142, 148, 155, 30, 135, 233, 206, 85, 40, 223,
    140, 161, 137, 13, 191, 230, 66, 104, 65, 153, 45, 15, 176, 84, 187, 22,
)
_PIC_RCON = (1, 2, 4, 8, 16, 32, 64, 128, 27, 54)
_PIC_SBOX_INV = [0] * 256
for _pic_i in range(256):
    _PIC_SBOX_INV[_PIC_SBOX[_pic_i]] = _pic_i


def _pic_xtime(a):
    a = a << 1
    if a & 0x100:
        a = (a ^ 0x1b) & 0xff
    return a


def _pic_mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        b >>= 1
        a = _pic_xtime(a)
    return r


def _pic_rotr(w, n):
    return ((w >> n) | ((w << (32 - n)) & 0xffffffff)) & 0xffffffff


_PIC_TD0 = []
for _pic_i in range(256):
    _pic_s = _PIC_SBOX_INV[_pic_i]
    _PIC_TD0.append((_pic_mul(_pic_s, 0x0e) << 24) | (_pic_mul(_pic_s, 0x09) << 16)
                    | (_pic_mul(_pic_s, 0x0d) << 8) | _pic_mul(_pic_s, 0x0b))
_PIC_TD1 = [_pic_rotr(_pic_w, 8) for _pic_w in _PIC_TD0]
_PIC_TD2 = [_pic_rotr(_pic_w, 16) for _pic_w in _PIC_TD0]
_PIC_TD3 = [_pic_rotr(_pic_w, 24) for _pic_w in _PIC_TD0]


def _pic_inv_mix(w):
    b0 = (w >> 24) & 0xff
    b1 = (w >> 16) & 0xff
    b2 = (w >> 8) & 0xff
    b3 = w & 0xff
    return (((_pic_mul(b0, 0x0e) ^ _pic_mul(b1, 0x0b) ^ _pic_mul(b2, 0x0d) ^ _pic_mul(b3, 0x09)) << 24)
            | ((_pic_mul(b0, 0x09) ^ _pic_mul(b1, 0x0e) ^ _pic_mul(b2, 0x0b) ^ _pic_mul(b3, 0x0d)) << 16)
            | ((_pic_mul(b0, 0x0d) ^ _pic_mul(b1, 0x09) ^ _pic_mul(b2, 0x0e) ^ _pic_mul(b3, 0x0b)) << 8)
            | (_pic_mul(b0, 0x0b) ^ _pic_mul(b1, 0x0d) ^ _pic_mul(b2, 0x09) ^ _pic_mul(b3, 0x0e)))


def _pic_dec_keys():
    """AES-128 解密密钥序列: rk[10] | InvMixColumns(rk[9..1]) | rk[0]。"""
    rk = []
    for _pic_i in range(4):
        rk.append((_PIC_KEY[4 * _pic_i] << 24) | (_PIC_KEY[4 * _pic_i + 1] << 16)
                  | (_PIC_KEY[4 * _pic_i + 2] << 8) | _PIC_KEY[4 * _pic_i + 3])
    for _pic_i in range(4, 44):
        _pic_t = rk[_pic_i - 1]
        if _pic_i % 4 == 0:
            _pic_t = ((_pic_t << 8) | ((_pic_t >> 24) & 0xff)) & 0xffffffff
            _pic_t = ((_PIC_SBOX[(_pic_t >> 24) & 0xff] << 24)
                      | (_PIC_SBOX[(_pic_t >> 16) & 0xff] << 16)
                      | (_PIC_SBOX[(_pic_t >> 8) & 0xff] << 8)
                      | _PIC_SBOX[_pic_t & 0xff]) ^ (_PIC_RCON[_pic_i // 4 - 1] << 24)
        rk.append(rk[_pic_i - 4] ^ _pic_t)
    kd = [rk[40], rk[41], rk[42], rk[43]]
    for _pic_r in range(9, 0, -1):
        for _pic_i in range(4):
            kd.append(_pic_inv_mix(rk[4 * _pic_r + _pic_i]))
    kd.extend([rk[0], rk[1], rk[2], rk[3]])
    return kd


_PIC_KD = _pic_dec_keys()


def _pic_ints(data):
    """bytes/bytearray/str -> int 列表 (py2/py3/Jython 通用)。"""
    if isinstance(data, bytearray):
        return [v & 0xff for v in data]
    try:
        if isinstance(data, bytes):
            return list(bytearray(data))
    except Exception:
        pass
    if isinstance(data, _STR):
        return [ord(c) & 0xff for c in data]
    try:
        return [int(v) & 0xff for v in data]
    except Exception:
        return []


def _pic_bval(v):
    """Java byte[] 元素 / py2 单字符 / int -> 0-255 整数 (三种运行时都安全)。"""
    if isinstance(v, int):
        return v & 0xff
    if isinstance(v, _STR):
        try:
            return ord(v) & 0xff
        except Exception:
            return 0
    try:
        return int(v) & 0xff
    except Exception:
        return 0


def _pic_unpad_java(barr):
    """Java byte[] 上的 PKCS7 校验剥离 (只读尾部 pad 个字节, 不整表遍历)。"""
    n = len(barr)
    if n < 16 or n % 16:
        return barr
    pad = _pic_bval(barr[n - 1])
    if pad < 1 or pad > 16 or pad > n:
        return barr
    for _pic_i in range(n - pad, n):
        if _pic_bval(barr[_pic_i]) != pad:
            return barr
    try:
        from java.util import Arrays as _pic_Arrays
        return _pic_Arrays.copyOf(barr, n - pad)
    except:
        return barr


def _pic_kind_java(barr):
    """按图片魔数判定类型; 不是图片说明没解对, 返回空串让调用方降级。"""
    if len(barr) < 4:
        return u""
    b0 = _pic_bval(barr[0])
    b1 = _pic_bval(barr[1])
    b2 = _pic_bval(barr[2])
    b3 = _pic_bval(barr[3])
    if b0 == 0xff and b1 == 0xd8 and b2 == 0xff:
        return u"jpeg"
    if b0 == 0x89 and b1 == 0x50 and b2 == 0x4e and b3 == 0x47:
        return u"png"
    if b0 == 0x47 and b1 == 0x49 and b2 == 0x46:
        return u"gif"
    if b0 == 0x52 and b1 == 0x49 and b2 == 0x46 and b3 == 0x46:
        return u"webp"
    if b0 == 0x42 and b1 == 0x4d:
        return u"bmp"
    return u""


def _pic_shrink_java(barr):
    """盒端用 android.graphics 把封面缩到 _PIC_SHRINK_W 宽再重编码 (体积降一个量级);
    拿不到图形类或任何异常都返回 None, 调用方按原尺寸内嵌。"""
    try:
        from android.graphics import BitmapFactory as _pic_BF
        from android.graphics import Bitmap as _pic_BM
        from java.io import ByteArrayOutputStream as _pic_BAOS
    except:
        return None
    try:
        bm = _pic_BF.decodeByteArray(barr, 0, len(barr))
        if bm is None:
            return None
        w = bm.getWidth()
        h = bm.getHeight()
        if w > _PIC_SHRINK_W and h > 0:
            nh = int(round(float(h) * float(_PIC_SHRINK_W) / float(w)))
            if nh < 1:
                nh = 1
            try:
                bm2 = _pic_BM.createScaledBitmap(bm, _PIC_SHRINK_W, nh, True)
            except:
                bm2 = None
            if bm2 is not None:
                try:
                    bm.recycle()
                except:
                    pass
                bm = bm2
        bos = _pic_BAOS()
        try:
            ok = bm.compress(_pic_BM.CompressFormat.JPEG, _PIC_SHRINK_Q, bos)
        except:
            ok = False
        try:
            bm.recycle()
        except:
            pass
        if not ok:
            return None
        small = bos.toByteArray()
        if len(small) < 512:
            return None
        return small
    except:
        return None


def _pic_b64_java(barr):
    """Java byte[] -> base64 文本 (用 Android 自带实现, 不建 Python int 列表)。"""
    try:
        from android.util import Base64 as _pic_B64
        return _txt(_pic_B64.encodeToString(barr, _pic_B64.NO_WRAP))
    except:
        pass
    try:
        from javax.xml.bind import DatatypeConverter as _pic_DTC
        return _txt(_pic_DTC.printBase64Binary(barr))
    except:
        return u""


def _pic_bytes_from_java(barr):
    """Java byte[] -> py2 字节串 (逐字节写 bytearray, 不建中间列表)。"""
    try:
        n = len(barr)
        ba = bytearray(n)
        for _pic_i in range(n):
            ba[_pic_i] = _pic_bval(barr[_pic_i])
        return bytes(ba)
    except:
        return None


def _pic_java_miss():
    """Java 快路径这一次没出图: 记账; 若连一张都出不来就关掉快路径, 放行纯 Python 回退。"""
    _PIC_JAVA_TRY[0] = _PIC_JAVA_TRY[0] + 1
    if _PIC_JAVA_HIT[0] == 0 and _PIC_JAVA_TRY[0] >= 8:
        _PIC_JAVA_OK[0] = False
    return u""


def _pic_uri_java(url, ua, ref):
    """盒端快路径: 下载 -> AES 解密 -> 缩图 -> base64 全程走 Java, 不建任何 Python 大列表,
    内存与耗时都远低于纯 Python 回退; 站点抖动/空响应立刻重试一次 (_PIC_TRIES 次都出不了图
    才记账), 任何异常 (含 java.lang.Error) 一律兜底返回 u""。"""
    try:
        from java.net import URL as _pic_URL
        from javax.crypto import Cipher as _pic_Cipher
    except:
        _PIC_JAVA_OK[0] = False           # 连 Java 类都拿不到: 判定回退 (预热线程数随之压低)
        return u""
    _PIC_JAVA_OK[0] = True
    for _pic_att in range(_PIC_TRIES):
        uri = _pic_uri_java_once(url, ua, ref)
        if uri:
            _PIC_JAVA_TRY[0] = _PIC_JAVA_TRY[0] + 1
            _PIC_JAVA_HIT[0] = _PIC_JAVA_HIT[0] + 1
            return uri
    return _pic_java_miss()


def _pic_uri_java_once(url, ua, ref):
    """单次尝试: 下载密文 -> AES 解密 -> 去 PKCS7 -> 缩图 -> base64; 任何失败返回 u""。"""
    try:
        from java.net import URL as _pic_URL
        from java.io import ByteArrayOutputStream as _pic_BAOS2
        from jarray import zeros as _pic_zeros
        from javax.crypto import Cipher as _pic_Cipher
        from javax.crypto.spec import SecretKeySpec as _pic_SKey
        from javax.crypto.spec import IvParameterSpec as _pic_IVSpec
    except:
        return u""
    con = None
    try:
        con = _pic_URL(_txt(url)).openConnection()
        try:
            con.setConnectTimeout(_PIC_DL_TIMEOUT * 1000)
            con.setReadTimeout(_PIC_DL_TIMEOUT * 1000)
            con.setRequestProperty(u"User-Agent", _txt(ua))
            con.setRequestProperty(u"Referer", _txt(ref))
        except:
            pass
        ins = con.getInputStream()
        buf = _pic_zeros(16384, "b")
        bos = _pic_BAOS2()
        got = 0
        while True:
            n = ins.read(buf)
            if n <= 0:
                break
            bos.write(buf, 0, n)
            got += n
            if got > _PIC_RAW_LIMIT:
                break
        try:
            ins.close()
        except:
            pass
        ct = bos.toByteArray()
        n = len(ct) // 16 * 16
        if n < 32:
            return u""
        if n != len(ct):
            try:
                from java.util import Arrays as _pic_Arrays2
                ct = _pic_Arrays2.copyOf(ct, n)
            except:
                return u""
        key = _pic_zeros(16, "b")
        for _pic_i in range(16):
            _pic_v = _PIC_KEY[_pic_i]
            key[_pic_i] = _pic_v - 256 if _pic_v > 127 else _pic_v
        iv = _pic_zeros(16, "b")
        for _pic_i in range(16):
            _pic_v = _PIC_IV[_pic_i]
            iv[_pic_i] = _pic_v - 256 if _pic_v > 127 else _pic_v
        cipher = _pic_Cipher.getInstance(u"AES/CBC/NoPadding")
        cipher.init(_pic_Cipher.DECRYPT_MODE, _pic_SKey(key, u"AES"), _pic_IVSpec(iv))
        dec = cipher.doFinal(ct)
        dec = _pic_unpad_java(dec)
        kind = _pic_kind_java(dec)
        if not kind:
            return u""
        small = _pic_shrink_java(dec)      # 能缩就缩 (缩完统一按 jpeg 标注, 体积降一个量级)
        if small is not None:
            dec = small
            kind = u"jpeg"
        b64 = _pic_b64_java(dec)
        if not b64:
            raw2 = _pic_bytes_from_java(dec)
            if raw2:
                try:
                    b64 = _txt(base64.b64encode(raw2))
                except:
                    b64 = u""
        if not b64:
            return u""
        return u"data:image/" + kind + u";base64," + b64
    except:
        return u""
    finally:
        try:
            if con is not None:
                con.disconnect()
        except:
            pass


def _pic_aes_py(ints):
    """纯 Python AES-128-CBC 解密 (NoPadding), 输入输出均为 int 列表 (CPython 约 0.2s/150KB)。"""
    n = len(ints) // 16 * 16
    if n <= 0:
        return None
    kd = _PIC_KD
    td0 = _PIC_TD0
    td1 = _PIC_TD1
    td2 = _PIC_TD2
    td3 = _PIC_TD3
    si = _PIC_SBOX_INV
    out = [0] * n
    prev = list(_PIC_IV)
    for off in range(0, n, 16):
        s0 = ((ints[off] << 24) | (ints[off + 1] << 16) | (ints[off + 2] << 8) | ints[off + 3]) ^ kd[0]
        s1 = ((ints[off + 4] << 24) | (ints[off + 5] << 16) | (ints[off + 6] << 8) | ints[off + 7]) ^ kd[1]
        s2 = ((ints[off + 8] << 24) | (ints[off + 9] << 16) | (ints[off + 10] << 8) | ints[off + 11]) ^ kd[2]
        s3 = ((ints[off + 12] << 24) | (ints[off + 13] << 16) | (ints[off + 14] << 8) | ints[off + 15]) ^ kd[3]
        for r in range(1, 10):
            b = r * 4
            t0 = td0[(s0 >> 24) & 0xff] ^ td1[(s3 >> 16) & 0xff] ^ td2[(s2 >> 8) & 0xff] ^ td3[s1 & 0xff] ^ kd[b]
            t1 = td0[(s1 >> 24) & 0xff] ^ td1[(s0 >> 16) & 0xff] ^ td2[(s3 >> 8) & 0xff] ^ td3[s2 & 0xff] ^ kd[b + 1]
            t2 = td0[(s2 >> 24) & 0xff] ^ td1[(s1 >> 16) & 0xff] ^ td2[(s0 >> 8) & 0xff] ^ td3[s3 & 0xff] ^ kd[b + 2]
            t3 = td0[(s3 >> 24) & 0xff] ^ td1[(s2 >> 16) & 0xff] ^ td2[(s1 >> 8) & 0xff] ^ td3[s0 & 0xff] ^ kd[b + 3]
            s0 = t0
            s1 = t1
            s2 = t2
            s3 = t3
        o0 = ((si[(s0 >> 24) & 0xff] << 24) | (si[(s3 >> 16) & 0xff] << 16)
              | (si[(s2 >> 8) & 0xff] << 8) | si[s1 & 0xff]) ^ kd[40]
        o1 = ((si[(s1 >> 24) & 0xff] << 24) | (si[(s0 >> 16) & 0xff] << 16)
              | (si[(s3 >> 8) & 0xff] << 8) | si[s2 & 0xff]) ^ kd[41]
        o2 = ((si[(s2 >> 24) & 0xff] << 24) | (si[(s1 >> 16) & 0xff] << 16)
              | (si[(s0 >> 8) & 0xff] << 8) | si[s3 & 0xff]) ^ kd[42]
        o3 = ((si[(s3 >> 24) & 0xff] << 24) | (si[(s2 >> 16) & 0xff] << 16)
              | (si[(s1 >> 8) & 0xff] << 8) | si[s0 & 0xff]) ^ kd[43]
        out[off] = ((o0 >> 24) & 0xff) ^ prev[0]
        out[off + 1] = ((o0 >> 16) & 0xff) ^ prev[1]
        out[off + 2] = ((o0 >> 8) & 0xff) ^ prev[2]
        out[off + 3] = (o0 & 0xff) ^ prev[3]
        out[off + 4] = ((o1 >> 24) & 0xff) ^ prev[4]
        out[off + 5] = ((o1 >> 16) & 0xff) ^ prev[5]
        out[off + 6] = ((o1 >> 8) & 0xff) ^ prev[6]
        out[off + 7] = (o1 & 0xff) ^ prev[7]
        out[off + 8] = ((o2 >> 24) & 0xff) ^ prev[8]
        out[off + 9] = ((o2 >> 16) & 0xff) ^ prev[9]
        out[off + 10] = ((o2 >> 8) & 0xff) ^ prev[10]
        out[off + 11] = (o2 & 0xff) ^ prev[11]
        out[off + 12] = ((o3 >> 24) & 0xff) ^ prev[12]
        out[off + 13] = ((o3 >> 16) & 0xff) ^ prev[13]
        out[off + 14] = ((o3 >> 8) & 0xff) ^ prev[14]
        out[off + 15] = (o3 & 0xff) ^ prev[15]
        prev = ints[off:off + 16]
    return out


def _pic_unpad(vals):
    """密文按整块补齐, 站点 NoPadding 解密后尾部是 PKCS7 填充, 校验通过再剥离。"""
    n = len(vals)
    if n < 16 or n % 16:
        return vals
    pad = vals[n - 1]
    if pad < 1 or pad > 16 or pad > n:
        return vals
    for _pic_i in range(n - pad, n):
        if vals[_pic_i] != pad:
            return vals
    return vals[:n - pad]


def _pic_kind(vals):
    """按图片魔数判定类型; 不是图片说明没解对, 返回空串让调用方降级。"""
    if len(vals) < 4:
        return u""
    if vals[0] == 0xff and vals[1] == 0xd8 and vals[2] == 0xff:
        return u"jpeg"
    if vals[0] == 0x89 and vals[1] == 0x50 and vals[2] == 0x4e and vals[3] == 0x47:
        return u"png"
    if vals[0] == 0x47 and vals[1] == 0x49 and vals[2] == 0x46:
        return u"gif"
    if vals[0] == 0x52 and vals[1] == 0x49 and vals[2] == 0x46 and vals[3] == 0x46:
        return u"webp"
    if vals[0] == 0x42 and vals[1] == 0x4d:
        return u"bmp"
    return u""


def _pic_data_uri(raw):
    """封面密文字节 -> data:image/*;base64 URI; 空/超限/解密失败/非图片一律返回 u"" (调用方保留原 URL)。"""
    if not raw:
        return u""
    ints = _pic_ints(raw)
    if len(ints) < 32 or len(ints) > _PIC_RAW_LIMIT:
        return u""
    vals = _pic_aes_py(ints)
    if not vals:
        return u""
    vals = _pic_unpad(vals)
    kind = _pic_kind(vals)
    if not kind:
        return u""
    try:
        b64 = base64.b64encode(bytes(bytearray(vals)))
    except Exception:
        return u""
    return u"data:image/" + kind + u";base64," + _txt(b64)


def _txt(v):
    if v is None:
        return u""
    if isinstance(v, bytes):
        try:
            return v.decode("utf-8")
        except Exception:
            return v.decode("utf-8", "ignore")
    if isinstance(v, _STR):
        return v
    try:
        return unicode(v)
    except NameError:
        return str(v)
    except Exception:
        return u""


def _unescape_once(s):
    """单次 HTML 实体解码, 绝不重复调用 (防简介双重解码乱码)。"""
    s = _txt(s)
    try:
        from html import unescape as _html_unescape
        return _html_unescape(s)
    except Exception:
        pass
    try:
        from HTMLParser import HTMLParser as _HP
        return _HP().unescape(s)
    except Exception:
        pass
    return (s.replace(u"&amp;", u"&").replace(u"&quot;", u'"')
             .replace(u"&#39;", u"'").replace(u"&#039;", u"'")
             .replace(u"&lt;", u"<").replace(u"&gt;", u">")
             .replace(u"&nbsp;", u" "))


try:
    from base.spider import BaseSpider
except Exception:
    try:
        from base.spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            def fetch(self, url, headers=None):
                req = _Request(url, headers=headers or {})
                resp = _urlopen(req, timeout=12)
                try:
                    data = resp.read()
                finally:
                    try:
                        resp.close()
                    except Exception:
                        pass
                if isinstance(data, bytes):
                    data = data.decode("utf-8", "ignore")

                class _Resp(object):
                    pass

                r = _Resp()
                r.text = data
                return r


class Spider(BaseSpider):
    def __init__(self):
        self.host = u"https://alcohol.kzjdba.cc"
        self.ua = (u"Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   u"AppleWebKit/537.36 (KHTML, like Gecko) "
                   u"Chrome/124.0.0.0 Safari/537.36")
        self.headers = {
            "User-Agent": self.ua,
            "Referer": self.host + u"/",
            "Accept-Language": u"zh-CN,zh;q=0.9",
        }
        self._pic_lock = threading.Lock()         # 预热线程的取号锁 (封面缓存在模块级共享)

    def getName(self):
        return u"91jav"

    def init(self, extend=""):
        pass

    def getDependence(self):
        return ""

    def isVideoFormat(self, url):
        u = _txt(url).lower()
        return any(x in u for x in (u".m3u8", u".mp4", u".mkv"))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def localProxy(self, param):
        # T4 空实现: 本源不走代理线路, 直连优先
        return []

    # ---------------- 通用 ----------------

    def _fetch(self, url):
        """优先壳内 fetch, 异常时 urllib 直连兜底 (读取超时 12s, 连接 8s 内由壳/超时收口)。"""
        text = u""
        try:
            resp = self.fetch(url, headers=self.headers)
        except TypeError:
            try:
                resp = self.fetch(url)
            except Exception:
                resp = None
        except Exception:
            resp = None
        if resp is not None:
            if isinstance(resp, _STR) or isinstance(resp, bytes):
                text = _txt(resp)
            else:
                text = _txt(getattr(resp, "text", u""))
                if not text:
                    text = _txt(getattr(resp, "content", u""))
            if text:
                return text
            if isinstance(resp, _STR) or getattr(resp, "text", None) is not None:
                return u""
        try:
            req = _Request(_txt(url), headers=self.headers)
            r = _urlopen(req, timeout=12)
            try:
                data = r.read()
            finally:
                try:
                    r.close()
                except Exception:
                    pass
            return _txt(data)
        except Exception:
            return u""

    @staticmethod
    def _clean(s):
        """strip 标签 + 单次 unescape, 供标题/简介使用。"""
        s = re.sub(r"<[^>]+>", u"", _txt(s or u""))
        return _unescape_once(s).strip()

    @staticmethod
    def _groups(pat, text):
        """finditer 取第 1 组: 真 Jython 2.7.3 的 re.findall 在个别模式上会返回错值, finditer 实测正确, 故详情提取一律走 finditer。"""
        return [m.group(1) for m in re.finditer(pat, text or u"")]

    @staticmethod
    def _skip_minor(name):
        n = _txt(name or u"").lower()
        keys = (u"萝莉", u"幼女", u"小学生", u"loli", u"underage", u"未成年", u"女童")
        return any(k in n for k in keys)

    def _fix_pic(self, pic):
        pic = _txt(pic or u"").strip()
        if not pic:
            return u""
        if pic.startswith(u"//"):
            return u"https:" + pic
        if pic.startswith(u"/"):
            return self.host + pic
        return pic

    # ---------------- 封面解密 ----------------

    def _pic_bytes(self, url):
        """封面密文按原始字节读 (不能走 self._fetch, 它会把字节解码成文本丢信息)。"""
        try:
            req = _Request(_txt(url), headers=self.headers)
            r = _urlopen(req, timeout=10)
            try:
                raw = r.read()
            finally:
                try:
                    r.close()
                except Exception:
                    pass
        except Exception:
            return None
        if isinstance(raw, bytes):
            return raw
        if isinstance(raw, _STR):
            try:
                return raw.encode("latin-1", "ignore")
            except Exception:
                return None
        return None

    def _pic_uri(self, url):
        """密文封面 URL -> data URI; 成功的进模块级缓存 (失败不进缓存, 只累计次数),
        站点抖动造成的个别空白下一轮请求自动补上; 盒端优先走全程 Java 的快路径。"""
        url = _txt(url or u"").strip()
        if not url.startswith(u"http"):
            return u""
        hit = _pic_store_get(url)
        if hit:
            return hit
        if _pic_fail_get(url) >= _PIC_FAIL_MAX:
            return u""
        uri = u""
        if _pic_java_ok():
            try:
                uri = _pic_uri_java(url, self.ua, self.host + u"/")
            except:
                uri = u""
        if not uri and _PIC_JAVA_OK[0] is not True:
            try:
                uri = _pic_data_uri(self._pic_bytes(url))
            except:
                uri = u""
        if uri:
            _pic_store_put(url, uri)
        else:
            _pic_fail_bump(url)
        return uri

    def _fill_pics(self, items):
        """列表封面: 命中缓存直接换成 data URI, 其余并行下载解密 (Java 快路径 16 线程,
        纯 Python 回退压到 6 线程); 整页封面一轮排完队, 只有 3.5s 硬上限到点才收尾,
        到点没赶上的条目保留原 URL (下一轮请求会自动补上), 绝不拖死列表。"""
        pending = []
        for it in items or []:
            try:
                pic = _txt(it.get("vod_pic") or u"").strip()
            except Exception:
                continue
            if not pic.startswith(u"http"):
                continue
            hit = _pic_store_get(pic)
            if hit:
                it["vod_pic"] = hit
                continue
            if _pic_fail_get(pic) >= _PIC_FAIL_MAX:
                continue
            pending.append(it)
        if not pending:
            return items
        hard_end = time.time() + _PIC_HARD_CAP
        state = {"idx": 0, "used": 0}
        total = len(pending)
        lock = self._pic_lock

        def _work():
            while True:
                lock.acquire()
                try:
                    i = state["idx"]
                    if i >= total:
                        return
                    state["idx"] = i + 1
                finally:
                    lock.release()
                if state["used"] >= _PIC_URI_BUDGET or i >= _PIC_MAX_ITEMS:
                    return
                if time.time() >= hard_end:
                    return                     # 到点不再起新活, 结果也来不及塞进响应
                try:
                    it = pending[i]
                    uri = self._pic_uri(_txt(it.get("vod_pic") or u""))
                except:
                    uri = u""
                if uri:
                    it["vod_pic"] = uri
                    lock.acquire()
                    try:
                        state["used"] = state["used"] + len(uri)
                    finally:
                        lock.release()

        if total <= 1:
            try:
                _work()
            except:
                pass
            return items
        workers = _PIC_WORKERS if _pic_java_ok() else _PIC_WORKERS_PY
        if workers > total:
            workers = total
        ths = []
        try:
            for _pic_n in range(workers):
                t = threading.Thread(target=_work)
                try:
                    t.setDaemon(True)
                except:
                    pass
                ths.append(t)
                t.start()
        except:
            return items                       # 起不了线程就退化成原 URL, 不让列表挂掉
        for t in ths:
            try:
                rest = hard_end - time.time()
                t.join(rest if rest > 0 else 0.0)
            except:
                pass
        return items

    def _parse_list(self, html):
        """按 /videos/ 锚点分卡解析: 有封面的卡优先覆盖同番号无封面的卡 (首页榜单区先出现无封面卡)。"""
        if not html:
            return []
        order = []
        by_id = {}
        for m in re.finditer(r'<a[^>]*href="/videos/([^"/]+)"[^>]*>([\s\S]{0,2000}?)</a>', html, re.I):
            code = _txt(m.group(1)).strip()
            if not code or u"/" in code:
                continue
            block = m.group(2)
            pic = u""
            pm = re.search(r'(?:z-image-loader-url|data-src)="(https://[^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"', block, re.I)
            if pm:
                pic = pm.group(1)
            else:
                pm = re.search(r'<img[^>]*?\ssrc="(https://[^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"', block, re.I)
                if pm:
                    pic = pm.group(1)
            name = u""
            tm = re.search(r"<p[^>]*>([^<]+)</p>", block)
            if tm:
                name = self._clean(tm.group(1))
            if not name:
                am = re.search(r'alt="([^"]+)"', block)
                if am:
                    name = self._clean(am.group(1))
            if not name:
                name = code
            if self._skip_minor(name) or self._skip_minor(code):
                continue
            remarks = u""
            rm = re.search(r'<span class="label">([^<]+)</span>', block)
            if rm:
                remarks = self._clean(rm.group(1))
            pic = self._fix_pic(pic)
            if code in by_id:
                if not by_id[code]["vod_pic"] and pic:
                    by_id[code]["vod_pic"] = pic
                    by_id[code]["vod_name"] = name
                    by_id[code]["vod_remarks"] = remarks
                continue
            item = {
                "vod_id": code,
                "vod_name": name,
                "vod_pic": pic,
                "vod_remarks": remarks,
                "style": dict(_BIG),
            }
            by_id[code] = item
            order.append(item)
        # 封面解密内嵌: 站点封面是 AES 密文, 不处理壳端只显示空白; 封面环节整体兜底, 不许影响列表
        try:
            self._fill_pics(order)
        except:
            pass
        return order

    def _has_next(self, html, next_frag):
        """下一页判定: 优先看分页区是否含下一页路径, 兜底每页 24 条满页 (阈值 = 实际每页条数)。"""
        if html and next_frag and next_frag in html:
            return True
        return False

    def _page_result(self, items, page, has_next):
        pagecount = page + 1 if (has_next and items) else page
        if pagecount < 1:
            pagecount = 1
        return {
            "list": items,
            "page": page,
            "pagecount": pagecount,
            "limit": max(1, len(items) or 24),
            "total": pagecount * max(1, len(items) or 24),
        }

    # ---------------- 首页 ----------------

    def _home_videos(self):
        videos = self._parse_list(self._fetch(self.host + u"/"))
        if not videos:
            videos = self._parse_list(self._fetch(self.host + u"/new"))
        return videos

    def homeContent(self, filter):
        classes = [
            {"type_id": "home", "type_name": u"首页最新"},
            {"type_id": "new", "type_name": u"今日更新"},
            {"type_id": "theme/detail/3", "type_name": u"中文字幕"},
            {"type_id": "theme/detail/11/hot", "type_name": u"无码高清"},
            {"type_id": "actress/hot", "type_name": u"热门女优"},
            {"type_id": "theme", "type_name": u"专题合集"},
            {"type_id": "recommend", "type_name": u"官方推荐"},
            {"type_id": "release", "type_name": u"全新上市"},
            {"type_id": "popular", "type_name": u"热门影片"},
            {"type_id": "theme/detail/17/hot", "type_name": u"网黄精选"},
            {"type_id": "theme/detail/3/hot", "type_name": u"中文字幕热门"},
        ]
        filters = {}
        sort_filter = {"key": "sort", "name": u"排序", "value": [
            {"n": u"全部", "v": ""},
            {"n": u"最新", "v": "update"},
            {"n": u"热门", "v": "hot"},
        ]}
        for c in classes:
            if c["type_id"].startswith("theme/detail/"):
                filters[c["type_id"]] = [sort_filter]
            else:
                filters[c["type_id"]] = []
        return {"class": classes, "list": self._home_videos(), "filters": filters}

    def homeVideoContent(self):
        return {"list": self._home_videos()}

    # ---------------- 分类 ----------------

    def _category_url(self, tid, page, extend):
        """路径式分页 (原稿 ?page= 恒回第 1 页, 已按实测改写)。"""
        tid = _txt(tid or u"home").strip().strip(u"/")
        if tid == "home" or tid == "":
            return self.host + u"/", True
        sort = u""
        if isinstance(extend, dict):
            sort = _txt(extend.get("sort", u"")).strip()
        base = self.host + u"/" + tid
        if tid.startswith("theme/detail/"):
            if tid.endswith("/hot"):
                url = base if page <= 1 else base + u"/" + _txt(page)
                return url, False
            if sort == "hot":
                url = base + u"/hot" if page <= 1 else base + u"/hot/" + _txt(page)
                return url, False
            # 默认/最新: 第 1 页走原路径, 翻页走 /update/{pg} (站内分页链接即此格式)
            url = base + u"/" if page <= 1 else base + u"/update/" + _txt(page)
            return url, False
        if tid in ("new", "release", "actress/hot"):
            url = base + u"/" if page <= 1 else base + u"/" + _txt(page)
            return url, False
        # popular / recommend / theme(目录页) 无分页
        return base + u"/", True

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1
        url, single = self._category_url(tid, page, extend)
        html = self._fetch(url)
        items = self._parse_list(html)
        if single:
            return self._page_result(items, page, False)
        # 下一页: 看分页区是否含下一页路径, 兜底满 24 条 (实测每页 24 条主卡)
        next_frag = u""
        tid_s = _txt(tid or u"").strip().strip(u"/")
        if tid_s.startswith("theme/detail/") and not tid_s.endswith("/hot"):
            next_frag = tid_s + u"/update/" + _txt(page + 1)
            if isinstance(extend, dict) and _txt(extend.get("sort", u"")) == "hot":
                next_frag = tid_s + u"/hot/" + _txt(page + 1)
        elif tid_s.startswith("theme/detail/"):
            next_frag = tid_s + u"/" + _txt(page + 1)
        elif tid_s in ("new", "release", "actress/hot"):
            next_frag = u"/" + tid_s + u"/" + _txt(page + 1)
        has_next = self._has_next(html, next_frag) or len(items) >= 24
        return self._page_result(items, page, has_next)

    # ---------------- 搜索 ----------------

    def searchContent(self, key, quick, pg="1"):
        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1
        q = _txt(key or u"").strip()
        if not q:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}
        enc = _quote(q.encode("utf-8") if isinstance(q, _STR) else _txt(q), safe="")
        # 实测: /search/{kw}?type=video 回首页; 唯 /cn/search/{kw}[/{pg}] (翻页会 302 到 /search/{kw}/{pg}) 返回真搜索页
        if page > 1:
            url = u"%s/cn/search/%s/%s" % (self.host, enc, page)
        else:
            url = u"%s/cn/search/%s" % (self.host, enc)
        html = self._fetch(url)
        items = self._parse_list(html)
        has_next = self._has_next(html, u"/search/" + enc + u"/" + _txt(page + 1)) or len(items) >= 24
        return self._page_result(items, page, has_next)

    # ---------------- 详情 ----------------

    def _meta_title(self, html):
        for pat in (
            r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"',
            r"<title>([^<]+)</title>",
        ):
            m = re.search(pat, html or u"", re.I)
            if m:
                t = self._clean(m.group(1))
                for s in (u" - 91jav", u" | 91jav", u" - 91JAV"):
                    if t.endswith(s):
                        t = t[: -len(s)]
                return t.strip()
        return u""

    def _extract_hls(self, html):
        if not html:
            return u""
        m = re.search(r'var\s+hlsUrl\s*=\s*"([^"]+\.m3u8[^"]*)"', html)
        if m:
            return _unescape_once(m.group(1)).replace(u"\\/", u"/")
        m = re.search(r'(https://[^"\']+\.m3u8[^"\']*)', html)
        if m:
            return _unescape_once(m.group(1)).replace(u"\\/", u"/")
        return u""

    def detailContent(self, ids):
        code = _txt(ids[0] if ids else u"").strip().lstrip(u"/")
        if code.startswith("videos/"):
            code = code[7:]
        if not code:
            return {"list": []}
        url = u"%s/videos/%s" % (self.host, code)
        html = self._fetch(url)
        if not html:
            return {"list": []}
        name = self._meta_title(html) or code
        pic = u""
        vm = re.search(r'<video[^>]+data-src="([^"]+)"', html, re.I)
        if vm:
            pic = vm.group(1)
        if not pic:
            pm = re.search(r'https://d3dm9qako275qq\.cloudfront\.net/upload[^"\']+\.(?:jpg|jpeg|png|webp)', html, re.I)
            if pm:
                pic = pm.group(0)
        # 简介: 只取 jav-detail-des 里 "发行日期:" 之前的正文, strip 标签后单次 unescape
        content = u""
        dm = re.search(r'jav-detail-des[^>]*>([\s\S]*?)<!--', html)
        if not dm:
            dm = re.search(r'jav-detail-des[^>]*>([\s\S]{0,4000})', html)
        if dm:
            raw = dm.group(1)
            raw = raw.split(u"发行日期:")[0]
            raw = re.sub(r"<br\s*/?>", u"\n", raw)
            raw = re.sub(r"<h2[^>]*>[^<]*</h2>", u"", raw)
            content = self._clean(raw)
            content = u" ".join(content.split())
        if not content:
            mm = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]+)"', html, re.I)
            if mm:
                content = self._clean(mm.group(1))
        # 演员: "演员:" 行内 <a>; 去重保序
        actors = []
        am = re.search(u"演员:" + r"([\s\S]{0,600}?)<br", html)
        if am:
            for n in self._groups(r"<a[^>]*>([^<]+)</a>", am.group(1)):
                n = self._clean(n)
                if n and n not in actors:
                    actors.append(n)
        if not actors:
            for n in self._groups(r'<a[^>]+class="model"[^>]+title="([^"]+)"', html):
                n = self._clean(n)
                if n and n not in actors:
                    actors.append(n)
        actor_tags = u" ".join(u'[a=cr:{"name":"%s"}/]%s[/a]' % (a, a) for a in actors)
        # 类型: 主题 cat <em>; 标签: jav-detail-tags 内 # <em> (标签行只取前 3 个, 其余进 vod_type 不再重复)
        cats = []
        for n in self._groups(r'class="cat"><span>//</span><em>([^<]+)</em>', html):
            n = self._clean(n)
            if n and n not in cats:
                cats.append(n)
        tags = []
        tm = re.search(r'jav-detail-tags[\s\S]{0,3000}', html)
        if tm:
            for n in self._groups(r'<span>#</span><em>([^<]+)</em>', tm.group(0)):
                n = self._clean(n)
                if n and n not in tags:
                    tags.append(n)
        type_tags = u" ".join(u'[a=cr:{"name":"%s"}/]%s[/a]' % (c, c) for c in cats)
        if tags:
            tag_line = u" ".join(u'[a=cr:{"name":"%s"}/]%s[/a]' % (t, t) for t in tags[:3])
            if type_tags:
                type_tags = type_tags + u" " + tag_line
            else:
                type_tags = tag_line
        date_m = re.search(u"发行日期:" + r"\s*([\d-]+)", html)
        date_s = date_m.group(1) if date_m else u""
        year = date_s[:4] if len(date_s) >= 4 else u""
        stream = self._extract_hls(html)
        if stream:
            play_from = [u"91jav"]
            play_url = [u"正片$" + stream]
        else:
            play_from = [u"提示"]
            play_url = [u"暂无$0"]
        # 详情封面同样是站点 AES 密文, 解密成 data URI 再给壳端 (失败保留原 URL)
        pic = self._fix_pic(pic)
        try:
            pic = self._pic_uri(pic) or pic
        except:
            pass
        return {
            "list": [
                {
                    "vod_id": code,
                    "vod_name": name,
                    "vod_pic": pic,
                    "vod_content": content,
                    "vod_actor": actor_tags,
                    "vod_director": u"",
                    "vod_year": year,
                    "vod_area": u"",
                    "vod_type": type_tags,
                    "vod_remarks": date_s,
                    "vod_play_from": u"$$$".join(play_from),
                    "vod_play_url": u"$$$".join(play_url),
                }
            ]
        }

    # ---------------- 播放 ----------------

    def playerContent(self, flag, id, vipFlags):
        raw = _txt(id or u"").strip()
        if not raw or raw == u"0":
            return {"parse": 0, "jx": 0, "url": u"", "msg": u"无播放地址"}
        if u"$" in raw:
            raw = raw.split(u"$")[-1].strip()
        if raw.startswith(u"//"):
            raw = u"https:" + raw
        headers = {
            "User-Agent": self.ua,
            "Referer": self.host + u"/",
        }
        if raw.startswith(u"http") and any(x in raw.lower() for x in (u".m3u8", u".mp4")):
            return {"parse": 0, "jx": 0, "url": raw, "header": headers}
        # 番号形态: 详情页实时取 hlsUrl 直链, 取不到才返回详情页纯嗅探 (不混写 jx)
        code = raw.lstrip(u"/")
        if code.startswith("videos/"):
            code = code[7:]
        if code and u"/" not in code and u"." not in code:
            stream = self._extract_hls(self._fetch(u"%s/videos/%s" % (self.host, code)))
            if stream:
                return {"parse": 0, "jx": 0, "url": stream, "header": headers}
            return {"parse": 1, "url": u"%s/videos/%s" % (self.host, code), "header": headers}
        return {"parse": 1, "url": raw, "header": headers}
