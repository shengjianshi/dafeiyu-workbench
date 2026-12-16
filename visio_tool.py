# -*- coding: utf-8 -*-
"""大肥鱼转图工具（命令行入口，PyInstaller 用这个文件做入口）。"""

import sys

from diagram_convert.cli import main

if __name__ == "__main__":
    sys.exit(main())
