import logging
import os
from pathlib import Path
from urllib.parse import urlsplit

import streamlit as st
from dotenv import load_dotenv
from openai import RateLimitError

from accounts import authenticate, list_chats, load_chat, save_turn, username_key
from rag import Answer, answer_question
from store import retrieve

logger = logging.getLogger(__name__)


def select_chat(chat_id):
    st.session_state.active_chat = chat_id


def logout():
    st.session_state.clear()


def show_sources(chunks, numbers):
    st.caption("출처")
    sources = (item for item in chunks if item.id in numbers)
    for chunk in sorted(sources, key=lambda item: numbers[item.id]):
        with st.expander(f"[{numbers[chunk.id]}] {chunk.title} · {chunk.locator}"):
            st.text(chunk.publisher)
            st.text(chunk.text)
            if urlsplit(chunk.url).scheme in {"http", "https"}:
                st.link_button("원본 자료", chunk.url)


def show_turn(question, result, chunks, *, show_question=True):
    if show_question:
        st.chat_message("user").text(question)
    with st.chat_message("assistant", avatar=":material/menu_book:"):
        if result.status == "no_sources":
            st.info("관련 자료를 찾지 못했습니다.")
        elif result.status == "insufficient":
            st.info("자료에서 질문에 답할 근거를 확인하지 못했습니다.")
        elif result.status == "search_error":
            st.error("검색을 완료하지 못했습니다. 잠시 후 다시 시도해 주세요.")
        elif result.status == "embedding_quota":
            st.warning("OpenAI API 크레딧이 소진되어 의미 검색과 답변 작성을 진행할 수 없습니다.")
            if chunks:
                st.info("키워드 검색에서 찾은 관련 원문을 출처와 함께 표시합니다.")
                show_sources(chunks, {chunk.id: number for number, chunk in enumerate(chunks, 1)})
        elif result.status == "error":
            st.error("답변 작성 또는 평가를 완료하지 못했습니다. 잠시 후 다시 시도해 주세요.")
        else:
            if result.status == "partial":
                st.info("자료에서 확인된 내용만 표시합니다.")
            used = {}
            for sentence in result.sentences:
                numbers = []
                for chunk_id in dict.fromkeys(sentence.chunk_ids):
                    used.setdefault(chunk_id, len(used) + 1)
                    numbers.append(f"[{used[chunk_id]}]")
                st.text(f"{sentence.text} {' '.join(numbers)}")
            show_sources(chunks, used)


load_dotenv(Path(__file__).with_name(".env"), encoding="utf-8-sig", interpolate=False)
st.set_page_config(page_title="영양·건강 자료 검색", layout="centered", initial_sidebar_state="auto")
st.html("""
<style>
    div[data-testid="stMainBlockContainer"] {
        max-width: 54rem;
        padding-top: clamp(3rem, 7vh, 6rem);
    }
    .st-key-chat_sidebar [data-testid="stButton"] button {
        justify-content: flex-start;
        text-align: left;
        min-height: 2.65rem;
        border-radius: 0.65rem;
    }
    .st-key-new_chat button {
        background: color-mix(in srgb, #1b9579 18%, transparent);
        border-color: color-mix(in srgb, #1b9579 60%, transparent);
    }
    .st-key-chat_history [data-testid="stButton"] button {
        border-color: transparent;
    }
    .st-key-chat_history [data-testid="stButton"] button:hover,
    .st-key-chat_history .st-key-active_row [data-testid="stButton"] button {
        background: color-mix(in srgb, #1b9579 15%, transparent);
        border-color: color-mix(in srgb, #1b9579 35%, transparent);
    }
    .st-key-chat_history [data-testid="stButton"] button p {
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    [data-testid="stChatMessage"] [data-testid="stText"] {
        white-space: pre-wrap;
        overflow-wrap: anywhere;
    }
</style>
""")

with st.sidebar:
    with st.expander("개인정보 처리 안내"):
        st.write(
            "계정 확인에는 아이디와 비밀번호 해시를, 대화 목록에는 질문·답변·출처를 "
            "Neon에 저장합니다. 로그인 요청을 제한하기 위해 아이디와 접속 주소를 기록합니다. "
            "질문과 검색한 자료는 검색·답변 검증을 위해 OpenAI API에 전달됩니다. "
            "로그아웃하면 현재 로그인 세션이 끝납니다. 기록 삭제는 실습 운영자에게 요청할 수 있습니다."
        )

if not os.getenv("DATABASE_URL"):
    st.info("서버 설정이 필요합니다. DATABASE_URL")
    st.stop()

user_id = st.session_state.get("user_id")
if user_id is None:
    st.title("영양·건강 자료 검색")
    with st.form("login", clear_on_submit=True):
        username = st.text_input("아이디", max_chars=32)
        password = st.text_input("비밀번호", type="password", max_chars=128)
        submitted = st.form_submit_button("로그인", type="primary")
    if submitted:
        try:
            user_id = authenticate(username, password, st.context.ip_address or "local")
        except Exception:
            st.error("로그인을 처리할 수 없습니다. 서버 연결을 확인해 주세요.")
            st.stop()
        if user_id is None:
            st.error("로그인하지 못했습니다. 입력값을 확인하거나 잠시 후 다시 시도해 주세요.")
        else:
            st.session_state.user_id = user_id
            st.session_state.username = username_key(username)
            select_chat(None)
            st.rerun()
    st.stop()

st.session_state.setdefault("active_chat", None)
active_chat = st.session_state.active_chat
with st.sidebar:
    st.text(st.session_state.username)
    st.button("로그아웃", key="logout", on_click=logout)
try:
    chats = dict(list_chats(user_id))
    if active_chat not in chats:
        active_chat = None
        select_chat(None)
    turns = load_chat(user_id, active_chat) if active_chat is not None else []
except Exception:
    st.error("대화 기록을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.")
    st.stop()

with st.sidebar, st.container(key="chat_sidebar"):
    st.button("새 채팅", key="new_chat", icon=":material/edit_square:", width="stretch",
              on_click=select_chat, args=(None,))
    st.divider()
    st.header("대화 목록")
    with st.container(key="chat_history", gap="xxsmall"):
        if not chats:
            st.caption("질문을 보내면 여기에 대화가 표시됩니다.")
        for chat_id, first_question in chats.items():
            label = first_question if len(first_question) <= 30 else first_question[:29] + "…"
            with st.container(key="active_row" if chat_id == active_chat else None):
                st.button(label, key=f"open_chat_{chat_id}", help=first_question, icon=":material/chat_bubble:",
                          width="stretch", on_click=select_chat, args=(chat_id,))

st.title("영양·건강 자료 검색")
if active_chat is None:
    st.caption("식품 성분과 식생활 지침을 질문하면 공공데이터에서 근거와 출처를 찾아드립니다.")

missing = [key for key in ("OPENAI_API_KEY",) if not os.getenv(key)]
if missing:
    st.info("서버 설정이 필요합니다. " + ", ".join(missing))

for turn in turns:
    show_turn(*turn)

prompt = st.chat_input("식품의 영양성분이나 식생활 지침을 질문해 보세요",
                       key=f"question_{active_chat}", max_chars=1500, disabled=bool(missing))
if prompt and (question := prompt.strip()):
    st.chat_message("user").text(question)
    chunks = []
    try:
        threshold = float(os.getenv("BGE_MIN_SCORE", "0.25"))
        if not 0 < threshold < 1:
            raise ValueError("BGE_MIN_SCORE must be between zero and one")
        with st.spinner("자료를 검색하고 답변의 근거를 확인하고 있습니다."):
            chunks = retrieve(question, threshold)
            result = answer_question(question, chunks)
    except RateLimitError as exc:
        result = Answer("search_error")
        if exc.code in {"credit_balance_exhausted", "insufficient_quota"}:
            result = Answer("embedding_quota")
            try:
                chunks = retrieve(question, threshold, keyword_only=True)
            except Exception as fallback_error:
                logger.warning("Keyword fallback failed (%s)", type(fallback_error).__name__)
    except Exception as exc:
        logger.warning("Chat retrieval failed (%s)", type(exc).__name__)
        result = Answer("search_error")

    try:
        select_chat(save_turn(user_id, active_chat, question, result, chunks))
    except Exception:
        st.error("이 대화를 저장하지 못했습니다.")
        show_turn(question, result, chunks, show_question=False)
    else:
        st.rerun()
