import io
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import os

from ingest import ocr_content, split_text, table_sections
from rag import (
    Chunk, Draft, Evaluation, Sentence, Verdict, answer_question, evaluate,
    fuse, generate,
)
from store import search_terms
from retrieval_models import embed, rerank


CHUNKS = [
    Chunk("one", "삶은 달걀, 100 g당 단백질 12.58 g", "식품성분 DB", "https://example.org/one", "7행"),
    Chunk("two", "곡류의 식생활 지침", "식생활 지침", "https://example.org/two", "2페이지"),
    Chunk("three", "근거 C", "다른 자료", "https://example.org/three", "3페이지"),
]


CATALOG = [("식품성분 DB", "공공기관", "https://example.org", "공공누리", 3)]


def verdict(score=95, supported=True, answers=True, quote="단백질 12.58 g"):
    return Evaluation(answers_question=answers, score=score, feedback="출처를 확인하세요.",
                      verdicts=[Verdict(sentence_index=0, supported=supported, quote=quote)])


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

    def test_exact_food_name_and_powder_are_distinct(self):
        plain = Chunk("p", "식품명: 메밀묵 | 식품 코드: A001\n에너지(kcal): 54", "DB", "", "27행")
        powder = Chunk("f", "식품명: 메밀묵, 가루 | 식품 코드: A002\n에너지(kcal): 371", "DB", "", "28행")
        rows = [powder, plain]
        def scores(*_):
            return [6, 5]
        self.assertEqual(rerank("메밀묵의 열량", rows, 0.5, scores), [plain])
        self.assertEqual(rerank("메밀묵 가루 열량", rows, 0.5, scores), [powder])
        self.assertEqual(rerank("A001 열량", rows, 0.5, scores), [plain])
        self.assertEqual(rerank("A001 열량", rows, 0.5, lambda *_: [-6, -5]), [])

    def test_failed_generation_is_not_reviewed(self):
        judge = Mock()
        result = answer_question("달걀", CHUNKS, Mock(side_effect=TimeoutError()), judge)
        self.assertEqual((result.status, result.sentences), ("generation_error", ()))
        judge.assert_not_called()

    def test_invalid_citations_never_reach_review(self):
        draft, judge = Mock(return_value=self.draft), Mock()
        result = answer_question("달걀", CHUNKS, draft, judge)
        self.assertEqual((result.status, result.sentences), ("insufficient", ()))
        self.assertEqual(draft.call_count, 2)
        judge.assert_not_called()

    def test_pass_stops_early(self):
        draft = Mock(return_value=Draft(sentences=self.draft.sentences[:1]))
        judge = Mock(return_value=verdict())
        answer = answer_question("달걀", CHUNKS, draft, judge)
        self.assertEqual((answer.status, answer.score, answer.attempts), ("ok", 95, 1))
        self.assertEqual(judge.call_count, 1)

    def test_empty_draft_is_not_evaluated(self):
        judge = Mock()
        result = answer_question("달걀", CHUNKS, Mock(return_value=Draft(sentences=[])), judge)
        self.assertEqual(result.status, "insufficient")
        judge.assert_not_called()

    def test_failed_review_does_not_expose_current_draft(self):
        draft = Mock(return_value=Draft(sentences=self.draft.sentences[:1]))
        failed = Mock(side_effect=RuntimeError("provider unavailable"))
        result = answer_question("달걀", CHUNKS, draft, failed)
        self.assertEqual((result.status, result.sentences), ("evaluation_error", ()))
        self.assertEqual(draft.call_count, 1)

    def test_evaluator_must_pass_all_conditions(self):
        good = Draft(sentences=self.draft.sentences[:1])
        for v in (verdict(79), verdict(supported=False), verdict(answers=False),
                  verdict(quote="실제로 없는 문구"), verdict(101), verdict(quote=" "),
                  verdict().model_copy(update={"verdicts": []})):
            with self.subTest(review=v):
                reply = answer_question("달걀", CHUNKS, Mock(return_value=good), Mock(return_value=v))
                self.assertEqual((reply.status, reply.sentences), ("insufficient", ()))

    def test_local_number_check_rejects_unverified_fact(self):
        draft = Draft(sentences=[Sentence(text="달걀 단백질은 50 g입니다.", chunk_ids=["one"])])
        result = answer_question("달걀", CHUNKS, Mock(return_value=draft), Mock(return_value=verdict()))
        self.assertFalse(result.sentences)

    def test_correction_pass_uses_feedback(self):
        draft = Mock(return_value=Draft(sentences=self.draft.sentences[:1]))
        judge = Mock(side_effect=[verdict(65), verdict()])
        result = answer_question("달걀", CHUNKS, draft, judge)
        self.assertEqual((result.status, result.attempts), ("ok", 2))
        self.assertEqual(draft.call_args.args[2], "출처를 확인하세요.")

    def test_embedding_prefixes_and_dimensions(self):
        model = Mock()
        model.embed.return_value = [[1] + [0] * 383]
        with patch("retrieval_models.embedding_model", return_value=model):
            self.assertEqual(len(json.loads(embed(["문서"])[0])), 384)
            embed(["질문"], query=True)
            self.assertEqual([c.args[0] for c in model.embed.call_args_list],
                             [["passage: 문서"], ["query: 질문"]])
            model.embed.return_value = [[0]*384]
            with self.assertRaises(ValueError):
                embed(["invalid"])

    def test_gpt_writes_and_claude_independently_checks(self):
        gpt, claude = Mock(), Mock()
        gpt.responses.create.return_value = SimpleNamespace(status="completed", output_text=self.draft.model_dump_json())
        reply = SimpleNamespace(stop_reason="end_turn", parsed_output=verdict())
        claude.messages.parse.return_value = reply
        with (patch("rag.openai_client", return_value=gpt),
              patch("rag.claude_client", return_value=claude),
              patch.dict(os.environ, {"OPENAI_MODEL": "test-gpt", "EVAL_MODEL": "test-claude"})):
            self.assertEqual(generate("달걀", [{"id": "one"}], ""), self.draft)
            self.assertEqual(evaluate("달걀", [{"id": "one"}], self.draft), verdict())
            gpt.responses.create.assert_called_once()
            self.assertEqual(gpt.responses.create.call_args.kwargs["model"], "test-gpt")
            kwargs = claude.messages.parse.call_args.kwargs
            self.assertEqual(kwargs["model"], "test-claude")
            self.assertIs(kwargs["output_format"], Evaluation)
            self.assertIn("draft", kwargs["messages"][0]["content"][0]["text"])
            reply.stop_reason = "max_tokens"
            with self.assertRaises(ValueError):
                evaluate("달걀", [], self.draft)

    def test_pdf_ocr_payload_keeps_only_requested_page(self):
        import base64
        from pypdf import PdfReader, PdfWriter

        writer = PdfWriter()
        writer.add_blank_page(90, 100)
        writer.add_blank_page(210, 297)
        output = io.BytesIO()
        writer.write(output)
        content = ocr_content(Path("source.pdf"), output.getvalue(), 2)
        self.assertEqual(content["type"], "document")
        self.assertEqual(content["source"]["media_type"], "application/pdf")
        decoded = base64.b64decode(content["source"]["data"])
        pdf = PdfReader(io.BytesIO(decoded))
        self.assertEqual((len(pdf.pages), int(pdf.pages[0].mediabox.width)), (1, 210))

    def test_claude_ocr_and_cache(self):
        from ingest import ocr_page, OCRPage
        from unittest.mock import MagicMock
        con, client = MagicMock(), Mock()
        con.execute.return_value.fetchone.return_value = None
        client.messages.parse.return_value = SimpleNamespace(
            stop_reason="end_turn", parsed_output=OCRPage(text="원문", unreadable=[]))
        with patch("rag.claude_client", return_value=client):
            self.assertEqual(ocr_page(con, Path("x.png"), b"image", "f", 1), ("원문", [], None))
            args = client.messages.parse.call_args.kwargs
            self.assertIs(args["output_format"], OCRPage)
            block = args["messages"][0]["content"][0]
            self.assertEqual((block["type"], block["source"]["media_type"]), ("image", "image/png"))
            con.execute.return_value.fetchone.return_value = ("원문", [], None)
            ocr_page(con, Path("x.png"), b"image", "f", 1)
            client.messages.parse.assert_called_once()

    def test_numeric_ocr_requires_human_review(self):
        from ingest import sections
        with patch("ingest.ocr_page",return_value=("100 g", [], None)):
            with self.assertRaisesRegex(ValueError, "검수 대기"):
                list(sections(None, Path("example.jpg"), b"test", {}))

    def test_shared_file_cannot_override_db(self):
        from tempfile import TemporaryDirectory
        from settings import load_settings
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True), patch("settings.ROOT", Path(tmp)):
            (Path(tmp)/".env").write_text("DATABASE_URL=own\nAI_KEYS_FILE=shared.env\n", encoding="utf-8")
            (Path(tmp)/"shared.env").write_text("DATABASE_URL=other\nOPENAI_API_KEY=test\nOTHER=test\n", encoding="utf-8")
            load_settings()
            self.assertEqual(os.getenv("DATABASE_URL"), "own")
            self.assertEqual(os.getenv("OPENAI_API_KEY"), "test")
            self.assertNotIn("OTHER", os.environ)

    def test_authenticated_chat_with_no_matches_skips_both_providers(self):
        from streamlit.testing.v1 import AppTest
        history = []
        def save(uid, chat, prompt, result, chunks):
            history.append((prompt, result, chunks))
            return 100

        with (
            patch.dict(os.environ, {"DATABASE_URL":"test", "ANTHROPIC_API_KEY":"test", "OPENAI_API_KEY":"test"}),
            patch("accounts.authenticate", return_value=1),
            patch("accounts.get_access", return_value="member"),
            patch("accounts.list_chats", side_effect=lambda uid: [(100, history[0][0])] if history else []),
            patch("accounts.load_chat", side_effect=lambda uid, chat: history),
            patch("accounts.save_turn", side_effect=save),
            patch("store.source_catalog", return_value=CATALOG),
            patch("store.retrieve", return_value=[]),
            patch("rag.openai_client") as gpt, patch("rag.claude_client") as claude,
        ):
            page = AppTest.from_file("app.py", default_timeout=10).run()
            page.text_input[0].set_value("user1")
            page.text_input[1].set_value("test password")
            page.button[0].click().run()
            page.chat_input[0].set_value("내일 서울의 날씨는?").run()
            self.assertFalse(page.exception)
            self.assertTrue(any("관련 자료를 찾지 못했습니다" in e.value for e in page.info))
            gpt.assert_not_called()
            claude.assert_not_called()
            page.sidebar.button(key="new_chat").click().run()
            self.assertEqual(len(page.chat_message), 0)

    def test_login_is_required_even_for_localhost(self):
        import streamlit as st
        from streamlit.testing.v1 import AppTest
        with (patch.dict(os.environ, {"LOCAL_GUEST":"1","DATABASE_URL":"test"}),
              patch("accounts.list_chats") as chats,
              patch("store.retrieve") as search):
            for address in [None, "127.0.0.1", "192.0.2.1"]:
                with self.subTest(ip=address), patch.object(type(st.context), "ip_address", property(lambda _:address)):
                    page = AppTest.from_file("app.py").run()
                    self.assertFalse(page.exception)
                    self.assertFalse(page.chat_input)
                    self.assertEqual(len(page.text_input), 2)
                    self.assertFalse(page.sidebar.button)
            chats.assert_not_called()
            search.assert_not_called()

    def test_permissions_checked_on_every_rerun(self):
        from streamlit.testing.v1 import AppTest
        from rag import Answer
        with (patch.dict(os.environ, {"DATABASE_URL":"test"}),
              patch("accounts.authenticate", return_value=1),
              patch("accounts.get_access", return_value="read_only") as role,
              patch("accounts.list_chats", return_value=[(1, "나의 질문")]),
              patch("accounts.load_chat", return_value=[("나의 질문",Answer("no_sources"),[])]),
              patch("store.source_catalog", return_value=CATALOG),
              patch("store.retrieve") as search, patch("accounts.save_turn") as save):
            page = AppTest.from_file("app.py").run()
            page.text_input[0].set_value("user1")
            page.text_input[1].set_value("test password")
            page.button[0].click().run()
            self.assertFalse(page.exception)
            self.assertFalse(page.chat_input)
            self.assertNotIn("새 채팅", [b.label for b in page.sidebar.button])
            page.sidebar.button(key="open_chat_1").click().run()
            self.assertEqual(len(page.chat_message), 2)
            role.return_value = "disabled"
            page.run()
            self.assertFalse(page.exception)
            self.assertFalse(page.chat_message)
            self.assertEqual(len(page.text_input), 2)
            search.assert_not_called()
            save.assert_not_called()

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

        keys = {"OPENAI_API_KEY": "test", "DATABASE_URL": "test", "ANTHROPIC_API_KEY": "test", "LOCAL_GUEST": "0"}
        history = {}

        def save(user, chat, question, result, chunks):
            if chat is None:
                chat = len(history)
                history[user, chat] = []
            history[user, chat].append((question, result, chunks))
            return chat

        with (
            patch.dict(os.environ, keys),
            patch("store.source_catalog", return_value=CATALOG),
            patch("accounts.authenticate", side_effect=lambda name, *_: {"user1": 1, "user2": 2}.get(name)),
            patch("accounts.get_access", return_value="member"),
            patch("accounts.list_chats", side_effect=lambda user: [
                (chat, turns[0][0]) for (owner, chat), turns in reversed(history.items()) if owner == user
            ]),
            patch("accounts.load_chat", side_effect=lambda user, chat: history[user, chat]),
            patch("accounts.save_turn", side_effect=save),
            patch("store.retrieve", return_value=CHUNKS) as search,
            patch("rag.answer_question", return_value=SimpleNamespace(
                status="ok", score=95, sentences=self.draft.sentences[:1])),
        ):
            page = AppTest.from_file("app.py").run()
            self.assertFalse(page.chat_input)
            page.text_input[0].set_value("user1")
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
            page.sidebar.text_input(key="chat_filter").set_value("달걀").run()
            self.assertNotIn("메밀묵 성분", [b.label for b in page.sidebar.button])
            page.sidebar.button(key="open_chat_0").click().run()
            self.assertFalse(page.exception)
            self.assertEqual(len(page.chat_message), 4)
            page.sidebar.button(key="logout").click().run()
            self.assertFalse(page.chat_message)
            page.text_input[0].set_value("user2")
            page.text_input[1].set_value("test password")
            page.button[0].click().run()
            self.assertFalse(page.chat_message)
            self.assertEqual([button.label for button in page.sidebar.button], ["로그아웃", "새 채팅"])
            page.sidebar.button(key="logout").click().run()
            page.text_input[0].set_value("user1")
            page.text_input[1].set_value("test password")
            page.button[0].click().run()
            page.sidebar.button(key="open_chat_0").click().run()
            self.assertEqual(len(page.chat_message), 4)
            self.assertEqual(search.call_count, 3)


if __name__ == "__main__":
    unittest.main()
