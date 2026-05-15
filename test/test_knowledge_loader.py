import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook

from app.services.knowledge_loader import load_xlsx_to_chroma


class FakeVectorStore:
    """
    用于测试的假向量库。

    真实代码里会把结果写入 Chroma，这里只需要记录 add_texts 的入参，
    便于断言 loader 最终准备写入的数据是否符合预期。
    """

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.deleted = False

    def add_texts(self, texts, metadatas, ids) -> None:
        self.calls.append({"texts": texts, "metadatas": metadatas, "ids": ids})

    def delete_collection(self) -> None:
        self.deleted = True


class KnowledgeLoaderTest(unittest.TestCase):
    def _create_workbook(self, rows: list[list[str]]) -> str:
        """
        创建一个最小可用的临时 Excel 文件。

        生成的表结构与生产导入逻辑一致，只包含三列：
        - メールID
        - メールID枝番
        - 本文

        这样每个测试都可以只关注输入内容和预期输出，而不用依赖仓库中的真实样例文件。
        """
        wb = Workbook()
        ws = wb.active
        ws.append(["メールID", "メールID枝番", "本文"])
        for row in rows:
            ws.append(row)

        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        xlsx_path = Path(temp_dir.name) / "sample.xlsx"
        wb.save(xlsx_path)
        return str(xlsx_path)

    def test_loads_structured_question_into_chroma(self) -> None:
        """
        验证标准模板型 question 可以被正确拆分并写入。

        预期：
        1. 只抽取“お問い合わせ内容”作为 document。
        2. 其余结构化字段写入 metadata。
        3. id 由“メールID-メールID枝番”组成。
        """
        body = """いつもご利用いただきありがとうございます。
『ぽちゃガチョ！』サポート担当です。

回答本文です。

> アプリバージョン : 1.1.4
> ご利用のOSバージョン : 14
> ご利用端末名 : Xperia10
> お問い合わせ内容の種類 : 不具合について
> ご利用環境 : Google Play
> お問い合わせ内容 ： ログインできません
> 添付ファイル :
"""
        xlsx_path = self._create_workbook([["3080", "2", body]])
        fake_store = FakeVectorStore()

        with patch("app.services.knowledge_loader.get_vector_store", return_value=fake_store):
            count = load_xlsx_to_chroma(xlsx_path)

        self.assertEqual(count, 1)
        self.assertTrue(fake_store.deleted)
        self.assertEqual(len(fake_store.calls), 1)
        payload = fake_store.calls[0]
        self.assertEqual(payload["texts"], ["ログインできません"])
        self.assertEqual(payload["ids"], ["3080-2"])
        self.assertEqual(
            payload["metadatas"],
            [
                {
                    # 这些字段来自 question 中的“字段名 : 值”结构。
                    "app_version": "1.1.4",
                    "os_version": "14",
                    "device_name": "Xperia10",
                    "inquiry_type": "不具合について",
                    "environment": "Google Play",
                    "answer": "いつもご利用いただきありがとうございます。\n『ぽちゃガチョ！』サポート担当です。\n回答本文です。",
                }
            ],
        )

    def test_falls_back_to_full_question_for_unstructured_quote(self) -> None:
        """
        验证非模板型 question 的回退逻辑。

        这个场景模拟的是普通邮件回复，引用部分没有“字段名 : 值”的结构，
        只有自然语言正文。

        预期：
        1. 整段单层引用文本作为 document 保存。
        2. 嵌套引用的历史邮件内容被忽略。
        3. 所有结构化 metadata 字段保持空字符串。
        """
        body = """いつもご利用いただきありがとうございます。
サポート担当です。

ご返信ありがとうございます。

> ご担当者様
> 重ねてのご連絡失礼いたします。
> 当件について、時間を置いて再度App Storeを確認したところアップデートが表示されるようになりました。
> ご対応頂きありがとうございました。
> > 2024/03/31 12:04、過去メール
"""
        xlsx_path = self._create_workbook([["3075", "2", body]])
        fake_store = FakeVectorStore()

        with patch("app.services.knowledge_loader.get_vector_store", return_value=fake_store):
            count = load_xlsx_to_chroma(xlsx_path)

        self.assertEqual(count, 1)
        self.assertTrue(fake_store.deleted)
        payload = fake_store.calls[0]
        self.assertEqual(
            payload["texts"],
            [
                "\n".join(
                    [
                        "ご担当者様",
                        "重ねてのご連絡失礼いたします。",
                        "当件について、時間を置いて再度App Storeを確認したところアップデートが表示されるようになりました。",
                        "ご対応頂きありがとうございました。",
                    ]
                )
            ],
        )
        self.assertEqual(
            payload["metadatas"],
            [
                {
                    # 非模板文本无法拆出结构化字段时，metadata 按约定留空。
                    "app_version": "",
                    "os_version": "",
                    "device_name": "",
                    "inquiry_type": "",
                    "environment": "",
                    "answer": "いつもご利用いただきありがとうございます。\nサポート担当です。\nご返信ありがとうございます。",
                }
            ],
        )
        self.assertEqual(payload["ids"], ["3075-2"])

    def test_skips_rows_without_required_opening_line(self) -> None:
        """
        验证不符合入口规则的行会被跳过。

        这里的正文虽然也包含应用版本和咨询内容，但它不是以
        “いつもご利用いただきありがとうございます。” 作为首个非空行，
        因此不属于当前导入器要处理的“客服回复 + 引用咨询”格式。
        """
        body = """お問い合わせ
アプリバージョン : 1.1.4
お問い合わせ内容 ： 前にプレイしていたデータが消えた
"""
        xlsx_path = self._create_workbook([["3098", "1", body]])
        fake_store = FakeVectorStore()

        with patch("app.services.knowledge_loader.get_vector_store", return_value=fake_store):
            count = load_xlsx_to_chroma(xlsx_path)

        self.assertEqual(count, 0)
        self.assertTrue(fake_store.deleted)
        self.assertEqual(fake_store.calls, [])


if __name__ == "__main__":
    # 允许直接运行该文件做本地测试。
    unittest.main()
