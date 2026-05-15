import unittest
from unittest.mock import patch

from app.api.schemas import EmailReplyAcceptRequest
from app.services.reply_service import ReplyService


class FakeVectorStore:
    """
    用于验证 accept 入库请求最终写入 Chroma 的数据结构。
    """

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def add_texts(self, texts, metadatas, ids) -> None:
        self.calls.append({"texts": texts, "metadatas": metadatas, "ids": ids})


class ReplyAcceptTest(unittest.TestCase):
    def test_save_accepted_reply_uses_structured_inquiry_content(self) -> None:
        request = EmailReplyAcceptRequest(
            inquiry_text=(
                "アプリバージョン : 1.1.4\n"
                "ご利用のOSバージョン : 14\n"
                "ご利用端末名 : Xperia10\n"
                "お問い合わせ内容の種類 : 不具合について\n"
                "ご利用環境 : Google Play\n"
                "お問い合わせ内容 ： ログインできません\n"
            ),
            reply_text="こちらで状況を確認し、再ログインをお試しください。",
        )
        fake_store = FakeVectorStore()

        with patch("app.services.reply_service.get_accept_vector_store", return_value=fake_store):
            ReplyService().save_accepted_reply(request)

        self.assertEqual(len(fake_store.calls), 1)
        payload = fake_store.calls[0]
        self.assertEqual(payload["texts"], ["ログインできません"])
        self.assertEqual(
            payload["metadatas"],
            [
                {
                    "app_version": "1.1.4",
                    "os_version": "14",
                    "device_name": "Xperia10",
                    "inquiry_type": "不具合について",
                    "environment": "Google Play",
                    "answer": "こちらで状況を確認し、再ログインをお試しください。",
                }
            ],
        )
        self.assertEqual(len(payload["ids"]), 1)
        self.assertTrue(payload["ids"][0].startswith("accepted-"))

    def test_save_accepted_reply_falls_back_to_raw_inquiry_text(self) -> None:
        request = EmailReplyAcceptRequest(
            inquiry_text="アプリが起動できません。昨日から画面が止まります。",
            reply_text="端末の再起動後に再度お試しください。",
        )
        fake_store = FakeVectorStore()

        with patch("app.services.reply_service.get_accept_vector_store", return_value=fake_store):
            ReplyService().save_accepted_reply(request)

        payload = fake_store.calls[0]
        self.assertEqual(payload["texts"], ["アプリが起動できません。昨日から画面が止まります。"])
        self.assertEqual(
            payload["metadatas"],
            [
                {
                    "app_version": "",
                    "os_version": "",
                    "device_name": "",
                    "inquiry_type": "",
                    "environment": "",
                    "answer": "端末の再起動後に再度お試しください。",
                }
            ],
        )


if __name__ == "__main__":
    unittest.main()
