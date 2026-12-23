# 오늘의 강의 · 로그인 세션에서 RAG 답변까지

**로그인 세션은 현재 사용자를 식별하고, 대화 기록은 Neon에 남습니다. 벡터 검색은 어떤 청크를 읽을지 결정하고, 답변의 근거는 그 청크의 저장된 원문입니다.**

## 수업 순서

| 순서 | 화면에 보여줄 것 | 수강생에게 물어볼 것 |
| --- | --- | --- |
| 1. 큰 그림 | [로그인부터 답변까지 흐름도](#2-로그인부터-답변과-출처까지) | 로그인한 사실과 대화 내용은 각각 어디에 남을까요? |
| 2. 두 계정으로 실습 | A로 질문 → 로그아웃 → B로 로그인 → A로 다시 로그인 | 로그아웃했는데 A의 대화가 왜 다시 보일까요? |
| 3. SQL 결과 확인 | [메밀묵 캡처](#4-강의에서-보여줄-예시)의 위·아래 표에서 같은 ID 찾기 | 위쪽에서 얻은 ID로 아래쪽에서 어떤 값을 읽었나요? |
| 4. 앱 코드와 연결 | `accounts.py`의 소유자 조건과 `store.py`의 `ORDER BY`·`SELECT` | 사용자 ID와 청크 ID는 각각 무엇을 고르는 데 쓰이나요? |
| 5. GitHub에서 비교 | [브랜치 트리](#5-github에서-브랜치-비교하기)와 GitHub의 비교 안내 | `ahead 4`에서 4는 무엇을 센 걸까요? |
| 6. PR과 머지 | [PR 전후 커밋 트리](#6-pr을-열고-머지하면) | 머지한 뒤에도 실습 브랜치가 왜 1개 뒤처질까요? |

## 수강생 실습

1. 강사가 만들어 둔 A 계정으로 로그인합니다. 질문을 보내고 대화 제목을 확인합니다.
2. 로그아웃한 뒤 B 계정으로 로그인합니다. 왼쪽 목록에서 A의 대화가 보이는지 확인합니다.
3. A로 다시 로그인해 대화를 엽니다. 브라우저에 다시 로그인하고도 질문과 답변이 보이는 이유를 한 문장으로 설명합니다.
4. 메밀묵 캡처의 위쪽 표에서 1위 청크 ID를 찾고 아래쪽 표에서 같은 값을 확인합니다. `WHERE id = …`로 읽은 값이 `body` 원문이라는 점을 짚습니다.

강사가 앱을 준비하는 명령은 [README의 로컬 실행 절차](../README.md#로컬-실행)에 있습니다.

### 로그인 화면

실습 계정의 아이디와 비밀번호를 입력합니다. 로그인하기 전 화면에서 왼쪽의 **개인정보 처리 안내**도 열어 볼 수 있습니다.

![아이디와 비밀번호를 입력하기 전의 로그인 화면](images/classroom-login.png)

### 두 계정의 대화 목록 비교

왼쪽 위의 아이디와 **대화 목록**을 같이 보세요. `student_a`에는 **실습 A · 메밀묵 열량**, `student_b`에는 **실습 B · 메밀묵 가루 열량**이 표시됩니다. 두 예시 대화는 계정 전환을 보여주려고 공공데이터를 확인해 미리 저장했습니다.

**A 계정 화면**

![student_a가 로그인한 실제 화면과 A 계정의 대화](images/classroom-student-a.png)

**B 계정 화면**

![student_b가 로그인한 실제 화면과 B 계정의 대화](images/classroom-student-b.png)

## 1. 로그인은 세션으로, 대화는 DB에

- 로그인 화면의 **개인정보 처리 안내**에서 실습에 쓰는 정보와 외부 API 전달 범위를 확인합니다.
- 서버는 사용자 아이디와 Argon2id 비밀번호 해시를 확인한 뒤 현재 Streamlit 세션에 사용자 ID를 올립니다. 브라우저에서 전달한 사용자 ID를 신뢰하지 않고, 서버 세션의 사용자 ID로 대화의 소유자를 확인합니다.
- 로그인 세션은 현재 접속을 위한 상태입니다. 로그아웃하거나 세션이 끝나도 Neon에 저장한 대화는 다시 로그인하면 조회할 수 있습니다. 채팅 목록·조회·저장 모두 현재 사용자 ID로 범위를 제한합니다.
- 일반 로그인은 아이디와 비밀번호로 진행합니다. 이번 실습 범위는 세션 로그인과 사용자별 기록 저장입니다.

### Vercel Data Editor에서 저장된 행 따라가기

1. `app_users.id`에서 로그인한 계정의 사용자 ID를 찾습니다. 아래 화면에는 계정 이름과 ID 열만 담았습니다.

   ![실제 app_users 테이블에서 student_a의 ID는 1, student_b의 ID는 2](images/neon-app-users.png)

2. `app_chats.user_id`에서 같은 값을 찾습니다. A의 대화만 보려면 `user_id = 1`인 행을 고릅니다. 왼쪽 `id`는 대화 자체의 ID입니다.

   ![실제 app_chats 테이블에서 사용자 1과 2에 연결된 대화 제목](images/neon-app-chats.png)

3. `app_chat_turns.chat_id`를 `app_chats.id`와 맞춰 질문과 답변을 읽습니다. 질문은 `question`에, 답변은 `answer`에 JSON으로 저장됩니다.

   ![실제 app_chat_turns 테이블에서 chat_id에 연결된 질문과 JSON 답변](images/neon-app-chat-turns.png)

## 2. 로그인부터 답변과 출처까지

아래 그림은 역할을 설명하기 위해 후보 순위 결정과 원문 조회를 분리해 그렸습니다. **현재 SQL은 유사도 순으로 청크 행을 고르면서 그 행의 원문과 출처도 함께 반환합니다.** 실제 앱에서는 이미 읽은 원문을 RRF와 BGE 단계에서 다시 활용합니다.

```mermaid
flowchart TD
    START["아이디·비밀번호 입력"] --> AUTH["서버가 Argon2id 해시로 비밀번호 검증"]
    AUTH <-->|"계정 조회"| USERS[("Neon · 사용자 계정")]
    AUTH -->|"성공"| SESSION["Streamlit 서버 세션에 사용자 ID 저장"]
    AUTH -->|"실패"| FAIL["로그인 실패 안내"]
    SESSION --> LIST["현재 사용자 ID로 대화 목록 조회"]
    LIST <-->|"계정별 조회"| HISTORY[("Neon · 사용자별 대화와 메시지")]
    SESSION --> Q["사용자가 질문을 보냄"]
    Q --> KEY["키워드 검색"]
    Q --> EMBED["OpenAI SDK · 질문을 1,536차원 벡터로 변환"]
    EMBED --> VEC["pgvector · 기존 청크 벡터와 코사인 유사도 비교"]
    VEC --> IDS["후보 청크 ID와 순위"]
    KEY --> FUSE["RRF로 후보 순위 통합"]
    IDS --> FUSE
    FUSE --> BODY["청크 ID에 연결된 body와 출처를 읽음"]
    BODY --> BGE["BGE로 원문 관련도 재평가"]
    BGE --> FOUND{"질문에 관련된 근거가 있나?"}
    FOUND -->|"있음"| GEN["GPT-6 Luna 작성 → GPT-6.1 Terra 검수"]
    FOUND -->|"없음"| EMPTY["근거 부족 안내"]
    GEN --> SHOW["답변과 출처 표시"]
    SHOW -->|"현재 사용자 ID와 대화 ID 아래 저장"| HISTORY
    EMPTY -->|"질문과 안내 저장"| HISTORY
    SESSION --> LOGOUT["로그아웃 · 서버 세션의 사용자와 선택 대화 초기화"]
```

첫 답변이 검수 기준에 미달하면 같은 근거로 최대 3회 재작성합니다. 최대 4회 평가 후에도 미달하면 최고점 후보에서 근거가 확인된 문장만 보여줍니다. 자료가 검색되지 않으면 답변 작성·평가 호출 없이 안내합니다. 자세한 흐름은 [기존 RAG 아키텍처](architecture.md)를 참고합니다.

## 3. 원본 파일, 청크 원문, 벡터

```mermaid
flowchart LR
    RAW["공공데이터 파일 · data/public/"] --> T["텍스트 추출 · 필요한 페이지는 OCR"]
    T --> C["청크 분할 · 청크 ID와 출처 부여"]
    C -->|"원문"| B["rag_chunks.body"]
    C -->|"OpenAI 임베딩"| E["rag_chunks.embedding · vector(1536)"]
    B --> DB[("Neon PostgreSQL · 같은 청크 ID의 행")]
    E --> DB
    C --> SOURCE[("rag_sources · 기관 · 원본 URL · 버전")]
```

| 데이터 | 위치 | 언제 읽나 |
| --- | --- | --- |
| 계정과 비밀번호 해시 | Neon `app_users` | 로그인 검증 |
| 현재 로그인 사용자 ID | Streamlit 서버 세션 | 화면 접근과 대화 소유권 확인 |
| 채팅 기록 | Neon `app_chats`와 `app_chat_turns` | 로그인 뒤 목록 조회, 대화 열기, 새 질문의 결과 저장 |
| 원본 파일 | 로컬 `data/public/` | 수집·재적재 또는 원본 대조 |
| 청크 원문 | Neon `rag_chunks.body` | 키워드 검색 결과를 읽을 때, 벡터 검색 후보의 원문을 가져올 때, BGE 평가와 답변 근거 구성 |
| 청크 벡터 | Neon `rag_chunks.embedding` | 질문을 임베딩한 뒤, pgvector로 후보를 고를 때 |
| 원본 링크와 위치 | `rag_sources.source_url`과 `rag_chunks.locator` | 답변의 출처를 표시할 때 |

### 주요 테이블 ERD

수업에서 다루는 다섯 테이블입니다. 위쪽 세 개(`app_*`)는 누가 어떤 대화를 했는지 저장하고, 아래 두 개(`rag_*`)는 답변의 근거가 되는 자료를 저장합니다. 컬럼은 [`schema.sql`](../schema.sql)에서 주요한 것만 골랐습니다.

```mermaid
erDiagram
    app_users ||--o{ app_chats : "user_id"
    app_chats ||--o{ app_chat_turns : "chat_id"
    rag_sources ||--o{ rag_chunks : "filename"
    rag_chunks }o..o{ app_chat_turns : "sources에 복사 (FK 없음)"

    app_users {
        bigint id PK
        text username UK
        text password_hash "비밀번호 원문은 저장하지 않음"
    }
    app_chats {
        bigint id PK
        bigint user_id FK "대화의 주인"
        text title
        timestamptz updated_at
    }
    app_chat_turns {
        bigint id PK
        bigint chat_id FK
        text question
        jsonb answer
        jsonb sources "답변에 쓴 청크의 사본"
    }
    rag_sources {
        text filename PK
        text title
        text publisher
        text source_url
    }
    rag_chunks {
        text id PK "청크 ID"
        text filename FK
        text locator "원본 안의 위치"
        text body "원문"
        vector embedding "1536차원"
    }
```

- 대화 목록을 열 때는 `app_chats.user_id`로 로그인한 사용자의 것만 고릅니다.
- 점선은 외래키가 아닙니다. 답변할 때 쓴 청크를 `app_chat_turns.sources`에 JSON으로 복사해 두므로, 자료를 다시 적재해도 지난 대화의 출처는 그대로 남습니다.

### Vercel Query에서 원문과 벡터를 함께 조회하기

아래 화면은 메밀묵 청크를 ID로 조회한 실제 결과입니다. 같은 행에 `body` 원문과 `embedding` 벡터가 들어 있습니다. 쿼리는 화면에 맞게 두 값의 앞부분만 가져오고, `vector_dims(embedding)`으로 전체 차원 1,536을 확인합니다.

![Vercel Query에서 메밀묵 청크 한 행의 원문 발췌, 벡터 일부, 전체 차원 1536을 조회한 결과](images/neon-rag-chunks-query.png)

| 화면에서 하는 일 | 사용하는 테이블과 열 |
| --- | --- |
| 로그인한 사람의 채팅방 목록 불러오기 | `app_chats.user_id`로 현재 사용자 ID의 대화만 선택 |
| 질문과 가까운 청크 찾기 | 질문 벡터와 `rag_chunks.embedding`을 비교해 후보 행의 `id` 선택 |
| 선택한 청크의 원문 읽기 | 같은 `rag_chunks` 행의 `body`를 읽어 관련도 재평가와 답변의 근거로 사용 |

## 4. 강의에서 보여줄 예시

![Neon에서 벡터 유사도 검색 후 선택한 ID로 원문을 조회한 결과](images/neon-chunk-lookup.png)

이 캡처는 저장된 메밀묵 임베딩으로 실제 Neon 검색을 실행한 결과입니다. 같은 벡터가 1위이므로 유사도가 1.0000으로 표시됩니다. 강의에서 두 단계를 보여주기 위해 1위의 ID로 별도 원문 조회도 실행했습니다.

**“메밀묵의 단백질은 얼마야?”** → 질문을 벡터로 변환 → 의미가 가까운 벡터의 청크 ID를 후보로 선택 → 해당 행의 `body`에서 식품명·단백질 수치·기준량을 읽음 → 답변에 원문 출처 표시.

```mermaid
flowchart LR
    Q["메밀묵의 단백질은 얼마야?"] --> E["질문 벡터 생성"]
    E --> S["저장된 청크 벡터와 유사도 비교"]
    S --> I["후보 청크 ID · 예시 chunk_027"]
    I --> B["RDB에서 같은 ID의 body와 출처 읽기"]
    B --> A["원문에 근거해 답변 작성"]
```

벡터를 텍스트로 되돌리는 과정을 거치지 않고 **청크 ID로 연결된 원문**을 사용합니다. 오늘은 각 질문을 독립적으로 검색합니다. “그럼 열량은?”처럼 앞선 내용을 가리키는 질문을 풀어 쓰는 기능은 후속 실습으로 남깁니다.

### 실제 질문을 벡터로 검색하고 ID로 원문 가져오기

프로젝트 루트에서 실행합니다. OpenAI SDK가 현재 질문을 1,536차원 벡터로 변환합니다. 스크립트는 Neon에서 후보 3개의 ID와 유사도를 출력하고, 1위 ID로 같은 테이블의 원문 `body`를 읽습니다.

```bash
python -m docs.run_vector_query "메밀묵 열량"
```

```mermaid
flowchart LR
    Q["실제 질문 · 메밀묵 열량"] --> E["OpenAI SDK · 질문 벡터"]
    subgraph First["SQL 1 · 같은 테이블의 embedding으로 후보 찾기"]
        S["rag_chunks.embedding과 코사인 거리 비교"] --> I["후보 ID · 90827732354002b28821f5ae"]
    end
    subgraph Second["SQL 2 · 같은 테이블의 id로 원문 행 찾기"]
        B["WHERE id = 90827732354002b28821f5ae"] --> T["같은 행의 body · 메밀묵 원문"]
    end
    E --> S
    I -->|"첫 쿼리가 반환한 ID를 사용"| B
    classDef matching fill:#dbeafe,stroke:#2563eb,color:#172554
    class I,B matching
```

```sql
-- SQL 1 · 매개변수 $1은 OpenAI SDK가 만든 질문 벡터
SELECT id, food_name, 1 - (embedding <=> $1::vector) AS cosine_similarity
FROM public.rag_chunks
ORDER BY embedding <=> $1::vector, id
LIMIT 3;

-- SQL 2 · 별도 호출의 $1은 앞 쿼리가 반환한 청크 ID
SELECT id, body FROM public.rag_chunks WHERE id = $1;
```

두 쿼리 모두 `rag_chunks`를 읽습니다. 연결에 쓰는 `id`는 애플리케이션의 청크 기본키입니다. 그림의 ID는 아래에 나온 저장 벡터 실습의 예시입니다. 새 질문으로 실행하면 순위와 ID가 달라질 수 있습니다. 실제 앱에서는 유사도 순으로 고른 행의 `id`와 `body`를 한 SQL에서 함께 반환합니다.

| `rag_chunks.id` · 2단계에서 행 선택 | `rag_chunks.embedding` · 1단계에서 비교 | `rag_chunks.body` · 2단계에서 원문 반환 |
| --- | --- | --- |
| **`90827732354002b28821f5ae`** | 메밀묵의 1,536차원 벡터 | 식품명 메밀묵 · 가식부 100 g당 에너지 54 kcal |

아래 Vercel 캡처는 저장된 메밀묵 벡터로 실행한 재현입니다. 실행 당시 실습 OpenAI API 크레딧이 소진돼 새 질문 벡터는 생성되지 않았습니다. `hits`에서 후보 ID를 구하고 `c.id = h.id`로 같은 테이블의 원문을 붙이는 모습이 보입니다. 자기 자신과 비교한 메밀묵 행의 유사도는 `1.0000`입니다.

![Vercel Query에서 저장된 메밀묵 벡터로 후보 ID를 뽑고 같은 테이블의 body를 조인한 결과](images/neon-vector-id-query.png)

## 5. GitHub에서 브랜치 비교하기

브랜치는 **커밋을 가리키는 이름**입니다. `main`에서 새 브랜치를 만들면 두 이름이 같은 커밋을 가리킵니다. `lecture/session-rag`에서 커밋을 만들 때마다 그 이름이 새 커밋으로 이동합니다. 아래 화면에서는 `main`을 기준으로 강의 브랜치를 비교합니다.

![GitHub에서 강의 브랜치가 main보다 4개 커밋 앞서 있다고 표시한 화면](images/github-ahead-four.png)

![커밋 트리 두 가지. 실제 캡처는 ahead 4와 behind 0이며 가상 예시는 ahead 2와 behind 1이다](images/git-branch-ahead-behind.png)

| 화면에 보이는 말 | `lecture/session-rag` 입장에서 세는 것 |
| --- | --- |
| `ahead` | 강의 브랜치 이력에 있고 `main` 이력에는 없는 커밋 수 |
| `behind` | `main` 이력에 있고 강의 브랜치 이력에는 없는 커밋 수 |

캡처 당시 `ahead 4 / behind 0`은 강의 브랜치에만 커밋 4개가 있었다는 뜻입니다. 두 브랜치가 각자 커밋을 쌓으면 그림 아래처럼 두 숫자가 함께 나옵니다. 기준과 비교 대상을 바꾸면 두 숫자의 의미도 바뀝니다.

터미널에서 같은 기준으로 확인합니다. 출력은 왼쪽부터 `behind`, `ahead`입니다. 강의 문서를 추가로 커밋하면 현재 값은 캡처의 숫자보다 커질 수 있습니다.

```bash
git fetch origin
git rev-list --left-right --count origin/main...origin/lecture/session-rag
```

GitHub의 **Compare & pull request**를 누르면 두 브랜치의 변경을 검토하고, 원하면 강의 브랜치를 `main`에 합쳐 달라고 요청할 수 있습니다. [GitHub 브랜치 비교](https://docs.github.com/en/pull-requests/how-tos/commit-changes/comparing-commits) · [Git 커밋 집계](https://git-scm.com/docs/git-rev-list)
## 6. PR을 열고 머지하면

기준은 `main`, 비교 대상은 `lecture/session-rag`입니다. 두 브랜치에 추가 커밋이 없고 머지 후에도 실습 브랜치가 그대로 남는 경우를 예로 듭니다.

### PR을 열기 전과 연 직후 · ahead 2 / behind 0

```mermaid
gitGraph
    commit id: "O"
    branch lecture/session-rag
    checkout lecture/session-rag
    commit id: "A"
    commit id: "B"
```

PR을 열면 검토가 시작됩니다. 브랜치가 가리키는 커밋은 그대로여서 실습 브랜치에만 A와 B가 있습니다.

### Create a merge commit 직후 · ahead 0 / behind 1

```mermaid
gitGraph
    commit id: "O"
    branch lecture/session-rag
    checkout lecture/session-rag
    commit id: "A"
    commit id: "B"
    checkout main
    merge lecture/session-rag id: "M"
```

`main`은 M을 가리킵니다. M의 부모는 O와 B여서 `main`의 이력에도 A와 B가 들어갑니다. 실습 브랜치는 B를 계속 가리키므로 `main`에만 있는 M 하나가 `behind`에 잡힙니다.

| 상태 | ahead | behind |
| --- | ---: | ---: |
| PR을 열기 전 | 2 | 0 |
| PR을 열고 아직 머지하지 않았을 때 | 2 | 0 |
| 머지 커밋 M을 만들고 실습 브랜치를 그대로 뒀을 때 | 0 | 1 |
| 이후 두 브랜치가 모두 M을 가리킬 때 | 0 | 0 |

**Squash and merge**를 쓰면 `main`에 새 커밋 S가 생깁니다. 위 예시에서는 A와 B가 여전히 실습 브랜치에만 있고 S가 `main`에만 있어 `ahead 2 / behind 1`이 됩니다. [GitHub 머지 방식](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/about-merge-methods-on-github)
