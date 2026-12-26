# -*- coding: utf-8 -*-
"""后端一键本地校验：pycodestyle（app / tests / scripts）→ pytest 全量。

用法（在 backend/ 目录下，使用项目虚拟环境的 python）：
    python scripts/verify.py
    python scripts/verify.py --no-tests     # 只跑风格检查

与 CI 的门禁保持同一套命令；失败时返回非零退出码。
"""
import argparse
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


def _run(title: str, args: list[str]) -> int:
    print(f"\n▶ {title}: {' '.join(args)}")
    return subprocess.call([sys.executable, *args], cwd=str(BASE))


def main() -> int:
    parser = argparse.ArgumentParser(description="CodeMentor 后端校验")
    parser.add_argument("--no-tests", action="store_true", help="跳过 pytest")
    args = parser.parse_args()

    code = _run("pycodestyle", ["-m", "pycodestyle", "app", "tests", "scripts"])
    if code == 0 and not args.no_tests:
        code = _run("pytest", ["-m", "pytest", "tests", "-q"])
    if code == 0:
        print("\n✅ 后端校验通过")
    else:
        print("\n❌ 后端校验失败")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
