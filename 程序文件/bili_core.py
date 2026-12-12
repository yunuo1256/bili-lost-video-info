"""B 站视频查询工具的核心模块：登录凭证与查询所需的接口封装。

只服务于「单视频查询」，不包含批量收藏、批量恢复等批处理功能。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

import requests

HERE = Path(__file__).resolve().parent

API = "https://api.bilibili.com"
PASSPORT = "https://passport.bilibili.com"

# TV 端扫码登录使用的公开 appkey / appsec（客户端内静态密钥）
APPKEYS = {
    "tv": ("4409e2ce8ffd12b8", "59b43e04ad6965f34319062b478f83dd"),
}

UA_WEB = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# BV -> av（新版 BV1xxxxxxxxx 算法）
BV_ALPHABET = "FcwAPNKTMug3GV5Lj7EJnHpWsx4tb8haYeviqBz6rkCy12mUSDQX9RdoZf"
BV_XOR = 23442827791579
BV_MASK = 2251799813685247

SESSION_FILE = HERE / "bili_session.json"

APP_RES_PATH = "/x/v3/fav/folder/resources"
APP_RES_BASE = {"platform": "ios", "mobi_app": "iphone", "build": "89501100"}


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------

def md5(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def app_sign(params: dict, key: str = "tv") -> dict:
    """按 B 站 APP 签名规则给参数追加 appkey 与 sign。"""
    appkey, appsec = APPKEYS[key]
    p = {k: str(v) for k, v in params.items()}
    p["appkey"] = appkey
    p = dict(sorted(p.items()))
    p["sign"] = md5(urlencode(p) + appsec)
    return p


def bv_to_av(bvid: str) -> int | None:
    """把 BV1xxxxxxxxx 转换成 avid（新版算法，纯本地计算，不联网）。"""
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


def av_to_bv(aid: int | str) -> str | None:
    """把 avid 转换成 BV1xxxxxxxxx（纯本地计算，不联网）。"""
    try:
        aid = int(aid)
    except (TypeError, ValueError):
        return None
    if aid < 0:
        return None
    chars = list("BV1000000000")
    idx = len(chars) - 1
    tmp = ((1 << 51) | aid) ^ BV_XOR
    while tmp > 0 and idx > 2:
        chars[idx] = BV_ALPHABET[tmp % 58]
        tmp //= 58
        idx -= 1
    chars[3], chars[9] = chars[9], chars[3]
    chars[4], chars[7] = chars[7], chars[4]
    return "".join(chars)


def atomic_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


# ---------------------------------------------------------------------------
# 登录凭证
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


# ---------------------------------------------------------------------------
# 扫码登录（TV 端，一次同时拿到 access_key 与 Cookie）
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


def login(session_path: Path = SESSION_FILE) -> bool:
    """扫码登录，成功返回 True。"""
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
        return False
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
            cred.save(session_path)
            print(f"\n登录成功！mid={cred.mid}  SESSDATA={'有' if cookies.get('SESSDATA') else '无'}  "
                  f"access_key={'有' if cred.access_key else '无'}")
            print(f"凭证已保存到 {session_path}（权限 600，请勿外传）")
            return True
        if code == 86038:
            print("二维码已过期，请重新执行 login。")
            return False
        if code in (86039, 86090, 86101):
            print("  等待扫码 / 等待手机确认 ...", end="\r", flush=True)
        else:
            print(f"\n登录失败 code={code} message={j.get('message')}")
            return False
        time.sleep(3)
    print("\n二维码超时，请重新执行 login。")
    return False


# ---------------------------------------------------------------------------
# APP 端收藏夹资源接口（用于失效视频的元数据恢复）
# ---------------------------------------------------------------------------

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
    """把 APP / Web 收藏夹记录归一化为元数据字典。"""
    oid = str(rec.get("oid") or rec.get("id") or rec.get("aid") or "").strip()
    if not oid.isdigit():
        return None
    upper = rec.get("upper") or rec.get("owner") or {}
    return {
        "aid": int(oid),
        "title": str(rec.get("title") or "").strip(),
        "intro": str(rec.get("intro") or rec.get("desc") or "").strip(),
        "up_name": str(upper.get("name") or "").strip(),
        "up_mid": str(upper.get("mid") or "").strip(),
        "cover": str(rec.get("cover") or rec.get("pic") or "").strip(),
        "duration": int(rec.get("duration") or 0),
        "bvid": str(rec.get("bvid") or rec.get("bv_id") or "").strip(),
        "is_invalid": bool(rec.get("is_invalid") or rec.get("attr")),
        "media_id": str(media_id),
        "fav_time": rec.get("fav_time") or 0,
    }


def meta_score(m: dict) -> tuple:
    """信息完整度打分：用于恢复时保留更全的那条记录。"""
    return (bool(m.get("title")), bool(m.get("up_name")), bool(m.get("cover")),
            bool(m.get("up_mid")), bool(m.get("bvid")))


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="B 站视频查询工具 - 登录")
    parser.add_argument("command", nargs="?", default="login", choices=["login"])
    parser.add_argument("--session", default=str(SESSION_FILE), help="凭证文件")
    args = parser.parse_args()
    ok = login(Path(args.session))
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
