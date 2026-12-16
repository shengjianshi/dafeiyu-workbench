# -*- coding: utf-8 -*-
"""转换结果的数据模型；保持 Python 3.8 可运行。"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

TARGETS = ("pdf", "dwg", "dxf")
TARGET_LABELS = {"pdf": "PDF", "dwg": "DWG", "dxf": "DXF"}
STATUS_LABELS = {
    "success": "成功",
    "partial": "部分成功",
    "failed": "失败",
}
ENGINE_LABELS = {
    "visio-native": "Visio 原生导出",
    "libreoffice-compatible": "LibreOffice 兼容模式",
    "none": "未找到可用引擎",
}


def now_iso() -> str:
    """带本地时区偏移的 ISO 时间，便于单位和家里机器对照日志。"""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def parse_targets(text: str) -> List[str]:
    """解析 ``pdf,dwg,dxf``；去重并保持固定顺序。"""
    if text is None:
        raise ValueError("没有指定输出格式")
    # 中文逗号也认，省得主人切换输入法被坑。
    raw = text.replace("，", ",").split(",")
    wanted = set()
    for item in raw:
        name = item.strip().lower()
        if not name:
            continue
        if name == "all":
            wanted.update(TARGETS)
        elif name in TARGETS:
            wanted.add(name)
        else:
            raise ValueError(
                "不支持的输出格式 %r；可选：pdf,dwg,dxf（或 all）" % item.strip()
            )
    if not wanted:
        raise ValueError("没有指定输出格式；可选：pdf,dwg,dxf（或 all）")
    return [name for name in TARGETS if name in wanted]


@dataclass
class Artifact:
    target: str
    path: str
    page_number: Optional[int] = None
    page_name: Optional[str] = None
    size_bytes: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "target": self.target,
            "path": self.path,
            "page_number": self.page_number,
            "page_name": self.page_name,
            "size_bytes": self.size_bytes,
        }


@dataclass
class JobResult:
    source: str
    output_dir: str
    status: str = "failed"
    engine: str = "none"
    engine_version: str = ""
    fidelity: str = "none"
    pages_total: Optional[int] = None
    artifacts: List[Artifact] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    started_at: str = ""
    duration_ms: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "output_dir": self.output_dir,
            "status": self.status,
            "engine": self.engine,
            "engine_version": self.engine_version,
            "fidelity": self.fidelity,
            "pages_total": self.pages_total,
            "artifacts": [item.to_dict() for item in self.artifacts],
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "started_at": self.started_at,
            "duration_ms": self.duration_ms,
        }


@dataclass
class RunReport:
    tool: str
    version: str
    requested_targets: List[str]
    engine_requested: str = "auto"
    generated_at: str = field(default_factory=now_iso)
    engines_used: List[str] = field(default_factory=list)
    jobs: List[JobResult] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        if not self.jobs:
            return "failed"
        if all(job.status == "success" for job in self.jobs):
            return "success"
        if any(job.artifacts for job in self.jobs):
            return "partial"
        return "failed"

    def counts(self) -> Dict[str, int]:
        result = {"success": 0, "partial": 0, "failed": 0}
        for job in self.jobs:
            if job.status in result:
                result[job.status] += 1
        return result

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tool": self.tool,
            "version": self.version,
            "generated_at": self.generated_at,
            "status": self.status,
            "requested_targets": list(self.requested_targets),
            "engine_requested": self.engine_requested,
            "engines_used": list(self.engines_used),
            "counts": self.counts(),
            "warnings": list(self.warnings),
            "jobs": [job.to_dict() for job in self.jobs],
        }
