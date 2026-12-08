#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
B 站批量收藏脚本（支持失效 / 不可见 av 号，UWP 通道）

背景 / 实测结论
--------------
Web 常用的 x/v3/fav/resource/deal 对失效稿件并不报错，而是返回 code=0「OK」
却静默丢弃 —— 收藏夹毫无变化（已用正常视频 av2 对照确认）。

UWP 客户端（biliuwp-lite）实际调用的是媒资网关接口：
    POST /medialist/gateway/coll/resource/deal
    参数 add_media_ids / rid / type=2
该接口不校验稿件可见性，实测仅用 SESSDATA Cookie + csrf 就能把 av1 这类
62002「稿件不可见」的失效视频真实收进收藏夹。脚本已把它作为首选通道。

因此「接口返回成功」不等于「收藏成功」。本脚本把各接口封装成「通道」，
probe 在每条通道提交后都会回查收藏夹，只有确认该 av 号真实出现才算通过；
全部不通过时会明确报错并清空已选通道，避免批量跑出一堆假成功。
verify 命令可随时只读核验列表里有多少 aid 真的在收藏夹。

快速开始（推荐：一键自动）
------------------------
把视频列表 txt 放到启动程序旁边，然后：
  Windows  双击「一键收藏.bat」
  Mac/Linux 运行 ./一键收藏.sh
  或命令行执行: python3 bili_batch_fav.py auto

auto 会自动完成：扫描同目录符合要求的 txt -> 检查/扫码登录 -> 探测可用通道
-> 批量收藏（全程无需再输命令）。已有有效登录凭证时不会重复扫码。
  --scan-only   只显示扫描到的 txt 与登录状态，不执行收藏（用于确认选对了文件）

手动分步（排障用）
----------------
  python3 bili_batch_fav.py login          # 手机 B 站扫码登录
  python3 bili_batch_fav.py folders       # 查看收藏夹，拿到 media_id
  python3 bili_batch_fav.py probe         # 试探通道，并验证是否真实入库
  python3 bili_batch_fav.py clean         # 清空收藏夹 + 重置进度（每次测试前）
  python3 bili_batch_fav.py run --yes     # 批量收藏
  python3 bili_batch_fav.py verify        # 只读核验：列表里有多少真的收藏了
  python3 bili_batch_fav.py recover --up "UP主名字"
                                          # 恢复失效视频信息，筛出该 UP 主发布的 av 号
  python3 bili_batch_fav.py selftest      # 离线自检（不联网）

收藏夹容量 / 自动分夹
--------------------
  B 站容量：默认收藏夹 50000 条，自建收藏夹 1000 条/夹（最多 99 个夹）。
  脚本默认把视频全部收进默认收藏夹，只有默认夹达到 50000 才新建夹；
  新建夹按 1000 条/夹分批。
  --default-capacity N  默认收藏夹容量，默认 50000（测试设小值可快速触发建夹）
  --folder-capacity N   脚本新建夹的容量，默认 1000
  --clean-before        run 前自动清空并重置进度，保证每次测试从零开始
  clean 命令            清空目标夹，并删除脚本自动创建的夹（--keep-created 可保留）

失效视频信息恢复 / 按 UP 主筛选（集成 Bili Recovery 插件）
--------------------------------------------------------
浏览器插件 Bili Recovery（作者：帝国悍将王亨利）用 APP 端接口
  /x/v3/fav/folder/resources?platform=ios&mobi_app=iphone&build=89501100
恢复收藏夹里失效视频的标题、封面、UP 主名字与 mid（Web 列表只给「已失效视频」
占位标题，还会漏列）。本脚本集成了该能力，并照搬插件的「降速 + 空页重试 +
多轮并集」策略，因为这个接口分页不稳定（偶发空页、每页 9~50 条不等）。

前提：失效视频的单 aid 查询接口均返回 -404，只能从收藏夹里恢复，所以这些
av 号必须先被收进某个收藏夹（先跑 auto / run）。

  recover --up "UP主名字"       恢复信息并输出该 UP 主的失效 av 号
  recover --up-mid 123456 --file 名单.txt
                                按 mid 精确筛选，且只在名单范围内找
  recover --all-folders         扫描全部收藏夹；不指定 --up 时输出全量表 + UP 主分布
  --passes N / --page-delay S / --max-pages N / --refresh

产出（--out 目录，默认脚本同目录）
  recovered_meta.json   元数据缓存（断点续传，--refresh 强制重扫）
  recovered_meta.csv    全量：aid / 标题 / 简介 / UP主 / mid / BV / 封面 / 时长
  up_stats.txt          每个 UP 主各多少条
  up_matched.txt        匹配目标 UP 主的 av 号（可直接当收藏列表用）
  up_matched.csv        同上 + 恢复出的标题与简介
  recover_missing.txt   范围内但没恢复到的 aid（通常尚未收藏）

常用参数
--------
  --file invalid_av.txt       视频列表（每行一个 av/BV/纯数字/视频链接）
  --media-id 123456,789      目标收藏夹 id（不填则自动用默认收藏夹）
  --channel uwp_gateway      手动指定通道（跳过 probe）
  --delay 2.0                每条间隔秒数，默认 2.0，另有随机抖动
  --limit 20                 只处理前 N 条，先小批量验证
  --verify-every 20          每 20 条抽查一次真实入库，防止假成功
  --dry-run                  只解析 txt，不发送任何请求
  --yes                      跳过运行前确认
  --cookie-string "SESSDATA=...; bili_jct=...; DedeUserID=..."
                              手动提供浏览器 Cookie（不想扫码时用）
  --access-key xxxx          手动提供 App 端 access_key
  --channels-file x.json     自定义通道（不填也会自动读同目录 channels.json）

自定义通道（精确复现 UWP 抓包请求）
----------------------------------
若内置通道全部失败，可把 UWP 客户端收藏时的真实请求写成 channels.json，
脚本会优先尝试它。字段支持 headers / extra，extra 值可用占位符：
  {aid} {media_id} {access_key} {csrf} {ts} {mid}
示例：
  [{
    "name": "uwp_capture",
    "url": "https://api.bilibili.com/x/v3/fav/resource/deal",
    "method": "POST", "body": "deal", "auth": "app", "key": "uwp",
    "headers": {"User-Agent": "BiliUWP/2.2109.2801.15"},
    "extra": {"platform": "uwp", "mobi_app": "uwp", "ts": "{ts}"}
  }]

产出文件（默认写在脚本所在目录）
--------------------------------
  bili_session.json    登录凭证（含 SESSDATA/access_key，权限 600，请勿外传）
  fav_progress.json    进度，支持断点续传
  fav_result.csv       每条明细（aid, 返回码, 消息, 通道, 时间）
  fav_success.txt      成功的 av 号
  fav_failed.txt       失败的 av 号 + 原因（可直接作为 --file 重跑）

依赖：requests（必需）；qrcode + Pillow（可选，用于把登录二维码画出来）
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlencode

try:
    import requests
except ImportError:
    print("缺少依赖 requests，请先执行: pip install requests")
    sys.exit(1)

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

HERE = Path(__file__).resolve().parent

API = "https://api.bilibili.com"
APP_API = "https://app.bilibili.com"
PASSPORT = "https://passport.bilibili.com"

# 已公开的 appkey / appsec（客户端内静态密钥）
APPKEYS = {
    "android": ("1d8b6e7d45233436", "560c52ccd288fed045859ed18bffd973"),
    "tv": ("4409e2ce8ffd12b8", "59b43e04ad6965f34319062b478f83dd"),
    "uwp": ("84956560bc028eb7", "94aba54af9065f71de72f5508f1cd42e"),
    "uwp2": ("85eb6835b0a1034e", "2ad42749773c441109bdc0191257a664"),
}

UA_WEB = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
UA_APP = "BiliDroid/7.76.0 (bbcallen@gmail.com) os/android mobi_app/android build/7760300 channel/master"
UA_UWP = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) BiliUWP/2.2109.2801.15 (Windows)"

# BV -> av（新版 BV1xxxxxxxxx 算法）
BV_ALPHABET = "FcwAPNKTMug3GV5Lj7EJnHpWsx4tb8haYeviqBz6rkCy12mUSDQX9RdoZf"
BV_XOR = 23442827791579
BV_MASK = 2251799813685247

SESSION_FILE = HERE / "bili_session.json"
PROGRESS_FILE = HERE / "fav_progress.json"
DEFAULT_LIST = HERE.parent / "invalid_av.txt"

# B 站收藏夹容量：默认夹 50000 条，自建夹 1000 条/夹（最多 99 个夹）
DEFAULT_FAV_CAP = 50000
CREATED_FAV_CAP = 1000

# auto 扫描列表时排除脚本自己产出的结果文件
QUERY_HISTORY_NAME = "已查询AV号.txt"
OUTPUT_TXT = {
    QUERY_HISTORY_NAME.lower(),
    "fav_success.txt", "fav_failed.txt", "fav_verified.txt", "fav_missing.txt",
    "up_matched.txt", "up_stats.txt", "recover_missing.txt",
    "fav_result.txt", "使用说明.txt", "readme.txt", "说明.txt",
}

# 业务返回码：视为「收藏成功」（11202 = 已在该收藏夹，天然幂等）
OK_CODES = {0, 11202}
# 业务返回码：凭证 / 签名类错误
FATAL_CODES = {-101, -111, -2, -3, -403}
# 仅当所有通道都返回下列码时，才判定「凭证整体失效」并中止任务
# （-111/-403 可能只是某条通道的参数问题，换通道即可，不中止）
STOP_CODES = {-101, -2, -3}
# 业务返回码：疑似风控，需要退避后重试
RISK_CODES = {-352, -412, -509}


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------

def md5(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def app_sign(params: dict, key: str = "android") -> dict:
    """按 B 站 APP 签名规则给参数追加 appkey 与 sign。

    规则：加 appkey -> 按 key 排序 -> urlencode -> 拼 appsec -> md5。
    """
    appkey, appsec = APPKEYS[key]
    p = {k: str(v) for k, v in params.items()}
    p["appkey"] = appkey
    p = dict(sorted(p.items()))
    query = urlencode(p)
    p["sign"] = md5(query + appsec)
    return p


def bv_to_av(bvid: str) -> int | None:
    """把 BV1xxxxxxxxx 转换成 avid（新版算法，纯本地计算，不联网）。

    注意需要先把第 3/9 位、第 4/7 位交换回去，再按 58 进制解码。
    """
    bvid = bvid.strip()
    if not re.fullmatch(r"BV1[0-9A-Za-z]{9}", bvid):
        return None
    chars = list(bvid)
    chars[3], chars[9] = chars[9], chars[3]
    chars[4], chars[7] = chars[7], chars[4]
    body = "".join(chars[3:])
    tmp = 0
    for ch in body:
        idx = BV_ALPHABET.find(ch)
        if idx < 0:
            return None
        tmp = tmp * 58 + idx
    return (tmp & BV_MASK) ^ BV_XOR


def parse_ids(path: Path) -> list[tuple[int, str]]:
    """解析视频列表，返回 [(aid, 原始行)]，去重且保持原顺序。

    支持：av81604818 / 81604818 / BV1xx411c7mD / 完整视频链接 /
    fav_failed.txt 里带制表符的行。
    """
    if not path.exists():
        raise FileNotFoundError(f"找不到列表文件: {path}")
    out: list[tuple[int, str]] = []
    seen: set[int] = set()
    bad = 0
    for lineno, raw in enumerate(path.read_text(encoding="utf-8-sig", errors="ignore").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        token = line.split()[0].split("\t")[0]
        aid = None
        m = re.fullmatch(r"(?i)av(\d+)", token)
        if m:
            aid = int(m.group(1))
        elif re.fullmatch(r"\d+", token):
            aid = int(token)
        else:
            m2 = re.search(r"(BV1[0-9A-Za-z]{9})", line)
            if m2:
                aid = bv_to_av(m2.group(1))
            else:
                m3 = re.search(r"(?i)(?:/video/|b23\.tv/)av(\d+)", line)
                if m3:
                    aid = int(m3.group(1))
        if not aid or aid <= 0:
            bad += 1
            if bad <= 5:
                print(f"  [跳过] 第 {lineno} 行无法识别: {line[:60]}")
            continue
        if aid not in seen:
            seen.add(aid)
            out.append((aid, line))
    return out


def atomic_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------------------
# 凭证
# ---------------------------------------------------------------------------

class Cred:
    """登录凭证：Cookie（Web）+ access_key（App）。"""

    def __init__(self, data: dict | None = None):
        self.data = data or {}

    @property
    def cookies(self) -> dict:
        return self.data.get("cookies", {}) or {}

    @property
    def csrf(self) -> str:
        return self.data.get("csrf") or self.cookies.get("bili_jct", "")

    @property
    def access_key(self) -> str:
        return self.data.get("access_key", "") or ""

    @property
    def mid(self) -> str:
        return str(self.data.get("mid") or self.cookies.get("DedeUserID") or "")

    @property
    def channel(self) -> str:
        return self.data.get("channel", "") or ""

    @property
    def media_id(self) -> str:
        return str(self.data.get("media_id", "") or "")

    def save(self, path: Path = SESSION_FILE) -> None:
        self.data["update_time"] = int(time.time())
        atomic_json(path, self.data)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

    @classmethod
    def load(cls, path: Path = SESSION_FILE) -> "Cred":
        if not path.exists():
            return cls()
        try:
            return cls(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            return cls()

    def valid(self) -> bool:
        return bool(self.cookies.get("SESSDATA") or self.access_key)


def parse_cookie_string(text: str) -> dict:
    out = {}
    for part in text.split(";"):
        part = part.strip()
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = unquote(v.strip())
    return out


# ---------------------------------------------------------------------------
# 通道
# ---------------------------------------------------------------------------

@dataclass
class Channel:
    name: str
    url: str
    body: str = "deal"          # deal | v2 | legacy
    auth: str = "app"           # cookie | app | signed_cookie | hybrid
    key: str = "android"        # APPKEYS 的键
    method: str = "POST"
    ua: str = UA_APP
    extra: dict = field(default_factory=dict)
    headers: dict = field(default_factory=dict)


def default_channels() -> list[Channel]:
    """候选通道，按「最可能收藏失效视频」的优先级排列。"""
    deal = f"{API}/x/v3/fav/resource/deal"
    v2 = f"{API}/x/v2/fav/video/add"
    # UWP 客户端（biliuwp-lite）实际使用的媒资网关接口，不校验稿件可见性，
    # 实测仅凭 SESSDATA Cookie + csrf 即可把 62002 失效稿件真实收进收藏夹。
    gateway = f"{API}/medialist/gateway/coll/resource/deal"
    return [
        Channel("uwp_gateway", gateway, "deal", "cookie", ua=UA_WEB,
                headers={"Referer": "https://www.bilibili.com/"}),
        Channel("web_deal", deal, "deal", "cookie", ua=UA_WEB),
        Channel("app_deal_android", deal, "deal", "app", "android"),
        Channel("app_deal_uwp", deal, "deal", "app", "uwp", ua=UA_UWP),
        Channel("app_deal_uwp2", deal, "deal", "app", "uwp2", ua=UA_UWP),
        Channel("app_deal_tv", deal, "deal", "app", "tv"),
        Channel("hybrid_deal_android", deal, "deal", "hybrid", "android"),
        Channel("signed_cookie_android", deal, "deal", "signed_cookie", "android", ua=UA_WEB),
        Channel("signed_cookie_uwp", deal, "deal", "signed_cookie", "uwp", ua=UA_UWP),
        Channel("app_deal_uwp_appdomain", f"{APP_API}/x/v3/fav/resource/deal", "deal", "app", "uwp", ua=UA_UWP),
        Channel("v2_add_android", v2, "v2", "app", "android"),
        Channel("v2_add_uwp", v2, "v2", "app", "uwp", ua=UA_UWP),
        Channel("legacy_add", "https://api.bilibili.cn/favourite/add", "legacy", "app", "android",
                method="GET"),
    ]


CHANNEL_MAP = {c.name: c for c in default_channels()}

# 自定义通道（来自 channels.json），优先级高于内置通道
CUSTOM_CHANNELS: list[Channel] = []


def all_channels() -> list[Channel]:
    return CUSTOM_CHANNELS + default_channels()


def find_channel(name: str) -> Channel | None:
    for c in all_channels():
        if c.name == name:
            return c
    return None


def load_custom_channels(path: Path | str | None) -> int:
    """载入 channels.json 里的自定义通道（用于精确复现 UWP 抓包请求）。

    字段与 Channel 一致，另可写 headers / extra；extra 的值支持占位符：
    {aid} {media_id} {access_key} {csrf} {ts} {mid}
    """
    global CUSTOM_CHANNELS
    p = Path(path) if path else (HERE / "channels.json")
    if not p.exists():
        return 0
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"警告: 读取自定义通道失败 {p}: {e}")
        return 0
    if isinstance(data, dict):
        data = data.get("channels", [])
    out = []
    for d in data:
        try:
            out.append(Channel(
                name=d["name"], url=d["url"],
                body=d.get("body", "deal"), auth=d.get("auth", "app"),
                key=d.get("key", "android"), method=d.get("method", "POST"),
                ua=d.get("ua", UA_UWP), extra=d.get("extra", {}) or {},
                headers=d.get("headers", {}) or {},
            ))
        except Exception as e:
            print(f"警告: 跳过无效通道配置 {d}: {e}")
    CUSTOM_CHANNELS = out
    return len(out)


def render_extra(ch: Channel, aid: int, media_ids: str, cred: Cred) -> dict:
    """展开 extra 里的占位符。"""
    repl = {
        "{aid}": str(aid), "{media_id}": media_ids,
        "{access_key}": cred.access_key, "{csrf}": cred.csrf,
        "{ts}": str(int(time.time())), "{mid}": cred.mid,
    }
    out = {}
    for k, v in (ch.extra or {}).items():
        s = str(v)
        for a, b in repl.items():
            s = s.replace(a, b)
        out[k] = s
    return out


def build_params(ch: Channel, aid: int, media_ids: str, cred: Cred) -> dict:
    """按通道规则构造完整请求参数（签名覆盖全部提交参数）。"""
    if ch.body == "deal":
        p = {"rid": str(aid), "type": "2", "add_media_ids": media_ids}
    elif ch.body == "v2":
        p = {"aid": str(aid)}
    elif ch.body == "legacy":
        p = {"id": str(aid)}
    else:
        raise ValueError(f"未知通道 body: {ch.body}")

    p.update(render_extra(ch, aid, media_ids, cred))

    # Web / 混合通道：csrf 来自 bili_jct
    if ch.auth in ("cookie", "hybrid", "signed_cookie") and cred.csrf:
        p["csrf"] = cred.csrf

    # App / 混合通道：access_key + 时间戳 + appkey 签名
    if ch.auth in ("app", "hybrid", "signed_cookie"):
        if ch.auth != "signed_cookie" and cred.access_key:
            p["access_key"] = cred.access_key
        p["ts"] = str(int(time.time()))
        p = app_sign(p, ch.key)
    return p


class Bili:
    def __init__(self, cred: Cred, timeout: int = 15):
        self.cred = cred
        self.timeout = timeout
        self.s = requests.Session()
        self.s.headers.update({"Accept": "application/json, text/plain, */*"})
        for k, v in cred.cookies.items():
            if v:
                self.s.cookies.set(k, v, domain=".bilibili.com")

    def call(self, ch: Channel, aid: int, media_ids: str) -> tuple[int, str, int]:
        """返回 (业务码, 消息, HTTP 状态码)。"""
        params = build_params(ch, aid, media_ids, self.cred)
        headers = {"User-Agent": ch.ua}
        headers.update({k: str(v) for k, v in (ch.headers or {}).items()})
        try:
            if ch.method == "GET":
                resp = self.s.get(ch.url, params=params, headers=headers, timeout=self.timeout)
            else:
                resp = self.s.post(ch.url, data=params, headers=headers, timeout=self.timeout)
        except requests.RequestException as e:
            return -999, f"网络异常: {e}", 0

        http = resp.status_code
        if http == 412:
            return -412, "HTTP 412 风控拦截", http
        try:
            j = resp.json()
        except ValueError:
            return -998, f"HTTP {http} 非 JSON 响应: {resp.text[:80]}", http
        code = j.get("code", -997)
        msg = str(j.get("message", ""))
        return int(code) if isinstance(code, (int, float)) else -997, msg, http

    def get_folders(self) -> list[dict]:
        """获取自己创建的收藏夹，Cookie 方式失败时自动尝试 App 签名方式。"""
        mid = self.cred.mid
        if not mid:
            return []
        base = f"{API}/x/v3/fav/folder/created/list-all"
        attempts = [
            {"up_mid": str(mid), "type": "2"},
        ]
        if self.cred.access_key:
            signed = app_sign({"up_mid": str(mid), "type": "2", "access_key": self.cred.access_key,
                               "ts": str(int(time.time()))}, "android")
            attempts.append(signed)
        for params in attempts:
            try:
                r = self.s.get(base, params=params, headers={"User-Agent": UA_WEB}, timeout=self.timeout)
                j = r.json()
                if j.get("code") == 0 and j.get("data"):
                    return j["data"].get("list") or []
            except Exception:
                continue
        return []


def fav_query_session(cred: Cred, media_id: str = "") -> requests.Session:
    """只读查询用的 session：必须带浏览器指纹，否则 B 站 WAF 会返回 -412。"""
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA_WEB,
        "Accept": "application/json, text/plain, */*",
        "Referer": (f"https://space.bilibili.com/{cred.mid or ''}/favlist?fid={media_id}"
                    if media_id else "https://www.bilibili.com/"),
    })
    for k, v in cred.cookies.items():
        if v:
            s.cookies.set(k, v, domain=".bilibili.com")
    return s


def fav_list_page(s: requests.Session, media_id: str, pn: int = 1, ps: int = 20,
                  timeout: int = 12) -> dict | None:
    """拉取收藏夹某一页内容；查询失败/被风控返回 None。

    注意: 该接口 ps 上限为 20，传 50 会返回 -400 请求错误。
    """
    params = {"media_id": media_id, "pn": pn, "ps": ps, "keyword": "",
              "order": "mtime", "type": 2, "tid": 0, "platform": "web"}
    for attempt in range(3):
        try:
            j = s.get(f"{API}/x/v3/fav/resource/list", params=params, timeout=timeout).json()
            if j.get("code") == 0:
                return j.get("data") or {}
        except Exception:
            pass
        time.sleep(1.5 * (attempt + 1))
    return None


def folder_info(cred: Cred, media_id: str, timeout: int = 12) -> dict | None:
    """查询收藏夹信息（含 media_count）。"""
    s = fav_query_session(cred, str(media_id))
    try:
        j = s.get(f"{API}/x/v3/fav/folder/info",
                  params={"media_id": str(media_id)}, timeout=timeout).json()
        if j.get("code") == 0:
            return j.get("data") or {}
    except Exception:
        pass
    return None


def folder_count(cred: Cred, media_id: str) -> int | None:
    d = folder_info(cred, media_id)
    return int(d.get("media_count") or 0) if d is not None else None


def wait_folder_count(cred: Cred, media_id: str, expected: int,
                      rounds: int = 8, interval: float = 1.0) -> int | None:
    """等待收藏夹计数追上期望值。

    folder/info 的 media_count 是异步更新的，连续快速提交时会明显滞后，
    固定 sleep 后再查容易把「延迟」误判成「假成功」。
    """
    last = None
    for _ in range(rounds):
        c = folder_count(cred, media_id)
        if c is not None and c >= expected:
            return c
        last = c if c is not None else last
        time.sleep(interval)
    return last


def create_folder(cred: Cred, title: str, privacy: int = 0,
                  intro: str = "") -> int | None:
    """新建收藏夹，返回新 media_id。"""
    s = fav_query_session(cred)
    try:
        j = s.post(f"{API}/x/v3/fav/folder/add", data={
            "title": title, "intro": intro, "privacy": str(privacy),
            "csrf": cred.csrf}, timeout=12).json()
        if j.get("code") == 0:
            return (j.get("data") or {}).get("id")
        print(f"  新建收藏夹失败: code={j.get('code')} {j.get('message')}")
    except Exception as e:
        print(f"  新建收藏夹异常: {e}")
    return None


def clean_folder(cred: Cred, media_id: str, wait: int = 10) -> tuple[bool, int]:
    """清空收藏夹内容。clean 接口异步生效，需轮询确认 media_count 归零。"""
    s = fav_query_session(cred)
    try:
        j = s.post(f"{API}/x/v3/fav/resource/clean", data={
            "media_id": str(media_id), "csrf": cred.csrf}, timeout=12).json()
        if j.get("code") != 0:
            return False, folder_count(cred, media_id) or -1
    except Exception:
        return False, -1
    for _ in range(wait):
        time.sleep(1)
        c = folder_count(cred, media_id)
        if c == 0:
            return True, 0
    return False, folder_count(cred, media_id) or -1


def delete_folder(cred: Cred, media_id: str) -> bool:
    s = fav_query_session(cred)
    try:
        j = s.post(f"{API}/x/v3/fav/folder/del", data={
            "media_ids": str(media_id), "csrf": cred.csrf}, timeout=12).json()
        return j.get("code") == 0
    except Exception:
        return False


def verify_in_fav(cred: Cred, aid: int, media_ids: str = "",
                  before: int | None = None, settle: float = 1.5) -> bool | None:
    """确认 aid 是否「真实」入库。

    判据用 folder/info 的 media_count 变化：resource/list 会漏列部分失效稿件，
    且计数有 1~2 秒异步延迟，因此需等待 settle 秒后再查。
    before 为提交前的计数；若未提供，退化为查 resource/list。
    """
    mid = (media_ids or str(cred.data.get("media_id") or "")).split(",")[0].strip()
    if not mid:
        return None
    if settle:
        time.sleep(settle)
    after = folder_count(cred, mid)
    if after is None:
        return None
    if before is not None and after > before:
        return True
    # 计数未增长：可能本来已收藏（幂等），用列表兜底
    data = fav_list_page(fav_query_session(cred, mid), mid)
    if data is None:
        return False if before is not None else None
    if any(str(x.get("id")) == str(aid) for x in (data.get("medias") or [])):
        return True
    return False if before is not None else None


def is_success(code: int, msg: str) -> bool:
    if code in OK_CODES:
        return True
    low = msg.lower()
    return ("已收藏" in msg) or ("already" in low) or ("重复" in msg)


def is_risk(code: int, msg: str, http: int) -> bool:
    return http == 412 or code in RISK_CODES or "频繁" in msg or "风控" in msg


def is_fatal(code: int) -> bool:
    return code in FATAL_CODES


# ---------------------------------------------------------------------------
# 登录（TV 端扫码，一次同时拿到 access_key 与 Cookie）
# ---------------------------------------------------------------------------

def show_qrcode(url: str) -> None:
    print("\n请用手机 B 站 App 扫描下方二维码（有效期 180 秒）：\n")
    try:
        import qrcode
        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        qr.make(fit=True)
        try:
            qr.print_ascii(invert=True)
        except Exception:
            pass
        img = qr.make_image(fill_color="black", back_color="white")
        png = HERE / "bili_login_qr.png"
        img.save(png)
        print(f"\n二维码图片已保存: {png}（若终端方块错乱，直接打开这张图扫码）")
        # 尽量自动弹出二维码图片，方便直接扫码
        try:
            import subprocess
            if sys.platform == "win32":
                os.startfile(str(png))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(png)])
            else:
                subprocess.Popen(["xdg-open", str(png)],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
    except ImportError:
        print("未安装 qrcode 库，无法直接绘制二维码。")
        print("请把下面这个链接复制到任意二维码生成器中生成二维码后扫码：")
        print(f"  {url}\n")


def cmd_login(args) -> None:
    s = requests.Session()
    s.headers.update({"User-Agent": UA_WEB, "Accept": "application/json, text/plain, */*"})

    def signed(extra: dict) -> dict:
        p = {"local_id": "0", "ts": str(int(time.time()))}
        p.update(extra)
        return app_sign(p, "tv")

    print("正在申请登录二维码 ...")
    r = s.post(f"{PASSPORT}/x/passport-tv-login/qrcode/auth_code",
               params=signed({}), timeout=15).json()
    if r.get("code") != 0 or not r.get("data", {}).get("auth_code"):
        print(f"申请二维码失败: {r}")
        return
    url = r["data"]["url"]
    auth_code = r["data"]["auth_code"]
    show_qrcode(url)

    deadline = time.time() + 180
    while time.time() < deadline:
        try:
            j = s.post(f"{PASSPORT}/x/passport-tv-login/qrcode/poll",
                       params=signed({"auth_code": auth_code}), timeout=15).json()
        except Exception as e:
            print(f"轮询异常: {e}")
            time.sleep(3)
            continue
        code = j.get("code")
        if code == 0:
            data = j.get("data", {})
            token = data.get("token_info", {}) or {}
            cookies = {}
            for c in (data.get("cookie_info", {}) or {}).get("cookies", []) or []:
                if c.get("name"):
                    cookies[c["name"]] = c.get("value", "")
            cred = Cred({
                "access_key": token.get("access_token", ""),
                "refresh_token": token.get("refresh_token", ""),
                "mid": str(token.get("mid") or cookies.get("DedeUserID", "")),
                "cookies": cookies,
                "csrf": cookies.get("bili_jct", ""),
                "login_time": int(time.time()),
            })
            cred.save(Path(args.session))
            print(f"\n登录成功！mid={cred.mid}  SESSDATA={'有' if cookies.get('SESSDATA') else '无'}  "
                  f"access_key={'有' if cred.access_key else '无'}")
            print(f"凭证已保存到 {args.session}（权限 600，请勿外传）")
            return
        if code == 86038:
            print("二维码已过期，请重新执行 login。")
            return
        if code in (86039, 86090, 86101):
            print("  等待扫码 / 等待手机确认 ...", end="\r", flush=True)
        else:
            print(f"\n登录失败 code={code} message={j.get('message')}")
            return
        time.sleep(3)
    print("\n二维码超时，请重新执行 login。")


# ---------------------------------------------------------------------------
# 业务命令
# ---------------------------------------------------------------------------

def resolve_media_id(args, bili: Bili, cred: Cred) -> str:
    """确定目标收藏夹 media_id。"""
    if args.media_id:
        return args.media_id.strip()
    if cred.media_id:
        return cred.media_id
    folders = bili.get_folders()
    if folders:
        first = folders[0]
        fid = str(first.get("id", ""))
        print(f"未指定收藏夹，自动使用: {first.get('title')} (media_id={fid}, "
              f"{first.get('media_count')} 个内容)")
        cred.data["folders"] = folders
        cred.data["media_id"] = fid
        cred.save(Path(args.session))
        return fid
    print("警告: 未能获取收藏夹列表。若使用 v2/legacy 通道，视频会进入默认收藏夹；"
          "若使用 deal 通道，请务必用 --media-id 指定，否则会失败。")
    return ""


def ordered_channels(cred: Cred, override: str = "") -> list[Channel]:
    pool = all_channels()
    if override:
        ch = find_channel(override)
        if not ch:
            raise ValueError(f"未知通道 {override}，可选: {', '.join(c.name for c in pool)}")
        return [ch] + [c for c in pool if c.name != override]
    preferred = cred.channel
    chosen = find_channel(preferred) if preferred else None
    if chosen:
        return [chosen] + [c for c in pool if c.name != preferred]
    return pool


def write_result(out: Path, aid: int, code: int, msg: str, ch: str) -> None:
    csv_path = out / "fav_result.csv"
    new = not csv_path.exists()
    with csv_path.open("a", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["aid", "av", "code", "message", "channel", "time"])
        w.writerow([aid, f"av{aid}", code, msg, ch, now()])


def load_progress(out: Path) -> dict:
    p = out / "fav_progress.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"done": [], "ok": 0, "fail": 0}


def cmd_folders(args, bili: Bili, cred: Cred) -> None:
    folders = bili.get_folders()
    if not folders:
        print("未取到收藏夹。请确认已登录，或用 --cookie-string 手动提供凭证。")
        return
    print(f"\n共 {len(folders)} 个收藏夹：\n")
    print(f"  {'media_id':<14} {'数量':>7}  名称")
    for f in folders:
        print(f"  {str(f.get('id','')):<14} {str(f.get('media_count','')):>7}  {f.get('title','')}")
    print("\n用法: python3 bili_batch_fav.py run --media-id <media_id>")
    cred.data["folders"] = folders
    cred.save(Path(args.session))


def cmd_probe(args, ids: list[tuple[int, str]], bili: Bili, cred: Cred) -> None:
    if not ids:
        print("列表为空，无法探测。")
        return
    aid = args.probe_aid or ids[0][0]
    media_ids = resolve_media_id(args, bili, cred)
    pool = all_channels()
    print(f"\n探测 aid=av{aid}  media_id={media_ids or '(默认收藏夹)'}  共 {len(pool)} 条通道")
    print("判据: 接口返回成功 != 收藏成功，必须确认该 av 号真实出现在收藏夹内\n")

    results: list[dict] = []
    chosen = ""
    fake_ok = 0
    first_mid = media_ids.split(",")[0].strip()
    before = folder_count(cred, first_mid)
    for ch in pool:
        code, msg, http = bili.call(ch, aid, media_ids)
        verified: bool | None = None
        if is_success(code, msg):
            verified = verify_in_fav(cred, aid, media_ids, before=before)
        if code == 0 and verified is True:
            flag = "真实成功"
        elif code == 0 and verified is False:
            flag = "假成功(未入库)"
            fake_ok += 1
        elif code == 0:
            flag = "成功(无法核验)"
        elif is_success(code, msg):
            flag = "已收藏/幂等"
        else:
            flag = "失败"
        vstr = {True: "是", False: "否"}.get(verified, "未知") if verified is not None else "-"
        print(f"  [{ch.name:<28}] code={code:<8} http={http:<4} 入库={vstr:<4} {flag:<18} {msg[:40]}")
        results.append({"channel": ch.name, "code": code, "message": msg, "verified": verified})
        if code == 0 and verified is True:
            chosen = ch.name
            break
        before = folder_count(cred, first_mid) or before
        time.sleep(1.0)

    cred.data["probe_result"] = results
    cred.data["probe_verified"] = bool(chosen)
    cred.data["media_id"] = media_ids
    if chosen:
        cred.data["channel"] = chosen
        cred.save(Path(args.session))
        print(f"\n已选定通道: {chosen}（真实入库验证通过，写入 {args.session}）")
        print("接下来执行: python3 bili_batch_fav.py run")
    else:
        cred.data["channel"] = ""
        cred.save(Path(args.session))
        print("\n所有通道均未真实入库，已清空已选通道（run 不会沿用错误结果）。")
        if fake_ok:
            print(f"其中 {fake_ok} 条通道返回 code=0 但收藏夹毫无变化 —— "
                  "这是 B 站对失效稿件的「静默丢弃」，不是脚本报错。")
        print("诊断: 请求/凭证/收藏夹参数均有效（已用正常视频对照确认），"
              "服务端会校验稿件可见性，失效稿件无法走 Web/Cookie 通道新增收藏。")
        print("下一步: 需要 UWP 客户端抓包到的真实收藏请求（URL + 完整参数），"
              "或改用 UWP appkey 签发的 access_key 登录后重试 App 通道。")


def cmd_run(args, ids: list[tuple[int, str]], bili: Bili, cred: Cred) -> None:
    if not cred.data.get("probe_verified"):
        print("警告: 尚未通过 probe 的「真实入库」验证。B 站 deal 接口对失效稿件会返回")
        print("      code=0 却不入库，本轮统计可能全部是假成功。建议先执行 probe。\n")
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    # 测前自动清空：复用 clean 命令（清空目标夹 + 删除脚本分夹 + 重置进度）
    if getattr(args, "clean_before", False):
        print("\n[测前清空]")
        cmd_clean(args, ids, bili, cred)

    base_media_ids = resolve_media_id(args, bili, cred)
    channels = ordered_channels(cred, args.channel)
    preferred = channels[0].name
    if not cred.channel and not args.channel:
        print("提示: 尚未探测通道，本次会自动逐条切换通道找可用的一条；"
              "建议先执行 probe 选定通道，速度更快。")
    progress = load_progress(out)
    done = set(progress.get("done", []))
    cap_default = int(getattr(args, "default_capacity", DEFAULT_FAV_CAP) or 0)
    cap_created = int(getattr(args, "folder_capacity", 0) or 0)
    prefix = getattr(args, "folder_prefix", "批量收藏")
    ve = int(getattr(args, "verify_every", 0) or 0)
    created = list(cred.data.get("created_folders") or [])
    created_ids = {str(x) for x in created}
    first_mid = base_media_ids.split(",")[0].strip()
    cur_mid = str(progress.get("current_media_id") or (first_mid if cap_default > 0 else base_media_ids))
    filled = int(progress.get("folder_filled") or 0)

    def cap_of(mid: str) -> int:
        """默认收藏夹容量 50000，脚本新建的夹容量 1000。"""
        return cap_created if mid.split(",")[0].strip() in created_ids else cap_default

    folder_base = 0
    if (cap_of(cur_mid) > 0 or ve > 0) and not getattr(args, "no_sleep", False):
        folder_base = folder_count(cred, cur_mid.split(",")[0].strip()) or 0

    todo = [(a, raw) for a, raw in ids if a not in done]
    if args.limit:
        todo = todo[: args.limit]

    print(f"\n账号 mid={cred.mid or '(未知)'}   起始收藏夹={cur_mid}")
    print(f"首选通道={preferred}   备用通道={len(channels) - 1} 条（失败自动切换）")
    print(f"收藏夹容量: 默认夹 {cap_default or '不限制'} 条 / 新建夹 {cap_created or '不限制'} 条"
          f"（B站上限: 默认夹 50000、自建夹 1000）")
    print(f"列表共 {len(ids)} 个 aid，已完成 {len(done)} 个，本次待处理 {len(todo)} 个")
    print(f"间隔 {args.delay}s ± {args.jitter}s，预计约 {len(todo) * (args.delay + args.jitter / 2) / 60:.1f} 分钟")
    if not args.yes:
        ans = input("\n确认开始？(y/N) ").strip().lower()
        if ans not in ("y", "yes"):
            print("已取消。")
            return

    ok_count = 0
    fail_count = 0
    stopped = False
    for idx, (aid, raw) in enumerate(todo, 1):
        # 收藏夹满了 -> 自动新建收藏夹，后续视频收进新夹
        cap = cap_of(cur_mid)
        if cap > 0 and filled >= cap:
            title = f"{prefix}-{len(created) + 1:03d}-{time.strftime('%m%d%H%M')}"
            new_id = create_folder(cred, title, privacy=0, intro="脚本自动分批收藏")
            if not new_id:
                print("\n新建收藏夹失败，已停止。可手动 --media-id 指定新夹后继续。")
                stopped = True
                break
            cur_mid = str(new_id)
            created.append(int(new_id))
            cred.data["created_folders"] = created
            cred.save(Path(args.session))
            filled = 0
            folder_base = 0
            print(f"  >>> 已达该夹容量 {cap}，新建收藏夹「{title}」media_id={new_id}")

        success = False
        last_code, last_msg, used = 0, "", ""
        codes: list[int] = []
        for ch in channels:
            code, msg, http = 0, "", 200
            for attempt in range(args.retries + 1):
                code, msg, http = bili.call(ch, aid, cur_mid)
                if is_success(code, msg):
                    success = True
                    break
                if is_risk(code, msg, http):
                    wait = 15 * (attempt + 1)
                    print(f"  [风控] 退避 {wait}s 后重试 ({attempt + 1}/{args.retries})")
                    time.sleep(0 if args.no_sleep else wait)
                    continue
                break
            codes.append(code)
            last_code, last_msg, used = code, msg, ch.name
            if success:
                channels.remove(ch)
                channels.insert(0, ch)
                break
            time.sleep(0 if args.no_sleep else 0.4)

        stamp = f"[{idx}/{len(todo)}] av{aid}"
        if success:
            ok_count += 1
            done.add(aid)
            filled += 1
            print(f"{stamp} OK  夹={cur_mid} 通道={used}")
            with (out / "fav_success.txt").open("a", encoding="utf-8") as f:
                f.write(f"av{aid}\n")
            # 周期性抽查：用 media_count 判断（resource/list 会漏列部分失效稿件）
            if ve and ok_count % ve == 0:
                expected = folder_base + filled
                c = wait_folder_count(cred, cur_mid.split(",")[0].strip(), expected)
                if c is not None and c < expected - 1:
                    print(f"\n抽查异常: 夹 {cur_mid} 期望约 {expected} 条，等待后仍只有 {c} 条，"
                          "疑似假成功，已停止。请重新 probe。")
                    stopped = True
                elif c is None:
                    print(f"{stamp} 抽查: 查询失败（可能被风控），跳过")
        else:
            fail_count += 1
            print(f"{stamp} FAIL code={last_code} {last_msg[:40]} 通道={used}")
            with (out / "fav_failed.txt").open("a", encoding="utf-8") as f:
                f.write(f"av{aid}\t{last_code}\t{last_msg}\n")
            if codes and all(c in STOP_CODES for c in codes):
                print("\n所有通道均提示凭证失效（-101/-2/-3），已停止。请重新 login 后再跑。")
                stopped = True
        write_result(out, aid, last_code, last_msg, used)
        atomic_json(out / "fav_progress.json",
                    {"done": sorted(done), "ok": progress.get("ok", 0) + ok_count,
                     "fail": progress.get("fail", 0) + fail_count,
                     "channel": channels[0].name, "media_id": cur_mid,
                     "current_media_id": cur_mid, "folder_filled": filled,
                     "created_folders": created, "update_time": now()})
        if stopped:
            break
        if idx < len(todo):
            time.sleep(0 if args.no_sleep else max(0.1, args.delay + random.uniform(0, args.jitter)))

    print(f"\n本次完成: 成功 {ok_count}，失败 {fail_count}，累计完成 {len(done)}/{len(ids)}")
    print(f"当前收藏夹 {cur_mid} 已放 {filled} 条；脚本累计创建 {len(created)} 个新收藏夹")
    print(f"明细: {out / 'fav_result.csv'}")
    print(f"失败清单: {out / 'fav_failed.txt'}（可直接用 --file 指向它重跑）")
    if fail_count and not stopped:
        print("提示: 若失败集中在 11010/62002，说明当前通道仍被稿件可见性拦截，"
              "可执行 probe 重新选路，或用 --channel 指定别的通道。")


def cmd_verify(args, ids: list[tuple[int, str]], bili: Bili, cred: Cred) -> None:
    """只读核验：统计列表里的 aid 有多少真实存在于收藏夹。"""
    media_ids = resolve_media_id(args, bili, cred)
    mid = (media_ids or str(cred.data.get("media_id") or "")).split(",")[0].strip()
    if not mid:
        print("未指定 media_id，请用 --media-id 传入收藏夹 id。")
        return
    s = fav_query_session(cred, mid)
    in_fav: set[str] = set()
    total = 0
    for pn in range(1, 51):
        data = fav_list_page(s, mid, pn=pn, ps=20)
        if data is None:
            print(f"第 {pn} 页查询失败（可能被风控），已停止分页。")
            break
        medias = data.get("medias") or []
        for x in medias:
            in_fav.add(str(x.get("id")))
        info = data.get("info") or {}
        total = info.get("media_count") or len(in_fav)
        if len(medias) < 20:
            break
        time.sleep(0.3)

    wanted = {str(a) for a, _ in ids}
    hit = sorted(wanted & in_fav, key=int)
    missing = sorted(wanted - in_fav, key=int)
    real_count = folder_count(cred, mid)
    print(f"\n收藏夹 {mid} 接口计数 {real_count} 条，resource/list 列出 {len(in_fav)} 条"
          "（失效稿件可能被列表漏列，以计数为准）")
    print(f"列表 {len(wanted)} 个 aid：列表可见 {len(hit)}，未见 {len(missing)}")

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "fav_verified.txt").write_text("".join(f"av{a}\n" for a in hit), encoding="utf-8")
    (out / "fav_missing.txt").write_text("".join(f"av{a}\n" for a in missing), encoding="utf-8")
    print(f"已写出: {out / 'fav_verified.txt'}、{out / 'fav_missing.txt'}")
    if hit:
        print("列表可见示例:", ", ".join(f"av{a}" for a in hit[:5]))


def cmd_clean(args, ids: list[tuple[int, str]], bili: Bili, cred: Cred) -> None:
    """测前清空：清空目标收藏夹、清理脚本创建的分夹、重置进度。"""
    media_ids = resolve_media_id(args, bili, cred)
    targets = [x.strip() for x in media_ids.split(",") if x.strip()]
    created = list(cred.data.get("created_folders") or [])
    keep = getattr(args, "keep_created", False)

    if created and not keep:
        print(f"清理脚本创建的 {len(created)} 个收藏夹:")
        left = []
        for mid in created:
            if delete_folder(cred, str(mid)):
                print(f"  已删除 {mid}")
            else:
                ok, c = clean_folder(cred, str(mid))
                print(f"  删除 {mid} 失败，改为清空: {'成功' if ok else '未确认'}，剩余 {c}")
                left.append(mid)
        cred.data["created_folders"] = left
        cred.save(Path(args.session))

    print(f"\n清空目标收藏夹: {', '.join(targets) or '(未指定)'}")
    for mid in targets:
        b4 = folder_count(cred, mid)
        ok, c = clean_folder(cred, mid)
        print(f"  {mid}: 原有 {b4} 条 -> {'已清空' if ok else '未确认'}，剩余 {c} 条")

    if not getattr(args, "no_reset", False):
        out = Path(args.out).resolve()
        for name in ("fav_progress.json", "fav_success.txt", "fav_failed.txt",
                     "fav_result.csv", "fav_verified.txt", "fav_missing.txt"):
            p = out / name
            if p.exists():
                p.unlink()
        print(f"  已重置进度与结果文件（{out}）")


# ---------------------------------------------------------------------------
# 失效视频信息恢复（集成 Bili Recovery 浏览器插件的 APP 补全接口）
# ---------------------------------------------------------------------------
#
# 插件（作者：帝国悍将王亨利）核心接口：
#   GET /x/v3/fav/folder/resources
#       ?media_id=..&pn=..&platform=ios&mobi_app=iphone&build=89501100
# 即使稿件已失效，返回里仍带 title / cover / upper.name / upper.mid /
# duration（Web 的 resource/list 只能给出「已失效视频」占位标题，还会漏列）。
# 该接口分页不稳定（偶发空页、每页 9~50 条不等），插件用「降速 + 空页重试
# + 多轮并集」应对，这里照搬同一策略。
# 前提：失效视频的单 aid 查询接口均返回 -404，只能从收藏夹里恢复，所以
# 这些 av 号必须先被收进某个收藏夹（先跑 auto / run）。

APP_RES_PATH = "/x/v3/fav/folder/resources"
APP_RES_BASE = {"platform": "ios", "mobi_app": "iphone", "build": "89501100"}


def app_resource_page(s: requests.Session, media_id: str, pn: int,
                      timeout: int = 12) -> tuple[list[dict], bool]:
    """拉取 APP 端收藏夹资源一页，返回 (原始记录, has_more)。"""
    p = {"media_id": str(media_id), "pn": str(pn), **APP_RES_BASE}
    response = s.get(f"{API}{APP_RES_PATH}", params=p, timeout=timeout)
    response.raise_for_status()
    j = response.json()
    if j.get("code") != 0:
        raise RuntimeError(f"APP接口 code={j.get('code')} {j.get('message')}")
    d = j.get("data") or {}
    return (d.get("list") or []), bool(d.get("has_more"))


def normalize_app_record(rec: dict, media_id: str) -> dict | None:
    """把 APP 记录归一化为元数据字典。"""
    oid = str(rec.get("oid") or rec.get("id") or "").strip()
    if not oid.isdigit():
        return None
    upper = rec.get("upper") or {}
    return {
        "aid": int(oid),
        "title": str(rec.get("title") or "").strip(),
        "intro": str(rec.get("intro") or rec.get("desc") or "").strip(),
        "up_name": str(upper.get("name") or "").strip(),
        "up_mid": str(upper.get("mid") or "").strip(),
        "cover": str(rec.get("cover") or "").strip(),
        "duration": int(rec.get("duration") or 0),
        "bvid": str(rec.get("bvid") or rec.get("bv_id") or "").strip(),
        "is_invalid": bool(rec.get("is_invalid")),
        "media_id": str(media_id),
        "fav_time": rec.get("fav_time") or 0,
    }


def meta_score(m: dict) -> tuple:
    """信息完整度打分：用于多轮并集时保留更全的那条记录。"""
    return (bool(m.get("title")), bool(m.get("up_name")), bool(m.get("cover")),
            bool(m.get("up_mid")), bool(m.get("bvid")))


def scan_folder_meta(cred: Cred, media_id: str, passes: int = 3,
                     page_delay: float = 0.65, max_pages: int = 400,
                     retries: int = 3, cache: dict | None = None,
                     verbose: bool = True) -> dict[str, dict]:
    """多轮并集扫描一个收藏夹，返回 {aid(str): 元数据}。

    插件同款策略：接口偶发返回空页，且收藏夹内容可能同时在增长，因此用
    「空页重试 + 多轮 + 并集」补齐，信息更全的记录覆盖旧的。
    """
    s = fav_query_session(cred, media_id)
    found: dict[str, dict] = dict(cache or {})
    for p in range(1, passes + 1):
        before = len(found)
        empty_streak = 0
        for pn in range(1, max_pages + 1):
            recs: list[dict] = []
            has_more = True
            for attempt in range(1, retries + 1):
                try:
                    recs, has_more = app_resource_page(s, media_id, pn)
                    if recs:
                        break
                except Exception:
                    recs, has_more = [], True
                if attempt < retries:
                    time.sleep(0.9 * attempt)
            if recs:
                empty_streak = 0
                for rec in recs:
                    meta = normalize_app_record(rec, media_id)
                    if not meta:
                        continue
                    k = str(meta["aid"])
                    old = found.get(k)
                    if old is None or meta_score(meta) > meta_score(old):
                        found[k] = meta
            else:
                empty_streak += 1
            if not has_more and recs:
                break
            if empty_streak >= 5:
                break
            time.sleep(page_delay)
        if verbose:
            print(f"  第 {p}/{passes} 轮: 累计 {len(found)} 条，本轮新增 {len(found) - before}")
        if len(found) == before and p >= 2:
            break
        if p < passes:
            time.sleep(1.2)
    return found


def cmd_recover(args, ids: list[tuple[int, str]], bili: Bili, cred: Cred) -> None:
    """恢复失效视频信息，并按需筛出特定 UP 主发布的 av 号。"""
    if args.dry_run:
        print("dry-run：未发送任何请求。")
        return
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    cache_path = out / "recovered_meta.json"
    cache: dict = {}
    if cache_path.exists() and not getattr(args, "refresh", False):
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
            print(f"已载入缓存 {len(cache)} 条（--refresh 可强制重扫）")
        except Exception:
            cache = {}

    if getattr(args, "all_folders", False):
        folders = bili.get_folders()
        targets = [str(f.get("id")) for f in folders if f.get("id")]
    else:
        mi = resolve_media_id(args, bili, cred)
        targets = [x.strip() for x in mi.split(",") if x.strip()]
    if not targets:
        print("未找到收藏夹，请用 --media-id 指定，或加 --all-folders。")
        return

    print(f"\n扫描 {len(targets)} 个收藏夹（APP 补全接口，每页间隔 {args.page_delay}s）")
    for mid in targets:
        c = folder_count(cred, mid)
        print(f"\n收藏夹 {mid}  接口计数={c}")
        cache = scan_folder_meta(cred, mid, passes=args.passes,
                                 page_delay=args.page_delay,
                                 max_pages=args.max_pages, cache=cache)
        atomic_json(cache_path, cache)

    # 显式 --file 时，只统计该列表范围内的 aid；否则统计扫描到的全部
    explicit = str(Path(args.file).resolve()) != str(DEFAULT_LIST.resolve())
    wanted = {str(a) for a, _ in ids} if (explicit and ids) else None
    scope = {k: v for k, v in cache.items() if wanted is None or k in wanted}

    with (out / "recovered_meta.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["aid", "av", "title", "intro", "up_name", "up_mid", "bvid",
                    "is_invalid", "duration", "cover", "media_id"])
        for k in sorted(scope, key=int):
            v = scope[k]
            w.writerow([k, f"av{k}", v.get("title", ""), v.get("intro", ""),
                        v.get("up_name", ""), v.get("up_mid", ""), v.get("bvid", ""),
                        v.get("is_invalid", ""), v.get("duration", 0),
                        v.get("cover", ""), v.get("media_id", "")])

    from collections import Counter
    stat = Counter((v.get("up_name") or "未知UP") for v in scope.values())
    with (out / "up_stats.txt").open("w", encoding="utf-8") as f:
        for name, n in stat.most_common():
            f.write(f"{n}\t{name}\n")
    print(f"\n恢复总计 {len(cache)} 条；本次范围内 {len(scope)} 条，涉及 {len(stat)} 个 UP 主")
    print("UP 主分布 Top 15：")
    for name, n in stat.most_common(15):
        print(f"  {n:>5}  {name}")

    if wanted is not None:
        missing = sorted(wanted - set(scope), key=int)
        (out / "recover_missing.txt").write_text(
            "".join(f"av{a}\n" for a in missing), encoding="utf-8")
        if missing:
            print(f"\n有 {len(missing)} 个 aid 未恢复（通常还没被收进收藏夹），"
                  f"清单: {out / 'recover_missing.txt'}")
            print("提示: 先执行 auto / run 把这些 av 号收藏，再重跑 recover。")

    up_name = (getattr(args, "up_name", "") or "").strip().lower()
    up_any = (getattr(args, "up_any", "") or "").strip()
    # 支持多个名字关键词：--up-any "A,B,C"，任一命中即可（用于改名/旧名不确定的情况）
    names = [x.strip().lower() for x in up_any.split(",") if x.strip()]
    if up_name:
        names.append(up_name)
    up_mid = (getattr(args, "up_mid", "") or "").strip()
    if not names and not up_mid:
        print("\n未指定目标 UP 主：只输出了全量表与分布统计。")
        print("用 --up \"UP主名字\"、--up-any \"名1,名2\" 或 --up-mid 123456 可筛出该 UP 主的失效视频。")
        return
    matched = [k for k, v in sorted(scope.items(), key=lambda x: int(x[0]))
               if (up_mid and str(v.get("up_mid", "")) == up_mid)
               or any(nm in str(v.get("up_name", "")).lower() for nm in names)]
    (out / "up_matched.txt").write_text(
        "".join(f"av{k}\n" for k in matched), encoding="utf-8")
    with (out / "up_matched.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["aid", "av", "title", "intro", "up_name", "up_mid", "bvid", "cover"])
        for k in matched:
            v = scope[k]
            w.writerow([k, f"av{k}", v.get("title", ""), v.get("intro", ""),
                        v.get("up_name", ""), v.get("up_mid", ""), v.get("bvid", ""),
                        v.get("cover", "")])
    label = up_mid or ", ".join(names)
    print(f"\n=== 匹配 UP 主「{label}」: {len(matched)} 条 ===")
    for k in matched[:10]:
        v = scope[k]
        print(f"  av{k:<12} {v.get('up_name', ''):<16} {str(v.get('title', ''))[:36]}")
    if len(matched) > 10:
        print(f"  ... 其余 {len(matched) - 10} 条见 {out / 'up_matched.csv'}")
    print(f"\n已写出: {out / 'up_matched.txt'}（可直接作为 --file 使用）")
    print(f"        {out / 'up_matched.csv'}（含恢复出的标题）")


# ---------------------------------------------------------------------------
# 一键自动流程（扫描 txt -> 登录 -> 探测 -> 批量收藏）
# ---------------------------------------------------------------------------

def nav_login_ok(cred: Cred) -> bool:
    """联网确认登录态是否仍有效（比只看本地凭证更可靠）。"""
    if not cred.valid():
        return False
    try:
        r = requests.get(f"{API}/x/web-interface/nav", cookies=cred.cookies,
                         headers={"User-Agent": UA_WEB,
                                  "Referer": "https://www.bilibili.com/"},
                         timeout=12).json()
        return bool((r.get("data") or {}).get("isLogin"))
    except Exception:
        return False


def scan_list_files(folder: Path) -> list[tuple[Path, int]]:
    """扫描同目录里符合要求的 txt，返回 [(路径, 有效 aid 数)]，按数量降序。

    「符合要求」= 是 .txt、不是脚本自己产出的结果文件、且能解析出至少 1 个
    合法 aid（av 号 / 纯数字 / BV 号 / 视频链接）。
    """
    found: list[tuple[Path, int]] = []
    for p in sorted(folder.glob("*.txt")):
        if p.name.lower() in OUTPUT_TXT or p.name.startswith("fav_"):
            continue
        try:
            if p.stat().st_size > 5 * 1024 * 1024:  # 跳过明显不是列表的大文件
                continue
            text = p.read_text(encoding="utf-8-sig", errors="ignore")
        except OSError:
            continue
        seen: set[str] = set()
        for line in text.splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            t = s.split()[0].split("\t")[0]
            if (re.fullmatch(r"(?i)av\d+", t) or re.fullmatch(r"\d+", t)
                    or re.search(r"BV1[0-9A-Za-z]{9}", line)
                    or re.search(r"(?i)(?:/video/|b23\.tv/)av\d+", line)):
                seen.add(t)
        if seen:
            found.append((p, len(seen)))
    found.sort(key=lambda x: (x[1], x[0].stat().st_mtime), reverse=True)
    return found


def pick_list_file(args) -> Path | None:
    """确定列表文件：显式 --file 优先，否则自动扫描脚本同目录。"""
    explicit = bool(args.file) and str(Path(args.file).resolve()) != str(DEFAULT_LIST.resolve())
    if explicit:
        p = Path(args.file)
        if not p.exists():
            print(f"指定的列表文件不存在: {p}")
            return None
        print(f"\n[列表] 使用指定文件: {p}")
        return p
    folder = DEFAULT_LIST.parent
    found = scan_list_files(folder)
    print(f"\n[自动扫描] 在启动程序同目录找到 {len(found)} 个符合要求的 txt：")
    for p, n in found[:10]:
        print(f"  {p.name:<40} {n:>7} 个 aid")
    if not found:
        print("  没有找到列表。请把视频列表 txt 放到启动程序旁边")
        print("  （每行一个 av 号 / BV 号 / 纯数字 / 视频链接），然后重新运行。")
        return None
    best, n = found[0]
    if len(found) > 1:
        print(f"  检测到多个列表，已自动选择 aid 最多的: {best.name}（{n} 个）")
        print("  若想改用别的，请加参数 --file 文件名.txt")
    else:
        print(f"  已选择: {best.name}（{n} 个 aid）")
    return best


def cmd_auto(args) -> None:
    """一键流程：扫描列表 -> 检查/扫码登录 -> 探测通道 -> 批量收藏。"""
    print("=" * 62)
    print(" B 站批量收藏 · 一键自动模式")
    print("=" * 62)

    # 1) 列表
    list_path = pick_list_file(args)
    if list_path is None:
        return
    args.file = str(list_path)
    ids = parse_ids(list_path)
    print(f"\n列表: {list_path.name}  解析到 {len(ids)} 个 aid "
          f"(示例 {', '.join('av' + str(a) for a, _ in ids[:3])})")
    if getattr(args, "scan_only", False):
        cred0 = Cred.load(Path(args.session))
        state = "已登录且有效" if nav_login_ok(cred0) else "未登录 / 凭证失效（运行时会自动扫码）"
        print(f"登录状态: {state}")
        print("\n--scan-only：仅检查，未发送任何收藏请求。")
        return

    # 2) 登录（已有有效凭证则跳过扫码）
    cred = Cred.load(Path(args.session))
    if nav_login_ok(cred):
        print(f"\n[登录] 已有有效凭证，跳过扫码（mid={cred.mid}）")
    else:
        print("\n[登录] 未登录或凭证已失效，正在申请扫码二维码 ...")
        cmd_login(args)
        cred = Cred.load(Path(args.session))
        if not nav_login_ok(cred):
            print("\n登录未完成（超时或未确认）。请重新运行，用手机 B 站 App 扫码并点确认。")
            return
        print(f"[登录] 成功 mid={cred.mid}")

    # 3) 通道探测（已验证过就跳过）
    bili = Bili(cred)
    if cred.data.get("probe_verified") and cred.channel:
        print(f"[通道] 已验证: {cred.channel}，跳过探测")
    else:
        print("\n[通道] 首次运行，正在探测能真实收藏的通道 ...")
        cmd_probe(args, ids, bili, cred)
        cred = Cred.load(Path(args.session))
        if not cred.data.get("probe_verified"):
            print("\n通道探测未通过，已停止（不会跑出一堆假成功）。")
            return
        bili = Bili(cred)

    # 4) 批量收藏（自动确认，断点续传）
    args.yes = True
    print("\n[收藏] 开始批量执行（自动确认，断点续传已开启）\n")
    cmd_run(args, ids, bili, cred)


# ---------------------------------------------------------------------------
# 离线自检（不联网）
# ---------------------------------------------------------------------------

def cmd_selftest(args) -> None:
    import tempfile
    from unittest import mock

    print("== 离线自检（不发送任何网络请求）==")
    # 1. APP 签名算法：与官方文档示例比对
    # 注意：官方文档示例中的分隔符是全角逗号「，」，部分网页转载会误写成半角
    signed = app_sign({"id": 114514, "str": "1919810", "test": "いいよ，こいよ"}, "android")
    assert signed["sign"] == "01479cf20504d865519ac50f33ba3a7d", signed["sign"]
    print("[OK] 1/5 APP 签名算法与官方示例一致")

    # 2. txt 解析（列表不存在时用内置样本，保证解压后的工具包也能自检）
    sample = Path(args.file)
    _tmp = None
    if not sample.exists():
        import tempfile
        _tmp = tempfile.TemporaryDirectory()
        sample = Path(_tmp.name) / "sample.txt"
        sample.write_text("av2\nBV17x411w7KC\nav81604818\n# 注释行\n", encoding="utf-8")
    ids = parse_ids(sample)
    assert len(ids) > 0, "解析结果为空"
    assert all(isinstance(a, int) and a > 0 for a, _ in ids)
    assert len({a for a, _ in ids}) == len(ids), "存在重复 aid"
    print(f"[OK] 2/5 列表解析: {len(ids)} 个 aid，无重复，示例 {ids[0][0]} / {ids[-1][0]}")

    # 3. BV -> av（B 站官方对应关系）
    assert bv_to_av("BV1xx411c7mD") == 2, bv_to_av("BV1xx411c7mD")
    assert bv_to_av("BV17x411w7KC") == 170001, bv_to_av("BV17x411w7KC")
    print("[OK] 3/5 BV 转 av: BV1xx411c7mD -> av2, BV17x411w7KC -> av170001")

    # 4. 通道参数构造
    cred = Cred({"cookies": {"SESSDATA": "s", "bili_jct": "j", "DedeUserID": "1"},
                 "access_key": "ak", "csrf": "j", "mid": "1"})
    for ch in default_channels():
        p = build_params(ch, 81604818, "123456", cred)
        assert "rid" in p or "aid" in p or "id" in p
        if ch.auth in ("app", "hybrid", "signed_cookie"):
            assert "sign" in p and "appkey" in p
        if ch.auth in ("cookie", "hybrid", "signed_cookie"):
            assert p["csrf"] == "j"
    custom = Channel("uwp_capture", f"{API}/x/v3/fav/resource/deal",
                     extra={"rid": "{aid}", "platform": "uwp", "ts": "{ts}"},
                     headers={"Referer": "https://www.bilibili.com/"})
    cp = build_params(custom, 81604818, "123456", cred)
    assert cp["rid"] == "81604818" and cp["platform"] == "uwp" and "sign" in cp
    print(f"[OK] 4/5 {len(default_channels())} 条内置通道 + 自定义通道占位符渲染正常")

    # 5. 模拟批量运行：首选通道失败 -> 自动切换 -> 断点续传
    with tempfile.TemporaryDirectory() as td:
        calls = {"n": 0}

        def fake_call(self, ch, aid, media_ids):
            calls["n"] += 1
            if ch.name == "app_deal_uwp":
                return 0, "0", 200
            return 11010, "内容不存在", 200

        ns = argparse.Namespace(out=td, media_id="123456", channel="", limit=3, delay=0,
                                jitter=0, yes=True, retries=0, no_sleep=True, session=str(SESSION_FILE),
                                probe_aid=None, file=args.file)
        c2 = Cred({"cookies": {"SESSDATA": "s", "bili_jct": "j", "DedeUserID": "1"},
                   "access_key": "ak", "csrf": "j", "mid": "1", "channel": "web_deal"})
        b = Bili(c2)
        with mock.patch.object(Bili, "call", fake_call), mock.patch("time.sleep", lambda *_: None):
            cmd_run(ns, ids[:3], b, c2)
        p = json.loads((Path(td) / "fav_progress.json").read_text(encoding="utf-8"))
        assert len(p["done"]) == len(ids[:3]), p
        assert Path(td, "fav_success.txt").exists()
        assert p["channel"] == "app_deal_uwp", p
        # 再跑一次：应全部跳过
        before = calls["n"]
        with mock.patch.object(Bili, "call", fake_call), mock.patch("time.sleep", lambda *_: None):
            ns.limit = 0
            cmd_run(ns, ids[:3], b, c2)
        assert calls["n"] == before, "断点续传未生效"
    print(f"[OK] 5/5 模拟批量运行: 自动切换通道 + 断点续传正常（共 {calls['n']} 次请求）")
    print("\n全部自检通过。脚本逻辑无问题，可以联网使用。")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="B 站批量收藏脚本（支持失效 av 号 / UWP 通道）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="推荐: auto 一键完成；分步: login -> folders -> probe -> clean -> run；verify 可随时核验")
    parser.add_argument("command", nargs="?", default="auto",
                        choices=["auto", "login", "folders", "probe", "run", "verify",
                                 "clean", "recover", "selftest"],
                        help="子命令，默认 auto（一键自动）")
    parser.add_argument("--file", default=str(DEFAULT_LIST), help=f"视频列表，默认 {DEFAULT_LIST.name}")
    parser.add_argument("--session", default=str(SESSION_FILE), help="凭证文件")
    parser.add_argument("--out", default=str(HERE), help="结果输出目录")
    parser.add_argument("--media-id", default="", help="目标收藏夹 media_id，多个用逗号分隔")
    parser.add_argument("--channel", default="", help="手动指定通道，跳过自动选路")
    parser.add_argument("--probe-aid", type=int, default=None, help="probe 使用的 aid")
    parser.add_argument("--limit", type=int, default=0, help="只处理前 N 条")
    parser.add_argument("--delay", type=float, default=2.0, help="每条间隔秒数，默认 2.0")
    parser.add_argument("--jitter", type=float, default=0.8, help="随机抖动上限，默认 0.8")
    parser.add_argument("--retries", type=int, default=2, help="风控退避重试次数，默认 2")
    parser.add_argument("--verify-every", type=int, default=0,
                        help="每 N 条抽查一次真实入库（0=关闭），建议 20")
    parser.add_argument("--default-capacity", type=int, default=DEFAULT_FAV_CAP,
                        help=f"默认收藏夹容量，默认 {DEFAULT_FAV_CAP}（B站上限 50000；测试设小值可触发自动建夹）")
    parser.add_argument("--folder-capacity", type=int, default=CREATED_FAV_CAP,
                        help=f"脚本新建夹的容量，默认 {CREATED_FAV_CAP}（B站自建夹上限 1000；0=不限制）")
    parser.add_argument("--folder-prefix", default="批量收藏",
                        help="自动新建收藏夹的标题前缀，默认「批量收藏」")
    parser.add_argument("--clean-before", action="store_true",
                        help="run 前自动清空目标收藏夹并重置进度（测试可重复）")
    parser.add_argument("--keep-created", action="store_true",
                        help="clean 时保留脚本自动创建的收藏夹（默认删除）")
    parser.add_argument("--no-reset", action="store_true",
                        help="clean 时不重置进度/结果文件")
    parser.add_argument("--dry-run", action="store_true", help="只解析列表，不发送请求")
    parser.add_argument("--scan-only", action="store_true",
                        help="auto 专用：只扫描 txt 与检查登录状态，不执行收藏")
    parser.add_argument("--up", dest="up_name", default="",
                        help="recover 专用：目标 UP 主名字（包含匹配）")
    parser.add_argument("--up-any", dest="up_any", default="",
                        help="recover 专用：多个 UP 主名字关键词，逗号分隔，任一命中即可"
                             "（如 \"懒懒的博博,雨诺,起床战争之王\"）")
    parser.add_argument("--up-mid", default="",
                        help="recover 专用：目标 UP 主 mid（精确匹配）")
    parser.add_argument("--all-folders", action="store_true",
                        help="recover 专用：扫描账号下所有收藏夹")
    parser.add_argument("--passes", type=int, default=3,
                        help="recover 专用：并集扫描轮数，默认 3")
    parser.add_argument("--page-delay", type=float, default=0.65,
                        help="recover 专用：每页间隔秒数，默认 0.65（插件同款）")
    parser.add_argument("--max-pages", type=int, default=400,
                        help="recover 专用：单夹单轮最多扫多少页，默认 400")
    parser.add_argument("--refresh", action="store_true",
                        help="recover 专用：忽略元数据缓存，强制重扫")
    parser.add_argument("--yes", action="store_true", help="跳过运行前确认")
    parser.add_argument("--cookie-string", default="", help="手动提供浏览器 Cookie")
    parser.add_argument("--access-key", default="", help="手动提供 App 端 access_key")
    parser.add_argument("--channels-file", default="", help="自定义通道 JSON（同目录 channels.json 也会自动加载）")
    parser.add_argument("--no-sleep", action="store_true", help="仅供自检使用：去掉所有等待")
    args = parser.parse_args()

    n_custom = load_custom_channels(args.channels_file or None)
    if n_custom:
        print(f"已载入 {n_custom} 条自定义通道（优先尝试）")

    if args.command == "selftest":
        cmd_selftest(args)
        return

    if args.command == "login":
        cmd_login(args)
        return

    if args.command == "auto":
        cmd_auto(args)
        return

    if args.command == "selftest":
        ids = []
    elif args.command == "recover":
        lp = Path(args.file)
        ids = parse_ids(lp) if lp.exists() else []
    else:
        ids = parse_ids(Path(args.file))
    if args.command in ("probe", "run", "folders", "verify", "recover"):
        print(f"列表: {args.file}  解析到 {len(ids)} 个 aid")
        if args.dry_run:
            print("前 5 个:", ", ".join(f"av{a}" for a, _ in ids[:5]))
            print("dry-run 模式，未发送任何请求。")
            return
        if args.limit and args.command == "run":
            print(f"--limit {args.limit}: 本次只处理前 {args.limit} 条")

    cred = Cred.load(Path(args.session))
    if args.cookie_string:
        cookies = parse_cookie_string(args.cookie_string)
        cred.data["cookies"] = {**cred.cookies, **cookies}
        cred.data["csrf"] = cookies.get("bili_jct", cred.csrf)
        if cookies.get("DedeUserID"):
            cred.data["mid"] = cookies["DedeUserID"]
    if args.access_key:
        cred.data["access_key"] = args.access_key

    if args.command != "selftest" and not cred.valid():
        print("\n尚未登录。请先执行: python3 bili_batch_fav.py login")
        print("或手动提供凭证: --cookie-string \"SESSDATA=...; bili_jct=...; DedeUserID=...\"")
        sys.exit(2)

    bili = Bili(cred)
    if args.command == "folders":
        cmd_folders(args, bili, cred)
    elif args.command == "probe":
        cmd_probe(args, ids, bili, cred)
    elif args.command == "run":
        cmd_run(args, ids, bili, cred)
    elif args.command == "verify":
        cmd_verify(args, ids, bili, cred)
    elif args.command == "clean":
        cmd_clean(args, ids, bili, cred)
    elif args.command == "recover":
        cmd_recover(args, ids, bili, cred)


if __name__ == "__main__":
    main()
