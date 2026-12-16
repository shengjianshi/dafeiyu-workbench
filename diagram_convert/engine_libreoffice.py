# -*- coding: utf-8 -*-
"""LibreOffice 兼容引擎：没装 Visio 时用无界面模式把 Visio 图导成 PDF。

LibreOffice Draw 能导入 Visio 图，但不能导出 DWG/DXF；所以本引擎只接 PDF。
Win7 SP1 的基线版本是 25.2.7.2（TDF 列出的最后支持版本），不把库塞进主程序。
"""

import locale
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote

from .fsutil import make_temp_dir, remove_tree
from .models import JobResult, now_iso
from .naming import OutputAllocator, pdf_name
from .validator import validate_artifact


class EngineUnavailable(RuntimeError):
    pass


class LibreOfficeError(RuntimeError):
    pass


def _creationflags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def _make_profile_dir(output_dir: str) -> str:
    """建一个独立的 LibreOffice 用户配置目录；优先 %TEMP%，不行就退到输出目录。

    注意：PyInstaller 冻结后 tempfile.tempdir 可能被缓存成工作目录，不能靠它；
    mkdtemp 的 Windows 权限异常分支还可能在 os.access 说谎时死循环，所以用
    fsutil.make_temp_dir 失败即抛错。中文路径用百分号编码的 file URI 实测可用。
    """
    parents = []
    for key in ("TEMP", "TMP"):
        candidate = os.environ.get(key)
        if candidate and os.path.isdir(candidate):
            parents.append(candidate)
    parents.append(output_dir)
    last_error = None
    for parent in parents:
        try:
            made = make_temp_dir("ffvt_lo_profile_", parent)
            _trace("profile dir made in %r -> %r" % (parent, made))
            return made
        except OSError as exc:
            last_error = exc
            _trace("profile parent %r unusable: %r" % (parent, exc))
    raise LibreOfficeError("无法创建 LibreOffice 临时配置目录：%s" % last_error)


def _file_uri_from_windows_path(path: str) -> str:
    """把绝对 Windows 路径转成 file:/// URI，不做 resolve。"""
    forward = path.replace("\\", "/")
    if not forward.startswith("/"):
        forward = "/" + forward
    return "file://" + quote(forward, safe="/:")


def _trace(message: str) -> None:
    """排障用：设置 FATFISH_CONVERT_TRACE=<日志文件> 时记录子进程生命周期。"""
    path = os.environ.get("FATFISH_CONVERT_TRACE")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("%s [%d] %s\n" % (
                time.strftime("%Y-%m-%d %H:%M:%S"), os.getpid(), message,
            ))
    except Exception:
        pass


def _child_environment(temp_dir: Optional[str] = None) -> Dict[str, str]:
    """给 LibreOffice 子进程一个干净环境。

    PyInstaller 冻结后会给自己加 _PYI_* 变量，pywin32 的运行时钩子还会把
    PyInstaller 的 pywin32_system32 塞到 PATH 最前面；把它自己的临时目录
    指到输出任务目录，既隔离又避开冻结进程无权写系统 TEMP 的情况。
    """
    env = dict(os.environ)
    if temp_dir:
        os.makedirs(temp_dir, exist_ok=True)
        env["TEMP"] = temp_dir
        env["TMP"] = temp_dir
        env["TMPDIR"] = temp_dir
    for key in list(env):
        if key.startswith("_PYI_"):
            env.pop(key, None)
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        root = os.path.normcase(os.path.abspath(meipass)).rstrip("\\/") + os.sep
        parts = env.get("PATH", "").split(os.pathsep)
        kept = []
        for part in parts:
            if not part:
                continue
            normalized = os.path.normcase(os.path.abspath(part))
            if normalized.startswith(root) or normalized + os.sep == root:
                continue
            kept.append(part)
        env["PATH"] = os.pathsep.join(kept)
    # 这些是给 Python 子进程用的；对自带运行时的 LibreOffice 没好处，去掉更干净。
    for key in ("PYTHONHOME", "PYTHONPATH", "PYTHONIOENCODING", "PYTHONUTF8",
                "PYTHONLEGACYWINDOWSSTDIO"):
        env.pop(key, None)
    return env


def _decode(data: bytes) -> str:
    if not data:
        return ""
    encodings = ["utf-8", locale.getpreferredencoding(False) or "utf-8", "mbcs"]
    seen = set()
    for enc in encodings:
        if enc.lower() in seen:
            continue
        seen.add(enc.lower())
        try:
            return data.decode(enc)
        except Exception:
            continue
    return data.decode("utf-8", errors="replace")


def _snippet(data: bytes, limit: int = 400) -> str:
    text = " ".join(_decode(data).split())
    if len(text) > limit:
        text = text[:limit] + "…"
    return text


def _kill_process_tree(pid: int) -> None:
    """只杀本引擎启动的 LibreOffice 进程树；按 PID 定点，不用 taskkill /IM。"""
    if os.name != "nt":
        return
    taskkill = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")
    try:
        subprocess.run(
            [taskkill, "/F", "/T", "/PID", str(int(pid))],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=_creationflags(), timeout=15,
        )
    except Exception:
        pass


def _run_console(cmd: List[str], timeout: int,
                 env: Optional[Dict[str, str]] = None) -> Tuple[int, bytes, bytes]:
    """跑有超时控制的子进程；超时只杀自己的进程树。"""
    _trace("Popen: %r" % (cmd,))
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_creationflags(),
        env=env,
    )
    _trace("Popen started pid=%s timeout=%s" % (proc.pid, timeout))
    try:
        out, err = proc.communicate(timeout=timeout)
        _trace("communicate done rc=%s out=%d err=%d" % (proc.returncode, len(out or b""), len(err or b"")))
        if out:
            _trace("child stdout: %s" % _decode(out))
        if err:
            _trace("child stderr: %s" % _decode(err))
    except subprocess.TimeoutExpired:
        _trace("TIMEOUT pid=%s; taskkill /T /F" % proc.pid)
        _kill_process_tree(proc.pid)
        _trace("taskkill returned")
        try:
            proc.communicate(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        _trace("after timeout cleanup")
        raise LibreOfficeError("LibreOffice 转换超时（超过 %d 秒），已结束本工具的 LibreOffice 子进程" % timeout)
    return int(proc.returncode), out or b"", err or b""


class LibreOfficeEngine:
    engine_id = "libreoffice-compatible"
    fidelity = "compatible"

    def __init__(self, soffice_path: Optional[str] = None, timeout: int = 180):
        self.soffice = ""
        self.version = ""
        self.timeout = max(10, int(timeout))
        self._explicit = soffice_path

    @classmethod
    def find_soffice(cls, explicit: Optional[str] = None) -> Optional[str]:
        def usable(path: Optional[str]) -> bool:
            return bool(path) and os.path.isfile(path)

        if explicit:
            return os.path.abspath(explicit) if usable(explicit) else None

        seen = set()

        def pick(path: Optional[str]) -> Optional[str]:
            if not usable(path):
                return None
            absolute = os.path.abspath(path)
            key = os.path.normcase(absolute)
            if key in seen:
                return None
            seen.add(key)
            return absolute

        env_path = os.environ.get("FATFISH_SOFFICE")
        hit = pick(env_path)
        if hit:
            return hit
        for name in ("soffice.com", "soffice.exe"):
            hit = pick(shutil.which(name))
            if hit:
                return hit
        roots = []
        for env_name in ("ProgramFiles", "ProgramFiles(x86)"):
            root = os.environ.get(env_name)
            if root:
                roots.append(os.path.join(root, "LibreOffice", "program"))
        local = os.environ.get("LOCALAPPDATA")
        if local:
            roots.append(os.path.join(local, "Programs", "LibreOffice", "program"))
        for root in roots:
            for name in ("soffice.com", "soffice.exe"):
                hit = pick(os.path.join(root, name))
                if hit:
                    return hit
        return None

    def start(self) -> "LibreOfficeEngine":
        if self._explicit and not os.path.isfile(self._explicit):
            raise EngineUnavailable("指定的 LibreOffice 程序不存在：%s" % self._explicit)
        self.soffice = self.find_soffice(self._explicit) or ""
        if not self.soffice:
            raise EngineUnavailable(
                "没有找到 LibreOffice（soffice.com / soffice.exe）。"
                "Win7 请安装 25.2.7.2，或用 --soffice 指定程序路径。"
            )
        try:
            _trace("version probe: %s" % self.soffice)
            rc, out, err = _run_console(
                [self.soffice, "--headless", "--nologo", "--version"], 30,
                env=_child_environment(),
            )
            _trace("version probe returned rc=%s out=%r err=%r" % (rc, out[:200], err[:300]))
        except Exception as exc:
            raise EngineUnavailable("LibreOffice 无法启动：%s" % exc)
        text = _decode(out) + "\n" + _decode(err)
        match = re.search(r"LibreOffice\s+([^\s]+)", text)
        if rc != 0 or not match:
            raise EngineUnavailable(
                "LibreOffice 自检失败（退出码 %s）：%s" % (rc, " ".join(text.split())[:300])
            )
        self.version = match.group(1)
        return self

    def close(self) -> None:
        pass

    def __enter__(self) -> "LibreOfficeEngine":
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
        try:
            Path(output_dir).mkdir(parents=True, exist_ok=True)
            allocator = OutputAllocator(Path(output_dir), overwrite=overwrite)
            unsupported = [t for t in targets if t != "pdf"]
            if unsupported:
                job.errors.append(
                    "LibreOffice 兼容引擎只能导出 PDF；未生成 %s（DWG/DXF 需要 Visio 原生引擎）"
                    % "、".join(t.upper() for t in unsupported)
                )

            if "pdf" in targets:
                work_root = None
                profile_dir = None
                try:
                    work_root = make_temp_dir(".ffvt_lo_", str(output_dir))
                    profile_dir = _make_profile_dir(str(output_dir))
                    profile_uri = _file_uri_from_windows_path(profile_dir)
                    out_dir = Path(work_root).resolve()
                    src = Path(source).resolve()
                    cmd = [
                        self.soffice,
                        "--headless", "--nologo", "--nodefault", "--nolockcheck",
                        "--norestore", "--nofirststartwizard",
                        "-env:UserInstallation=" + profile_uri,
                        "--convert-to", "pdf:draw_pdf_Export",
                        "--outdir", str(out_dir),
                        str(src),
                    ]
                    _trace("convert: source=%s out_dir=%s profile=%s" % (src, out_dir, profile_dir))
                    child_temp = make_temp_dir("lo_temp_", work_root)
                    rc, out, err = _run_console(cmd, self.timeout, env=_child_environment(child_temp))
                    _trace("convert returned rc=%s out=%r err=%r" % (rc, out[:300], err[:300]))
                    expected = out_dir / (src.stem + ".pdf")
                    produced = expected
                    if not produced.is_file():
                        pdfs = [p for p in out_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"]
                        if len(pdfs) == 1:
                            produced = pdfs[0]
                    if not produced.is_file():
                        detail = _snippet(out + b"\n" + err) or "无输出"
                        raise LibreOfficeError(
                            "LibreOffice 没有生成 PDF（退出码 %d）：%s" % (rc, detail)
                        )
                    size = validate_artifact(str(produced), "pdf")
                    final = allocator.allocate(pdf_name(source))
                    os.replace(str(produced), str(final))
                    from .models import Artifact
                    job.artifacts.append(Artifact(
                        target="pdf", path=str(final), size_bytes=int(size),
                    ))
                    if rc != 0:
                        job.warnings.append(
                            "LibreOffice 返回了退出码 %d，但 PDF 已生成并通过文件头校验；请核对版式。"
                            % rc
                        )
                    job.warnings.append(
                        "这是 LibreOffice 兼容模式导出的 PDF：版式、字体、连接线与 Visio 原文"
                        "可能存在差异，请逐页对照源文件复核。"
                    )
                except Exception as exc:
                    if os.environ.get("FATFISH_CONVERT_DEBUG"):
                        import traceback
                        traceback.print_exc()
                    job.errors.append("PDF 兼容导出失败：%s" % exc)
                finally:
                    _trace("cleanup work_root=%s profile=%s" % (work_root, profile_dir))
                    ok_work = remove_tree(work_root) if work_root else True
                    ok_profile = remove_tree(profile_dir) if profile_dir else True
                    _trace("cleanup done work=%s profile=%s" % (ok_work, ok_profile))
                    if profile_dir and not ok_profile:
                        job.warnings.append(
                            "LibreOffice 临时配置目录未能完全清理，可手动删除：%s" % profile_dir
                        )
        except Exception as exc:
            job.errors.append("输出目录或转换准备失败：%s" % exc)
        finally:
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
