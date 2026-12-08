"""双击运行：B 站视频查询工具。"""
from pathlib import Path
import runpy
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
PROGRAM = ROOT / '程序文件'
SESSION = PROGRAM / 'bili_session.json'


def run(*args):
    """在程序文件目录下执行一条命令，返回退出码。"""
    return subprocess.run([sys.executable, *args], cwd=PROGRAM).returncode


def have_login():
    """凭证文件存在且 SESSDATA/access_key 有效时返回 True。"""
    return run('-c', 'from bili_batch_fav import Cred; import sys; '
                     'sys.exit(0 if Cred.load().valid() else 1)') == 0


def do_login():
    """扫码登录，返回是否登录成功。"""
    print('\n现在打开扫码登录：请用手机 B 站 App 扫码，并在手机上点「确认登录」。')
    try:
        rc = run('bili_batch_fav.py', 'login')
        if rc:
            print(f'\n登录程序退出码 {rc}。')
    except KeyboardInterrupt:
        print('\n已取消登录。')
    ok = have_login()
    if ok:
        print('登录成功，凭证已保存。')
    else:
        print('登录未完成，可稍后重试。')
    return ok


def install_deps():
    """确保查询所需依赖可用。"""
    if run('-c', 'import requests, qrcode, PIL') == 0:
        return True
    print('缺少查询组件，正在安装……', flush=True)
    if run('-m', 'pip', 'install', 'requests', 'qrcode', 'pillow'):
        print('安装失败，请检查上方提示和网络后重试。')
        return False
    return True


def main():
    sys.path.insert(0, str(PROGRAM))
    print('B 站视频查询工具')
    while True:
        print('\n[1] 查询视频信息（输入 av 号，直接回车开始）')
        print('[2] 扫码登录 / 重新登录')
        print('[3] 恢复出厂设置')
        print('[0] 退出')
        choice = input('请选择：').strip()
        if choice == '0':
            return
        if choice == '':
            choice = '1'
        if choice not in ('1', '2', '3'):
            print('请输入 1、2、3 或 0。')
            continue

        if choice == '3':
            try:
                runpy.run_path(str(PROGRAM / 'factory_reset.py'), run_name='__main__')
            except SystemExit as err:
                if err.code:
                    print(f'操作未完成：{err.code}')
            continue

        if not install_deps():
            continue
        if choice == '2':
            do_login()
            continue
        # 查询前确保已登录：失效视频必须临时收藏才能恢复信息。
        if not have_login():
            print('\n尚未登录或登录已失效，需要先扫码登录。')
            if not do_login():
                print('登录未完成，已返回主菜单。')
                continue
        try:
            import up_wizard
            up_wizard.main_video()
        except SystemExit as err:
            if err.code:
                print(f'操作未完成：{err.code}')


if __name__ == '__main__':
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        pass
    except Exception:
        import traceback
        traceback.print_exc()
        input('启动失败，请保留上方错误信息。按回车退出。')
