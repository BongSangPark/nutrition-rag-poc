import os
from pathlib import Path
from urllib.parse import urlsplit

import streamlit as st
from dotenv import load_dotenv

from rag import Answer, answer_question
from store import retrieve


def select_chat(chat_id):
    st.session_state.active_chat = chat_id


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
            st.caption("출처")
            sources = (item for item in chunks if item.id in used)
            for chunk in sorted(sources, key=lambda item: used[item.id]):
                with st.expander(f"[{used[chunk.id]}] {chunk.title} · {chunk.locator}"):
                    st.text(chunk.publisher)
                    st.text(chunk.text)
                    if urlsplit(chunk.url).scheme in {"http", "https"}:
                        st.link_button("원본 자료", chunk.url)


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

st.session_state.setdefault("chats", {})
st.session_state.setdefault("active_chat", None)
chats = st.session_state.chats
active_chat = st.session_state.active_chat

with st.sidebar, st.container(key="chat_sidebar"):
    st.button("새 채팅", key="new_chat", icon=":material/edit_square:", width="stretch",
              on_click=select_chat, args=(None,))
    st.divider()
    st.header("대화 목록")
    with st.container(key="chat_history", gap="xxsmall"):
        if not chats:
            st.caption("질문을 보내면 여기에 대화가 표시됩니다.")
        for chat_id in reversed(chats):
            first_question = " ".join(chats[chat_id][0][0].split())
            label = first_question if len(first_question) <= 30 else first_question[:29] + "…"
            with st.container(key="active_row" if chat_id == active_chat else None):
                st.button(label, key=f"open_chat_{chat_id}", help=first_question, icon=":material/chat_bubble:",
                          width="stretch", on_click=select_chat, args=(chat_id,))

st.title("영양·건강 자료 검색")
if active_chat is None:
    st.caption("식품 성분과 식생활 지침을 질문하면 공공데이터에서 근거와 출처를 찾아드립니다.")

missing = [key for key in ("DATABASE_URL", "OPENAI_API_KEY") if not os.getenv(key)]
if missing:
    st.info("서버 설정이 필요합니다. " + ", ".join(missing))

for turn in chats.get(active_chat, []):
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
    except Exception:
        result = Answer("search_error")

    turn = (question, result, chunks)
    if active_chat is None:
        chat_id = len(chats)
        chats[chat_id] = [turn]
        select_chat(chat_id)
        st.rerun()
    chats[active_chat].append(turn)
    show_turn(*turn, show_question=False)
