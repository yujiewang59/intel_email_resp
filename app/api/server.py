import asyncio

from fastapi import FastAPI

from app.api.schemas import (
    EmailReplyAcceptRequest,
    EmailReplyRequest,
    EmailReplyResponse,
    HealthResponse,
    SimpleStatusResponse,
)
from app.core.config import get_settings
from app.services.reply_service import ReplyService

settings = get_settings()
app = FastAPI(title=settings.app_name, version=settings.app_version)
reply_service = ReplyService()
reply_status: dict[str, str] = {"status": "idle", "result": "", "message": ""}


@app.get("/health")
def health() -> HealthResponse:
    # 从内存字典中读取当前任务状态，供前端轮询获取结果。
    return HealthResponse(**reply_status)


async def run_email_reply_task(request: EmailReplyRequest) -> None:
    try:
        result = await reply_service.generate_reply(request)

        print(f"生成的邮件回复: {result.result}")

        # 后台任务执行成功后，将结果写回字典并更新状态。
        reply_status["status"] = "success"
        reply_status["result"] = result.result
        reply_status["message"] = ""
    except Exception as exc:
        reply_status["status"] = "failed"
        reply_status["result"] = ""
        reply_status["message"] = str(exc)


async def run_accept_reply_task(request: EmailReplyAcceptRequest) -> None:
    # accept 后的入库异步执行，接口快速返回，不阻塞用户后续操作。
    try:
        await asyncio.to_thread(reply_service.save_accepted_reply, request)
    except Exception as exc:
        print(f"accept reply save failed: {exc}")


@app.post("/api/v1/email/reply", response_model=EmailReplyResponse)
async def email_reply(request: EmailReplyRequest) -> EmailReplyResponse:
    # 每次收到新请求时，先重置状态，再启动后台生成任务。
    reply_status["status"] = "processing"
    reply_status["result"] = ""
    reply_status["message"] = ""
    asyncio.create_task(run_email_reply_task(request))
    return EmailReplyResponse(result="processing")


@app.post("/api/v1/email/reply/accept", response_model=SimpleStatusResponse)
async def accept_email_reply(request: EmailReplyAcceptRequest) -> SimpleStatusResponse:
    # accept 只负责触发后台入库任务，不等待实际写入完成。
    asyncio.create_task(run_accept_reply_task(request))
    return SimpleStatusResponse(status="accepted")
