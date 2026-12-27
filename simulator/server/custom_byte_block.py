# SPDX-License-Identifier: MIT
"""§2.2.20 只校验不透明字节的长度。文本编码仅供控制台输入。"""

from __future__ import annotations

from .sample_stream import SampleStream


MAX_DATA_BYTES = 300


def validate_data(data: bytes | None) -> None:
    if data is None:
        return
    if not isinstance(data, bytes):
        raise ValueError("CustomByteBlock.data 须为字节串或省略")
    if len(data) > MAX_DATA_BYTES:
        raise ValueError(f"自定义数据不能超过 {MAX_DATA_BYTES} 字节，当前为 {len(data)} 字节")


def parse_console_block(form: dict) -> tuple[bytes | None, dict]:
    encoding = form.get("encoding", "hex")
    if encoding not in ("hex", "utf8", "absent"):
        raise ValueError("请选择十六进制、UTF-8 或省略数据字段")
    data = None
    saved = {"encoding": encoding, "hex_data": "", "text_data": ""}
    if encoding == "hex":
        text = form.get("hex_data")
        if not isinstance(text, str):
            raise ValueError("请提供十六进制字符串")
        # 每段必须包含完整字节，不能跨分隔符拼接两个半字节。
        if "," in text and any(not group.strip() for group in text.split(",")):
            raise ValueError("逗号之间需填写完整的十六进制字节")
        digits = " ".join(text.replace(",", " ").split())
        try:
            data = bytes.fromhex(digits)
        except ValueError:
            raise ValueError("请提供成对的十六进制数字") from None
        validate_data(data)
        saved["hex_data"] = data.hex(" ")
    elif encoding == "utf8":
        text = form.get("text_data")
        if not isinstance(text, str):
            raise ValueError("请提供 UTF-8 文本")
        try:
            data = text.encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError("文本无法编码为 UTF-8") from None
        validate_data(data)
        saved["text_data"] = text
    return data, saved


class CustomByteStream(SampleStream):
    PERIOD_SECONDS = 1 / 50
    PERIOD = PERIOD_SECONDS  # 保留旧工具读取的属性。

    def begin(self, owner, payload, generation, connection, now):
        """payload 为不可变字节或 None，now 为单调时钟秒数。"""
        self._start(owner, payload, generation, connection, now + self.PERIOD_SECONDS)

    def advance(self, now):
        self.waiting = False
        self.count += 1
        self.deadline += self.PERIOD_SECONDS
        if self.deadline <= now:
            self.deadline = now + self.PERIOD_SECONDS
