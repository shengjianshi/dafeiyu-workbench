# -*- coding: utf-8 -*-
"""把 RunReport 写成中文文本和 JSON；文本用 UTF-8 BOM，Win7 记事本也能认。"""

import json
import os
from pathlib import Path
from typing import Optional, Tuple

from .models import (
    ENGINE_LABELS, STATUS_LABELS, TARGET_LABELS, JobResult, RunReport,
)

REPORT_TEXT_NAME = "转换报告.txt"
REPORT_JSON_NAME = "转换报告.json"


def _human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024.0 or unit == "GB":
            if unit == "B":
                return "%d B" % int(value)
            return "%.1f %s" % (value, unit)
        value /= 1024.0
    return "%d B" % size


def format_report_text(report: RunReport) -> str:
    lines = []
    lines.append("大肥鱼转图工具 %s  -  转换报告" % report.version)
    lines.append("生成时间：%s" % report.generated_at)
    lines.append("请求格式：%s" % "、".join(TARGET_LABELS[x] for x in report.requested_targets))
    lines.append("总状态：%s" % STATUS_LABELS.get(report.status, report.status))
    if report.engines_used:
        used = "、".join(ENGINE_LABELS.get(x, x) for x in report.engines_used)
        lines.append("实际引擎：%s" % used)
    for warning in report.warnings:
        lines.append("提示：%s" % warning)
    lines.append("")

    for index, job in enumerate(report.jobs, 1):
        lines.append("[%s] %s  (%d/%d)" % (
            STATUS_LABELS.get(job.status, job.status),
            os.path.basename(job.source), index, len(report.jobs),
        ))
        lines.append("    源文件：%s" % job.source)
        engine_name = ENGINE_LABELS.get(job.engine, job.engine)
        version = (" " + job.engine_version) if job.engine_version else ""
        lines.append("    引擎：%s%s" % (engine_name, version))
        if job.engine == "libreoffice-compatible":
            lines.append("    保真度：兼容模式（非 Visio 原生排版，请逐页核对）")
        elif job.engine == "visio-native":
            lines.append("    保真度：Visio 原生导出（DWG/DXF 仍需在 CAD 中复核可编辑性）")
        if job.pages_total is not None:
            lines.append("    页数：%d" % job.pages_total)
        lines.append("    输出目录：%s" % job.output_dir)
        if job.artifacts:
            lines.append("    已生成：")
            for art in job.artifacts:
                where = ""
                if art.page_number is not None:
                    where = "  第 %d 页" % art.page_number
                    if art.page_name:
                        where += "：%s" % art.page_name
                lines.append("      [OK] %-4s %s  (%s)%s" % (
                    TARGET_LABELS.get(art.target, art.target),
                    os.path.basename(art.path),
                    _human_size(art.size_bytes),
                    where,
                ))
        if job.errors:
            lines.append("    错误：")
            for message in job.errors:
                lines.append("      - %s" % message)
        if job.warnings:
            lines.append("    提醒：")
            for message in job.warnings:
                lines.append("      - %s" % message)
        lines.append("    耗时：%.1f 秒" % (job.duration_ms / 1000.0))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_reports(report: RunReport, output_dir: Path) -> Tuple[Path, Path]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    text_path = output_dir / REPORT_TEXT_NAME
    json_path = output_dir / REPORT_JSON_NAME
    text = format_report_text(report)
    payload = json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n"
    # 原子替换，避免半截报告。UTF-8 BOM 给记事本；JSON 保持标准 UTF-8。
    tmp_text = output_dir / (REPORT_TEXT_NAME + ".tmp")
    tmp_json = output_dir / (REPORT_JSON_NAME + ".tmp")
    with open(tmp_text, "w", encoding="utf-8-sig", newline="\n") as handle:
        handle.write(text)
    with open(tmp_json, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(payload)
    os.replace(str(tmp_text), str(text_path))
    os.replace(str(tmp_json), str(json_path))
    return text_path, json_path


def make_failed_job(source: str, output_dir: str, message: str,
                    engine: str = "none") -> JobResult:
    from .models import now_iso
    return JobResult(
        source=source,
        output_dir=output_dir,
        status="failed",
        engine=engine,
        engine_version="",
        fidelity="none",
        errors=[message],
        started_at=now_iso(),
    )
