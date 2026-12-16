# -*- coding: utf-8 -*-
"""大肥鱼转图工具：纯逻辑单元测试；可在 Python 3.8 / 3.12 下运行。"""

import json
import os
from pathlib import Path

import pytest

from diagram_convert import TOOL_NAME, __version__
from diagram_convert.cli import InputError, collect_inputs
from diagram_convert.models import (
    Artifact, JobResult, RunReport, now_iso, parse_targets,
)
from diagram_convert.naming import (
    OutputAllocator, page_name, pdf_name, safe_stem, sanitize_part,
)
from diagram_convert.reporting import (
    REPORT_JSON_NAME, REPORT_TEXT_NAME, format_report_text, write_reports,
)
from diagram_convert.validator import ArtifactError, validate_artifact
from diagram_convert.fsutil import make_temp_dir, remove_tree
from diagram_convert.engine_libreoffice import _child_environment


def test_parse_targets_normalizes_order_and_commas():
    assert parse_targets("dxf, PDF，dwg,dxf") == ["pdf", "dwg", "dxf"]
    assert parse_targets("all") == ["pdf", "dwg", "dxf"]
    assert parse_targets("dwg, dwg") == ["dwg"]
    for bad in ("", "  ", "doc,pdf", "png"):
        with pytest.raises(ValueError):
            parse_targets(bad)


def test_sanitize_part_makes_safe_windows_fragments():
    assert sanitize_part('  a<b>c:d"e/f\\g|h?i*j  ') == "a_b_c_d_e_f_g_h_i_j"
    assert sanitize_part("一次接线图") == "一次接线图"
    assert sanitize_part("name... ") == "name"
    assert sanitize_part("a\x00b\nc\td") == "a_b_c_d"
    assert sanitize_part("x" * 100, max_len=24) == "x" * 24


def test_safe_stem_and_reserved_names():
    assert safe_stem("CON") == "_CON"
    assert safe_stem("nul") == "_nul"  # Windows 设备名不分大小写
    assert safe_stem("///") == "未命名"
    assert safe_stem("...") == "未命名"


def test_artifact_names_include_page_number_and_clean_title():
    src = r"D:\图纸\测试接线图.vsdx"
    assert pdf_name(src) == "测试接线图.pdf"
    assert page_name(src, 1, "一次接线图", "dwg") == "测试接线图_p01_一次接线图.dwg"
    assert page_name(src, 12, '页/名:含*非法?字符"', "dxf") == "测试接线图_p12_页_名_含_非法_字符.dxf"
    assert page_name(src, 2, "///", "dwg") == "测试接线图_p02.dwg"


def test_output_allocator_keeps_existing_files_and_avoids_in_run_collision(tmp_path):
    (tmp_path / "图.pdf").write_bytes(b"old")
    alloc = OutputAllocator(tmp_path, overwrite=False)
    assert alloc.allocate("图.pdf").name == "图_2.pdf"
    assert alloc.allocate("图.pdf").name == "图_3.pdf"
    assert (tmp_path / "图.pdf").read_bytes() == b"old"

    alloc2 = OutputAllocator(tmp_path, overwrite=True)
    assert alloc2.allocate("图.pdf").name == "图.pdf"
    assert alloc2.allocate("图.pdf").name == "图_2.pdf"  # 同一次运行内仍不互撞


def test_output_allocator_warns_when_win7_path_would_be_too_long(tmp_path):
    long_name = "长" * 120 + ".dwg"
    alloc = OutputAllocator(tmp_path, overwrite=False)
    # tmp_path 本身较长时直接超限；若没有，就再用文件名补足。
    candidate = tmp_path / long_name
    if len(str(candidate)) <= 255:
        alloc2 = OutputAllocator(Path(str(tmp_path) + os.sep + "子目录" * 20), overwrite=False)
        with pytest.raises(ValueError):
            alloc2.allocate(long_name)
    else:
        with pytest.raises(ValueError):
            alloc.allocate(long_name)


def test_validator_accepts_magic_bytes_and_rejects_shells(tmp_path):
    files = {
        "a.pdf": (b"%PDF-1.7\nhello", "pdf"),
        "a.dwg": (b"AC1027\x00\x00", "dwg"),
        "a.dxf": (b"  0\r\nSECTION\r\n", "dxf"),
        "bin.dxf": (b"AutoCAD Binary DXF\r\n", "dxf"),
    }
    for name, (data, target) in files.items():
        path = tmp_path / name
        path.write_bytes(data)
        assert validate_artifact(str(path), target) == len(data)

    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"<html>not a pdf</html>")
    for name, target in (("bad.pdf", "pdf"), ("a.pdf", "dwg"), ("a.dwg", "pdf")):
        with pytest.raises(ArtifactError):
            validate_artifact(str(tmp_path / name), target)
    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    with pytest.raises(ArtifactError):
        validate_artifact(str(empty), "pdf")
    with pytest.raises(ArtifactError):
        validate_artifact(str(tmp_path / "missing.pdf"), "pdf")
    with pytest.raises(ArtifactError):
        validate_artifact(str(tmp_path / "a.pdf"), "step")


def test_collect_inputs_filters_and_recurses(tmp_path):
    (tmp_path / "b.vsd").write_bytes(b"x")
    (tmp_path / "a.vsdx").write_bytes(b"x")
    (tmp_path / "~$a.vsdx").write_bytes(b"x")
    (tmp_path / "note.txt").write_text("x", encoding="utf-8")
    sub = tmp_path / "子目录"
    sub.mkdir()
    (sub / "c.vsdm").write_bytes(b"x")
    out = tmp_path / "转换结果"
    out.mkdir()
    (out / "ignore.vsdx").write_bytes(b"x")

    top = collect_inputs([str(tmp_path)])
    assert [Path(p).name for p in top] == ["a.vsdx", "b.vsd"]
    deep = collect_inputs([str(tmp_path)], recursive=True)
    assert [Path(p).name for p in deep] == ["a.vsdx", "b.vsd", "c.vsdm"]
    # 显式传文件 + 文件夹时去重
    both = collect_inputs([str(tmp_path / "a.vsdx"), str(tmp_path)])
    assert [Path(p).name for p in both] == ["a.vsdx", "b.vsd"]
    with pytest.raises(InputError):
        collect_inputs([str(tmp_path / "note.txt")])
    with pytest.raises(InputError):
        collect_inputs([str(tmp_path / "missing.vsdx")])


def _sample_job(status="success", engine="visio-native"):
    job = JobResult(
        source=r"D:\图纸\测试接线图.vsdx", output_dir=r"D:\图纸\转换结果",
        status=status, engine=engine, engine_version="16.0",
        fidelity="native" if engine == "visio-native" else "compatible",
        pages_total=2, started_at=now_iso(), duration_ms=1234,
    )
    if status in ("success", "partial"):
        job.artifacts.append(Artifact(
            target="pdf", path=r"D:\图纸\转换结果\测试接线图.pdf", size_bytes=38932,
        ))
        if engine == "visio-native":
            job.artifacts.append(Artifact(
                target="dwg", path=r"D:\图纸\转换结果\测试接线图_p01_一次接线图.dwg",
                page_number=1, page_name="一次接线图", size_bytes=24015,
            ))
    if status == "partial":
        job.errors.append("DXF 第 1 页导出失败：模拟错误")
    return job


def test_report_status_aggregation_and_text():
    ok = RunReport(TOOL_NAME, __version__, ["pdf", "dwg", "dxf"], engines_used=["visio-native"])
    ok.jobs.append(_sample_job("success"))
    assert ok.status == "success"
    assert ok.counts() == {"success": 1, "partial": 0, "failed": 0}
    text = format_report_text(ok)
    for needle in ("Visio 原生导出", "测试接线图_p01_一次接线图.dwg", "[OK] PDF", "第 1 页"):
        assert needle in text

    partial = RunReport(TOOL_NAME, __version__, ["pdf", "dwg"])
    partial.jobs.append(_sample_job("partial", engine="libreoffice-compatible"))
    assert partial.status == "partial"
    compat_text = format_report_text(partial)
    assert "兼容模式" in compat_text and "模拟错误" in compat_text

    failed = RunReport(TOOL_NAME, __version__, ["pdf"])
    failed.jobs.append(JobResult(source="x", output_dir="y", errors=["没引擎"]))
    assert failed.status == "failed"
    assert "失败" in format_report_text(failed)
    assert RunReport(TOOL_NAME, __version__, ["pdf"]).status == "failed"


def test_make_temp_dir_unique_and_remove_tree(tmp_path):
    one = make_temp_dir("ffvt_test_", str(tmp_path))
    two = make_temp_dir("ffvt_test_", str(tmp_path))
    assert one != two and os.path.isdir(one) and os.path.isdir(two)
    target = Path(one)
    (target / "只读.txt").write_text("x", encoding="utf-8")
    os.chmod(str(target / "只读.txt"), 0o444)
    assert remove_tree(one) is True and not os.path.exists(one)
    assert remove_tree(two) is True
    assert remove_tree(str(tmp_path / "never_existed")) is True


def test_child_environment_is_clean_and_gets_private_temp(monkeypatch, tmp_path):
    monkeypatch.setenv("_PYI_ARCHIVE_FILE", "x")
    monkeypatch.setenv("_PYI_PARENT_PROCESS_LEVEL", "1")
    monkeypatch.setenv("PYTHONUTF8", "1")
    monkeypatch.setenv("PYTHONHOME", "x")
    priv = tmp_path / "子目录" / "temp"
    env = _child_environment(str(priv))
    assert os.path.isdir(str(priv))
    assert env["TEMP"] == str(priv) and env["TMP"] == str(priv) and env["TMPDIR"] == str(priv)
    assert not any(k.startswith("_PYI_") for k in env)
    assert "PYTHONUTF8" not in env and "PYTHONHOME" not in env


def test_write_reports_is_utf8_and_json_roundtrips(tmp_path):
    report = RunReport(
        TOOL_NAME, __version__, ["pdf", "dwg"],
        engine_requested="auto", engines_used=["visio-native"],
        warnings=["测试提醒"],
    )
    report.jobs.append(_sample_job("success"))
    text_path, json_path = write_reports(report, tmp_path)
    assert text_path.name == REPORT_TEXT_NAME and json_path.name == REPORT_JSON_NAME
    assert text_path.read_bytes().startswith(b"\xef\xbb\xbf")  # Win7 记事本认 BOM
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["status"] == "success"
    assert data["tool"] == "FatFishVisioTool"
    assert data["jobs"][0]["artifacts"][1]["page_name"] == "一次接线图"
    assert data["warnings"] == ["测试提醒"]
    # 固定文件名重复写应覆盖，不能留下 .tmp
    write_reports(report, tmp_path)
    assert not list(tmp_path.glob("*.tmp"))
