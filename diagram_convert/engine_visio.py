# -*- coding: utf-8 -*-
"""Visio 原生引擎：只通过 Visio 自己的 COM 导出接口工作。

已验证要点（Visio Pro 2024 16.0，Windows）：
* 打开只读文档必须保留可见的文档窗口（Application.Visible=False 可以），
  不能用 visOpenHidden，否则 Page.Export 会报“标识您正导出的文件类型”。
* PDF 用 Document.ExportAsFixedFormat(1, path, 1, 0)，一次导出全部页。
* DWG/DXF 用 Page.Export(path) 逐页导出；Document.SaveAs 到 DWG 不是公开的
  程序化路径，本工具不用。
* 源文件只读打开；所有产物先写临时目录，校验通过后再搬到最终文件名。
"""

import gc
import os
import time
import traceback
from pathlib import Path
from typing import List, Optional

from .fsutil import make_temp_dir, remove_tree
from .models import JobResult, now_iso
from .naming import OutputAllocator, page_name, pdf_name
from .validator import validate_artifact

# Visio SaveArgs 枚举（见 Microsoft Visio VisOpenSaveArgs 文档）
VIS_OPEN_RO = 2
VIS_OPEN_MACROS_DISABLED = 128
VIS_OPEN_DONT_LIST = 8
# VisFixedFormatTypes / VisDocExIntent / VisPrintOutRange
VIS_FIXED_FORMAT_PDF = 1
VIS_DOC_EX_INTENT_PRINT = 1
VIS_PRINT_ALL = 0
# 对话框统一应答（不弹窗）；专用实例里设置，不影响用户自己的 Visio。
VIS_ALERT_RESPONSE_NO = 7


class EngineUnavailable(RuntimeError):
    """本机没有可用的 Visio，或 COM 自动化起不来。"""


def describe_exception(exc: BaseException) -> str:
    text = " ".join(str(exc).split())
    if not text:
        text = exc.__class__.__name__
    if len(text) > 600:
        text = text[:600] + "…"
    return text


class VisioEngine:
    engine_id = "visio-native"
    fidelity = "native"

    def __init__(self, temp_parent: Optional[str] = None):
        self.version = ""
        self._temp_parent = temp_parent
        self._private_temp = None
        self._pythoncom = None
        self._app = None
        self._raw = None
        self._com_initialized = False

    def start(self) -> "VisioEngine":
        try:
            import pythoncom
            import win32com.client.dynamic as dynamic
        except Exception as exc:  # pragma: no cover - 取决于运行环境
            raise EngineUnavailable("缺少 pywin32（%s）" % describe_exception(exc))
        self._pythoncom = pythoncom
        env_backup = None
        try:
            pythoncom.CoInitialize()
            self._com_initialized = True
            # 老格式 .vsd 在打开时 Visio 会用到 TEMP。给本次专用实例一个任务内的
            # 可写临时目录；冻结版/受限账户下系统 TEMP 不一定可写，.vsd 会报“访问被拒绝”。
            if self._temp_parent:
                try:
                    self._private_temp = make_temp_dir(".ffvt_v_", self._temp_parent)
                    env_backup = {key: os.environ.get(key) for key in ("TEMP", "TMP")}
                    os.environ["TEMP"] = self._private_temp
                    os.environ["TMP"] = self._private_temp
                except OSError:
                    self._private_temp = None
                    env_backup = None
            # 显式 CoCreateInstance，每次新开一个专用 Visio 实例（不复用用户的窗口）。
            raw = pythoncom.CoCreateInstance(
                "Visio.Application", None, pythoncom.CLSCTX_SERVER, pythoncom.IID_IDispatch
            )
            self._raw = raw
            self._app = dynamic.Dispatch(raw)
            self._app.Visible = False
            try:
                self._app.AlertResponse = VIS_ALERT_RESPONSE_NO
            except Exception:
                pass
            self.version = str(self._app.Version)
            return self
        except Exception as exc:
            self.close()
            raise EngineUnavailable("无法启动 Visio COM 自动化：%s" % describe_exception(exc))
        finally:
            # 子进程已有自己的环境副本；恢复本进程的 TEMP/TMP，别污染调用方。
            if env_backup is not None:
                for key, value in env_backup.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value

    def close(self) -> None:
        app = self._app
        raw = self._raw
        self._app = None
        self._raw = None
        if app is not None:
            try:
                app.Quit()
            except Exception:
                pass
        # 先放掉所有 COM 引用再 CoUninitialize；否则 Visio 已断开时 pywin32
        # 可能在 CoUninitialize 里抛 RPC_E_DISCONNECTED（0x80010108）。
        del app
        del raw
        gc.collect()
        if self._com_initialized and self._pythoncom is not None:
            try:
                self._pythoncom.CoUninitialize()
            except Exception:
                pass
            self._com_initialized = False
        if self._private_temp:
            remove_tree(self._private_temp)
            self._private_temp = None

    def __enter__(self) -> "VisioEngine":
        return self.start()

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def convert_job(self, source: str, output_dir: str, targets: List[str],
                    overwrite: bool = False) -> JobResult:
        started = time.time()
        job = JobResult(
            source=os.path.abspath(source),
            output_dir=os.path.abspath(output_dir),
            engine=self.engine_id,
            engine_version=self.version,
            fidelity=self.fidelity,
            started_at=now_iso(),
        )
        if self._app is None:
            job.errors.append("Visio 引擎尚未启动")
            job.duration_ms = int((time.time() - started) * 1000)
            return job
        doc = None
        work_root = None
        try:
            Path(output_dir).mkdir(parents=True, exist_ok=True)
            allocator = OutputAllocator(Path(output_dir), overwrite=overwrite)
            work_root = make_temp_dir(".ffvt_", str(output_dir))
            flags = VIS_OPEN_RO | VIS_OPEN_MACROS_DISABLED | VIS_OPEN_DONT_LIST
            doc = self._app.Documents.OpenEx(str(Path(source).resolve()), flags)
            pages_total = int(doc.Pages.Count)
            job.pages_total = pages_total
            if pages_total <= 0:
                raise RuntimeError("Visio 文档里没有页面")

            if "pdf" in targets:
                tmp_pdf = os.path.join(work_root, "export.pdf")
                try:
                    doc.ExportAsFixedFormat(
                        VIS_FIXED_FORMAT_PDF, tmp_pdf,
                        VIS_DOC_EX_INTENT_PRINT, VIS_PRINT_ALL,
                    )
                    size = validate_artifact(tmp_pdf, "pdf")
                    final = allocator.allocate(pdf_name(source))
                    os.replace(tmp_pdf, str(final))
                    job.artifacts.append(_artifact("pdf", final, size))
                except Exception as exc:
                    job.errors.append("PDF 导出失败：%s" % describe_exception(exc))

            for page_no in range(1, pages_total + 1):
                page = doc.Pages.Item(page_no)
                try:
                    title = str(page.Name)
                except Exception:
                    title = ""
                for target in ("dwg", "dxf"):
                    if target not in targets:
                        continue
                    tmp_file = os.path.join(work_root, "page_%03d.%s" % (page_no, target))
                    try:
                        page.Export(tmp_file)
                        size = validate_artifact(tmp_file, target)
                        final = allocator.allocate(page_name(source, page_no, title, target))
                        os.replace(tmp_file, str(final))
                        job.artifacts.append(
                            _artifact(target, final, size, page_no, title or None)
                        )
                    except Exception as exc:
                        job.errors.append("%s 第 %d 页导出失败：%s" % (
                            target.upper(), page_no, describe_exception(exc),
                        ))

            if job.artifacts:
                job.warnings.append(
                    "Visio 导出的是交换文件：建议在 CAD 中打开，核对文字、图块、图层和标注是否满足要求。"
                )
        except Exception as exc:
            job.errors.append("打开或转换失败：%s" % describe_exception(exc))
            if os.environ.get("FATFISH_CONVERT_DEBUG"):
                traceback.print_exc()
        finally:
            if doc is not None:
                # 只读打开的文档不需要保存；先标记 Saved 再关闭，避免退出提示。
                try:
                    doc.Saved = True
                except Exception:
                    pass
                try:
                    doc.Close()
                except Exception:
                    pass
                doc = None
            if work_root:
                remove_tree(work_root)
            job.duration_ms = int((time.time() - started) * 1000)
            if job.errors and job.artifacts:
                job.status = "partial"
            elif job.errors:
                job.status = "failed"
            elif job.artifacts:
                job.status = "success"
            else:
                job.status = "failed"
                if not job.errors:
                    job.errors.append("没有生成任何文件")
        return job


def _artifact(target: str, path: Path, size: int,
              page_number: Optional[int] = None,
              title: Optional[str] = None):
    from .models import Artifact
    return Artifact(
        target=target, path=str(path), page_number=page_number,
        page_name=title, size_bytes=int(size),
    )
