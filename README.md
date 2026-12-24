# 영양 자료실

Streamlit에서 식품명이나 식생활 지침을 질문하면 공개된 국내 영양 자료 3종에서 관련 원문을 찾습니다. 검색 근거가 없는 질문에는 답변 모델을 호출하지 않습니다.

## 어떤 자료를 검색하나요?

| 자료 | 원문 위치 |
| --- | --- |
| [농촌진흥청 국가표준식품성분 DB 10.4](https://www.nics.go.kr/food/kfi/notice/view?bbsSnn=41) | 엑셀 식품별 행과 영양소 묶음 |
| [한국인을 위한 식생활지침](https://www.korea.kr/news/policyNewsView.do?newsId=148886239) | 정책브리핑 본문 |
| [2025 한국인 영양소 섭취기준 개정](https://www.korea.kr/briefing/pressReleaseView.do?newsId=156737581) | 보건복지부 보도자료 PDF의 페이지 |

식품명, 조리 상태, 기준량, 단위와 출처를 확인할 수 있습니다. [자료 이용 조건과 수집 방법](docs/data-sources.md)

## 이 PC에서 실행

복습 폴더에서 `start-nutrition.cmd`를 실행합니다. 로컬 PostgreSQL이 꺼져 있으면 먼저 시작합니다. [영양 자료실](http://127.0.0.1:8501)은 이 PC에서만 사용합니다.

- 로그인 후 왼쪽의 **새 채팅**에서 질문합니다. **채팅 목록**에서는 본인 대화만 제목으로 검색하고 다시 열 수 있습니다.
- 이 PC에 등록한 실습 계정은 `user1`과 `user2`입니다. 최초 비밀번호는 설치한 Windows 사용자 계정에서 복습 폴더의 `show-nutrition-logins.cmd`로 확인하세요.
- 계정별 채팅 권한과 사용자 테이블은 [운영 안내](docs/operations.md#사용자별-권한)에 정리했습니다.
- 프로젝트 `.env`의 `AI_KEYS_FILE`은 공용 설정 파일을 가리킵니다. OpenAI와 Anthropic 키만 읽고 DB는 프로젝트 설정을 사용합니다. 키를 바꾸면 앱을 다시 시작하세요.

## 답변 경로

1. PostgreSQL의 키워드 검색과 다국어 E5의 코사인 유사도 검색을 수행합니다.
2. RRF로 합친 후보를 BGE로 재정렬합니다. 기준을 통과한 청크가 없으면 관련 자료가 없다고 안내합니다.
3. GPT가 문장별로 근거 ID를 지정하고 Claude가 질문 관련성, 근거 원문과 수치를 평가합니다.
4. 모든 문장이 검증되고 80점 이상이면 출처와 함께 표시합니다. 검수 실패나 API 오류 시 초안은 공개하지 않습니다.

## 개발 환경

Python 3.11 이상과 pgvector 및 pg_trgm을 설치한 PostgreSQL이 필요합니다. 프로젝트 루트의 PowerShell에서 실행하세요. 최초 실행 시 E5와 BGE 모델을 내려받습니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-ingest.txt
# 최초 설정 시에만 .env.example을 .env로 복사한 후 DB 주소와 키를 지정합니다.
.\.venv\Scripts\python.exe -X utf8 ingest.py init
.\.venv\Scripts\python.exe -X utf8 collect.py
.\.venv\Scripts\python.exe -X utf8 ingest.py load
# 새 DB에서만 최초 계정을 등록하고 비밀번호를 설정합니다.
.\.venv\Scripts\python.exe -X utf8 accounts.py user1
.\.venv\Scripts\python.exe -X utf8 -m streamlit run app.py --server.address=127.0.0.1 --server.port=8501
```

이미 적재를 마친 DB는 초기화·수집·적재를 반복할 필요가 없습니다. `python -X utf8 -m unittest -v`로 API 과금 없이 검증할 수 있습니다.

[검색과 평가 구조](docs/architecture.md) · [환경 설정과 OCR 검수](docs/operations.md) · [Streamlit 사용법](docs/ui.md) · [기존 강의 자료](docs/session-rag-lesson.md)
