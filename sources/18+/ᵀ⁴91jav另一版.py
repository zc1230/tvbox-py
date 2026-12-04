# -*- coding: utf-8 -*-
# 91jav 另一版（独立实现，就地检修，不取其他 91jav 版本逻辑）
# 站点：alcohol.kzjdba.cc / www.91jav1.com（双域名互备）
# 列表：/theme/detail/{tid}/page/{pg}，每页 21 条；首页多区共约 53 条
# 详情：/videos/{CODE} -> var hlsUrl = "https://{cdn}/videos5/{hash}/{hash}.m3u8?sign=..."
#   签名有时效，每次播放前重新取详情页，不缓存播放链
# 搜索：/search/{quote(kw)}/{pg}，每页 24 条
# 本版相对原稿的修复：
#   1) Jython 2.7 兼容：urllib.parse/urllib.request/gzip.decompress/HTMLParser
#      全部双回退；unicode 用 basestring/_STR 判断，中文走 _txt()；
#   2) 超时 25s -> 12s；IncompleteRead 取 partial，不再整页丢弃；
#      空响应不进缓存（原稿缓存空串，站方抖动一次就整轮空白）；
#   3) pagecount 不再恒写 999：有 rel="next" 才 pg+1，否则 pg，壳子
#      到末页即停；首页 pagecount=1；
#   4) searchContent 删除“无结果回退到最新列表”的掩盖逻辑，无结果
#      就返回空列表（站方本身对无意义关键词也会返回通用列表，
#      那是站方行为，脚本不再二次伪造）；
#   5) detailContent 补全站内字段：h1 标题、video data-src 封面、
#      data-video_tag_name 标签 + .cat 分类、标题尾缀演员、
#      “影片介绍”段简介（去时间点章节）；无流时仍返回详情条目，
#      不再整条丢弃；演员/类型写可点击小标签；
#   6) 全部视频卡加 _BIG 大图；homeContent 无推荐时取首分类第 1 页
#      补首页 list；补 homeVideoContent；localProxy 用 T4 空实现；
#   7) 播放直连优先 parse=0，取不到流不回退 parse=1 嗅探；
#   8) 封面修复：站点封面是 cloudfront 上的 AES-128-CBC 密文（key/iv 硬编码在
#      /assets/js/image.js；站内无明文图接口，网页是 XHR 取密文后 crypto-js 现解），
#      直接回原 URL 壳端只显示空白；改为脚本侧解密成 data URI 内嵌 vod_pic。
#   9) 盒端性能加固（2026-10-28）：首版用 Python int 列表解密 + 16 线程 9s 预热，盒端
#      Jython 每张图会造 ~15 万个 Integer 对象（峰值上百 MB）、响应被拖到十几秒，真机表现
#      就是列表加载不出来；现在盒端全程走 Java（java.net 下载 -> javax.crypto 解密 ->
#      BitmapFactory 缩到 480 宽 -> Base64 编码），不建 Python 大列表，预热取号 2.5s /
#      硬上限 3.5s 到点即返回，封面环节异常全部兜底。
#   10) 封面覆盖复修（2026-10-28）：真机反馈"有些封面能加载、有些加载不出来"。旧参数下取号 2.5s + 8 线程
#       + 4MB 内嵌总量只够做页首十来张（实测首页 48 条仅内嵌 10 张），其余条目保留原 URL 必然不显示；
#       且失败结果（u""）被永久写进缓存，站点抖动过的那张当轮不再重试。现在：取号不再提前截止（只剩
#       3.5s 硬上限）、单张下载 3s 超时且失败立刻重试 1 次、Java 快路径 16 线程（纯 Python 回退 6 线程）、
#       内嵌总量 8MB、缓存改模块级共享且失败只记次数不写结果，整页封面一轮排完；没赶上硬上限的封面下一轮
#       请求自动补上。

import re
import json
import gzip
import ssl
import time
import base64
import threading

try:
    from urllib.parse import quote as _quote
    from urllib.parse import unquote as _unquote
except Exception:
    from urllib import quote as _quote
    from urllib import unquote as _unquote

try:
    import urllib.request as _urlreq
    from http.client import IncompleteRead as _IncompleteRead
except Exception:
    import urllib2 as _urlreq
    _IncompleteRead = None

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        from base.spider import BaseSpider as _BaseSpider
    except Exception:
        class _BaseSpider(object):
            def __init__(self):
                pass

try:
    _STR = basestring
except Exception:
    _STR = str

try:
    _SSL_CTX = ssl._create_unverified_context()
except Exception:
    _SSL_CTX = None

NAME = u"91jav无码中字"
HOSTS = ["alcohol.kzjdba.cc", "www.91jav1.com"]
UA = (u"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      u"(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
_BIG = {"type": "rect", "ratio": 1.33}
_TIMEOUT = 12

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

# 18 个静态主题分类（首页菜单为 JS 驱动，只露出个别入口；实测
# tid 1/20/21 均 0 条、tid 0 会 fallback 到中文字幕，故不纳入）
CLASSES = [
    ("2", u"角色剧情"), ("3", u"中文字幕"), ("4", u"制服诱惑"), ("5", u"直接开啪"),
    ("6", u"丝袜美腿"), ("7", u"捆绑调教"), ("8", u"多P群交"), ("9", u"男友视角"),
    ("10", u"羞辱强暴"), ("11", u"无码高清"), ("12", u"盗摄偷拍"), ("13", u"女同百合"),
    ("14", u"乱伦伦理"), ("15", u"人妻诱惑"), ("16", u"AV解说"), ("17", u"网黄精选"),
    ("18", u"性爱知识"), ("19", u"英文字幕"),
]

RE_CARD = re.compile(u"<a href=\"(/videos/[^\"]+)\"\\s*>\\s*<img class=\"zximg\"[^>]*?(?:z-image-loader-url|data-src)=\"([^\"]+)\"[^>]*?alt=\"([^\"]*)\"")
RE_PLAYER = re.compile(u"var\\s+hlsUrl\\s*=\\s*\"([^\"]+)\"")
RE_H1 = re.compile(u"<h1[^>]*>(.*?)</h1>", re.S)
RE_TITLE = re.compile(u"<title>([^<]+)</title>")
RE_CAT = re.compile(u"<a[^>]*class=\"cat\"[^>]*><span[^>]*>.*?</span><em>([^<]+)</em></a>", re.S)
RE_TAGS = re.compile(u"data-video_tag_name=\"([^\"]+)\"")
RE_COVER = re.compile(u"<video[^>]*data-src=\"([^\"]+)\"[^>]*id=\"player\"", re.S)
RE_THUMB = re.compile(u"\"thumbnailUrl\"\\s*:\\s*\"([^\"]+)\"")
RE_INTRO = re.compile(u"影片介绍</h2>(.*?)(?:<!-- 0108|<div class=\"points-times\")", re.S)
RE_META_DESC = re.compile(u"<meta name=\"description\" content=\"([^\"]*)\"")
RE_DURATION = re.compile(u"\"duration\"\\s*:\\s*\"PT(?:(\\d+)H)?(?:(\\d+)M)?")
RE_NEXT = re.compile(u"rel=\"next\"")

# 常见繁体 -> 简体（仅无歧义高频字，站内标题混用繁简时做归一；
# 不做全量转换，避免生僻字误转）
_SIMP = {
    u"著": u"着", u"姊": u"姐", u"麼": u"么", u"讓": u"让", u"會": u"会",
    u"體": u"体", u"頭": u"头", u"臉": u"脸", u"親": u"亲", u"學": u"学",
    u"還": u"还", u"過": u"过", u"對": u"对", u"於": u"于", u"裡": u"里",
    u"臺": u"台", u"導": u"导", u"個": u"个", u"們": u"们", u"時": u"时",
    u"間": u"间", u"後": u"后", u"無": u"无", u"碼": u"码", u"開": u"开",
    u"關": u"关", u"長": u"长", u"發": u"发", u"豐": u"丰", u"滿": u"满",
}


def _txt(s):
    if s is None:
        return u""
    if isinstance(s, bytes):
        try:
            return s.decode("utf-8", "ignore")
        except Exception:
            return u""
    if isinstance(s, _STR):
        return s
    try:
        return unicode(s)
    except Exception:
        return str(s)


def _simp(s):
    s = _txt(s)
    for k, v in _SIMP.items():
        if k in s:
            s = s.replace(k, v)
    return s


def _clean(s):
    s = _txt(s)
    s = re.sub(u"<[^>]+>", u" ", s)
    return re.sub(u"\\s+", u" ", s).strip()


def _unescape_once(s):
    # 只解码一次：先 strip 标签再 unescape，禁止双重解码
    s = _txt(s)
    try:
        import html as _html
        return _html.unescape(s)
    except Exception:
        pass
    try:
        from HTMLParser import HTMLParser as _HP
        return _HP().unescape(s)
    except Exception:
        pass
    for a, b in ((u"&amp;", u"&"), (u"&lt;", u"<"), (u"&gt;", u">"),
                 (u"&quot;", u"\""), (u"&#39;", u"'"), (u"&nbsp;", u" ")):
        s = s.replace(a, b)
    return s


def _tag(name):
    # 可点击小标签（演员/类型共用格式）
    name = _clean(_simp(name))
    if not name:
        return u""
    return u'[a=cr:{"name":"%s"}/]%s[/a]' % (name, name)


def _quote_kw(key):
    s = _simp(_txt(key)).strip()
    try:
        return _quote(s)
    except Exception:
        try:
            return _quote(s.encode("utf-8"))
        except Exception:
            return _quote(u"")


def _gunzip(raw):
    if raw[:2] == b"\x1f\x8b":
        try:
            return gzip.decompress(raw)
        except Exception:
            pass
        try:
            import StringIO as _SIO
            import gzip as _gz
            return _gz.GzipFile(fileobj=_SIO.StringIO(raw)).read()
        except Exception:
            try:
                from io import BytesIO as _BIO
                import gzip as _gz2
                return _gz2.GzipFile(fileobj=_BIO(raw)).read()
            except Exception:
                return raw
    return raw


class Spider(_BaseSpider):
    def __init__(self):
        self.ext = {}
        self._cache = {}
        self._lock = threading.RLock()
        self._host = HOSTS[0]
        self._pic_lock = threading.Lock()         # 预热线程的取号锁 (封面缓存在模块级共享)

    def getDependence(self):
        return ""

    def getName(self):
        return NAME

    def init(self, extend=""):
        try:
            if isinstance(extend, dict):
                self.ext = extend
            elif extend:
                self.ext = json.loads(_txt(extend))
        except Exception:
            self.ext = {}
        return ""

    def getCategory(self):
        return ""

    def getFilter(self):
        # 主题页无站内筛选维度（hot/update 变体页码语义与主列表
        # 不一致，实测 /hot/page/1 标题为“第 0 页”，不硬接为筛选，
        # 以免分页错乱）；筛选留空 filters，不做文件夹。
        return {}

    def action(self, action):
        return ""

    def destroy(self):
        with self._lock:
            self._cache.clear()
        return ""

    def localProxy(self, param):
        # T4 空实现：本源不走代理线路，播放直连
        return []

    def isVideoFormat(self, url):
        text = _txt(url).lower()
        return bool(re.search(u"\\.(?:m3u8|mp4|mkv|flv|avi|ts)(?:[?#]|$)", text))

    def _fetch(self, url, referer=""):
        headers = {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept-Encoding": "gzip",
            "Connection": "close",
        }
        if referer:
            headers["Referer"] = referer
        raw = b""
        try:
            req = _urlreq.Request(url, headers=headers)
            try:
                resp = _urlreq.urlopen(req, timeout=_TIMEOUT, context=_SSL_CTX)
            except TypeError:
                # Jython 2.7 的 urllib2 不接受 context 参数
                resp = _urlreq.urlopen(req, timeout=_TIMEOUT)
            try:
                raw = resp.read()
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
        except Exception as e:
            if getattr(e, "code", None) in (404, 410):
                return u""
            # IncompleteRead：站方提前断流时用已读 partial，不整页丢弃
            partial = None
            if _IncompleteRead is not None and isinstance(e, _IncompleteRead):
                partial = e.partial
            else:
                partial = getattr(e, "partial", None)
            if partial:
                raw = partial
            else:
                try:
                    raw = e.read()
                except Exception:
                    raw = b""
            if not raw:
                return u""
        if isinstance(raw, _STR) and not isinstance(raw, bytes):
            return _txt(raw)
        try:
            raw = _gunzip(raw)
        except Exception:
            pass
        return _txt(raw)

    def _get(self, path, referer=""):
        if path.startswith("http"):
            url = path
        else:
            url = "https://" + self._host + (path if path.startswith("/") else "/" + path)
        with self._lock:
            cached = self._cache.get(url)
        if cached is not None:
            return cached
        body = self._fetch(url, referer)
        if not body and not path.startswith("http"):
            for host in HOSTS:
                if host == self._host:
                    continue
                alt = "https://" + host + (path if path.startswith("/") else "/" + path)
                body = self._fetch(alt, referer)
                if body:
                    self._host = host
                    url = alt
                    break
        # 空响应不缓存，避免一次抖动导致整轮空白
        if body:
            with self._lock:
                self._cache[url] = body
        return body

    def _abs_pic(self, pic):
        pic = _txt(pic).strip()
        if not pic:
            return u""
        if pic.startswith("//"):
            return u"https:" + pic
        if pic.startswith("/"):
            return u"https://" + self._host + pic
        return pic

    # ---------------- 封面解密 ----------------

    def _pic_bytes(self, url):
        """封面密文按原始字节读 (_fetch 会把字节解码成文本丢信息, 不能复用)。"""
        headers = {"User-Agent": UA, "Referer": "https://" + self._host + "/"}
        try:
            req = _urlreq.Request(_txt(url), headers=headers)
            try:
                resp = _urlreq.urlopen(req, timeout=_PIC_DL_TIMEOUT + 2, context=_SSL_CTX)
            except TypeError:
                resp = _urlreq.urlopen(req, timeout=_PIC_DL_TIMEOUT + 2)
            try:
                raw = resp.read()
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
        except Exception:
            return None
        if isinstance(raw, bytearray):
            return bytes(raw)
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
                uri = _pic_uri_java(url, UA, "https://" + self._host + "/")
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

    def _cards(self, body):
        out = []
        seen = set()
        for m in RE_CARD.finditer(_txt(body)):
            vid = _txt(m.group(1)).strip()
            if vid in seen:
                continue
            seen.add(vid)
            out.append({
                "vod_id": "https://" + self._host + vid,
                "vod_name": _simp(_clean(m.group(3))) or u"未知",
                "vod_pic": self._abs_pic(m.group(2)),
                "vod_remarks": u"",
                "style": dict(_BIG),
            })
        # 封面解密内嵌: 站点封面是 AES 密文, 不处理壳端只显示空白; 封面环节整体兜底, 不许影响列表
        try:
            self._fill_pics(out)
        except:
            pass
        return out

    def _stream_url(self, body):
        m = RE_PLAYER.search(_txt(body))
        return _txt(m.group(1)).strip() if m else u""

    def _pagecount(self, body, pg):
        # 有下一页链接才 pg+1，否则停在当前页（阈值 <= 每页实际条数）
        if RE_NEXT.search(_txt(body)):
            return pg + 1
        return pg

    def homeContent(self, *args):
        body = self._get("/")
        vods = self._cards(body)
        if not vods:
            # 无推荐接口时取首分类第 1 页补首页推荐
            vods = self._cards(self._get("/theme/detail/2/page/1"))
        return {
            "class": [{"type_id": tid, "type_name": name} for tid, name in CLASSES],
            "list": vods,
            "page": 1,
            "pagecount": 1,
            "limit": len(vods),
            "total": len(vods),
        }

    def homeVideoContent(self, *args):
        return self.homeContent(*args)

    def categoryContent(self, tid, pg, filter, extend, *args):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        tid = _txt(tid).strip().split("|")[0]
        body = self._get("/theme/detail/%s/page/%d" % (tid, pg))
        vods = self._cards(body)
        return {"list": vods, "page": pg,
                "pagecount": self._pagecount(body, pg) if body else pg,
                "limit": len(vods), "total": len(vods)}

    def _detail_one(self, vid):
        page = _txt(vid).strip()
        if not page.startswith("http"):
            if not page.startswith("/"):
                page = "/videos/" + page
            page = "https://" + self._host + page
        body = self._get(page, referer=page)
        if not body:
            return None
        m3u8 = self._stream_url(body)
        # 标题：h1 优先，缺失回退 <title> 去站名后缀
        name = u""
        mh = RE_H1.search(body)
        if mh:
            name = _simp(_clean(mh.group(1)))
        if not name:
            mt = RE_TITLE.search(body)
            if mt:
                name = _simp(_clean(_txt(mt.group(1)).rsplit(u" - 91jav", 1)[0]))
        if not name:
            name = u"未知"
        # 演员：站内 models 块为空，唯一来源是标题尾缀“ - 演员名”
        actor = u""
        if u" - " in name:
            tail = name.rsplit(u" - ", 1)[1].strip()
            if 0 < len(tail) <= 12 and u"91jav" not in tail:
                actor = tail
                name = name.rsplit(u" - ", 1)[0].strip()
        # 封面：播放器 data-src，缺失回退 JSON-LD thumbnailUrl
        pic = u""
        mc = RE_COVER.search(body)
        if mc:
            pic = self._abs_pic(mc.group(1))
        if not pic:
            mt2 = RE_THUMB.search(body)
            if mt2:
                pic = self._abs_pic(mt2.group(1))
        # 类型：站内 .cat 分类 + data-video_tag_name 标签，去重
        tags = []
        for c in RE_CAT.findall(body):
            c = _simp(_clean(c))
            if c and c not in tags:
                tags.append(c)
        mt3 = RE_TAGS.search(body)
        if mt3:
            for t in _txt(mt3.group(1)).split(u","):
                t = _simp(_clean(t))
                if t and t not in tags:
                    tags.append(t)
        # 简介：先 strip 标签再单次 unescape；时间点章节不属于简介
        content = u""
        mi = RE_INTRO.search(body)
        raw_intro = u""
        if mi:
            raw_intro = _clean(mi.group(1))
        if not raw_intro:
            md = RE_META_DESC.search(body)
            if md:
                raw_intro = _clean(md.group(1))
        if raw_intro:
            # 单次 unescape 后仅做空白归一（含 &nbsp; 转成的 \xa0），不二次解码
            _intro = _unescape_once(raw_intro).replace(u"\xa0", u" ")
            content = u"剧情简介：" + _simp(re.sub(u"\\s+", u" ", _intro).strip())
        # 时长备注（JSON-LD duration，仅作备注，不编造）
        remarks = u""
        mdur = RE_DURATION.search(body)
        if mdur:
            hh = _txt(mdur.group(1))
            mm = _txt(mdur.group(2))
            if hh and mm:
                remarks = hh + u"小时" + mm + u"分钟"
            elif mm:
                remarks = mm + u"分钟"
        play_url = u""
        if m3u8:
            play_url = u"第1集$%s" % m3u8
        # 详情封面同样是站点 AES 密文, 解密成 data URI 再给壳端 (失败保留原 URL)
        if pic:
            try:
                pic = self._pic_uri(pic) or pic
            except:
                pass
        return {
            "vod_id": page,
            "vod_name": name,
            "vod_pic": pic,
            "vod_actor": _tag(actor) if actor else u"",
            "vod_director": u"",
            "vod_type": u" ".join([_tag(t) for t in tags]),
            "vod_content": content,
            "vod_play_from": "91jav",
            "vod_play_url": play_url,
            "vod_remarks": remarks,
        }

    def detailContent(self, ids, *args):
        out = []
        for vid in ids:
            one = self._detail_one(vid)
            if one is not None:
                out.append(one)
        return {"list": out, "page": 1, "pagecount": 1,
                "limit": len(out), "total": len(out)}

    def playerContent(self, flag, id, vipFlags, *args):
        purl = _txt(id).strip()
        if u"$" in purl:
            purl = purl.rsplit(u"$", 1)[1].strip()
        if re.search(u"\\.m3u8(?:[?#]|$)", purl):
            return {"parse": 0, "url": purl,
                    "header": {"User-Agent": UA,
                               "Referer": "https://" + self._host + "/"}}
        if not purl.startswith("http"):
            if not purl.startswith("/"):
                purl = "/videos/" + purl
            purl = "https://" + self._host + purl
        body = self._get(purl, referer=purl)
        url = self._stream_url(body)
        if not url:
            # 取不到流不回退 parse=1 嗅探（必黑屏），如实返回空
            return {"parse": 0, "url": "", "msg": "stream url not found"}
        return {"parse": 0, "url": url,
                "header": {"User-Agent": UA,
                           "Referer": "https://" + self._host + "/"}}

    def searchContent(self, key, quick=False, pg=1, *args):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        q = _quote_kw(key)
        body = self._get("/search/%s/%d" % (q, pg))
        vods = self._cards(body)
        return {"list": vods, "page": pg,
                "pagecount": self._pagecount(body, pg) if body else pg,
                "limit": len(vods), "total": len(vods)}
