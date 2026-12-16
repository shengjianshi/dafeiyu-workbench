# -*- coding: utf-8 -*-
"""调度层测试：用假引擎模拟“没有 Visio / 没有 LibreOffice”的分支，不碰真 COM。"""

import os

from diagram_convert import converter
from diagram_convert.engine_libreoffice import EngineUnavailable as LoUnavailable
from diagram_convert.engine_visio import EngineUnavailable as VisioUnavailable
from diagram_convert.models import Artifact, JobResult


class _FailingVisio:
    def __init__(self, temp_parent=None):
        pass

    def start(self):
        raise VisioUnavailable("模拟：本机没有 Visio")

    def close(self):
        pass


class _FakeLo:
    engine_id = "libreoffice-compatible"
    fidelity = "compatible"
    instances = []

    def __init__(self, soffice_path=None, timeout=180):
        self.version = "25.2.7.2"
        self.closed = False
        _FakeLo.instances.append(self)

    def start(self):
        return self

    def convert_job(self, source, output_dir, targets, overwrite=False):
        job = JobResult(
            source=os.path.abspath(source), output_dir=os.path.abspath(output_dir),
            engine=self.engine_id, engine_version=self.version, fidelity=self.fidelity,
        )
        if "pdf" in targets:
            out = os.path.join(output_dir, "x.pdf")
            with open(out, "wb") as handle:
                handle.write(b"%PDF-1.4\n")
            job.artifacts.append(Artifact("pdf", out, size_bytes=9))
        unsupported = [t for t in targets if t != "pdf"]
        if unsupported:
            job.errors.append("LibreOffice 兼容引擎只能导出 PDF；未生成 %s" % "、".join(unsupported).upper())
        if job.errors and job.artifacts:
            job.status = "partial"
        elif job.errors:
            job.status = "failed"
        elif job.artifacts:
            job.status = "success"
        return job

    def close(self):
        self.closed = True


def _unavailable_lo(*args, **kwargs):
    raise LoUnavailable("模拟：本机没有 LibreOffice")


def test_auto_falls_back_to_libreoffice_pdf_and_reports_partial(monkeypatch, tmp_path):
    _FakeLo.instances = []
    monkeypatch.setattr(converter, "VisioEngine", _FailingVisio)
    monkeypatch.setattr(converter, "LibreOfficeEngine", _FakeLo)
    report = converter.run_conversion(
        [str(tmp_path / "图.vsdx")], str(tmp_path / "out"), ["pdf", "dwg"],
        engine="auto",
    )
    assert report.status == "partial"
    assert report.engines_used == ["libreoffice-compatible"]
    assert any("LibreOffice 兼容模式" in w for w in report.warnings)
    job = report.jobs[0]
    assert job.engine == "libreoffice-compatible" and job.fidelity == "compatible"
    assert job.artifacts and job.artifacts[0].target == "pdf"
    assert any("DWG" in e for e in job.errors)
    assert _FakeLo.instances[0].closed is True


def test_auto_without_any_engine_fails_all_jobs(monkeypatch, tmp_path):
    monkeypatch.setattr(converter, "VisioEngine", _FailingVisio)
    monkeypatch.setattr(converter, "LibreOfficeEngine", _unavailable_lo)
    report = converter.run_conversion(
        [str(tmp_path / "a.vsdx"), str(tmp_path / "b.vsdx")],
        str(tmp_path / "out"), ["pdf"], engine="auto",
    )
    assert report.status == "failed"
    assert report.engines_used == []
    assert len(report.jobs) == 2
    assert all("没有可用的转换引擎" in j.errors[0] for j in report.jobs)
    assert all(j.artifacts == [] for j in report.jobs)


def test_forced_visio_missing_does_not_fall_back(monkeypatch, tmp_path):
    monkeypatch.setattr(converter, "VisioEngine", _FailingVisio)
    report = converter.run_conversion(
        [str(tmp_path / "a.vsdx")], str(tmp_path / "out"), ["pdf"], engine="visio",
    )
    assert report.status == "failed"
    assert report.engines_used == []
    assert "Visio 原生引擎不可用" in report.jobs[0].errors[0]


def test_engine_exception_is_contained_per_job(monkeypatch, tmp_path):
    class _Exploding(_FakeLo):
        calls = 0

        def convert_job(self, source, output_dir, targets, overwrite=False):
            _Exploding.calls += 1
            if _Exploding.calls == 1:
                raise RuntimeError("模拟第一个文件炸了")
            return super().convert_job(source, output_dir, targets, overwrite)

    monkeypatch.setattr(converter, "VisioEngine", _FailingVisio)
    monkeypatch.setattr(converter, "LibreOfficeEngine", _Exploding)
    report = converter.run_conversion(
        [str(tmp_path / "a.vsdx"), str(tmp_path / "b.vsdx")],
        str(tmp_path / "out"), ["pdf"], engine="libreoffice",
    )
    assert len(report.jobs) == 2
    assert report.jobs[0].status == "failed"
    assert "未预期错误" in report.jobs[0].errors[0]
    assert report.jobs[1].status == "success"
    assert report.status == "partial"
