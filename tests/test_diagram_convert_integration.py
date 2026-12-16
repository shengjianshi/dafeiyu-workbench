# -*- coding: utf-8 -*-
"""需要本机装对应软件的集成测试；默认跳过，设置环境变量后运行。

Visio（Windows + 已激活的 Visio 专业版/标准版 + pywin32）：
  set FATFISH_TEST_VISIO=1
  python -m pytest tests/test_diagram_convert_integration.py -q

LibreOffice（指定 soffice.com）：
  set FATFISH_TEST_LO=1
  set FATFISH_SOFFICE=C:\\Program Files\\LibreOffice\\program\\soffice.com
  python -m pytest tests/test_diagram_convert_integration.py -q
"""

import hashlib
import os
from pathlib import Path

import pytest

from diagram_convert.converter import run_conversion
from diagram_convert.reporting import write_reports
from diagram_convert.validator import validate_artifact

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "visio" / "测试接线图.vsdx"
LEGACY_FIXTURE = FIXTURE.parent / "测试接线图_旧格式.vsd"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_fixture_exists():
    assert FIXTURE.is_file() and FIXTURE.stat().st_size > 0
    assert LEGACY_FIXTURE.is_file() and LEGACY_FIXTURE.stat().st_size > 0


@pytest.mark.skipif(not os.environ.get("FATFISH_TEST_VISIO"), reason="需要设置 FATFISH_TEST_VISIO=1 才跑真 Visio")
def test_real_visio_two_pages_pdf_dwg_dxf(tmp_path):
    assert FIXTURE.is_file(), "缺少两页测试稿"
    out = tmp_path / "转换结果"
    before = _sha(FIXTURE)
    report = run_conversion(
        [str(FIXTURE)], str(out), ["pdf", "dwg", "dxf"], engine="visio",
    )
    text_path, json_path = write_reports(report, out)
    assert report.status == "success", text_path.read_text(encoding="utf-8-sig")
    assert report.engines_used == ["visio-native"]
    assert len(report.jobs) == 1
    job = report.jobs[0]
    assert job.status == "success" and job.pages_total == 2
    assert job.errors == []
    assert _sha(FIXTURE) == before, "源文件被改动了"
    targets = [a.target for a in job.artifacts]
    assert targets == ["pdf", "dwg", "dxf", "dwg", "dxf"]
    for art in job.artifacts:
        validate_artifact(art.path, art.target)
    dwgs = [a for a in job.artifacts if a.target == "dwg"]
    assert [a.page_number for a in dwgs] == [1, 2]
    assert dwgs[0].page_name == "一次接线图" and dwgs[1].page_name == "二次回路图"
    assert os.path.isfile(str(out / "测试接线图.pdf"))
    assert text_path.is_file() and json_path.is_file()


@pytest.mark.skipif(not os.environ.get("FATFISH_TEST_LO"), reason="需要设置 FATFISH_TEST_LO=1 才跑真 LibreOffice")
def test_real_libreoffice_fallback_pdf_only(tmp_path):
    assert FIXTURE.is_file(), "缺少两页测试稿"
    soffice = os.environ.get("FATFISH_SOFFICE") or None
    out = tmp_path / "兼容输出"
    report = run_conversion(
        [str(FIXTURE)], str(out), ["pdf", "dwg"], engine="libreoffice",
        soffice_path=soffice, timeout=180,
    )
    text = report.jobs[0].errors if report.jobs else []
    assert report.jobs, "没有产生任务报告"
    job = report.jobs[0]
    assert job.engine == "libreoffice-compatible"
    assert job.fidelity == "compatible"
    assert job.errors, "请求了 DWG，应该明确报告不支持"
    assert any("DWG" in e for e in job.errors)
    assert report.status == "partial", (text, job.errors)
    pdfs = [a for a in job.artifacts if a.target == "pdf"]
    assert len(pdfs) == 1
    validate_artifact(pdfs[0].path, "pdf")
    assert not [a for a in job.artifacts if a.target != "pdf"]
    assert any("兼容" in w for w in job.warnings)


@pytest.mark.skipif(not os.environ.get("FATFISH_TEST_VISIO"), reason="需要设置 FATFISH_TEST_VISIO=1 才跑真 Visio")
def test_real_visio_legacy_vsd(tmp_path):
    out = tmp_path / "旧格式输出"
    report = run_conversion(
        [str(LEGACY_FIXTURE)], str(out), ["pdf"], engine="visio",
    )
    assert report.status == "success", report.jobs[0].errors
    job = report.jobs[0]
    assert job.pages_total == 2
    validate_artifact(job.artifacts[0].path, "pdf")
