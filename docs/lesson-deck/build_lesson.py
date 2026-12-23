"""강사용 HTML과 발표자 메모를 뺀 공개 교안을 생성합니다."""

import argparse
import base64
from html import escape
from pathlib import Path

from build_and_copy import copy_for_publish
from deck_engine import Deck, checklist, code, flow, grid, line, link, source, svg_text


DOCS = Path(__file__).resolve().parents[1]
TITLE = "로그인부터 RAG 답변까지"
BRANCH = "lecture/session-rag"
MERGE_DOCS = "https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/about-merge-methods-on-github"
COMPARE_DOCS = "https://docs.github.com/en/pull-requests/how-tos/commit-changes/comparing-commits"
GIT_DOCS = "https://git-scm.com/docs/git-rev-list"
REPO = "https://github.com/DevYeop/nutrition-rag-poc"
CHAPTERS = {
    "start": "전체 흐름",
    "session": "로그인과 대화",
    "rag": "벡터 검색과 원문",
    "git": "GitHub 브랜치와 PR",
    "practice": "실습",
}
CSS = """
.big{font-size:clamp(2.4rem,5.8vw,4.8rem);word-break:keep-all}
.ttl{font-size:clamp(1.5rem,3.45vw,3.25rem);word-break:keep-all}
.pv > .sub2{font-size:clamp(1rem,2vw,1.65rem)}
.cd{min-width:0}.cd .s{overflow-wrap:anywhere}
.split .pv{gap:clamp(.55rem,1.3vh,.85rem)}
.capture-row{display:grid;grid-template-columns:1fr 1fr;gap:16px;width:100%}
.capture-row figure{margin:0;min-width:0}
.capture-row figcaption{font-size:1rem;margin-bottom:8px}
.capture-row .shot{width:100%;max-height:38vh;object-position:top}
.shot{max-height:53vh}
.git-tree{width:min(100%,780px);height:auto;flex:none;max-height:36vh}
.git-tree .edge{stroke:#8796a9;stroke-width:3;fill:none}
.git-tree .shared{fill:#24303d;stroke:#8796a9;stroke-width:2}
.git-tree .feature{fill:#223d54;stroke:#76b8ff;stroke-width:2}
.git-tree .base{fill:#203c35;stroke:#78d9ac;stroke-width:2}
.tally{display:flex;gap:.7rem;flex-wrap:wrap}
.tally span{background:#24303d;border-radius:.45rem;padding:.3em .62em;font:700 1.1rem var(--fm)}
@media(max-width:650px){.capture-row{gap:6px}.tally span{font-size:.82rem}}
"""


def shot(name, description):
    data = base64.b64encode((DOCS / "images" / name).read_bytes()).decode("ascii")
    return f'<img class="shot" src="data:image/png;base64,{data}" alt="{escape(description)}">'


def checked(label, url):
    return source(link(label, url), "2026-12-23 확인")


def git_tree(mode):
    """브랜치 이름이 가리키는 커밋과 공통 조상을 같은 위치에 그립니다."""
    edges = ['<path class="edge" d="M95 166 H477"/>']
    nodes = [(95, 166, "O", "shared"), (286, 166, "A", "feature"), (477, 166, "B", "feature")]
    labels = [(477, 212, BRANCH, "#76b8ff")]
    if mode == "before":
        labels.append((95, 108, "main", "#78d9ac"))
        description = "main은 O를, 실습 브랜치는 O에서 이어진 A와 B 중 B를 가리킵니다."
    else:
        edges.append('<path class="edge" d="M95 166 C185 60 290 60 681 60"/>')
        commit = "M" if mode == "merge" else "S"
        nodes.append((681, 60, commit, "base"))
        labels.append((681, 23, "main", "#78d9ac"))
        if mode == "merge":
            edges.append('<path class="edge" d="M477 166 C560 166 600 60 681 60"/>')
            description = "머지 커밋 M은 O와 B를 부모로 가집니다. main은 M, 실습 브랜치는 B를 가리킵니다."
        else:
            description = "main의 S와 실습 브랜치의 A, B는 각각 O에서 이어진 별도 커밋입니다."

    contents = "".join(edges)
    for x, y, name, style in nodes:
        contents += f'<circle cx="{x}" cy="{y}" r="24" class="{style}"/>'
        contents += svg_text(x, y + 7, name, 20)
    for x, y, name, color in labels:
        contents += svg_text(x, y, name, 20, fill=color)
    return f'<svg class="git-tree" viewBox="0 0 780 228" role="img" aria-label="{description}">{contents}</svg>'


def tally(ahead, behind):
    return f'<div class="tally"><span>ahead {ahead}</span><span>behind {behind}</span></div>'


def build(output):
    deck = Deck(title=TITLE, label="SESSION-RAG", chapters=CHAPTERS, storage_key="session-rag-v2")
    deck.slide(
        "start", "표지", TITLE,
        f'<div class="big">{TITLE}</div><div class="mut sub">누가 묻고, 어디에 저장하며, 어떤 원문을 읽는가</div>',
        cover=True,
    )
    deck.slide(
        "start", "흐름", "로그인부터 답변과 저장까지",
        flow(
            deck.tile("로그인", "세션의 사용자 ID로 대화 목록 열기"),
            deck.tile("질문", "키워드·벡터로 후보 청크 찾기"),
            deck.tile("답변", "후보의 원문을 읽고 작성·검수"),
            deck.tile("저장", "Neon에 사용자별로 기록", highlight=True),
            label="세션 로그인, 검색, 답변, 사용자별 저장 순서",
        ) + line("개념도 (수치 아님)"),
        note="검색 근거가 없으면 안내만 표시하고 그 결과도 해당 사용자의 대화에 저장합니다.",
    )
    deck.slide(
        "session", "로그인", "로그인하면 세션에 사용자 ID가 생깁니다",
        shot("classroom-login.png", "아이디와 비밀번호를 입력하는 영양·건강 자료 검색 화면")
        + line("서버가 Argon2id 해시로 비밀번호를 확인합니다."),
        note="개인정보 처리 안내를 열어 외부 API에 전달되는 범위도 짚습니다.",
    )
    deck.slide(
        "session", "두-계정", "계정이 바뀌면 대화 목록도 바뀝니다",
        '<div class="capture-row"><figure><figcaption>student_a</figcaption>'
        + shot("classroom-student-a.png", "student_a 화면에 보이는 실습 A 대화 목록")
        + '</figure><figure><figcaption>student_b</figcaption>'
        + shot("classroom-student-b.png", "student_b 화면에 보이는 실습 B 대화 목록")
        + "</figure></div>"
        + line("A로 다시 로그인하면 Neon에 저장된 A의 대화가 다시 열립니다."),
        note="예시 대화는 공공데이터를 확인해 미리 저장했습니다. A에서 로그아웃한 뒤 B로 로그인하는 순서로 시연합니다.",
    )
    deck.slide(
        "session", "저장-위치", "대화는 Neon에 남습니다",
        grid(
            deck.tile("서버 세션", "현재 로그인한 사용자 ID"),
            deck.tile("app_users", "계정과 비밀번호 해시"),
            deck.tile("app_chats · app_chat_turns", "대화 목록과 질문·답변", highlight=True),
        ) + line("서버는 세션에 있는 사용자 ID로 그 사람의 대화만 조회합니다."),
        note="accounts.py의 WHERE user_id = %s를 보여줍니다. 로그아웃은 현재 접속 상태를 끝냅니다.",
    )
    deck.slide(
        "session", "app_users", "app_users에서 사용자 ID를 찾습니다",
        shot("neon-app-users.png", "Vercel Data Editor에서 student_a의 id는 1, student_b의 id는 2")
        + line("실습에서 <code>student_a</code>의 사용자 ID는 1, <code>student_b</code>는 2입니다."),
        note="실제 Neon 테이블에서 id와 username 열만 캡처했습니다. 비밀번호 해시는 화면 밖으로 잘랐습니다.",
    )
    deck.slide(
        "session", "app_chats", "채팅방 목록을 불러오는 app_chats",
        shot("neon-app-chats.png", "user_id 1과 2에 각각 실습 A와 B의 대화가 연결된 실제 화면")
        + line("<code>user_id</code>가 <code>app_users.id</code>와 같은 행을 찾으면 그 계정의 대화 목록이 나옵니다."),
        note="왼쪽 id는 대화의 ID입니다. 그 옆 user_id는 대화 주인의 ID입니다. 표의 두 예에서는 우연히 숫자가 같지만 역할이 다릅니다.",
    )
    deck.slide(
        "session", "app_chat_turns", "app_chat_turns는 chat_id로 대화에 연결됩니다",
        shot("neon-app-chat-turns.png", "chat_id가 1과 2인 행에 question과 JSON 형태의 answer가 저장된 화면")
        + line("<code>chat_id</code>로 <code>app_chats.id</code>를 찾아갑니다. 한 행에 질문과 답변이 함께 들어 있습니다."),
        note="answer는 JSONB로 저장됩니다. 화면에서는 칸 너비에 맞춰 값의 앞부분만 보입니다.",
    )
    deck.slide(
        "rag", "저장-구조", "한 행에 청크 원문과 벡터를 저장합니다",
        flow(
            deck.tile("공공데이터", "텍스트 추출과 OCR"),
            deck.tile("청크 ID", "문서의 작은 단위에 ID 부여"),
            deck.tile("rag_chunks", "id · body · embedding", highlight=True),
            label="공공데이터에서 만든 청크 원문과 임베딩을 같은 행에 저장",
        ) + line("embedding은 OpenAI SDK로 만든 1,536차원 벡터입니다.")
        + line("개념도 (수치 아님)"),
    )
    deck.slide(
        "rag", "rag_chunks", "검색 벡터와 원문을 저장하는 rag_chunks",
        shot("neon-rag-chunks-query.png", "Vercel Query에서 같은 청크 ID의 body, embedding 일부와 전체 차원 1536을 조회한 결과")
        + line("<code>embedding</code>으로 후보를 고르고, 같은 행의 <code>body</code>에서 원문을 읽습니다.")
        + line("캡처는 메밀묵 한 행에서 두 값의 앞부분을 보여줍니다."),
        note="dimensions 1536은 저장된 벡터의 전체 차원입니다. 이 장은 저장 형태를 보는 조회이며, 다음 장에서 질문 벡터로 후보를 고르는 과정을 다룹니다.",
    )
    deck.slide(
        "rag", "청크-후보", "질문 벡터에서 청크 원문까지",
        flow(
            deck.tile("질문을 벡터로", "메밀묵의 단백질은 얼마야?"),
            deck.tile("유사도 비교", "rag_chunks.embedding"),
            deck.tile("후보 청크 선택", "가까운 행의 id"),
            deck.tile("원문 읽기", "같은 행의 body", highlight=True),
            label="질문을 벡터로 바꿔 유사한 청크 ID를 고르고 같은 행의 원문을 읽습니다.",
        ) + line("실제 앱의 SQL은 유사도 순으로 행을 고르면서 같은 행의 원문과 출처를 함께 읽습니다.")
        + line("개념도 (수치 아님)"),
    )
    deck.slide(
        "rag", "neon-조회", "위쪽 1위 ID를 아래쪽에서 찾아보세요",
        shot("neon-chunk-lookup.png", "Neon의 실제 유사도 검색 결과와 1위 청크 ID로 조회한 메밀묵 원문")
        + line("이 실습은 저장해 둔 메밀묵 벡터로 검색해 자기 자신이 1.0000으로 나옵니다."),
        note="위 표는 유사도 순위, 아래 표는 같은 ID 행의 body입니다. 시연에서 SELECT를 둘로 나눴습니다.",
    )
    deck.slide(
        "rag", "store.py", "앱은 한 번의 SQL 조회로 원문을 읽습니다",
        code(
            "SELECT c.id, c.body, s.title, s.source_url, c.locator, s.publisher\n"
            "FROM rag_chunks c JOIN rag_sources s USING (filename)\n"
            "ORDER BY c.embedding <=> %s::vector, c.id\n"
            "LIMIT %s",
            "sql",
        ) + line("<code>ORDER BY</code>가 후보 순서를 정하고 <code>SELECT</code>가 ID·원문·출처를 반환합니다."),
    )
    deck.slide(
        "rag", "답변-근거", "관련 원문이 있을 때 답변을 작성합니다",
        flow(
            deck.tile("RRF", "키워드·벡터 순위 통합"),
            deck.tile("BGE", "질문과 원문의 관련도 재평가"),
            deck.tile("GPT 작성·검수", "근거가 확인된 문장과 출처 표시", highlight=True),
            label="두 검색 결과를 통합하고 원문을 재평가한 뒤 GPT로 작성하고 검수",
        ) + line("자료가 부족하면 관련 자료를 찾지 못했다고 안내합니다.")
        + line("개념도 (수치 아님)"),
        note="첫 평가 이후 최대 세 번 재작성합니다. 기준을 넘지 못하면 최고점 후보의 검증된 문장만 표시합니다.",
    )
    deck.slide(
        "git", "브랜치", "브랜치는 커밋을 가리키는 이름입니다",
        git_tree("before") + tally(2, 0)
        + line("main을 기준으로 세면 실습 브랜치에만 A와 B가 있습니다.")
        + line("개념도 (수치 아님) · 집계는 그림의 예시"),
        note="O는 공통 커밋입니다. 앞선 커밋과 뒤처진 커밋은 기준 브랜치를 먼저 고른 뒤 계산합니다.",
    )
    deck.slide(
        "git", "깃허브-화면", "GitHub에서도 같은 기준으로 읽습니다",
        shot("github-ahead-four.png", "강의 브랜치가 main보다 4개 커밋 앞선 GitHub 화면")
        + line("이 화면을 찍었을 때는 강의 브랜치에만 커밋 4개가 있었습니다."),
    )
    deck.slide(
        "git", "pr-열기", "PR을 열면 두 숫자는 그대로입니다",
        git_tree("before") + tally(2, 0)
        + line("PR은 변경을 검토하고 합쳐 달라는 요청입니다. A와 B는 제자리에 있습니다.")
        + checked("GitHub 커밋 비교", COMPARE_DOCS),
        note="예시의 base는 main, compare는 lecture/session-rag입니다. PR을 여는 동안 두 브랜치에 추가 커밋이 없는 경우입니다.",
    )
    deck.slide(
        "git", "머지-커밋", "머지하면 main이 M으로 이동합니다",
        git_tree("merge") + tally(0, 1)
        + line("main에 A와 B가 들어갑니다. 실습 브랜치에 없는 커밋은 M 하나입니다.")
        + line("두 브랜치에 추가 작업이 없고 실습 브랜치를 유지한 경우입니다.")
        + checked("GitHub 머지 방식", MERGE_DOCS),
        note="Create a merge commit 예시입니다. 두 브랜치에 추가 커밋이 없고 PR 머지 후 실습 브랜치를 유지한다고 가정합니다. 두 브랜치가 M을 가리키면 0 / 0입니다.",
    )
    deck.slide(
        "git", "스쿼시-머지", "Squash는 main에 새 커밋 S를 만듭니다",
        git_tree("squash") + tally(2, 1)
        + line("S에 변경은 합쳐지지만, A와 B의 커밋 ID는 실습 브랜치에 남습니다.")
        + checked("GitHub 머지 방식", MERGE_DOCS),
    )
    deck.slide(
        "git", "커밋-세기", "터미널에서는 behind부터 출력됩니다",
        code("git fetch origin\ngit rev-list --left-right --count \\\n  origin/main...origin/lecture/session-rag", "bash")
        + line("왼쪽은 main에만 있는 수(behind), 오른쪽은 실습 브랜치에만 있는 수(ahead)입니다.")
        + checked("git rev-list", GIT_DOCS),
    )
    deck.slide(
        "practice", "실습", "실제 화면에서 세 가지를 찾아보세요",
        checklist(
            "A → B → A로 로그인해 돌아왔을 때 A의 대화를 다시 엽니다.",
            "메밀묵 검색 화면의 두 표에서 동일한 청크 ID를 찾습니다.",
            "머지 그림에서 behind 1에 해당하는 커밋을 가리킵니다.",
        ) + line(link("전체 실습 문서와 Mermaid 보기", f"{REPO}/blob/{BRANCH}/docs/session-rag-lesson.md")),
    )
    return deck.write(output, extra_css=CSS)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="강사용 HTML 경로")
    parser.add_argument("--publish-dir", type=Path, default=DOCS / "lesson")
    args = parser.parse_args()
    copy_for_publish(build(args.output), args.publish_dir)
