#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成与 StarRail-MagicData 视觉统一的 StarRail-Toolbox 专属图标（app.ico + app.svg）。

视觉语言对齐 StarRail-MagicData：
  - 深紫夜空圆角方底 (#1c1840) + 紫曜外边框 (#5a4c9c) + 细星穹金内框 (#f2e0a8)
  - 中心标志性星穹四角星 (#ecc86c / #fff2cc)
  - 四象限微内核模块节点（象征平级生态与统一工具箱）
"""
import os
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(ROOT, "web", "assets")

SVG_CONTENT = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">
  <rect x="10" y="10" width="236" height="236" rx="54" fill="#1c1840" stroke="#5a4c9c" stroke-width="12"/>
  <rect x="20" y="20" width="216" height="216" rx="45" fill="none" stroke="#f2e0a8" stroke-width="3"/>
  <!-- 四象限微内核模块节点 -->
  <rect x="46" y="46" width="38" height="38" rx="10" fill="#2c2561" stroke="#8b7bff" stroke-width="3"/>
  <rect x="172" y="46" width="38" height="38" rx="10" fill="#2c2561" stroke="#8b7bff" stroke-width="3"/>
  <rect x="46" y="172" width="38" height="38" rx="10" fill="#2c2561" stroke="#8b7bff" stroke-width="3"/>
  <rect x="172" y="172" width="38" height="38" rx="10" fill="#2c2561" stroke="#f2c97d" stroke-width="3"/>
  <!-- 中心星穹四角星 -->
  <polygon points="128,44 146,110 212,128 146,146 128,212 110,146 44,128 110,110" fill="#ecc86c"/>
  <polygon points="128,82 138,118 174,128 138,138 128,174 118,138 82,128 118,118" fill="#fff2cc"/>
</svg>
"""


def render_icon(size: int = 1024) -> Image.Image:
    """以 4x 超采样绘制高清晰抗锯齿图标。"""
    s = size / 256.0
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 1. 外圈紫曜圆角底框
    d.rounded_rectangle(
        [int(6 * s), int(6 * s), int(250 * s), int(250 * s)],
        radius=int(58 * s),
        fill=(90, 76, 156, 255),
    )
    # 2. 深紫夜空内底
    d.rounded_rectangle(
        [int(16 * s), int(16 * s), int(240 * s), int(240 * s)],
        radius=int(48 * s),
        fill=(28, 24, 64, 255),
    )
    # 3. 细星穹金内框
    d.rounded_rectangle(
        [int(20 * s), int(20 * s), int(236 * s), int(236 * s)],
        radius=int(44 * s),
        outline=(242, 224, 168, 255),
        width=max(2, int(3.2 * s)),
    )

    # 4. 四象限微内核模块节点（右下角点缀星穹金，其余紫曜）
    nodes = [
        (46, 46, (139, 123, 255, 255)),
        (172, 46, (139, 123, 255, 255)),
        (46, 172, (139, 123, 255, 255)),
        (172, 172, (242, 201, 125, 255)),
    ]
    for nx, ny, border_col in nodes:
        d.rounded_rectangle(
            [int(nx * s), int(ny * s), int((nx + 38) * s), int((ny + 38) * s)],
            radius=int(10 * s),
            fill=(44, 37, 97, 255),
            outline=border_col,
            width=max(2, int(3.5 * s)),
        )

    # 5. 中心星穹四角星（外层金黄 + 内层浅金高光）
    outer_star = [
        (128 * s, 44 * s),
        (146 * s, 110 * s),
        (212 * s, 128 * s),
        (146 * s, 146 * s),
        (128 * s, 212 * s),
        (110 * s, 146 * s),
        (44 * s, 128 * s),
        (110 * s, 110 * s),
    ]
    inner_star = [
        (128 * s, 82 * s),
        (138 * s, 118 * s),
        (174 * s, 128 * s),
        (138 * s, 138 * s),
        (128 * s, 174 * s),
        (118 * s, 138 * s),
        (82 * s, 128 * s),
        (118 * s, 118 * s),
    ]
    d.polygon(outer_star, fill=(236, 200, 108, 255))
    d.polygon(inner_star, fill=(255, 242, 204, 255))
    return img


def main():
    os.makedirs(ASSETS_DIR, exist_ok=True)
    svg_path = os.path.join(ASSETS_DIR, "app.svg")
    ico_path = os.path.join(ASSETS_DIR, "app.ico")

    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(SVG_CONTENT)

    master = render_icon(1024)
    sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    master.resize((256, 256), Image.Resampling.LANCZOS).save(ico_path, format="ICO", sizes=sizes)
    print(f"已生成统一风格图标：{ico_path} & {svg_path}")


if __name__ == "__main__":
    main()
