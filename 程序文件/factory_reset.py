"""只重置本工具生成的本地数据，不访问网络。"""
from pathlib import Path
import stat


GENERATED = ('检测进度.json', 'bili_session.json', 'bili_login_qr.png', 'fav_progress.json',
             'fav_result.csv', 'fav_success.txt', 'fav_failed.txt', 'fav_verified.txt',
             'fav_missing.txt', 'recovered_meta.json', 'recovered_meta.csv',
             'up_stats.txt', 'up_matched.txt', 'up_matched.csv', 'recover_missing.txt')


def plain_dir(path):
    return (path.is_dir() and not path.is_symlink() and not
            getattr(path.lstat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def reset(root):
    files = [root / '已查询AV号.txt', root / '无法判断.txt']
    for folder in (root, root / '程序文件'):
        if plain_dir(folder):
            files.extend(folder / name for name in GENERATED)
    batches = []
    for folder in (root, root / '查询结果'):
        if plain_dir(folder):
            batches.extend(p for p in folder.glob('查找结果-*') if plain_dir(p))
    for batch in batches:
        files.extend(batch / name for name in ('命中.txt', '未确定.txt', '未能查询.txt'))
    for path in files:
        if path.is_file() or path.is_symlink():
            path.unlink()
    for batch in batches:
        if not any(batch.iterdir()):
            batch.rmdir()


if __name__ == '__main__':
    print('将删除本地登录信息、二维码、查询缓存及收藏工具生成的进度和结果。')
    print('保留输入名单与程序；不会更改 B 站账号或线上收藏夹。请先关闭其他运行中的任务。')
    if input('此操作不可撤销。输入「确认重置」继续，直接回车取消：').strip() == '确认重置':
        try:
            reset(Path(__file__).resolve().parent.parent)
            print('已恢复出厂设置，下次查询需要重新登录。')
        except OSError as err:
            raise SystemExit(f'重置未完成：{err}')
    else:
        print('已取消，未删除数据。')
