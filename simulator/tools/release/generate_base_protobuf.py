"""按客户端共享的 RM27 定义生成 Python 消息，或只比较版本库中的生成结果。"""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

GENERATOR_VERSION = "libprotoc 29.3"


def _require_generator(protoc: str) -> None:
    result = subprocess.run([protoc, "--version"], check=True, capture_output=True, text=True)
    version = result.stdout.strip()
    if version != GENERATOR_VERSION:
        raise RuntimeError(f"基础代码固定使用 {GENERATOR_VERSION}，当前为 {version}，未修改生成文件")


def generate(repo_root: Path, protoc: str, *, check: bool = False) -> Path:
    """返回共享消息的目标路径。检查时逐字节比对，不覆盖现有文件。"""
    schema = repo_root / "libs/protocol/proto/rm27_base.proto"
    target = repo_root / "simulator/protocol/rm27_base_pb2.py"
    if not schema.is_file():
        raise RuntimeError("基础 schema 生成需要完整源码仓库中的 libs/protocol/proto/rm27_base.proto")
    _require_generator(protoc)

    with tempfile.TemporaryDirectory(prefix="rm27-base-protobuf-") as directory:
        command = [protoc, f"--proto_path={schema.parent}", f"--python_out={directory}", str(schema)]
        subprocess.run(command, check=True)
        candidate = Path(directory) / target.name
        if not check:
            shutil.copyfile(candidate, target)
        elif not target.is_file() or candidate.read_bytes() != target.read_bytes():
            raise RuntimeError("rm27_base_pb2.py 与共享 schema 不一致，请重新生成")
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--protoc", default=shutil.which("protoc"))
    parser.add_argument("--check", action="store_true", help="只检查生成漂移，不写文件")
    args = parser.parse_args()
    try:
        if not args.protoc:
            raise RuntimeError("找不到 protoc 29.3，请通过 --protoc 指定")
        target = generate(args.repo_root.resolve(), args.protoc, check=args.check)
    except (RuntimeError, OSError, subprocess.CalledProcessError) as error:
        print(f"RM27 基础 Protobuf 检查失败：{error}")
        return 1
    print(f"RM27 基础 Protobuf {'漂移检查通过' if args.check else '已生成'}：{target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
