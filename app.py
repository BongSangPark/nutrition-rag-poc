import html
import logging
import os
import re
from urllib.parse import urlsplit

import streamlit as st

from accounts import ACCESS_LEVELS, authenticate, get_access, list_chats, load_chat, save_turn, username_key
from rag import Answer, answer_question
from settings import API_KEYS, load_settings
from store import retrieve, source_catalog

logger = logging.getLogger(__name__)
SUGGESTIONS = (
    ("메밀묵 100g의 열량과 단백질은 얼마인가요?", "rice_bowl"),
    ("식생활지침에서 권장하는 과일과 채소 섭취량은?", "nutrition"),
    ("2025년 탄수화물 에너지 적정 비율은 어떻게 바뀌었나요?", "article"),
)


def select_chat(chat_id):
    st.session_state.active_chat = chat_id


def logout():
    st.session_state.clear()


@st.cache_data(ttl=30, show_spinner=False)
def catalog():
    return source_catalog()


def show_sources(chunks, numbers):
    if not numbers:
        return
    st.caption(f"참고한 원문 {len(numbers)}건")
    sources = (item for item in chunks if item.id in numbers)
    for chunk in sorted(sources, key=lambda item: numbers[item.id]):
        with st.expander(f"[{numbers[chunk.id]}] {chunk.title} · {chunk.locator}"):
            st.caption(chunk.publisher)
            st.text(chunk.text)
            if urlsplit(chunk.url).scheme in {"http", "https"}:
                st.link_button("원본 자료 열기", chunk.url, icon=":material/open_in_new:")


def show_turn(question, result, chunks, *, show_question=True):
    if show_question:
        st.chat_message("user").text(question)
    with st.chat_message("assistant", avatar=":material/menu_book:"):
        if result.status == "no_sources":
            st.info("관련 자료를 찾지 못했습니다. 식품명이나 궁금한 영양소를 구체적으로 적어 주세요.")
        elif result.status == "insufficient":
            st.info("자료에서 질문에 답할 충분한 근거를 확인하지 못했습니다.")
        elif result.status == "search_error":
            st.error("자료 검색을 완료하지 못했습니다. 잠시 후 다시 시도해 주세요.")
        elif result.status in {"missing_keys", "generation_error", "evaluation_error", "embedding_quota"}:
            message = {
                "missing_keys": "GPT와 Claude의 API 키가 모두 필요합니다.",
                "generation_error": "GPT 답변을 받지 못했습니다.",
                "evaluation_error": "Claude 검수를 완료하지 못해 초안을 표시하지 않습니다.",
                "embedding_quota": "모델 사용 한도를 확인해 주세요.",
            }[result.status]
            st.warning(message + " 검색한 원문만 표시합니다.")
            show_sources(chunks, {c.id: i for i, c in enumerate(chunks, 1)})
        elif result.status == "ok" and result.sentences:
            used = {}
            for sentence in result.sentences:
                refs = []
                for chunk_id in dict.fromkeys(sentence.chunk_ids):
                    used.setdefault(chunk_id, len(used) + 1)
                    refs.append(f"[{used[chunk_id]}]")
                st.text(f"{sentence.text} {' '.join(refs)}")
            if result.score is not None:
                st.caption(f"GPT 작성  ·  Claude 근거 검수 통과  ·  {result.score}점")
            show_sources(chunks, used)
        else:
            st.info("검증된 답변을 표시할 수 없습니다.")


def login():
    with st.sidebar:
        st.markdown("**채팅 목록**")
        st.caption("로그인하면 내 채팅이 여기에 표시됩니다.")
        st.divider()
        st.caption("공공자료는 함께 검색하고, 대화는 계정별로 따로 보관합니다.")
    st.html('<h1 class="library-heading">영양 자료실 로그인</h1>'
            '<p class="library-caption">내 계정으로 로그인해 질문하거나 이전 채팅을 이어가세요.</p>')
    with st.form("login", clear_on_submit=True):
        username = st.text_input("아이디", placeholder="아이디를 입력하세요", max_chars=32)
        password = st.text_input("비밀번호", placeholder="비밀번호를 입력하세요", type="password", max_chars=128)
        submitted = st.form_submit_button("로그인", type="primary", width="stretch")
    if not submitted:
        return
    try:
        user_id = authenticate(username, password, st.context.ip_address or "local")
    except Exception:
        st.error("로그인을 처리할 수 없습니다. 서버 연결을 확인해 주세요.")
        return
    if user_id is None:
        st.error("로그인할 수 없습니다. 입력한 정보와 계정 상태를 확인해 주세요.")
        return
    st.session_state.clear()
    st.session_state.user_id = user_id
    st.session_state.username = username_key(username)
    select_chat(None)
    st.rerun()


def new_chat():
    select_chat(None)
    st.session_state.chat_filter = ""


def chat_menu(chats, active_chat, access):
    name = html.escape(st.session_state.username)
    with st.container(key="account", gap="xxsmall"):
        st.html(f'<div class="account-name">{name} <span>{ACCESS_LEVELS[access]}</span></div>')
        st.button("로그아웃", key="logout", icon=":material/logout:", type="tertiary", on_click=logout)
    if access == "member":
        st.button("새 채팅", key="new_chat", icon=":material/add:", width="stretch",
                  type="primary", on_click=new_chat)
    st.html(f'<div class="chat-list-title">채팅 목록 <span>{len(chats)}</span></div>')
    if not chats:
        st.caption("아직 저장한 채팅이 없습니다.")
        return
    query = st.text_input("채팅 제목 검색", key="chat_filter", placeholder="채팅 제목 검색",
                          icon=":material/search:", label_visibility="collapsed", max_chars=100).strip().casefold()
    visible = [(cid, title) for cid, title in chats.items() if query in title.casefold()]
    if not visible:
        st.caption("검색한 제목과 일치하는 채팅이 없습니다.")
        return
    with st.container(key="chat_history", height=320 if len(visible) > 6 else "content",
                      border=False, gap="xxsmall"):
        for chat_id, first_question in visible:
            clean = " ".join(first_question.split())
            title = clean[:32] + ("…" if len(clean) > 32 else "")
            active = chat_id == active_chat
            with st.container(key="active_row" if active else None):
                st.button(escape_markdown(title), key=f"open_chat_{chat_id}", help=escape_markdown(clean),
                          width="stretch", icon=":material/chat:" if active else ":material/chat_bubble_outline:",
                          on_click=select_chat, args=(chat_id,))


def escape_markdown(text):
    return re.sub(r"([\\`*_\[\]<>~|])", r"\\\1", text)


def request_answer(question):
    try:
        threshold = float(os.getenv("BGE_MIN_SCORE") or "0.5")
        with st.spinner("키워드와 의미로 검색하고 BGE로 관련성을 확인하고 있어요."):
            chunks = retrieve(question, threshold)
    except Exception as exc:
        logger.warning("Search failed (%s)", type(exc).__name__)
        return Answer("search_error"), []
    if not chunks:
        return Answer("no_sources"), []
    if any(not os.getenv(key) for key in API_KEYS):
        return Answer("missing_keys"), chunks
    with st.spinner("GPT가 원문을 바탕으로 작성하고 Claude가 문장별 근거를 확인하고 있어요."):
        result = answer_question(question, chunks)
    return result, chunks


load_settings()
st.set_page_config(page_title="영양 자료실", page_icon=":material/eco:", layout="centered",
                   initial_sidebar_state="expanded")
st.html("""
<style>
    [data-testid="stMainBlockContainer"] {
        max-width: 51rem; padding-top: clamp(3rem, 9vh, 7rem);
    }
    [data-testid="stSidebar"] { border-right: 1px solid #e3ece6; }
    [data-testid="stSidebar"] button p, [data-testid="stMain"] button p { text-align: left; }
    [data-testid="stSidebar"] [data-testid="stButton"] button, .st-key-prompts button {
        justify-content: flex-start; border-radius: 0.8rem; min-height: 2.8rem;
    }
    .st-key-prompts button {
        background: white; border: 1px solid #d8e6df; padding: 1rem; min-height: 3.8rem;
        gap: 0.8rem;
    }
    .st-key-prompts button:hover { background: #f4faf7; border-color: #82b7a2; }
    .st-key-prompts [data-testid="stIconMaterial"] { color: #14745a; }
    .st-key-chat_history button { background: transparent; border-color: transparent; }
    .st-key-chat_history .st-key-active_row button { background: #dfeee7; }
    .st-key-chat_history button p { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    [data-testid="stChatMessage"] [data-testid="stText"] {
        white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.75;
        font-family: inherit; font-size: 1rem;
    }
    [data-testid="stChatInput"] { border-radius: 1rem; border: 1px solid #c1d9cc; }
    .library { display:flex;align-items:center;gap:.6rem;font-size:1.23rem;font-weight:750; }
    .brand-mark {
        background: #14745a; width: 2rem; height: 2rem; border-radius: .6rem;
        position: relative; flex: none;
    }
    .brand-mark::before,.brand-mark::after {
        content: ""; position: absolute; width: .68rem; height: .9rem;
        background: #cbf3d9; border-radius: 90% 0; top: .4rem; left: 1rem;
    }
    .brand-mark::after { transform: scaleX(-1); left: .35rem; top: .78rem; background: #fff; }
    .st-key-account { padding:.8rem 1rem .5rem; border:1px solid #d7e8df;
        background:white; border-radius: .9rem; }
    .account-name,.chat-list-title { display:flex;align-items:center;justify-content:space-between;
        font-size:1rem;font-weight:700;overflow-wrap:anywhere;gap:.7rem; }
    .account-name span,.chat-list-title span {
        font-size:.79rem; font-weight:600; color:#14674f; padding:.18rem .6rem;
        border-radius:2rem; background:#e5f4ec; flex:none;
    }
    .chat-list-title { margin-top:.75rem; }
    .st-key-account [data-testid="stButton"] button { min-height:1.85rem;padding-left:0; }
    .st-key-chat_history [data-testid="stButton"] button { text-align:left; }
    .st-key-chat_history [data-testid="stButton"] button:hover {
        background:#e8f4ee;color:#17573f;border-color:transparent;
    }
    [data-testid="stForm"] { max-width:32rem; padding:1.45rem; border-radius:1.2rem; }
    [data-testid="stForm"] [data-testid="stFormSubmitButton"] button { min-height:2.85rem; }
    .library-heading { font-size:clamp(1.65rem,3.1vw,2.25rem); font-weight:750;
        line-height:1.35; letter-spacing:-.05em; margin:.45rem 0 .7rem; color:#183e33; }
    .library-caption { color:#526b62; line-height:1.7; font-size:1rem; margin-bottom:1.5rem; }
</style>
""")

with st.sidebar:
    st.html('<div class="library"><span class="brand-mark" aria-hidden="true"></span> 영양 자료실</div>')

if not os.getenv("DATABASE_URL"):
    st.error("프로젝트의 DATABASE_URL 설정을 확인해 주세요.")
    st.stop()

user_id = st.session_state.get("user_id")
if user_id is None:
    login()
    st.stop()

active_chat = st.session_state.setdefault("active_chat", None)
try:
    access = get_access(user_id)
    if access not in {"member", "read_only"}:
        logout()
        st.rerun()
    chats = dict(list_chats(user_id))
    if active_chat not in chats:
        active_chat = None
        select_chat(None)
    turns = load_chat(user_id, active_chat) if active_chat is not None else []
    sources = catalog()
except Exception as exc:
    logger.warning("Database unavailable (%s)", type(exc).__name__)
    st.error("자료실에 연결할 수 없습니다. 로컬 PostgreSQL 연결과 테이블을 확인해 주세요.")
    st.button("로그아웃", on_click=logout)
    st.stop()

with st.sidebar:
    chat_menu(chats, active_chat, access)
    st.divider()
    with st.expander(f"공공자료 {len(sources)}종", icon=":material/menu_book:"):
        st.caption(f"검색 가능한 원문 조각 {sum(row[4] for row in sources):,}개")
        for title, publisher, url, license_name, _ in sources:
            if urlsplit(url).scheme in {"http", "https"}:
                st.link_button(title.removesuffix(" 개정 보도자료"), url, icon=":material/open_in_new:",
                               type="tertiary", help=f"{title} · {publisher} · {license_name}")
    with st.expander("검색과 개인정보 안내", icon=":material/info:"):
        st.write("키워드와 의미 검색 결과를 RRF로 합친 뒤 BGE가 다시 정렬합니다. "
                 "관련 기준을 통과한 원문이 있을 때만 질문과 근거를 OpenAI와 Anthropic에 보냅니다.")
        st.write("대화와 출처는 이 계정의 기록으로 로컬 DB에 저장됩니다. "
                 "로그인 시도 제한에 아이디와 접속 주소를 사용합니다. 민감한 정보는 입력하지 마세요.")

if access == "read_only":
    st.info("읽기 전용 계정입니다. 왼쪽 채팅 목록에서 이전 대화를 선택할 수 있습니다.")
    for turn in turns:
        show_turn(*turn)
    st.stop()

if not sources:
    st.info("아직 적재한 공공자료가 없습니다. 자료를 적재한 뒤 다시 열어 주세요.")
    st.stop()
if any(not os.getenv(key) for key in API_KEYS):
    st.info("현재는 원문 검색만 가능합니다. 두 API 키를 설정하고 앱을 재시작하면 검증된 답변을 받을 수 있습니다.")

suggested = None
if not turns:
    st.html('<h1 class="library-heading">식품과 영양, 무엇이 궁금하세요?</h1>'
            '<p class="library-caption">공공자료에서 근거를 찾아 원문과 함께 답변합니다.<br>'
            '근거가 부족하면 답을 추측하지 않습니다.</p>')
    st.caption("이런 질문을 해보세요")
    with st.container(key="prompts", gap="small"):
        for idx, (example, icon) in enumerate(SUGGESTIONS):
            if st.button(example, icon=f":material/{icon}:", key=f"ask_{idx}", width="stretch"):
                suggested = example
else:
    for turn in turns:
        show_turn(*turn)

prompt = st.chat_input("식품명이나 식생활 지침을 질문하세요",
                       key=f"question_{active_chat}", max_chars=1500)
question = (prompt or suggested or "").strip()
if question:
    st.chat_message("user").text(question)
    result, chunks = request_answer(question)
    try:
        selected = save_turn(user_id, active_chat, question, result, chunks)
        select_chat(selected)
    except PermissionError:
        select_chat(None)
        st.rerun()
    except Exception:
        st.error("이 대화를 저장하지 못했습니다.")
        show_turn(question, result, chunks, show_question=False)
    else:
        st.rerun()
