import re
from typing import Final

from app.api.schemas import ParsedEmail


FIELD_MAP: Final[dict[str, str]] = {
    "アプリバージョン": "app_version",
    "ご利用のOSバージョン": "os_version",
    "ご利用端末名": "device_name",
    "お問い合わせ内容の種類": "inquiry_type",
    "ご利用環境": "environment",
    "お問い合わせ内容": "inquiry_content",
}


def _normalize_key(raw: str) -> str:
    key = raw.strip().replace("：", ":")
    return key.replace("お問い合わせ内容 ", "お問い合わせ内容")


def parse_email_text(email_text: str) -> ParsedEmail:
    parsed = ParsedEmail()

    # 预处理：去除空行后逐行解析，适配“字段名: 字段值”格式邮件
    lines = [line.strip() for line in email_text.splitlines() if line.strip()]
    buffer_content: list[str] = []
    in_content_block = False

    for line in lines:
        if ":" in line or "：" in line:
            key_raw, value_raw = re.split(r"[:：]", line, maxsplit=1)
            key = _normalize_key(key_raw)
            value = value_raw.strip()

            field_name = FIELD_MAP.get(key)
            if field_name:
                # 命中字段映射后，直接写入结构化对象
                setattr(parsed, field_name, value)
                # 当进入“咨询内容”字段时，后续无键名的多行正文会继续拼接
                in_content_block = field_name == "inquiry_content"
                continue

        if in_content_block:
            if line.startswith("添付ファイル"):
                in_content_block = False
            else:
                buffer_content.append(line)

    if buffer_content:
        # 将多行咨询正文合并，避免丢失跨行描述
        joined = " ".join(buffer_content).strip()
        parsed.inquiry_content = f"{parsed.inquiry_content} {joined}".strip()

    return parsed
