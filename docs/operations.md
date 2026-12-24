# 운영 안내

## 로컬 환경

프로젝트의 `.env`는 Git에서 제외합니다. 키와 DB 비밀번호는 소스 코드, 실행 로그, 대화에 붙이지 마세요. 실행 프로세스의 환경변수를 우선합니다.

| 설정 | 용도 |
| --- | --- |
| `AI_KEYS_FILE` | 공용 키 파일. 상대 경로는 프로젝트 기준입니다. 지정 시 아래 두 키만 이 파일에서 읽습니다. |
| `OPENAI_API_KEY` | 검색 결과에 기반한 GPT 초안 작성 |
| `ANTHROPIC_API_KEY` | Claude 문장 검수와 이미지·PDF 전사 |
| `OPENAI_MODEL` | 기본값 `gpt-5.4-mini` |
| `EVAL_MODEL` / `OCR_MODEL` | 기본 검수 모델 `claude-sonnet-4-6`. OCR 모델이 비어 있으면 검수 모델 사용 |
| `DATABASE_URL` | 런타임 검색, 계정 확인과 대화 저장 |
| `DATABASE_URL_UNPOOLED` | 스키마 설치, 자료 적재와 OCR 검수 |
| `BGE_MIN_SCORE` | 재정렬 기준. 기본값 0.5, 설정 범위 0 초과 1 미만 |
| `FASTEMBED_CACHE_PATH` | 로컬 E5와 BGE 캐시. Windows 기본값은 `%LOCALAPPDATA%\nutrition-rag-poc\bge` |

키를 변경한 뒤에는 Streamlit을 재시작합니다. DB와 모델 캐시가 준비되어 있으면 질문 검색과 원문 열람에는 외부 API가 필요하지 않습니다. 근거가 있는 질문은 GPT 생성과 Claude 검수 단계에서 두 공급자에게 질문과 발췌문이 전달되며 API 사용료가 발생할 수 있습니다. 이미지나 스캔 문서는 OCR 처리할 페이지가 Anthropic에 전송됩니다.

## DB와 계정

이 PC에서는 복습 폴더의 `start-nutrition.cmd`가 기존 DB와 앱을 함께 시작합니다. DB만 시작하려면 `.\start-nutrition.cmd db`를 실행하세요.

다른 PC에서는 pgvector와 pg_trgm을 활성화한 PostgreSQL DB를 준비합니다. 적재 계정이 테이블을 소유하고 일반 앱 계정은 소유자와 별도로 구성합니다. 앱 계정에는 rag_sources, rag_chunks, app_users 조회 권한, app_chat_turns 조회·추가 권한, app_chats 조회·추가·수정 권한, app_login_attempts 조회·추가·수정·삭제 권한, 채팅 및 메시지 ID 시퀀스 사용 권한만 부여합니다. 앱 계정은 행 수준 보안을 우회할 수 없어야 합니다.

`ingest.py init`은 빈 1,536차원 테이블만 384차원으로 전환합니다. 이전 임베딩이 있는 DB는 덮어쓰지 않습니다. 새 DB를 준비해 수집 원본으로 다시 적재하세요.

## 사용자별 권한

로컬 실습 DB는 `nutrition_rag`입니다. `public.app_users`의 `id`는 내부 번호, `username`은 로그인 아이디, `password_hash`는 Argon2id 비밀번호 해시, `access_level`은 권한, `created_at`은 등록 시각입니다. 계정 목록은 다음 쿼리로 확인합니다.

```sql
SELECT id, username, access_level, created_at
FROM public.app_users
ORDER BY id;
```

| 권한 | 로그인 | 내 대화 열람 | 질문과 대화 추가 |
| --- | --- | --- | --- |
| `member` | 가능 | 가능 | 가능 |
| `read_only` | 가능 | 가능 | 불가 |
| `disabled` | 불가 | 불가 | 불가 |

모든 계정은 본인의 채팅만 조회합니다. 로그인한 사용자 ID를 서버 세션에서 가져와 채팅 트랜잭션 안에서만 설정합니다. PostgreSQL 정책은 `app_chats.user_id`와 `app_chat_turns.chat_id`를 따라 대화 주인을 검사합니다. DB 관리 연결은 앱 사용자에게 제공하지 마세요.

설치한 Windows 계정으로 복습 폴더의 `show-nutrition-logins.cmd`를 열면 두 실습 계정의 초기 비밀번호가 표시됩니다. 이 PC의 사용자 프로필에 암호화해 보관하며 웹앱에는 표시하지 않습니다.

운영자는 프로젝트 폴더에서 아래 명령 중 필요한 것 하나를 실행합니다. 권한은 다음 요청부터 반영됩니다. 첫 번째 예시는 `user2`의 대화 작성을 제한합니다.

```powershell
.\.venv\Scripts\python.exe accounts.py user2 --set-access read_only
.\.venv\Scripts\python.exe accounts.py user2 --set-access disabled
.\.venv\Scripts\python.exe accounts.py user2 --set-access member
```

추가 계정 등록은 `python -X utf8 accounts.py <아이디>`를 사용합니다. 아이디는 영문 소문자·숫자·밑줄 3~32자, 비밀번호는 12~128자입니다. 로그인 시도 제한에 아이디와 접속 주소별 시도 횟수를 사용합니다.

## 데이터와 OCR

```powershell
python -X utf8 collect.py
python -X utf8 ingest.py init
python -X utf8 ingest.py load
```

기본 수집기는 공개자료 3종을 받습니다. 같은 자료를 그대로 다시 적재하면 모델 계산을 생략합니다. 수집한 엑셀과 텍스트에는 OCR이 필요 없습니다.

별도 검수 파일은 `파일명.확장자.source.json`에 `title`, `publisher`, `url`, `edition`, `license`가 필요합니다. PDF에서 텍스트가 없는 페이지는 자동으로, 텍스트가 일부만 남은 페이지는 `ocr_pages` 배열에 지정해 Claude OCR로 처리합니다. PNG와 JPEG는 한 페이지로 취급합니다.

숫자나 불확실한 문자가 있는 OCR 결과는 운영자가 원본과 비교한 UTF-8 텍스트로 승인해야 적재됩니다. 실제 자료가 아닌 예시 경로는 작업할 파일로 바꿔 사용하세요.

```powershell
python -X utf8 ingest.py show-ocr data/public/scanned.pdf 2
python -X utf8 ingest.py review-ocr data/public/scanned.pdf 2 verified-page-2.txt
python -X utf8 ingest.py load
```

다시 인식할 때는 `retry-ocr <파일> <페이지>`를 실행합니다. 재시도하면 해당 페이지의 이전 검수 결과가 초기화됩니다.

## 점검

`python -X utf8 -m unittest -v`로 네트워크를 호출하지 않고 검색, 모델 분리, 인용 검증, 오류 처리, OCR, 세션 격리를 점검합니다. 서버 정상 응답은 `http://127.0.0.1:8501/_stcore/health`에서 확인합니다.
