"""只重置本工具生成的本地数据，不访问网络。"""
from pathlib import Path


GENERATED = (
    'bili_session.json', 'bili_login_qr.png',
    # 兼容清理旧版本批量功能留下的文件
    'fav_progress.json', 'fav_result.csv', 'fav_success.txt', 'fav_failed.txt',
    'fav_verified.txt', 'fav_missing.txt', 'recovered_meta.json', 'recovered_meta.csv',
    'up_stats.txt', 'up_matched.txt', 'up_matched.csv', 'recover_missing.txt',
    '检测进度.json',
)


def reset(root):
    files = [root / '已查询AV号.txt', root / '无法判断.txt']
    for folder in (root, root / '程序文件'):
        if folder.is_dir() and not folder.is_symlink():
            files.extend(folder / name for name in GENERATED)
    for path in files:
        if path.is_file() or path.is_symlink():
            path.unlink()


if __name__ == '__main__':
    print('将删除本地登录信息、登录二维码及旧版本运行缓存。')
    print('保留程序与已下载的封面；不会更改 B 站账号或线上收藏夹。请先关闭其他运行中的任务。')
    if input('此操作不可撤销。输入「确认重置」继续，直接回车取消：').strip() == '确认重置':
        try:
            reset(Path(__file__).resolve().parent.parent)
            print('已恢复出厂设置，下次查询需要重新登录。')
        except OSError as err:
            raise SystemExit(f'重置未完成：{err}')
    else:
        print('已取消，未删除数据。')
