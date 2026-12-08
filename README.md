# B站失效视频信息查询工具

[![Python](https://img.shields.io/badge/python-3.8%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Download](https://img.shields.io/github/v/release/yunuo1256/bili-lost-video-info)](https://github.com/yunuo1256/bili-lost-video-info/releases/latest)

> **直接下载使用**：[前往 Releases 下载最新版压缩包](https://github.com/yunuo1256/bili-lost-video-info/releases/latest)，解压后即可运行。

一个本地运行的 Python 工具：**输入失效视频的 av 号 / BV 号，查询该视频的相关信息**。

B 站公开接口对已失效 / 不可见的稿件通常只返回「已失效视频」占位内容。本工具会先把该稿件临时收进专用收藏夹，再借助 APP 端接口恢复标题、UP 主、封面、分区、播放数据等信息，查询完成后立即从收藏夹移除，不改变原有收藏。

在此基础上，工具还附带批量收藏、按 UP 主筛选失效视频、封面下载等能力。

> 所有请求都在本地发起，不经过任何第三方服务器；登录凭证只保存在本机。

## 功能特性

- **失效视频查询（核心功能）**：输入失效视频的 av 号 / BV 号 / 视频链接，恢复并输出完整信息
  - 标题、BV 号、封面、分区、发布时间、时长、分辨率、分P、简介
  - 播放 / 弹幕 / 评论 / 点赞 / 投币 / 收藏 / 分享、历史最高排名
  - 标签、字幕（含 AI 字幕）、视频看点、背景音乐、合集、合作成员、荣誉
  - UP 主昵称、UID、签名、粉丝数、等级等
- **失效稿件信息恢复**：公开详情接口对失效稿件返回 `62002` / `-404` 时，自动走收藏夹恢复通道，查询后自动移除临时收藏
- **正常稿件查询**：未失效的视频直接查询，无需临时收藏
- **批量收藏**：
  - 支持失效 av 号的 UWP 媒资网关通道，并自动探测可用通道
  - 收藏后回查收藏夹，确认「真实入库」，避免接口假成功
  - 断点续传、自动分夹（默认夹 50000 条、自建夹 1000 条分批）
- **按 UP 主筛选**：恢复收藏夹中失效视频的元数据，按 UP 主名字或 mid 筛出对应 av 号
- **封面下载**：查询到封面后可一键保存到 `封面/` 目录
- **扫码登录**：手机 B 站 App 扫码，凭证本地保存，无需手动复制 Cookie
- **恢复出厂设置**：一键清理登录信息、缓存与运行结果，不触碰线上账号

## 环境要求

- Python 3.8 及以上
- 依赖：`requests`（必需）、`qrcode` + `pillow`（扫码登录用）
- Windows / macOS / Linux

## 快速开始

### 方式一：双击启动（推荐）

```bash
python 双击这里开始.py
```

Windows 用户也可以直接双击 `双击这里开始.py`。启动后按菜单操作：

```
[1] 查询视频信息（输入 av 号，直接回车开始）
[2] 扫码登录 / 重新登录
[3] 恢复出厂设置
[0] 退出
```

首次查询失效视频时会提示扫码登录，按提示用手机 B 站 App 扫码并确认即可。

### 方式二：批量收藏

1. 准备一个 txt 列表，每行一个 av 号 / BV 号 / 纯数字 / 视频链接（`#` 开头为注释）。
2. 把 txt 放到 `双击这里开始.py` 同级目录。
3. 运行：
   - Windows：双击 `程序文件/一键收藏.bat`
   - macOS / Linux：

     ```bash
     chmod +x 程序文件/一键收藏.sh
     ./程序文件/一键收藏.sh
     ```

脚本会自动扫描列表、检查登录、探测通道并开始批量收藏，全程无需再输入命令。

## 命令行用法

`程序文件/bili_batch_fav.py` 提供完整的分步命令，便于排障和自动化：

| 命令 | 说明 |
| --- | --- |
| `python3 bili_batch_fav.py auto` | 一键完成：扫描列表 → 登录 → 探测通道 → 批量收藏 |
| `login` | 手机 B 站扫码登录 |
| `folders` | 查看收藏夹并获取 `media_id` |
| `probe` | 探测可用通道并验证是否真实入库 |
| `run` | 批量收藏 |
| `verify` | 只读核验：列表中有多少 aid 真的在收藏夹 |
| `clean` | 清空目标收藏夹并重置进度 |
| `recover` | 恢复失效视频信息，按 UP 主名字 / mid 筛选 |
| `selftest` | 离线自检，不联网 |

常用参数：

```bash
# 只处理前 20 条，每条间隔 3 秒
python3 bili_batch_fav.py run --file 名单.txt --limit 20 --delay 3

# 恢复并筛选某个 UP 主的失效视频
python3 bili_batch_fav.py recover --up "UP主名字"

# 按 mid 精确筛选，且只在名单范围内查找
python3 bili_batch_fav.py recover --up-mid 123456 --file 名单.txt

# 扫描全部收藏夹，输出 UP 主分布
python3 bili_batch_fav.py recover --all-folders
```

完整参数说明见脚本顶部注释，或执行：

```bash
python3 程序文件/bili_batch_fav.py --help
```

## 目录结构

```
bili-lost-video-info/
├── 双击这里开始.py          # 图形菜单入口
├── requirements.txt
├── 程序文件/
│   ├── bili_batch_fav.py    # 核心：登录、收藏、通道探测、失效信息恢复
│   ├── up_wizard.py         # 单视频查询与信息展示
│   ├── factory_reset.py     # 恢复出厂设置
│   ├── 一键收藏.bat         # Windows 一键批量收藏
│   └── 一键收藏.sh          # macOS / Linux 一键批量收藏
├── 封面/                    # 查询后下载的封面（运行时生成）
└── 查询结果/                # 批量查询结果（运行时生成）
```

## 运行时生成的文件

| 文件 | 说明 |
| --- | --- |
| `程序文件/bili_session.json` | 登录凭证（含 SESSDATA / access_key，权限 600） |
| `程序文件/fav_progress.json` | 收藏进度，支持断点续传 |
| `程序文件/fav_result.csv` | 每条收藏的明细结果 |
| `程序文件/fav_success.txt` | 收藏成功的 av 号 |
| `程序文件/fav_failed.txt` | 收藏失败的 av 号及原因，可直接作为下次输入 |
| `程序文件/recovered_meta.csv` | 恢复出的失效视频元数据 |
| `程序文件/up_matched.csv` | 按 UP 主筛选出的 av 号与标题 |
| `封面/av{aid}.jpg` | 下载的视频封面 |

以上文件均已在 `.gitignore` 中排除，不会被提交到仓库。**请勿把 `bili_session.json` 分享给他人。**

## 工作原理（简述）

- 正常稿件：调用公开的 `x/web-interface/view` 等接口获取详情。
- 失效稿件：公开接口只返回「已失效视频」占位信息，因此工具会先把该稿件临时收藏，再通过 APP 端收藏夹接口读取其真实元数据，完成后从专用收藏夹移除。
- 收藏接口存在「返回成功但实际未入库」的情况，所以工具在提交后会回查收藏夹，只有确认出现才记为成功。

## 注意事项

- 请合理控制请求频率，避免对 B 站服务器造成压力。
- 失效稿件必须先成功收藏才能恢复信息；若收藏通道全部失效，工具会明确报错，不会伪造成功。
- 登录状态失效后需要重新扫码。
- 本项目仅用于个人学习、研究与数据备份。

## 免责声明

本工具是个人开发的**第三方非官方工具**，专门用于查询哔哩哔哩（bilibili）视频信息，但与哔哩哔哩官方没有任何隶属、授权或合作关系，也不代表官方立场。使用本工具产生的一切后果由使用者自行承担，包括但不限于账号风险、数据丢失或违反平台服务条款。请遵守当地法律法规及 B 站用户协议，不要用于商业用途或大规模抓取。如有侵权，请联系删除。

## 许可证

本项目基于 [MIT License](LICENSE) 开源。
