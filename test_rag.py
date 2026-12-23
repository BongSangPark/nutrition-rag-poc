import io
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import os

from ingest import ocr_content, split_text, table_sections
from rag import (
    Chunk, Draft, Evaluation, Sentence, Verdict, answer_question, embed, evaluate,
    fuse, generate, rerank,
)
from store import search_terms


CHUNKS = [
    Chunk("one", "삶은 달걀, 100 g당 단백질 12.58 g", "식품성분 DB", "https://example.org/one", "7행"),
    Chunk("two", "곡류의 식생활 지침", "식생활 지침", "https://example.org/two", "2페이지"),
    Chunk("three", "근거 C", "다른 자료", "https://example.org/three", "3페이지"),
]


def verdict(score=75, supported=(True, False)):
    return Evaluation(score=score, feedback="출처의 범위를 준수하세요.",
                      verdicts=[Verdict(sentence_index=i, supported=ok) for i, ok in enumerate(supported)])


class RagTest(unittest.TestCase):
    def setUp(self):
        self.draft = Draft(sentences=[
            Sentence(text="삶은 달걀 100 g에는 단백질이 12.58 g 들어 있습니다.", chunk_ids=["one"]),
            Sentence(text="출처에 없는 주장입니다.", chunk_ids=["fabricated"]),
        ])

    def test_rrf_merges_unique_candidates_and_rerank_filters(self):
        ordered = fuse(CHUNKS[:2], [CHUNKS[1], CHUNKS[2]])
        self.assertEqual([chunk.id for chunk in ordered], ["two", "one", "three"])
        result = rerank("달걀", ordered, 0.5, lambda *args: [-4, 4, -5])
        self.assertEqual([chunk.id for chunk in result], ["one"])
        with self.assertRaises(ValueError):
            rerank("달걀", ordered, 0.5, lambda *args: [0])

    def test_no_sources_never_calls_answer_models(self):
        draft, judge = Mock(), Mock()
        for candidates in ([], rerank("무관", CHUNKS, 0.5, lambda *args: [-10, -8, -9])):
            self.assertEqual(answer_question("무관", candidates, draft, judge).status, "no_sources")
        draft.assert_not_called()
        judge.assert_not_called()

    def test_best_score_filters_unverified_and_invalid_ids_after_four_rounds(self):
        draft = Mock(side_effect=[self.draft] * 4)
        judge = Mock(side_effect=[verdict(60), verdict(79, (True, True)), verdict(65), verdict(70)])
        result = answer_question("달걀", CHUNKS, draft, judge)
        self.assertEqual((result.status, result.attempts, result.score), ("partial", 4, 79))
        self.assertEqual(result.sentences, (self.draft.sentences[0],))
        self.assertEqual((draft.call_count, judge.call_count), (4, 4))
        self.assertIn("출처의 범위", draft.call_args_list[1].args[2])

    def test_pass_stops_early(self):
        draft = Mock(return_value=Draft(sentences=self.draft.sentences[:1]))
        judge = Mock(return_value=verdict(90, (True,)))
        self.assertEqual(answer_question("달걀", CHUNKS, draft, judge).status, "ok")
        self.assertEqual(judge.call_count, 1)

    def test_failed_review_does_not_expose_current_draft(self):
        failed = Mock(side_effect=RuntimeError("provider unavailable"))
        result = answer_question("달걀", CHUNKS, Mock(return_value=self.draft), failed)
        self.assertEqual((result.status, result.sentences), ("error", ()))

    def test_no_display_when_best_has_no_grounded_sentences(self):
        judge = Mock(side_effect=[verdict(70), verdict(79, (False, False)), verdict(65), verdict(75)])
        result = answer_question("달걀", CHUNKS, Mock(return_value=self.draft), judge)
        self.assertEqual((result.status, result.sentences), ("insufficient", ()))

    def test_openai_sdk_arguments_for_generation_and_evaluation(self):
        openai = Mock()
        openai.embeddings.create.return_value.data = [
            SimpleNamespace(index=0, embedding=[1] + [0] * 1535)
        ]
        openai.responses.create.side_effect = [
            SimpleNamespace(status="completed", output_text=self.draft.model_dump_json()),
            SimpleNamespace(status="completed", output_text=verdict().model_dump_json()),
        ]
        with patch("rag.openai_client", return_value=openai), patch.dict(os.environ, {"EVAL_MODEL": "gpt-6.1-terra"}):
            self.assertEqual(len(embed(["냉이"])[0].strip("[]").split(",")), 1536)
            self.assertEqual(generate("달걀", [], ""), self.draft)
            self.assertEqual(evaluate("달걀", [], self.draft), verdict())
        self.assertEqual(openai.embeddings.create.call_args.kwargs["dimensions"], 1536)
        self.assertEqual(openai.embeddings.create.call_args.kwargs["model"], "text-embedding-3-large")
        self.assertEqual([call.kwargs["model"] for call in openai.responses.create.call_args_list],
                         ["gpt-6-luna", "gpt-6.1-terra"])

    def test_pdf_ocr_payload_keeps_only_requested_page(self):
        import base64
        from pypdf import PdfReader, PdfWriter

        writer = PdfWriter()
        writer.add_blank_page(90, 100)
        writer.add_blank_page(210, 297)
        output = io.BytesIO()
        writer.write(output)
        content = ocr_content(Path("source.pdf"), output.getvalue(), 2)
        decoded = base64.b64decode(content["file_data"].split(",", 1)[1])
        pdf = PdfReader(io.BytesIO(decoded))
        self.assertEqual((len(pdf.pages), int(pdf.pages[0].mediabox.width)), (1, 210))

    def test_ingest_keeps_zero_units_and_basis(self):
        rows = iter([("보고서",), ("식품명", "식품코드", "함량 기준량", "단백질(g)", "당류(g)", "나트륨(mg)"),
                     ("달걀, 삶은 것", "A001", "100 g", 12.58, 0, None)])
        section, = table_sections(rows, "자료")
        self.assertIn("100 g", section.body)
        self.assertIn("당류(g): 0", section.body)
        self.assertNotIn("나트륨(mg)", section.body)
        self.assertEqual(section.code, "A001")
        self.assertTrue(all(part for _, part in split_text("가" * 5000)))
        self.assertEqual(search_terms("달걀 A001 알려줘"), ["달걀", "a001"])

    def test_streamlit_submission_and_sources(self):
        from streamlit.testing.v1 import AppTest

        keys = {"OPENAI_API_KEY": "test", "DATABASE_URL": "test", "ANTHROPIC_API_KEY": ""}
        history = {}

        def save(user, chat, question, result, chunks):
            if chat is None:
                chat = len(history)
                history[user, chat] = []
            history[user, chat].append((question, result, chunks))
            return chat

        with (
            patch.dict(os.environ, keys),
            patch("accounts.authenticate", side_effect=lambda name, *_: {"student_a": 1, "student_b": 2}.get(name)),
            patch("accounts.list_chats", side_effect=lambda user: [
                (chat, turns[0][0]) for (owner, chat), turns in reversed(history.items()) if owner == user
            ]),
            patch("accounts.load_chat", side_effect=lambda user, chat: history[user, chat]),
            patch("accounts.save_turn", side_effect=save),
            patch("store.retrieve", return_value=CHUNKS) as search,
            patch("rag.answer_question", return_value=SimpleNamespace(
                status="partial", sentences=self.draft.sentences[:1])),
        ):
            page = AppTest.from_file("app.py").run()
            self.assertFalse(page.chat_input)
            page.text_input[0].set_value("student_a")
            page.text_input[1].set_value("test password")
            page.button[0].click().run()
            page.chat_input[0].set_value("달걀 단백질").run()
            self.assertFalse(page.exception)
            self.assertEqual(len(page.main.expander), 1)
            self.assertIn("식품성분 DB", page.main.expander[0].label)
            self.assertNotIn("출처에 없는 주장", "\n".join(item.value for item in page.text))
            self.assertEqual([button.label for button in page.sidebar.button], ["로그아웃", "새 채팅", "달걀 단백질"])
            page.chat_input[0].set_value("기준량이 얼마야?").run()
            self.assertEqual(len(page.chat_message), 4)
            page.sidebar.button(key="new_chat").click().run()
            self.assertFalse(page.chat_message)
            page.chat_input[0].set_value("메밀묵 성분").run()
            self.assertEqual([button.label for button in page.sidebar.button],
                             ["로그아웃", "새 채팅", "메밀묵 성분", "달걀 단백질"])
            page.sidebar.button(key="open_chat_0").click().run()
            self.assertFalse(page.exception)
            self.assertEqual(len(page.chat_message), 4)
            page.sidebar.button(key="logout").click().run()
            self.assertFalse(page.chat_message)
            page.text_input[0].set_value("student_b")
            page.text_input[1].set_value("test password")
            page.button[0].click().run()
            self.assertFalse(page.chat_message)
            self.assertEqual([button.label for button in page.sidebar.button], ["로그아웃", "새 채팅"])
            page.sidebar.button(key="logout").click().run()
            page.text_input[0].set_value("student_a")
            page.text_input[1].set_value("test password")
            page.button[0].click().run()
            page.sidebar.button(key="open_chat_0").click().run()
            self.assertEqual(len(page.chat_message), 4)
            self.assertEqual(search.call_count, 3)


if __name__ == "__main__":
    unittest.main()
