# 영양·건강 공공데이터 RAG

식품 성분과 식생활 질문에 대해 한국 공공데이터에서 근거를 찾고, 답변과 원본 자료를 함께 보여주는 Streamlit PoC입니다.

![영양·건강 자료 검색 데스크톱 화면](docs/images/chat-desktop.png)

## 오늘의 강의 · 세션 로그인과 원문 조회

아이디·비밀번호로 로그인하면 Streamlit 서버 세션에 사용자 ID가 생깁니다. 앱은 해당 사용자의 대화만 Neon에서 읽습니다. 질문 벡터로 가까운 청크를 찾고, 그 행의 원문과 출처를 답변에 사용합니다.

```mermaid
flowchart LR
    L["아이디·비밀번호"] --> S["Streamlit 로그인 세션 · 사용자 ID"]
    S <-->|"내 대화 조회·저장"| H[("Neon · 대화 기록")]
    S --> Q["질문"]
    Q --> V["질문 벡터로 유사한 청크 검색"]
    V --> I["후보 청크 ID"]
    I --> B["Neon에서 청크 원문·출처 읽기"]
    B --> A["근거 검수 · 답변과 출처"]
```

[발표용 HTML 교안](https://devyeop.github.io/nutrition-rag-poc/) · [전체 Mermaid, 저장 위치, 강의 예시](docs/session-rag-lesson.md)


## 주요 흐름

- **문서 준비** — 공식 공개자료를 내려받아 청크로 나누고, 스캔 PDF와 이미지는 OpenAI SDK로 OCR합니다.
- **검색** — Neon PostgreSQL에서 키워드와 의미 검색을 수행합니다. RRF로 순위를 합치고 다국어 BGE로 재정렬합니다.
- **작성·검수** — GPT‑6 Luna가 자료를 인용하고 GPT‑6.1 Terra가 문장별 근거와 수치·단위를 확인합니다. 근거가 검색된 경우에만 두 답변 모델을 호출합니다.
- **화면** — 왼쪽의 새 채팅과 대화 목록으로 대화를 전환합니다. 대화 기록은 브라우저 연결 세션에 유지됩니다.

```mermaid
flowchart LR
    A["공식 공개자료"] --> B["파싱 · OCR · 청크 · 임베딩"]
    B --> N[("Neon PostgreSQL")]
    U["Streamlit 채팅"] --> S["키워드 + 의미 검색"]
    N --> S
    S --> R["RRF · BGE 리랭크"]
    R --> G{"관련 청크"}
    G -->|"있음"| L["Luna 작성 · Terra 검수"]
    G -->|"없음"| X["자료 부족 안내"]
    L --> Y["근거가 확인된 답변과 출처"]
```

## 로컬 실행

Python 3.11 이상과 Neon PostgreSQL을 사용합니다. `.env.example`을 복사해 실제 환경변수를 설정한 뒤 프로젝트 폴더에서 실행합니다.

```powershell
Copy-Item .env.example .env
python -m pip install -r requirements-ingest.txt
python -X utf8 collect.py
python -X utf8 ingest.py init
python -X utf8 ingest.py load
python -X utf8 accounts.py student_a
python -X utf8 accounts.py student_b
python -m streamlit run app.py
```

`ingest.py init`은 기존 DB에도 로그인과 채팅 테이블을 추가합니다. 공공데이터가 이미 적재되어 있으면 `collect.py`와 `ingest.py load`를 건너뜁니다. 운영자가 `accounts.py`로 실습 계정을 만들고, 비밀번호는 프롬프트에 입력합니다. 정확한 환경변수와 운영 절차는 [운영 안내](docs/operations.md)에 있습니다.

## 문서

| 문서 | 내용 |
| --- | --- |
| [아키텍처](docs/architecture.md) | 적재, Neon 검색, RRF·BGE, 모델 평가 흐름 |
| [데이터와 출처](docs/data-sources.md) | 공공데이터 원본, 이용조건, 수치 보존 |
| [운영 안내](docs/operations.md) | 로컬 실행, 환경변수, OCR 검수, 테스트 |
| [화면 안내](docs/ui.md) | 대화 목록, 실제 답변·출처, 모바일 화면 |

## 검증

```powershell
python -X utf8 -m unittest -v
```

자동 테스트는 대화 전환, RRF, 기준 미달 시 답변 모델 호출 생략, 평가 상한, 출처 유효성 등을 확인합니다. Neon에 공공데이터 3건에서 나온 9,082개 청크를 적재했고, 로컬 Streamlit에서 메밀묵 질문에 답변과 원문 출처가 표시되는 것을 확인했습니다.
