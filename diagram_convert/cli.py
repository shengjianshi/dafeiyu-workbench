# -*- coding: utf-8 -*-
"""命令行入口：大肥鱼转图工具（Win7 口径）。"""

import argparse
import os
import sys
from pathlib import Path
from typing import List, Optional, Sequence

from . import TOOL_NAME, __version__
from .converter import run_conversion
from .models import TARGET_LABELS, parse_targets
from .reporting import format_report_text, write_reports

SUPPORTED_INPUTS = (".vsdx", ".vsdm", ".vsd", ".vdx")
DEFAULT_OUTPUT_DIRNAME = "转换结果"
EXIT_BY_STATUS = {"success": 0, "partial": 2, "failed": 1}


class InputError(ValueError):
    pass


def _is_input(path: str) -> bool:
    name = os.path.basename(path)
    return (
        not name.startswith("~$")
        and os.path.splitext(name)[1].lower() in SUPPORTED_INPUTS
    )


def collect_inputs(paths: Sequence[str], recursive: bool = False) -> List[str]:
    """把文件/文件夹参数展开成待转的 Visio 文件列表（去重、排序、绝对路径）。"""
    files = []
    seen = set()

    def add(path: str) -> None:
        absolute = os.path.abspath(path)
        key = os.path.normcase(absolute)
        if key not in seen:
            seen.add(key)
            files.append(absolute)

    for raw in paths:
        path = os.path.abspath(os.path.expanduser(raw))
        if not os.path.exists(path):
            raise InputError("输入不存在：%s" % raw)
        if os.path.isfile(path):
            if not _is_input(path):
                raise InputError(
                    "不支持的输入格式：%s；支持 %s" % (raw, " ".join(SUPPORTED_INPUTS))
                )
            add(path)
        elif os.path.isdir(path):
            found = []
            if recursive:
                for root, dirs, names in os.walk(path):
                    dirs[:] = sorted(
                        d for d in dirs if not d.startswith(".") and d != DEFAULT_OUTPUT_DIRNAME
                    )
                    for name in sorted(names):
                        full = os.path.join(root, name)
                        if os.path.isfile(full) and _is_input(full):
                            found.append(full)
            else:
                for name in sorted(os.listdir(path)):
                    full = os.path.join(path, name)
                    if os.path.isfile(full) and _is_input(full):
                        found.append(full)
            if not found:
                raise InputError(
                    "文件夹里没有找到支持的 Visio 图：%s（用 -r 可递归子文件夹）" % raw
                )
            for item in found:
                add(item)
        else:
            raise InputError("输入既不是文件也不是文件夹：%s" % raw)
    return files


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=TOOL_NAME,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=(
            "大肥鱼转图工具 %s\n"
            "装了 Visio：原生导出 PDF + DWG + DXF；\n"
            "没装 Visio 但装了 LibreOffice：兼容导出 PDF（DWG/DXF 会明确报不可用）。" % __version__
        ),
        epilog=(
            "示例：\n"
            "  FatFishVisioTool.exe 图纸.vsdx\n"
            "  FatFishVisioTool.exe 图纸.vsdx -o D:\\转图输出 --to pdf,dwg\n"
            "  FatFishVisioTool.exe D:\\图纸文件夹 -r -o D:\\转图输出\n"
            "  FatFishVisioTool.exe 图纸.vsdx --engine libreoffice --to pdf\n"
            "\n"
            "输出目录默认是“第一个输入所在目录\\转换结果”。\n"
            "默认不覆盖已有文件（新文件自动加 _2、_3……）；加 --overwrite 才覆盖。\n"
            "退出码：0 全部成功；2 部分成功；1 失败。"
        ),
    )
    parser.add_argument("inputs", nargs="+", help="Visio 文件（.vsdx/.vsdm/.vsd/.vdx）或文件夹")
    parser.add_argument("-o", "--out", help="输出目录；默认是 <第一个输入所在目录>\\转换结果")
    parser.add_argument(
        "-t", "--to", default="pdf,dwg,dxf",
        help="输出格式，逗号分隔：pdf,dwg,dxf（默认全部）",
    )
    parser.add_argument(
        "--engine", choices=("auto", "visio", "libreoffice"), default="auto",
        help="auto=有 Visio 用原生，否则 LibreOffice 兜底；也可强制指定引擎",
    )
    parser.add_argument("--soffice", help="soffice.com 的路径（找不到 LibreOffice 时可手动指定）")
    parser.add_argument(
        "--overwrite", action="store_true",
        help="允许覆盖已有输出；默认改名为 _2、_3…",
    )
    parser.add_argument("-r", "--recursive", action="store_true", help="递归处理文件夹里的子文件夹")
    parser.add_argument(
        "--timeout", type=int, default=180,
        help="LibreOffice 单文件转换超时秒数（默认 180）",
    )
    parser.add_argument("--version", action="version", version="%s %s" % (TOOL_NAME, __version__))
    return parser


def _print_safe(text: str, stream=None) -> None:
    stream = stream or sys.stdout
    try:
        print(text, file=stream)
    except UnicodeEncodeError:
        # Win7 的 cp936 控制台个别符号编不出来时退化成替换字符，不让报告打印拖垮转换。
        enc = getattr(stream, "encoding", None) or "utf-8"
        print(text.encode(enc, errors="replace").decode(enc, errors="replace"), file=stream)


def main(argv: Optional[Sequence[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass
    # 可选排障：设置了 FATFISH_CONVERT_TRACE 时，每 10 秒把当前堆栈写到 *.stack。
    if os.environ.get("FATFISH_CONVERT_TRACE"):
        try:
            import faulthandler
            _stack_file = open(os.environ["FATFISH_CONVERT_TRACE"] + ".stack", "a", encoding="utf-8")
            faulthandler.dump_traceback_later(10, repeat=True, file=_stack_file)
        except Exception:
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        targets = parse_targets(args.to)
    except ValueError as exc:
        parser.error(str(exc))
    try:
        inputs = collect_inputs(args.inputs, recursive=args.recursive)
    except InputError as exc:
        _print_safe("错误：%s" % exc, sys.stderr)
        return 1

    output_dir = args.out or os.path.join(os.path.dirname(inputs[0]), DEFAULT_OUTPUT_DIRNAME)
    try:
        report = run_conversion(
            inputs, output_dir, targets,
            engine=args.engine, soffice_path=args.soffice,
            overwrite=args.overwrite, timeout=args.timeout,
        )
    except KeyboardInterrupt:
        _print_safe("已中断。", sys.stderr)
        return 130
    except Exception as exc:
        if os.environ.get("FATFISH_CONVERT_DEBUG"):
            import traceback
            traceback.print_exc()
        _print_safe("错误：无法开始转换：%s" % exc, sys.stderr)
        return 1

    try:
        text_path, json_path = write_reports(report, output_dir)
    except Exception as exc:
        _print_safe("错误：转换流程结束，但报告写不进输出目录：%s" % exc, sys.stderr)
        _print_safe(format_report_text(report), sys.stderr)
        return 1
    _print_safe(format_report_text(report))
    _print_safe("报告已保存：\n  %s\n  %s" % (text_path, json_path))
    return EXIT_BY_STATUS.get(report.status, 1)
