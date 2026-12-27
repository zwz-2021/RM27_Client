# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""历史样本的生成版本和文件描述符。解析源文件时只读取常量，实际导入由调用方单独触发。"""

from __future__ import annotations

import ast
import importlib.util
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from google.protobuf import descriptor_pb2
from google.protobuf.message import DecodeError


SCHEMA_NAME = "robomaster.proto"


@dataclass(frozen=True)
class ProtobufVersion:
    major: int
    minor: int
    patch: int
    suffix: str = ""

    @property
    def core(self) -> tuple[int, int, int]:
        return self.major, self.minor, self.patch

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}{self.suffix}"


class RuntimeContractError(RuntimeError):
    """表示版本契约无法被可靠读取。"""


def _generated_calls(path: Path, label: str) -> list[ast.Call]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeError, SyntaxError) as error:
        raise RuntimeContractError(f"无法解析{label}：{error}") from error
    return [node for node in ast.walk(tree) if isinstance(node, ast.Call)]


def parse_generated_runtime(path: Path) -> ProtobufVersion:
    """读取生成文件中唯一一次运行时版本校验，不执行文件。"""
    calls = [
        node for node in _generated_calls(path, "生成代码")
        if isinstance(node.func, ast.Attribute)
        and node.func.attr == "ValidateProtobufRuntimeVersion"
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "_runtime_version"
    ]
    if len(calls) != 1:
        raise RuntimeContractError("应当有且仅有一个 ValidateProtobufRuntimeVersion 调用")
    call = calls[0]
    if len(call.args) < 6:
        raise RuntimeContractError("生成代码的版本校验参数不完整")
    try:
        major, minor, patch, suffix = (ast.literal_eval(arg) for arg in call.args[1:5])
    except (ValueError, TypeError) as error:
        raise RuntimeContractError("生成代码的版本参数不是常量") from error
    if not all(isinstance(value, int) for value in (major, minor, patch)):
        raise RuntimeContractError("生成代码的版本号必须是整数")
    if not isinstance(suffix, str):
        raise RuntimeContractError("生成代码的版本后缀必须是字符串")
    return ProtobufVersion(major, minor, patch, suffix)


def _metadata_version(value: str) -> ProtobufVersion:
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(.*)", value)
    if match is None:
        raise RuntimeContractError(f"无法识别 protobuf.__version__={value!r}")
    return ProtobufVersion(
        int(match.group(1)),
        int(match.group(2)),
        int(match.group(3)),
        match.group(4),
    )


def import_runtime_version() -> ProtobufVersion:
    """导入当前 Python 环境中真实的 protobuf runtime。"""

    try:
        import google.protobuf
        from google.protobuf import runtime_version
    except (ImportError, AttributeError) as error:
        raise RuntimeContractError(f"无法导入 protobuf runtime：{error}") from error

    metadata = _metadata_version(google.protobuf.__version__)
    constants = ProtobufVersion(
        int(runtime_version.MAJOR),
        int(runtime_version.MINOR),
        int(runtime_version.PATCH),
        str(runtime_version.SUFFIX),
    )
    if metadata != constants:
        raise RuntimeContractError(
            f"protobuf 版本元数据不一致：__version__={metadata}，"
            f"runtime_version={constants}"
        )
    return constants


def import_generated_module(path: Path) -> str:
    """真实执行 pb2 导入，让 Protobuf 自带的版本校验生效。"""

    spec = importlib.util.spec_from_file_location("_rm27_legacy_pb2_check", path)
    if spec is None or spec.loader is None:
        raise RuntimeContractError("无法为生成代码创建导入器")
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as error:
        raise RuntimeContractError(f"导入生成代码失败：{error}") from error

    descriptor = getattr(module, "DESCRIPTOR", None)
    descriptor_name = getattr(descriptor, "name", None)
    if not isinstance(descriptor_name, str) or not descriptor_name:
        raise RuntimeContractError("生成模块没有有效的 DESCRIPTOR")
    return descriptor_name


def extract_generated_descriptor(path: Path) -> descriptor_pb2.FileDescriptorProto:
    """从提交的 pb2 中提取 protoc 写入的文件描述符。"""

    serialized_values: list[bytes] = []
    for node in _generated_calls(path, "生成代码描述符"):
        if not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr != "AddSerializedFile" or len(node.args) != 1:
            continue
        try:
            value = ast.literal_eval(node.args[0])
        except (ValueError, TypeError):
            continue
        if isinstance(value, bytes):
            serialized_values.append(value)

    if len(serialized_values) != 1:
        raise RuntimeContractError("应当有且仅有一个 AddSerializedFile 字节常量")

    descriptor = descriptor_pb2.FileDescriptorProto()
    try:
        descriptor.ParseFromString(serialized_values[0])
    except DecodeError as error:
        raise RuntimeContractError(f"生成代码描述符无法解析：{error}") from error
    if not descriptor.name:
        raise RuntimeContractError("生成代码描述符缺少文件名")
    return descriptor


def generate_canonical_descriptor(
    project_root: Path, *, protoc: str | None = None,
) -> descriptor_pb2.FileDescriptorProto:
    """从历史协议定义生成临时描述符，不改动模拟器源码。"""
    executable = protoc or shutil.which("protoc")
    if not executable:
        raise RuntimeContractError("找不到 protoc，无法复核历史协议定义")
    schema = project_root / "protocol" / SCHEMA_NAME
    if not schema.is_file():
        raise RuntimeContractError("缺少 protocol/robomaster.proto")

    result = descriptor_pb2.FileDescriptorSet()
    try:
        with tempfile.TemporaryDirectory(prefix="rm27-legacy-protobuf-") as directory:
            target = Path(directory) / "canonical.pb"
            command = [executable, f"--proto_path={schema.parent}", f"--descriptor_set_out={target}", str(schema)]
            completed = subprocess.run(command, capture_output=True, text=True, check=False)
            if completed.returncode != 0:
                details = (completed.stderr or completed.stdout).strip()
                raise RuntimeContractError(f"protoc 生成描述符失败：{details or completed.returncode}")
            result.ParseFromString(target.read_bytes())
    except (OSError, DecodeError) as error:
        raise RuntimeContractError(f"无法读取协议描述符：{error}") from error

    matches = [item for item in result.file if item.name == SCHEMA_NAME]
    if len(matches) != 1:
        raise RuntimeContractError("协议描述符中未找到唯一的 robomaster.proto")
    return matches[0]


def _normalized_bytes(source: descriptor_pb2.FileDescriptorProto) -> bytes:
    # 生成器会自动补 json_name。只在副本上清除，保留原始对象供定位差异。
    result = descriptor_pb2.FileDescriptorProto()
    result.CopyFrom(source)
    for field in result.extension:
        field.ClearField("json_name")
    pending = list(result.message_type)
    while pending:
        message = pending.pop()
        for field in (*message.field, *message.extension):
            field.ClearField("json_name")
        pending.extend(message.nested_type)
    return result.SerializeToString(deterministic=True)


def descriptors_equal(
    generated: descriptor_pb2.FileDescriptorProto,
    canonical: descriptor_pb2.FileDescriptorProto,
) -> bool:
    """比对去掉生成器补充字段后的定义，包括嵌套消息。"""
    return _normalized_bytes(generated) == _normalized_bytes(canonical)
