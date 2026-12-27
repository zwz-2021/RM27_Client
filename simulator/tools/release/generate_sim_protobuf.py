#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""仅更新历史模拟样本的 robomaster_pb2，客户端共享定义使用 generate_base_protobuf。"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Sequence

if __package__:
    from .check_sim_protobuf_runtime import ProtobufVersion, RuntimeContractError, parse_generated_runtime
else:
    from check_sim_protobuf_runtime import ProtobufVersion, RuntimeContractError, parse_generated_runtime


class GenerationError(RuntimeError):
    """表示生成环境或 protoc 执行结果不满足要求。"""


def build_command(project_root: Path, protoc: str, *, output_dir: Path | None = None) -> list[str]:
    """默认返回在独立模拟器协议目录生成的命令。正式写回前先输出到临时目录。"""
    protocol = project_root / "protocol"
    schema = protocol / "robomaster.proto"
    if not schema.is_file():
        raise GenerationError("缺少 protocol/robomaster.proto")
    destination = protocol if output_dir is None else output_dir
    return [protoc, f"--proto_path={protocol}", f"--python_out={destination}", str(schema)]


def _runtime_version(path: Path) -> ProtobufVersion:
    try:
        return parse_generated_runtime(path)
    except RuntimeContractError as error:
        raise GenerationError(str(error)) from error


def _run_compiler(command: list[str], candidate: Path) -> None:
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        details = (completed.stderr or completed.stdout).strip()
        raise GenerationError(f"protoc 执行失败：{details or completed.returncode}")
    if not candidate.is_file():
        raise GenerationError("protoc 未生成 robomaster_pb2.py")


def generate(project_root: Path, *, protoc: str | None = None) -> Path:
    """仅用生成版本相符的候选文件替换原文件，返回写回路径。"""
    executable = protoc or shutil.which("protoc")
    if not executable:
        raise GenerationError("找不到 protoc，请先安装 Protobuf 编译器")

    target = project_root / "protocol/robomaster_pb2.py"
    with tempfile.TemporaryDirectory(prefix="rm27-protobuf-generate-") as temporary:
        directory = Path(temporary)
        command = build_command(project_root, executable, output_dir=directory)
        if not target.is_file():
            raise GenerationError("缺少 protocol/robomaster_pb2.py，无法确认生成版本契约")
        expected = _runtime_version(target)

        # 历史样本需要的运行时与共享定义不同，禁止直接用共享生成器覆盖。
        candidate = directory / target.name
        _run_compiler(command, candidate)
        actual = _runtime_version(candidate)
        if actual != expected:
            raise GenerationError(
                f"生成器版本 {actual} 与保留的 {expected} 不一致，原 pb2 未修改。"
                "请使用匹配的 protoc，或先明确升级依赖和协议生成契约。"
            )
        shutil.copyfile(candidate, target)
    return target


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="从 protocol/robomaster.proto 生成 protocol/robomaster_pb2.py"
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=Path(__file__).resolve().parents[2],
        help="独立 simulator 项目根目录，默认由脚本位置推导",
    )
    parser.add_argument("--protoc", help="protoc 可执行文件，默认从 PATH 查找")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        generated = generate(args.project_root.resolve(), protoc=args.protoc)
    except (GenerationError, OSError) as error:
        print(f"模拟器 Protobuf 生成失败：{error}")
        return 1
    print(f"模拟器 Protobuf 已生成：{generated.relative_to(args.project_root.resolve())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
