# -*- coding: utf-8 -*-
"""输出文件名：清洗页名、避开重名和 Win7 的 260 字符路径限制。"""

import os
import re
from pathlib import Path
from typing import Optional

_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
}
# Win7 没有默认开启长路径；留一点余量给临时名与空终止符。
MAX_PATH_CHARS = 255


def sanitize_part(text: str, max_len: int = 32) -> str:
    """把任意页名变成 Windows 可用的文件名片段（保留中文）。"""
    if text is None:
        return ""
    cleaned = _INVALID_CHARS.sub("_", str(text))
    cleaned = re.sub(r"\s+", " ", cleaned).strip().rstrip(". ")
    # 文件名中的连续下划线没有信息量，压成一个。
    cleaned = re.sub(r"_+", "_", cleaned).strip(" ._")
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip(" ._")
    return cleaned


def safe_stem(text: str, max_len: int = 60) -> str:
    cleaned = sanitize_part(text, max_len=max_len)
    if not cleaned:
        cleaned = "未命名"
    if cleaned.upper() in _RESERVED:
        cleaned = "_" + cleaned
    return cleaned


def pdf_name(source: str) -> str:
    return safe_stem(Path(source).stem) + ".pdf"


def page_name(source: str, page_number: int, page_title: str, ext: str) -> str:
    """例：接线图_p01_一次接线图.dwg；页名清洗后为空就只留页号。"""
    stem = safe_stem(Path(source).stem)
    title = sanitize_part(page_title, max_len=24)
    if title:
        return "%s_p%02d_%s.%s" % (stem, int(page_number), title, ext.lstrip(".").lower())
    return "%s_p%02d.%s" % (stem, int(page_number), ext.lstrip(".").lower())


def check_path_length(path: Path) -> None:
    absolute = os.path.abspath(str(path))
    if len(absolute) > MAX_PATH_CHARS:
        raise ValueError(
            "输出路径过长（%d 字符，Win7 上限约 260）：%s；"
            "请把输出目录换到更短的路径，例如 D:\\转图输出" % (len(absolute), absolute)
        )


class OutputAllocator:
    """在输出目录里分配不冲突的名字。

    overwrite=False：已有同名文件（或本次已分配）时依次加 _2、_3……
    overwrite=True ：允许覆盖已有文件，但本次任务内部仍不会互相撞名。
    """

    def __init__(self, output_dir: Path, overwrite: bool = False):
        self.output_dir = Path(output_dir)
        self.overwrite = bool(overwrite)
        self._used = set()  # type: set

    def _key(self, path: Path) -> str:
        return os.path.normcase(os.path.abspath(str(path)))

    def allocate(self, filename: str) -> Path:
        base_name = Path(filename).name
        stem, ext = os.path.splitext(base_name)
        seq = 1
        while True:
            candidate_name = base_name if seq == 1 else "%s_%d%s" % (stem, seq, ext)
            candidate = self.output_dir / candidate_name
            key = self._key(candidate)
            if key not in self._used and (self.overwrite or not candidate.exists()):
                check_path_length(candidate)
                self._used.add(key)
                return candidate
            seq += 1
            if seq > 9999:
                raise ValueError("输出目录里同名文件太多，无法分配文件名：%s" % base_name)


def same_path(a: Optional[str], b: Optional[str]) -> bool:
    if not a or not b:
        return False
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))
