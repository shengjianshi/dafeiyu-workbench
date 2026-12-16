# -*- coding: utf-8 -*-
"""引擎选择与批量调度。"""

import os
import traceback
from typing import List, Optional

from . import TOOL_NAME, __version__
from .engine_libreoffice import EngineUnavailable as LibreOfficeUnavailable
from .engine_libreoffice import LibreOfficeEngine
from .engine_visio import EngineUnavailable as VisioUnavailable
from .engine_visio import VisioEngine
from .models import JobResult, RunReport, now_iso


def _failed_job(source: str, output_dir: str, message: str) -> JobResult:
    return JobResult(
        source=os.path.abspath(source),
        output_dir=os.path.abspath(output_dir),
        status="failed",
        engine="none",
        fidelity="none",
        errors=[message],
        started_at=now_iso(),
    )


def run_conversion(sources: List[str], output_dir: str, targets: List[str],
                   engine: str = "auto", soffice_path: Optional[str] = None,
                   overwrite: bool = False, timeout: int = 180) -> RunReport:
    """转换一批文件，返回报告；单个文件失败不抛出，写进报告。"""
    output_dir = os.path.abspath(output_dir)
    os.makedirs(output_dir, exist_ok=True)
    report = RunReport(
        tool=TOOL_NAME, version=__version__,
        requested_targets=list(targets), engine_requested=engine,
    )

    active = None
    try:
        visio_problem = None
        lo_problem = None

        if engine in ("auto", "visio"):
            try:
                active = VisioEngine(temp_parent=output_dir).start()
            except VisioUnavailable as exc:
                visio_problem = str(exc)
                if engine == "visio":
                    report.warnings.append("Visio 原生引擎不可用：%s" % visio_problem)

        if active is None and engine in ("auto", "libreoffice"):
            try:
                active = LibreOfficeEngine(soffice_path=soffice_path, timeout=timeout).start()
                report.engines_used.append(active.engine_id)
                if engine == "auto" and visio_problem:
                    report.warnings.append(
                        "Visio 原生引擎不可用（%s），已切换 LibreOffice 兼容模式：只能导出 PDF，"
                        "且版式需人工复核；DWG/DXF 未生成。" % visio_problem
                    )
            except LibreOfficeUnavailable as exc:
                lo_problem = str(exc)
        elif active is not None:
            report.engines_used.append(active.engine_id)

        if active is None:
            if engine == "visio":
                message = "Visio 原生引擎不可用：%s" % (visio_problem or "未知原因")
            elif engine == "libreoffice":
                message = "LibreOffice 兼容引擎不可用：%s" % (lo_problem or "未找到程序")
            else:
                message = "没有可用的转换引擎。Visio：%s；LibreOffice：%s" % (
                    visio_problem or "不可用", lo_problem or "不可用",
                )
            for source in sources:
                report.jobs.append(_failed_job(source, output_dir, message))
            return report

        for source in sources:
            try:
                job = active.convert_job(
                    source, output_dir, targets,
                    overwrite=overwrite,
                )
            except Exception as exc:
                # 引擎内部本应兜住；这是最后一道保险，绝不让一个文件拖垮整批。
                if os.environ.get("FATFISH_CONVERT_DEBUG"):
                    traceback.print_exc()
                job = _failed_job(
                    source, output_dir,
                    "%s 引擎发生未预期错误：%s" % (active.engine_id, exc),
                )
            report.jobs.append(job)
        return report
    finally:
        if active is not None:
            try:
                active.close()
            except Exception:
                pass
