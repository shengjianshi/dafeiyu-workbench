# -*- coding: utf-8 -*-
"""产物最小校验：只防“命令说成功但文件是空壳”，不冒充 CAD 语义验收。"""

import os


class ArtifactError(ValueError):
    pass


def validate_artifact(path: str, target: str) -> int:
    """检查存在、非空、文件头像对应格式；返回字节数。"""
    target = target.lower()
    if not os.path.isfile(path):
        raise ArtifactError("没有生成文件：%s" % path)
    size = os.path.getsize(path)
    if size <= 0:
        raise ArtifactError("生成的是空文件：%s" % path)
    with open(path, "rb") as handle:
        head = handle.read(1024)
    if target == "pdf":
        if b"%PDF-" not in head:
            raise ArtifactError("文件头不是 PDF：%s" % path)
    elif target == "dwg":
        if not head.startswith(b"AC10"):
            raise ArtifactError("文件头不是 DWG（应以 AC10xx 开头）：%s" % path)
    elif target == "dxf":
        binary_dxf = head.startswith(b"AutoCAD Binary DXF")
        text_dxf = head.lstrip().startswith(b"0") and b"SECTION" in head
        if not (binary_dxf or text_dxf):
            raise ArtifactError("文件头不是 DXF：%s" % path)
    else:
        raise ArtifactError("未知目标格式：%s" % target)
    return size
