# -*- coding: utf-8 -*-
"""新分件包自动装配流水线。
用法：python tools/assemble_parts.py <新分件目录> [--out 输出目录]

做四件事：
1. 校验：画布尺寸、透明底、白边比例、缺件清单
2. 自动算 bounds（从 alpha 通道），生成 layer_order.json
3. 复制成 pet_parts 目录结构
4. 打印缺失层（拿不到的用旧件占位）
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OLD_PACK = ROOT / "assets" / "pet_parts"

MOUTH_LIKE = ("_mouth",)
EYE_LIKE = ("_ball", "_iris", "_hl", "_lash", "_eyeL", "_eyeR")


def classify(name: str) -> str:
    if name.endswith(MOUTH_LIKE) or name.endswith(EYE_LIKE):
        return "02_表情部件"
    return "01_身体部件"


def inspect(path: Path) -> dict:
    im = Image.open(path)
    a = np.asarray(im.convert("RGBA"))
    al = a[:, :, 3]
    ys, xs = np.where(al > 10)
    if len(ys) == 0:
        return {"ok": False, "reason": "全透明"}
    bounds = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    edge = (al > 10) & (al < 235)
    e = a[edge][:, :3].astype(int) if edge.sum() else np.zeros((0, 3))
    white = int((e.min(axis=1) > 235).sum()) if len(e) else 0
    return {
        "ok": True,
        "size": im.size,
        "bounds": bounds,
        "white_fringe": white,
        "transparent_pct": round(100 * float((al < 10).mean()), 1),
    }


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    src = Path(sys.argv[1])
    if not src.is_dir():
        raise SystemExit(f"目录不存在：{src}")
    out = Path(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[2] == "--out" else ROOT / "_assembled_parts"
    if out.exists():
        shutil.rmtree(out)
    (out / "01_身体部件").mkdir(parents=True)
    (out / "02_表情部件").mkdir(parents=True)

    base_cfg = json.loads((OLD_PACK / "layer_order.json").read_text(encoding="utf-8"))
    layers: dict[str, dict] = {}
    problems = []

    for p in sorted(src.rglob("*.png")):
        name = p.stem
        info = inspect(p)
        if not info["ok"]:
            problems.append((name, info["reason"]))
            continue
        sub = classify(name)
        shutil.copyfile(p, out / sub / f"{name}.png")
        layers[name] = {
            "file": f"{sub}/{name}.png",
            "bounds": info["bounds"],
        }
        flag = ""
        if info["white_fringe"] > 200:
            flag += f" ⚠白边{info['white_fringe']}"
        if info["size"][0] != info["size"][1]:
            flag += f" ⚠非正方形{info['size']}"
        print(f"{name:22s} {str(info['size']):12s} bounds={info['bounds']} "
              f"透明{info['transparent_pct']:>5.1f}%{flag}")

    # 缺件：用旧件占位（缩放到同画布）
    missing = [k for k in base_cfg["layers"] if k not in layers]
    new_canvas = max(v["size"][0] for v in (inspect(p) for p in src.rglob("*.png")) if v["ok"])
    for name in missing:
        old = base_cfg["layers"][name]
        src_old = OLD_PACK / old["file"]
        sub = classify(name)
        im = Image.open(src_old).convert("RGBA")
        if new_canvas != 1024:
            s = new_canvas / 1024
            im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
            b = [int(round(v * s)) for v in old["bounds"]]
        else:
            b = list(old["bounds"])
        im.save(out / sub / f"{name}.png")
        layers[name] = {"file": f"{sub}/{name}.png", "bounds": b, "placeholder": True}

    cfg = dict(base_cfg)
    cfg["canvas"]["width"] = new_canvas
    cfg["canvas"]["height"] = new_canvas
    cfg["layers"] = layers
    (out / "layer_order.json").write_text(
        json.dumps(cfg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )

    print()
    print(f"画布：{new_canvas}×{new_canvas}")
    print(f"新件：{len(layers) - len(missing)}  占位：{len(missing)}  异常：{len(problems)}")
    if missing:
        print("占位（缺失）:", ", ".join(missing))
    if problems:
        print("异常:", problems)
    print("输出:", out)


if __name__ == "__main__":
    main()
