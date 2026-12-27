#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""核对独立模拟器历史样本的依赖、运行时和协议定义。"""

from __future__ import annotations

import argparse
import ast
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

if __package__:
    from . import protobuf_contract as contract
else:
    import protobuf_contract as contract

# 保留原生成工具和检查脚本使用的公开入口。
ProtobufVersion = contract.ProtobufVersion
RuntimeContractError = contract.RuntimeContractError
parse_generated_runtime = contract.parse_generated_runtime
import_runtime_version = contract.import_runtime_version
import_generated_module = contract.import_generated_module
extract_generated_descriptor = contract.extract_generated_descriptor
generate_canonical_descriptor = contract.generate_canonical_descriptor
descriptors_equal = contract.descriptors_equal

try:
    import tomllib
except ModuleNotFoundError:  # macOS 系统 Python 3.9 仍可运行仓库门禁。
    tomllib = None


@dataclass(frozen=True)
class RuntimeIssue:
    code: str
    path: str
    message: str


@dataclass(frozen=True)
class AuditResult:
    generated: ProtobufVersion | None
    runtime: ProtobufVersion | None
    issues: tuple[RuntimeIssue, ...]


def expected_requirement(generated: ProtobufVersion) -> str:
    """根据生成代码给出可安装的同主版本范围。"""

    return f"protobuf>={generated.major}.{generated.minor}.{generated.patch},<{generated.major + 1}"


def _package_name(specification: str) -> str | None:
    match = re.match(r"\s*([A-Za-z0-9_.-]+)", specification)
    if match is None:
        return None
    return match.group(1).lower().replace("_", "-")


def validate_dependency_specs(
    specifications: Sequence[str], *, expected: str, path: str,
) -> tuple[RuntimeIssue, ...]:
    declared = [spec.strip() for spec in specifications if _package_name(spec) == "protobuf"]
    if not declared:
        return (RuntimeIssue("dependency:missing", path, f"缺少与生成代码对应的 {expected}"),)

    issues = []
    if len(declared) > 1:
        issues.append(RuntimeIssue("dependency:duplicate", path, "protobuf 依赖只应声明一次"))
    for spec in declared:
        if re.sub(r"\s+", "", spec).lower() != expected.lower():
            message = f"当前为 {spec!r}，应与生成代码同步为 {expected!r}"
            issues.append(RuntimeIssue("dependency:range", path, message))
    return tuple(issues)


def _legacy_dependencies(source: str) -> list[str]:
    # 只有独立运行检查器的旧版 Python 才走这里，只取项目依赖数组。
    project = re.search(r"(?ms)^\[project\]\s*$\n(.*?)(?=^\[|\Z)", source)
    if project is None:
        raise KeyError("project")
    declaration = re.search(r"(?ms)^\s*dependencies\s*=\s*(\[.*?\])\s*$", project.group(1))
    if declaration is None:
        raise KeyError("dependencies")
    return ast.literal_eval(declaration.group(1))


def _read_pyproject_dependencies(path: Path) -> list[str]:
    try:
        source = path.read_text(encoding="utf-8")
        if tomllib is None:
            dependencies = _legacy_dependencies(source)
        else:
            dependencies = tomllib.loads(source)["project"]["dependencies"]
    except (OSError, SyntaxError, ValueError, KeyError, TypeError) as error:
        raise RuntimeContractError(f"无法读取 project.dependencies：{error}") from error
    if not isinstance(dependencies, list) or not all(isinstance(item, str) for item in dependencies):
        raise RuntimeContractError("project.dependencies 必须是字符串数组")
    return dependencies


def _read_requirements(path: Path) -> list[str]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise RuntimeContractError(f"无法读取依赖文件：{error}") from error
    return [
        content
        for raw_line in lines
        if (content := raw_line.split("#", 1)[0].strip())
    ]


def validate_runtime_version(
    generated: ProtobufVersion, runtime: ProtobufVersion,
) -> tuple[RuntimeIssue, ...]:
    if runtime.core < generated.core:
        message = f"已导入 {runtime}，但生成代码至少需要 {generated}"
        return (RuntimeIssue("runtime:too-old", "google.protobuf", message),)
    if runtime.major > generated.major:
        message = f"已导入 {runtime}，应保持在 {generated.major}.x 主版本内"
        return (RuntimeIssue("runtime:major-range", "google.protobuf", message),)
    return ()


def _dependency_issues(root: Path, generated: ProtobufVersion) -> list[RuntimeIssue]:
    expected = expected_requirement(generated)
    sources = (
        ("pyproject.toml", "dependency:pyproject", _read_pyproject_dependencies),
        ("requirements.txt", "dependency:requirements", _read_requirements),
    )
    issues = []
    for name, code, read_specs in sources:
        try:
            specs = read_specs(root / name)
        except RuntimeContractError as error:
            issues.append(RuntimeIssue(code, str(root / name), str(error)))
        else:
            issues.extend(validate_dependency_specs(specs, expected=expected, path=name))
    return issues


def _check_import(path: Path) -> list[RuntimeIssue]:
    try:
        name = import_generated_module(path)
    except RuntimeContractError as error:
        return [RuntimeIssue("gencode:import", str(path), str(error))]
    if name != contract.SCHEMA_NAME:
        message = f"descriptor 名称应为 {contract.SCHEMA_NAME!r}，当前为 {name!r}"
        return [RuntimeIssue("gencode:descriptor", str(path), message)]
    return []


def _descriptor_issues(root: Path, path: Path) -> list[RuntimeIssue]:
    try:
        generated = extract_generated_descriptor(path)
        canonical = generate_canonical_descriptor(root)
    except RuntimeContractError as error:
        return [RuntimeIssue("codegen:descriptor", "protocol/robomaster.proto", str(error))]
    if descriptors_equal(generated, canonical):
        return []
    return [RuntimeIssue("codegen:drift", "protocol/robomaster_pb2.py", "提交的 Python 描述符与协议定义不一致")]


def audit_repository(project_root: Path) -> AuditResult:
    """在独立模拟器根目录检查，按声明、运行时、导入、定义的顺序返回问题。"""
    path = project_root / "protocol/robomaster_pb2.py"
    try:
        generated = parse_generated_runtime(path)
    except RuntimeContractError as error:
        # 没有生成版本，无法计算所需运行时范围。
        return AuditResult(None, None, (RuntimeIssue("gencode:version", str(path), str(error)),))

    issues = []
    if (project_root / contract.SCHEMA_NAME).exists():
        issues.append(RuntimeIssue("schema:duplicate", contract.SCHEMA_NAME, "模拟器不得再手工维护第二份 RoboMaster schema"))
    issues.extend(_dependency_issues(project_root, generated))
    try:
        runtime = import_runtime_version()
    except RuntimeContractError as error:
        runtime = None
        issues.append(RuntimeIssue("runtime:import", "google.protobuf", str(error)))
    else:
        issues.extend(validate_runtime_version(generated, runtime))

    issues.extend(_check_import(path))
    issues.extend(_descriptor_issues(project_root, path))
    return AuditResult(generated, runtime, tuple(issues))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="检查模拟器 Protobuf 运行时契约")
    parser.add_argument(
        "--project-root",
        type=Path,
        default=Path(__file__).resolve().parents[2],
        help="独立 simulator 项目根目录，默认由检查器位置推导",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = audit_repository(args.project_root.resolve())
    if result.issues:
        print(f"模拟器 Protobuf 兼容性检查：未通过，共 {len(result.issues)} 项")
        for issue in result.issues:
            print(f"- {issue.path}: {issue.message} [{issue.code}]")
        return 1

    print(
        "模拟器 Protobuf 兼容性检查：通过"
        f"（生成代码 {result.generated}，实际运行时 {result.runtime}）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
