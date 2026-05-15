import json
from typing import Any

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
import logging

from app.api.schemas import ParsedEmail, RetrievalDoc
from app.core.config import get_settings
from app.prompts.japanese_prompts import CLEANING_SYSTEM_PROMPT, REPLY_SYSTEM_PROMPT
from app.services.vector_store import get_vector_store

logger = logging.getLogger(__name__)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)

def _extract_agent_text(result: Any) -> str:
    # 兼容不同 agent 返回结构，统一提取最终可读文本
    if isinstance(result, str):
        return result.strip()

    if isinstance(result, dict):
        output = result.get("output")
        if isinstance(output, str):
            return output.strip()

        messages = result.get("messages")
        if isinstance(messages, list) and messages:
            last = messages[-1]
            content = getattr(last, "content", "")
            if isinstance(content, str):
                return content.strip()
            if isinstance(content, list):
                text_parts: list[str] = []
                for item in content:
                    if isinstance(item, dict) and item.get("type") == "text":
                        text_parts.append(str(item.get("text", "")))
                return "\n".join(part for part in text_parts if part).strip()

    return str(result).strip()


class EmailReplyAgent:
    def __init__(self) -> None:
        settings = get_settings()
        # 统一模型入口：后续只需通过环境变量切换模型和网关
        self.model = ChatOpenAI(
            model=settings.llm_model_name or "",
            api_key=settings.llm_api_key or None,
            base_url=settings.llm_api_base or None,
            temperature=0.5,
            max_tokens=2048,
        )
        # 拆分为两个 agent：一个做关键事件抽取，一个做邮件回复生成
        self.clean_agent = create_agent(model=self.model, system_prompt=CLEANING_SYSTEM_PROMPT)
        self.reply_agent = create_agent(model=self.model, system_prompt=REPLY_SYSTEM_PROMPT)

    async def clean_key_event(self, parsed: ParsedEmail) -> str:
        input_data = parsed.inquiry_content
        user_input = (
            "请基于以下输入提取 key_event，并只返回 JSON。\n" + input_data
        )
        # 使用 agent 异步调用，保证接口链路可并发处理
        result = await self.clean_agent.ainvoke({"messages": [{"role": "user", "content": user_input}]})
        text = _extract_agent_text(result)

        logger.info(f"原始 key_event 抽取结果: {text}")

        try:
            # 优先按 JSON 解析，确保输出结构稳定
            data = json.loads(text)
            return str(data.get("key_event", "")).strip() or "咨询内容为空。"
        except json.JSONDecodeError:
            # 若模型未严格返回 JSON，退化为原文本兜底
            return text or "咨询内容为空。"

    def retrieve_topK(self, parsed: ParsedEmail, key_event: str, k: int = 3) -> list[RetrievalDoc]:
        vector_store = get_vector_store()
        # 召回查询由基础字段组成，提升语义匹配精度
        query = {
            "app_version": parsed.app_version,
            "os_version": parsed.os_version,
            "device_name": parsed.device_name,
            "inquiry_type": parsed.inquiry_type,
            "environment": parsed.environment,
        }

        docs_with_score = vector_store.similarity_search_with_score(
            query=key_event,
            # score_threshold=0.5,
            k=10
        )

        weighted_docs: list[RetrievalDoc] = []
        if len(docs_with_score) > 0:
            for doc, score in docs_with_score:
                weighted_score = float(score)/1000  # 原始分数通常较大，先归一化到 0-1 范围

                # 根据查询字段和召回 metadata 做逐项匹配，相同值时提高分数。
                for field_name, field_value in query.items():
                    if not field_value or field_value == "":
                        continue
                    metadata_value = doc.metadata.get(field_name).strip() if doc.metadata.get(field_name) else ""
                    if metadata_value == field_value:
                        weighted_score -= 0.05

                weighted_docs.append(
                    RetrievalDoc(
                        score=weighted_score,
                        content=doc.metadata.get("answer", "")
                    )
                )

            # 按加权后的分数从高到低排序，并截取前 k 条结果返回。
            weighted_docs.sort(key=lambda item: item.score, reverse=False)
            return weighted_docs[:k]
        else:
            logger.info("未检索到相关文档。")
            return weighted_docs

    async def compose_reply(
        self,
        parsed: ParsedEmail,
        retrieved: list[RetrievalDoc],
    ) -> str:
        user_input = (
            f"""
            对用户的咨询内容生成日文邮件回复正文，只输出正文字符串。
            ##用户咨询内容:
            {parsed.inquiry_content} 
            ##相关知识:
            {json.dumps([d.model_dump() for d in retrieved], ensure_ascii=False) if len(retrieved) > 0 else "无"}
            """
        )
        # 基于召回知识生成回复，避免无依据扩写
        result = await self.reply_agent.ainvoke({"messages": [{"role": "user", "content": user_input}]})
        answer = _extract_agent_text(result)
        logger.info(f"生成的邮件回复正文: {answer}")
        return answer
