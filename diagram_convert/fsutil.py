# -*- coding: utf-8 -*-
"""小文件工具：自己建临时目录，避开标准库 mkdtemp 在 Windows 权限异常时死循环。"""

import os
import shutil
import stat
import time
import uuid
from typing import Optional


def make_temp_dir(prefix: str, parent: Optional[str] = None) -> str:
    """在 parent 下建一个唯一目录；不指定 parent 时用系统临时目录。

    与 tempfile.mkdtemp 的区别：
    * 父目录权限不对时直接抛 OSError，不循环重试几千次把界面卡死；
    * 不依赖 tempfile.tempdir（PyInstaller 冻结后它可能被缓存成工作目录）。
    """
    parent = os.path.abspath(parent if parent is not None else (os.environ.get("TEMP") or os.getcwd()))
    last_error = None
    for _ in range(20):
        path = os.path.join(parent, prefix + uuid.uuid4().hex[:10])
        try:
            os.mkdir(path)
            return path
        except FileExistsError as exc:
            last_error = exc
            continue
        except OSError as exc:
            raise OSError("无法在 %s 创建临时目录：%s" % (parent, exc))
    raise OSError("无法在 %s 创建唯一临时目录：%s" % (parent, last_error))


def _extended_path(path: str) -> str:
    """Win7 默认 260 字符上限；LibreOffice 的深层配置目录用 \\\\?\\ 前缀才删得动。"""
    absolute = os.path.abspath(path)
    if os.name == "nt" and not absolute.startswith("\\\\?\\"):
        if absolute.startswith("\\\\"):
            return "\\\\?\\UNC\\" + absolute.lstrip("\\")
        # 始终加前缀：根目录可能短，但 LibreOffice 会往下建出 >260 字符的深层项。
        return "\\\\?\\" + absolute
    return absolute


def remove_tree(path: str, attempts: int = 8, delay: float = 0.25) -> bool:
    """删除本工具自己创建的临时目录；处理只读文件和 LibreOffice 退出后的短暂占用。"""
    if not path:
        return True
    target = _extended_path(path)

    def _on_error(func, failed_path, exc_info):
        try:
            os.chmod(failed_path, stat.S_IWRITE)
            func(failed_path)
        except OSError:
            pass

    for attempt in range(attempts):
        if not os.path.exists(target):
            return True
        try:
            shutil.rmtree(target)
        except OSError:
            try:
                shutil.rmtree(target, onerror=_on_error)
            except OSError:
                pass
        if not os.path.exists(target):
            return True
        if attempt + 1 < attempts:
            time.sleep(delay)
    return not os.path.exists(target)
