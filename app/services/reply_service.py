from uuid import uuid4

from app.api.schemas import EmailReplyAcceptRequest, EmailReplyRequest, EmailReplyResponse
from app.services.mail_parser import parse_email_text


def get_accept_vector_store():
    # accept 入库路径使用延迟导入，避免单元测试在未安装向量库依赖时提前失败。
    from app.services.vector_store import get_vector_store

    return get_vector_store()


class ReplyService:
    def __init__(self) -> None:
        # 回复生成依赖较重，延迟到真正生成回复时再初始化，避免其他路径被无关依赖阻塞。
        self.agent = None

    async def generate_reply(self, request: EmailReplyRequest) -> EmailReplyResponse:
        if self.agent is None:
            from app.services.agent_service import EmailReplyAgent

            self.agent = EmailReplyAgent()

        raw_email_text = request.email_text.strip()
        # 解析前先删除引用行（以 ">" 开头），避免历史会话干扰字段抽取。
        cleaned_lines = [line for line in raw_email_text.splitlines() if not line.lstrip().startswith(">")]
        cleaned_email_text = "\n".join(cleaned_lines).strip()
        # 步骤1-2：先做规则解析，提取基础结构化字段
        parsed = parse_email_text(cleaned_email_text)
        # 步骤3：抽取关键事件，去掉冗余语气信息
        key_event = await self.agent.clean_key_event(parsed)
        # 步骤4-5：以结构化信息和关键事件进行向量召回
        topK = self.agent.retrieve_topK(parsed, key_event)
        # 步骤6：结合召回知识生成最终邮件回复
        reply_text = await self.agent.compose_reply(parsed, topK)
        # 将原始输入逐行添加 ">" 前缀，并拼接到回复文本后。
        quoted_lines = [f">{line}" for line in raw_email_text.splitlines()]
        quoted_text = "\n".join(quoted_lines)
        final_result = f"{reply_text}\n\n{quoted_text}" if quoted_text else reply_text

        # 步骤7：返回最终结果
        return EmailReplyResponse(result=final_result)

    def save_accepted_reply(self, request: EmailReplyAcceptRequest) -> None:
        # 复用回复生成前的清洗逻辑，尽量只保留用户本次有效咨询，避免引用历史干扰结构化解析。
        raw_inquiry_text = request.inquiry_text.strip()
        cleaned_lines = [line for line in raw_inquiry_text.splitlines() if not line.lstrip().startswith(">")]
        cleaned_inquiry_text = "\n".join(cleaned_lines).strip()

        parsed = parse_email_text(cleaned_inquiry_text)
        document = parsed.inquiry_content.strip() or cleaned_inquiry_text or raw_inquiry_text
        if not document:
            return

        # 写入结构与 knowledge_loader 保持一致：document 保存咨询内容，metadata 保存结构化环境和回复正文。
        vector_store = get_accept_vector_store()
        vector_store.add_texts(
            texts=[document],
            metadatas=[
                {
                    "app_version": parsed.app_version,
                    "os_version": parsed.os_version,
                    "device_name": parsed.device_name,
                    "inquiry_type": parsed.inquiry_type,
                    "environment": parsed.environment,
                    "answer": request.reply_text.strip(),
                }
            ],
            ids=[f"accepted-{uuid4()}"],
        )
