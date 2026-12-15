# -*- coding: utf-8 -*-
"""platform/eval/runner.py —— 评测平台入口：跑评测 + 存档 + 回流

    python -m platform.eval.runner            # 全量 60 条
    python -m platform.eval.runner --quick 10 # 冒烟
"""
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def run(args: list[str] | None = None):
    """转调根目录的 run_eval.py（保持单一实现，避免两份逻辑漂移）"""
    args = args if args is not None else sys.argv[1:]
    old_argv, old_cwd = sys.argv[:], Path.cwd()
    try:
        sys.argv = ["run_eval.py"] + args
        import os
        os.chdir(ROOT)
        runpy.run_path(str(ROOT / "run_eval.py"), run_name="__main__")
    finally:
        sys.argv = old_argv
        import os
        os.chdir(old_cwd)


if __name__ == "__main__":
    run()
