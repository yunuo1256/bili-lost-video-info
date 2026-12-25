"""按 av 号查询单个视频信息。

输入 av 号 / BV 号 / 视频链接，按普通用户可读的字段输出「视频信息」和
「UP主信息」两个模块，中间用长横线分隔。
有效稿件查公开详情接口；失效稿件临时收进专用收藏夹恢复信息后立即移除。
补充接口：view/detail（TAG、UP 主资料）、view/detail/tag（失效稿件 TAG）、
card（UP 主资料）、player/v2（字幕、看点、背景音乐）。
检测到封面时询问是否下载到「封面/av{aid}.{扩展名}」。
"""
import os
import random
import re
import time
from contextlib import contextmanager
from datetime import datetime

import requests

from bili_core import (API, HERE, UA_WEB, Cred, app_resource_page, av_to_bv,
                       bv_to_av, normalize_app_record, meta_score)





# 单个视频查询：公开详情接口拿不到时，统一转收藏夹恢复通道
ATTR_LABELS = {
    1: '其他',
    2: '版权原因',
    3: '违规内容',
    5: '视频已失效',
    9: 'UP主自行删除',
    11: '已锁定',
}
# 封面下载目录（与名单、结果文件同在最外层）
COVER_DIR_NAME = '封面'
IMAGE_SUFFIXES = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp'}
SEPARATOR = '-' * 100


def _first(*values):
    """返回第一个有内容的值。"""
    for value in values:
        if value not in (None, '', [], {}):
            return value
    return None


def _desc(data):
    """取视频简介：优先 desc / intro，兼容新版 desc_v2 结构。"""
    text = _first(data.get('desc'), data.get('intro'))
    if text:
        return text
    parts = [str(item.get('raw_text') or '').strip()
             for item in (data.get('desc_v2') or [])
             if isinstance(item, dict) and item.get('raw_text')]
    return '\n'.join(parts)


def _num(value):
    try:
        return f'{int(value):,}'
    except (TypeError, ValueError):
        return None


def _duration(seconds):
    try:
        total = int(seconds)
    except (TypeError, ValueError):
        return None
    if total <= 0:
        return None
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if hours:
        parts.append(f'{hours}小时')
    if minutes:
        parts.append(f'{minutes}分')
    if secs or not parts:
        parts.append(f'{secs}秒')
    return ''.join(parts)


def _time(timestamp):
    try:
        value = int(timestamp)
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value).strftime('%Y-%m-%d %H:%M:%S')
    except (OSError, OverflowError, ValueError):
        return None


def _date(timestamp):
    text = _time(timestamp)
    return text.split(' ')[0] if text else None


def _recovery_level(data):
    """按核心字段是否齐全，区分“完整恢复”和“部分恢复”。"""
    title = str(data.get('title') or '').strip()
    has_title = bool(title and title != '已失效视频')
    has_cover = bool(data.get('cover') or data.get('pic'))
    upper = data.get('upper') or data.get('owner') or {}
    has_up = bool(upper.get('name'))
    duration = data.get('duration') or 0
    return '完整恢复' if (has_title and has_cover and has_up and duration) else '部分恢复'


def _line(label, value):
    if value not in (None, '', [], {}):
        print(f'{label}：{value}')


def _block(label, text):
    text = str(text or '').strip()
    if not text:
        return
    print(f'{label}：')
    for line in text.splitlines():
        print(f'  {line}')


def _tag_name(tag):
    """兼容字符串和字典两种标签格式。"""
    if isinstance(tag, str):
        return tag.strip()
    if isinstance(tag, dict):
        return str(tag.get('tag_name') or tag.get('name') or tag.get('title') or '').strip()
    return ''


def _tags_text(tags):
    names = [_tag_name(t) for t in tags or []]
    return '、'.join(dict.fromkeys(name for name in names if name))


def _record_tags(data):
    """优先使用收藏夹记录自带的标签。"""
    raw = []
    for key in ('tags', 'new_tags', 'tag'):
        value = data.get(key)
        if isinstance(value, list):
            raw.extend(value)
        elif value:
            raw.append(value)
    return list(dict.fromkeys(name for name in (_tag_name(t) for t in raw) if name))


def parse_video_input(text):
    """把 av 号 / BV 号 / 视频链接转成 aid；无法识别返回 None。"""
    text = (text or '').strip()
    if not text:
        return None
    m = re.fullmatch(r'(?i)av(\d+)', text)
    if m:
        return int(m.group(1))
    if text.isdigit():
        return int(text)
    m = re.search(r'(BV1[0-9A-Za-z]{9})', text)
    if m:
        return bv_to_av(m.group(1))
    m = re.search(r'(?i)(?:/video/|b23\.tv/)av(\d+)', text)
    if m:
        return int(m.group(1))
    return None


def print_video_module(data, tags, player, source, aid):
    """按普通用户能看懂的字段输出视频信息。"""
    from_fav = source != '公开详情接口'
    stats = data.get('stat') or data.get('cnt_info') or {}
    pages = data.get('pages') or []
    pubdate = _first(data.get('pubdate'), data.get('pubtime'), data.get('ctime'))
    ctime = data.get('ctime')
    videos = _first(data.get('videos'), data.get('page'))
    dimension = data.get('dimension') or {}

    print('\n【视频信息】')
    _line('AV号', f'av{aid}' if aid else None)
    _line('BV号', _first(data.get('bvid'), data.get('bv_id'),
                         av_to_bv(aid) if aid else None))
    _line('标题', data.get('title'))
    _line('视频链接', f'https://www.bilibili.com/video/av{aid}' if aid else None)
    _line('封面', _first(data.get('pic'), data.get('cover')))
    _line('分区', data.get('tname'))
    _line('版权类型', {1: '原创', 2: '转载', 3: '未填写'}.get(
        data.get('copyright'), data.get('copyright')))
    if from_fav:
        recover_source = data.get('_recover_source') or '收藏夹'
        _line('视频状态', f'已失效（{recover_source}恢复，{_recovery_level(data)}）')
        attr = data.get('attr')
        try:
            attr = int(attr)
        except (TypeError, ValueError):
            attr = 0
        if attr:
            _line('失效原因', ATTR_LABELS.get(attr, '其他'))
        elif data.get('_recover_source') != '公开接口':
            _line('失效原因', '其他')
        if data.get('_folder_title'):
            _line('收藏夹', data.get('_folder_title'))
            _line('收藏时间', _date(data.get('fav_time')))
    else:
        _line('视频状态', '已失效' if data.get('is_invalid') else '正常')
    _line('发布时间', _time(pubdate))
    if ctime and ctime != pubdate:
        _line('投稿时间', _time(ctime))
    _line('时长', _duration(data.get('duration')))
    if dimension.get('width') and dimension.get('height'):
        _line('分辨率', f"{dimension['width']}×{dimension['height']}")
    _line('分P数量', _num(videos))
    desc = _desc(data)
    if desc:
        _block('简介', desc)
    else:
        _line('简介', '未获取到（该视频可能未保留简介）')

    _line('播放量', _num(_first(stats.get('view'), stats.get('play'))))
    _line('弹幕数', _num(stats.get('danmaku')))
    _line('评论数', _num(stats.get('reply')))
    _line('点赞数', _num(_first(stats.get('like'), stats.get('thumb_up'))))
    _line('投币数', _num(stats.get('coin')))
    _line('收藏数', _num(_first(stats.get('favorite'), stats.get('collect'))))
    _line('分享数', _num(stats.get('share')))
    rank = _first(stats.get('his_rank'), stats.get('now_rank'))
    if isinstance(rank, int) and rank > 0:
        _line('历史最高排名', f'全站第 {rank} 名')
    _line('评分', stats.get('evaluation'))

    _line('标签', _tags_text(tags) or '无')

    if pages:
        print('分P列表：')
        for page in pages:
            number = page.get('page')
            part = str(page.get('part') or '').strip()
            duration = _duration(page.get('duration'))
            suffix = f'（{duration}）' if duration else ''
            print(f'  P{number}：{part}{suffix}' if part else f'  P{number}{suffix}')

    subtitles = list((data.get('subtitle') or {}).get('list') or [])
    for item in (((player or {}).get('subtitle') or {}).get('subtitles') or []):
        if item not in subtitles:
            subtitles.append(item)
    subtitle_names = []
    for item in subtitles:
        name = item.get('lan_doc') or item.get('lan') or '未知语言'
        if str(item.get('lan') or '').startswith('ai'):
            name += '（AI 字幕）'
        subtitle_names.append(name)
    _line('字幕', '、'.join(subtitle_names) if subtitle_names else '无')

    points = [str(item.get('content')) for item in ((player or {}).get('view_points') or [])
              if item.get('content')]
    _line('视频看点', '；'.join(points))

    bgm = (player or {}).get('bgm_info') or {}
    _line('背景音乐', bgm.get('music_title'))

    season = data.get('ugc_season') or {}
    if season.get('title'):
        count = season.get('ep_count')
        _line('所属合集', f"{season['title']}（共 {count} 集）" if count else season['title'])

    members = []
    for member in data.get('staff') or []:
        name = member.get('name')
        title = member.get('title')
        if name:
            members.append(f'{name}（{title}）' if title else name)
    _line('合作成员', '、'.join(members))

    honors = [item.get('desc') for item in ((data.get('honor_reply') or {}).get('honor') or [])
              if item.get('desc')]
    _line('视频荣誉', '、'.join(honors))

    _block('相关动态', data.get('dynamic'))
    _line('争议提示', (data.get('argue_info') or {}).get('argue_msg'))


def print_up_module(data, card):
    """按普通用户能看懂的字段输出 UP 主信息。"""
    owner = data.get('owner') or data.get('upper') or {}
    card_data = card or {}
    inner = card_data.get('card') or card_data
    if not owner and not inner:
        print(f'\n{SEPARATOR}\n\n【UP主信息】\n未获取到 UP 主信息')
        return
    print(f'\n{SEPARATOR}\n')
    print('【UP主信息】')
    _line('昵称', _first(inner.get('name'), owner.get('name')))
    _line('UID', _first(inner.get('mid'), owner.get('mid')))
    _line('头像', _first(inner.get('face'), owner.get('face')))
    _line('签名', inner.get('sign'))
    _line('粉丝数', _num(_first(inner.get('fans'), card_data.get('follower'))))
    _line('关注数', _num(inner.get('attention')))
    _line('投稿数', _num(_first(card_data.get('archive_count'), inner.get('archive_count'))))
    _line('获赞数', _num(_first(card_data.get('like_num'), inner.get('likes'))))
    level = (inner.get('level_info') or {}).get('current_level') or inner.get('level')
    if level:
        _line('等级', f'LV{level}')
    official = (inner.get('Official') or {}).get('title') or (
        inner.get('official_verify') or {}).get('desc')
    _line('认证', official)
    vip = inner.get('vip') or {}
    if vip.get('status'):
        _line('大会员', (vip.get('label') or {}).get('text') or '是')
    elif vip.get('type'):
        _line('大会员', '否')


def fetch_public_extras(client, aid):
    """view/detail 补充信息：返回 (Card, Tags)。

    x/web-interface/view 不含 TAG 和 UP 主粉丝等资料，view/detail 会一起返回
    View / Card / Tags / Reply / Related；这里只取 Card 与 Tags，Reply 和
    Related 不属于该视频自身信息。接口失败时不中断主查询。
    """
    try:
        r = client.get(f'{API}/x/web-interface/view/detail', params={'aid': aid}, timeout=15)
        r.raise_for_status()
        j = r.json()
    except (requests.RequestException, ValueError):
        return None, []
    if not isinstance(j, dict) or j.get('code') != 0:
        return None, []
    data = j.get('data') or {}
    return data.get('Card') or None, data.get('Tags') or []


def fetch_tags(client, aid, cid=None):
    """独立 TAG 接口：失效稿件也能返回 TAG（有 cid 时包含背景音乐 TAG）。"""
    params = {'aid': aid}
    if cid:
        params['cid'] = cid
    try:
        r = client.get(f'{API}/x/web-interface/view/detail/tag', params=params, timeout=15)
        r.raise_for_status()
        j = r.json()
    except (requests.RequestException, ValueError):
        return []
    if not isinstance(j, dict) or j.get('code') != 0:
        return []
    return j.get('data') or []


def fetch_tags_by_bvid(client, bvid):
    """按 bvid 取 TAG，作为 view/detail/tag 失败时的兜底（可绕过 412）。"""
    bvid = str(bvid or '').strip()
    if not bvid:
        return []
    try:
        r = client.get(f'{API}/x/tag/archive/tags', params={'bvid': bvid}, timeout=15)
        r.raise_for_status()
        j = r.json()
    except (requests.RequestException, ValueError):
        return []
    if not isinstance(j, dict) or j.get('code') != 0:
        return []
    return [name for name in (_tag_name(t) for t in (j.get('data') or [])) if name]


def fetch_reply_count(client, aid):
    """评论数兜底：失效视频的收藏夹记录不一定带 reply。"""
    try:
        r = client.get(f'{API}/x/v2/reply/count',
                       params={'oid': aid, 'type': 1}, timeout=15)
        r.raise_for_status()
        j = r.json()
    except (requests.RequestException, ValueError):
        return None
    if not isinstance(j, dict) or j.get('code') != 0:
        return None
    try:
        return int((j.get('data') or {}).get('count') or 0)
    except (TypeError, ValueError):
        return None


def fetch_web_fav_item(client, media_id, aid, pages=3, page_size=20):
    """读取 Web 收藏夹列表，返回目标 aid 的原始记录。

    APP 收藏夹接口不一定返回简介和 attr，Web 收藏夹列表通常更完整。
    """
    aid = str(aid)
    for pn in range(1, pages + 1):
        params = {
            'media_id': str(media_id), 'pn': pn, 'ps': page_size,
            'keyword': '', 'order': 'mtime', 'type': 0, 'tid': 0,
            'platform': 'web',
        }
        try:
            r = client.get(f'{API}/x/v3/fav/resource/list', params=params, timeout=15)
            r.raise_for_status()
            j = r.json()
        except (requests.RequestException, ValueError):
            return None
        if not isinstance(j, dict) or j.get('code') != 0:
            return None
        data = j.get('data') or {}
        for media in data.get('medias') or []:
            if str(media.get('id') or media.get('aid')) == aid:
                return media
        if not data.get('has_more'):
            break
    return None


def fetch_resource_info(client, cred, aid):
    """按资源 ID 直接查收藏夹资源信息。

    有些稿件（如 av1）能收藏、但不会出现在收藏夹列表里；这个接口仍可能返回
    标题、UP 主、封面等元数据。
    """
    payload = {'resources': f'{aid}:2'}
    for method in ('get', 'post'):
        try:
            if method == 'get':
                r = client.get(f'{API}/x/v3/fav/resource/infos',
                               params=payload, timeout=15)
            else:
                r = client.post(f'{API}/x/v3/fav/resource/infos',
                                data={**payload, 'csrf': cred.csrf if cred else ''},
                                timeout=15)
            r.raise_for_status()
            j = r.json()
        except (requests.RequestException, ValueError):
            continue
        if not isinstance(j, dict) or j.get('code') != 0:
            continue
        data = j.get('data') or []
        if isinstance(data, dict):
            data = data.get('list') or data.get('medias') or []
        for item in data:
            if not isinstance(item, dict):
                continue
            if str(item.get('id') or item.get('aid')) == str(aid):
                return item
    return None


def list_own_folders(client, mid):
    """列出当前账号创建的全部收藏夹。"""
    if not mid:
        return []
    try:
        r = client.get(f'{API}/x/v3/fav/folder/created/list-all',
                       params={'up_mid': str(mid)}, timeout=15)
        r.raise_for_status()
        j = r.json()
    except (requests.RequestException, ValueError):
        return []
    if not isinstance(j, dict) or j.get('code') != 0:
        return []
    data = j.get('data') or {}
    if isinstance(data, list):
        return data
    return data.get('list') or []


def fetch_folder_ids(client, media_id):
    """取一个收藏夹内的全部资源 ID。"""
    try:
        r = client.get(f'{API}/x/v3/fav/resource/ids',
                       params={'media_id': str(media_id)}, timeout=15)
        r.raise_for_status()
        j = r.json()
    except (requests.RequestException, ValueError):
        return []
    if not isinstance(j, dict) or j.get('code') != 0:
        return []
    return j.get('data') or []


def find_in_existing_folders(client, cred, aid):
    """临时夹恢复不到时，扫描已有收藏夹，找“加不进临时夹但已收藏”的稿件。"""
    info = fetch_resource_info(client, cred, aid)
    if info:
        info['_recover_source'] = '收藏夹'
        return info
    for folder in list_own_folders(client, cred.mid)[:50]:
        if not isinstance(folder, dict) or not folder.get('media_count'):
            continue
        fid = folder.get('id')
        if not fid:
            continue
        ids = fetch_folder_ids(client, fid)
        if not any(str(item.get('id')) == str(aid)
                   for item in ids if isinstance(item, dict)):
            continue
        info = fetch_resource_info(client, cred, aid)
        if not info:
            info = fetch_web_fav_item(client, fid, aid, pages=10)
        if info:
            info['_recover_source'] = '已有收藏夹'
            info['_folder_title'] = folder.get('title')
            return info
    return None


def merge_fav_records(primary, extra):
    """用 Web 收藏夹记录补全 APP 记录缺失的字段（简介、attr、pubtime 等）。"""
    if not isinstance(extra, dict):
        return primary
    merged = dict(primary)
    for key, value in extra.items():
        if value in (None, '', [], {}):
            continue
        if key not in merged or merged[key] in (None, '', [], {}, 0):
            merged[key] = value
    for key in ('cnt_info', 'upper', 'ugc'):
        if isinstance(extra.get(key), dict):
            base = dict(extra[key])
            for k, v in (primary.get(key) or {}).items():
                if v not in (None, '', 0):
                    base[k] = v
            merged[key] = base
    return merged


def fetch_up_card(client, mid):
    """按 UP 主 mid 获取卡片资料（失效稿件没有 view/detail 的 Card 时使用）。"""
    if not mid:
        return None
    try:
        r = client.get(f'{API}/x/web-interface/card', params={'mid': mid}, timeout=15)
        r.raise_for_status()
        j = r.json()
    except (requests.RequestException, ValueError):
        return None
    if not isinstance(j, dict) or j.get('code') != 0:
        return None
    return j.get('data') or None


def fetch_player_info(client, aid, cid):
    """播放器接口：补充字幕（含 AI 字幕）、视频看点、背景音乐等。"""
    if not cid:
        return None
    try:
        r = client.get(f'{API}/x/player/v2', params={'aid': aid, 'cid': cid}, timeout=15)
        r.raise_for_status()
        j = r.json()
    except (requests.RequestException, ValueError):
        return None
    if not isinstance(j, dict) or j.get('code') != 0:
        return None
    return j.get('data') or None


def cover_url(data):
    for key in ('pic', 'cover'):
        url = data.get(key)
        if isinstance(url, str) and url.strip():
            return url.strip()
    return ''


def download_cover(client, aid, url, folder):
    """下载封面并保存为 封面/av{aid}.{扩展名}，返回保存路径。"""
    if url.startswith('//'):
        url = 'https:' + url
    elif url.startswith('http://'):
        url = 'https://' + url[len('http://'):]
    r = client.get(url, timeout=30,
                   headers={'User-Agent': UA_WEB, 'Referer': 'https://www.bilibili.com/'})
    r.raise_for_status()
    suffix = os.path.splitext(url.split('?')[0])[1].lower()
    if suffix not in IMAGE_SUFFIXES:
        content_type = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
        type_map = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp',
                    'image/gif': '.gif', 'image/bmp': '.bmp'}
        suffix = type_map.get(content_type, '.jpg')
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'av{aid}{suffix}'
    path.write_bytes(r.content)
    return path


def ask_download_cover(client, aid, url):
    folder = HERE.parent / COVER_DIR_NAME
    print(f'\n检测到封面：{url}')
    try:
        answer = input(f'是否下载封面到「{folder}」？[y/N]：').strip().lower()
    except EOFError:
        return
    if answer not in ('y', 'yes', '是', '下载'):
        print('已跳过封面下载。')
        return
    try:
        path = download_cover(client, aid, url, folder)
    except (requests.RequestException, OSError) as err:
        print(f'封面下载失败：{err}')
    else:
        print(f'封面已保存：{path}')

















def configure_client(client, cred):
    client.headers.update({'User-Agent': UA_WEB, 'Referer': 'https://www.bilibili.com/',
                           'Accept': 'application/json, text/plain, */*'})
    for k, v in cred.cookies.items():
        if v:
            client.cookies.set(k, v, domain='.bilibili.com')


def create_temp_folder(client, cred):
    time.sleep(random.uniform(0, 0.4))
    title = 'UP主查询_临时_' + time.strftime('%m%d_%H%M%S')
    r = client.post(f'{API}/x/v3/fav/folder/add',
                    data={'title': title, 'intro': '', 'privacy': 1, 'csrf': cred.csrf},
                    timeout=15)
    r.raise_for_status()
    j = r.json()
    if j.get('code') != 0:
        raise RuntimeError(f'创建临时收藏夹失败：{j.get("code")} {j.get("message", "")}')
    fid = (j.get('data') or {}).get('id')
    if not fid:
        raise RuntimeError('创建临时收藏夹成功但未返回 id')
    return str(fid)


def delete_folder(client, cred, folder_id):
    r = client.post(f'{API}/x/v3/fav/folder/del',
                    data={'media_ids': str(folder_id), 'csrf': cred.csrf}, timeout=15)
    r.raise_for_status()
    return r.json()


def add_to_folder(client, cred, aid, folder_id):
    r = client.post(f'{API}/medialist/gateway/coll/resource/deal',
                    data={'rid': str(aid), 'type': '2',
                          'add_media_ids': str(folder_id), 'csrf': cred.csrf},
                    timeout=15)
    r.raise_for_status()
    j = r.json()
    if j.get('code') != 0:
        raise RuntimeError(f'临时收藏失败：{j.get("code")} {j.get("message", "")}')


def remove_from_folder(client, cred, aid, folder_id):
    r = client.post(f'{API}/x/v3/fav/resource/deal',
                    data={'rid': str(aid), 'type': '2',
                          'del_media_ids': str(folder_id), 'csrf': cred.csrf},
                    timeout=15)
    r.raise_for_status()
    return r.json()



FAV_RETRY_TIMES = 10   # 失效稿件正常模式（APP 收藏夹）重试次数
WEB_RETRY_TIMES = 10   # 正常模式全部失败后，Web 模式重试次数


def search_fav_record(client, cred, aid, folder_id, on_retry=None):
    """失效稿件：临时收藏到专用夹 -> APP 接口逐页/多轮查找 -> 立即移除。

    返回 (meta, raw)：meta 为归一化信息，raw 为接口原始记录（可能为 None）。
    实测的坑，必须都处理：
    1) 收藏入库有 1~3 秒延迟，APP 接口偶发返回空页、或 first page 还没有目标；
       专用夹里也可能残留上一条(移除异步生效)，目标被挤到后面的页。
       因此逐页翻找(最多 5 页)，而不是只查第 1 页。
    2) APP 接口偶发整页空返回：同一稿件可能前几次查不到、后面才出现
       （实测 av81604833 第 3 次才返回 UP 主）。因此先让正常模式完整重试
       FAV_RETRY_TIMES 次；全部失败后才开启 WEB_RETRY_TIMES 次 Web 模式查询，
       避免正常模式还没查完就提前跳到 Web 导致恢复来源变成 Web 收藏夹。
    on_retry(attempt, total)：每次失败后回调，用于前端实时显示重试次数。
    """
    add_to_folder(client, cred, aid, folder_id)
    best = None            # 信息最全的一条记录（可能 UP 主当时还为空）
    best_raw = None
    try:
        # 正常模式：APP 收藏夹接口，最多重试 FAV_RETRY_TIMES 次
        for attempt in range(1, FAV_RETRY_TIMES + 1):
            time.sleep(min(6, 2 + (attempt - 1) * 0.25) + random.uniform(0, 0.4))
            found = None
            for pn in range(1, 6):  # 逐页找目标，防它被残留记录挤到后面
                recs, has_more = app_resource_page(client, str(folder_id), pn, timeout=15)
                for rec in recs:
                    m = normalize_app_record(rec, str(folder_id))
                    if m and str(m['aid']) == str(aid):
                        if found is None or meta_score(m) > meta_score(found[0]):
                            found = (m, rec)
                if not has_more or found:
                    break
                time.sleep(0.3)
            if found:
                m, raw = found
                if isinstance(raw, dict):
                    raw.setdefault('_recover_source', 'APP收藏夹')
                if best is None or meta_score(m) > meta_score(best):
                    best, best_raw = m, raw
                # 有标题就说明记录已恢复；UP 主字段最多再等 3 轮，避免 10 轮空转
                if best.get('up_name') or (best.get('title') and attempt >= 3):
                    break
            # 本轮没拿到完整 UP 主：通知前端实时显示重试次数（成功时已 break，不会到这里）
            if on_retry:
                on_retry(attempt, FAV_RETRY_TIMES)

        # 正常模式全部失败：开启 Web 模式查询，最多重试 WEB_RETRY_TIMES 次
        if not best_raw:
            print(f'\n  正常模式 {FAV_RETRY_TIMES} 次均未查到，开启 Web 模式查询 ...', flush=True)
            for attempt in range(1, WEB_RETRY_TIMES + 1):
                web_item = fetch_web_fav_item(client, folder_id, aid)
                if web_item:
                    if isinstance(web_item, dict):
                        web_item['_recover_source'] = 'Web收藏夹'
                    best_raw = web_item
                    best = normalize_app_record(web_item, str(folder_id)) or {'aid': aid}
                    break
                if on_retry:
                    on_retry(attempt, WEB_RETRY_TIMES)
                time.sleep(min(6, 2 + (attempt - 1) * 0.25) + random.uniform(0, 0.4))

        # Web 模式也没找到：最后扫描已有收藏夹
        if not best_raw:
            existing = find_in_existing_folders(client, cred, aid)
            if existing:
                best_raw = existing
                best = normalize_app_record(existing, str(folder_id)) or {'aid': aid}

        # APP 记录缺少简介/attr 时，用 Web 收藏夹列表补全
        if best_raw and isinstance(best_raw, dict) and (
                not _first(best_raw.get('intro'), best_raw.get('desc'))
                or 'attr' not in best_raw):
            for _ in range(3):
                web_item = fetch_web_fav_item(client, folder_id, aid)
                if web_item:
                    best_raw = merge_fav_records(best_raw, web_item)
                    break
                time.sleep(1.2)
    finally:
        try:
            remove_from_folder(client, cred, aid, folder_id)
        except Exception as err:
            print(f'\n[警告] av{aid} 临时收藏后移除失败：{err}；稍后会随专用夹一并删除。')
    return best, best_raw



@contextmanager
def temp_folder(client, cred):
    """上下文管理器：确保专用收藏夹在任何情况下都被删除。"""
    fid = create_temp_folder(client, cred)
    cred.data['query_folder'] = str(fid)
    cred.save()
    print(f'专用收藏夹已创建（ID {fid}），查询结束后自动删除。')
    try:
        yield fid
    finally:
        try:
            delete_folder(client, cred, fid)
            print(f'专用收藏夹已删除（ID {fid}）。')
        except Exception as err:
            print(f'\n[警告] 删除专用收藏夹 {fid} 失败：{err}')
            print('请手动到 B 站删除该收藏夹；下次运行会尝试自动清理。')
            cred.data['query_folder'] = str(fid)   # 保留，供下次清理
        else:
            cred.data.pop('query_folder', None)
        cred.save()


def cleanup_stale_folder(client, cred):
    """清理上次遗留的专用收藏夹（如果有）。"""
    fid = cred.data.get('query_folder')
    if not fid:
        return
    print(f'发现上次遗留的专用收藏夹（ID {fid}），正在清理 ...')
    try:
        delete_folder(client, cred, fid)
        print('已清理。')
        cred.data.pop('query_folder', None)
        cred.save()
    except Exception as err:
        print(f'清理失败：{err}；请手动删除该收藏夹后重试。')
        raise SystemExit(1)














def fetch_public_data(client, aid):
    """公开详情接口，返回 (data, reason)：data 非空表示查到，reason 为查不到的原因。"""
    r = client.get(f'{API}/x/web-interface/view', params={'aid': aid}, timeout=15)
    r.raise_for_status()
    j = r.json()
    if not isinstance(j, dict) or 'code' not in j:
        raise ValueError('详情接口未返回有效数据')
    code = j.get('code')
    if code == 0:
        return (j.get('data') or {}), ''
    message = str(j.get('message') or '').strip()
    detail = f'code={code}' + (f' {message}' if message and message != str(code) else '')
    # 不管是失效、不可见还是其他错误码，都先交给收藏夹恢复通道。
    # 直接按错误码判失败，会漏掉 av1 这类“公开接口报错、但收藏夹仍有记录”的稿件。
    return None, detail


def query_one_video(client, cred, aid):
    """查询单个视频并输出全部信息；查到封面时询问是否下载。"""
    print(f'\n正在查询 av{aid} ...', flush=True)
    try:
        data, reason = fetch_public_data(client, aid)
    except (requests.RequestException, ValueError) as err:
        data, reason = None, f'公开接口异常：{err}'
    source = '公开详情接口'
    if data is None:
        print(f'公开接口查不到（{reason}），尝试临时收藏恢复（需要登录） ...', flush=True)
        if not cred.valid():
            print('尚未登录或登录已失效，无法恢复失效稿件。请先在主菜单扫码登录。')
            return
        with temp_folder(client, cred) as folder_id:
            def on_retry(attempt, total):
                print(f'\r  恢复中：第 {attempt}/{total} 次重试 ...', end='', flush=True)

            meta, record = search_fav_record(client, cred, aid, folder_id, on_retry)
            print()
        if not record:
            card, _ = fetch_public_extras(client, aid)
            owner = (card or {}).get('card') or {}
            if not owner:
                print(f'av{aid} 未能从接口获取到信息（失效稿件可能已被彻底删除）。')
                return
            data = {'owner': owner, 'is_invalid': True,
                    '_recover_source': '公开接口'}
            source = '失效稿件恢复（部分）'
            meta = {'up_name': owner.get('name')}
        else:
            data = record
            source = '失效稿件恢复'
        if not meta or not meta.get('up_name'):
            print('提示：部分字段未恢复（UP 主为空），其余已获取的信息仍会显示。')
    if source == '公开详情接口':
        card, tags = fetch_public_extras(client, aid)
        if not card:
            card = fetch_up_card(client, (data.get('owner') or {}).get('mid'))
        player = fetch_player_info(client, aid, data.get('cid'))
    else:
        cid = (data.get('ugc') or {}).get('first_cid') or data.get('cid')
        card = fetch_up_card(client, (data.get('upper') or {}).get('mid'))
        tags = _record_tags(data)
        if not tags:
            tags = fetch_tags(client, aid, cid)
        if not tags:
            tags = fetch_tags_by_bvid(client, data.get('bvid') or data.get('bv_id'))
        player = fetch_player_info(client, aid, cid)
    stats = data.get('stat') if isinstance(data.get('stat'), dict) and data.get('stat') else None
    if stats is None:
        stats = data.get('cnt_info') if isinstance(data.get('cnt_info'), dict) else None
    if stats is None:
        stats = {}
        data['stat'] = stats
    if not stats.get('reply'):
        count = fetch_reply_count(client, aid)
        if count:
            stats['reply'] = count
    print_video_module(data, tags, player, source, aid)
    print_up_module(data, card)
    url = cover_url(data)
    if url:
        ask_download_cover(client, aid, url)
    else:
        print('\n该视频没有返回封面地址。')


def main_video():
    """单视频查询入口：输入 av 号后输出接口返回的全部信息，并可下载封面。"""
    print('按 av 号查询视频信息：有效稿件查公开详情；失效稿件临时收进专用夹恢复后立即移除。')
    cred = Cred.load()
    with requests.Session() as client:
        configure_client(client, cred)
        cleanup_stale_folder(client, cred)
        while True:
            try:
                text = input('\n请输入视频 av 号（支持 av号 / BV号 / 视频链接，直接回车退出）：')
            except EOFError:
                break
            text = text.strip()
            if not text:
                break
            aid = parse_video_input(text)
            if not aid:
                print('无法识别的视频编号，请输入如 av81604813、81604813、BV1xx411c7mD 或视频链接。')
                continue
            try:
                query_one_video(client, cred, aid)
            except (requests.RequestException, RuntimeError, ValueError, OSError) as err:
                print(f'av{aid} 查询失败：{err}')


if __name__ == '__main__':
    try:
        main_video()
    except KeyboardInterrupt:
        print('\n已取消（专用收藏夹会在退出时自动清理）。')
    except (OSError, ValueError, RuntimeError) as err:
        raise SystemExit(f'操作未完成：{err}')
