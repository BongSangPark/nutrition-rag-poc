# 운영 안내

## 환경변수

로컬 환경변수는 프로젝트의 `.env`에서 읽습니다. 실행 프로세스에 같은 이름의 환경변수가 있으면 그 값을 우선합니다. 비밀 값 없이 시작할 때는 [환경변수 예시](../.env.example)를 참고합니다.

| 이름 | 역할 |
| --- | --- |
| `OPENAI_API_KEY` | OCR, 임베딩, Luna 작성, Terra 검수 |
| `DATABASE_URL` | 검색과 계정·채팅 조회 및 저장에 사용하는 Neon 풀링 연결 |
| `DATABASE_URL_UNPOOLED` | 스키마 설치와 적재에 사용하는 Neon 직접 연결 |
| `EVAL_MODEL` | OpenAI 검수 모델 ID. 기본값 `gpt-6.1-terra` |
| `BGE_MIN_SCORE` | 시그모이드로 변환한 BGE 관련도 기준. 기본값 `0.25` |
| `FASTEMBED_CACHE_PATH` | BGE 모델 캐시 폴더 |

서비스 계정에는 `rag_sources`와 `rag_chunks` 조회 권한, `app_*` 테이블과 해당 ID 시퀀스에는 계정·채팅 저장에 필요한 권한을 부여합니다. 자료 적재와 스키마 변경에는 직접 연결을 사용합니다. 환경변수를 변경한 뒤에는 Streamlit 프로세스를 재시작합니다.

## 계정과 로그인 세션

먼저 `python -X utf8 ingest.py init`을 실행합니다. 운영자는 `python -X utf8 accounts.py student_a`로 계정을 만들고 화면에 숨겨진 프롬프트에 비밀번호를 두 번 입력합니다. 로그인은 브라우저 연결의 Streamlit 세션으로 유지합니다. 새 연결에서 다시 로그인하면 Neon의 저장된 대화를 읽습니다.

로그인 시도 제한을 적용할 때 계정 이름과 Streamlit이 확인한 접속 주소를 Neon에 기록합니다. 범위별 제한은 15분 후 다시 계산됩니다. 공개 운영 환경에서는 보관 기간에 맞춰 만료된 `app_login_attempts` 행을 삭제하는 운영 절차와 개인정보 문의 창구를 정합니다.

## 새 DB 또는 변경된 자료

```powershell
python -X utf8 collect.py
python -X utf8 ingest.py init
python -X utf8 ingest.py load
```

`init`은 `vector`, `pg_trgm`과 테이블을 준비합니다. `load`는 동일한 자료를 건너뛰며 적재용 임베딩의 일시적 한도 오류를 재시도합니다. 출처별 완료 수가 콘솔에 표시됩니다.

추가 공개자료를 넣을 때는 파일 옆에 `파일명.확장자.source.json`을 만들고 `title`, `publisher`, `url`, `edition`, `license` 항목을 작성합니다. 텍스트가 일부만 있는 스캔 페이지는 `ocr_pages` 배열에 지정합니다.

## OCR 검수

숫자 또는 판독 불가 필드가 있는 OCR 결과가 생기면 해당 파일의 새 버전 적재를 보류합니다. 원본과 대조해 확인한 텍스트를 UTF-8 파일로 준비한 뒤 다음 순서로 반영합니다.

```powershell
python -X utf8 ingest.py show-ocr data/public/scanned.pdf 2
python -X utf8 ingest.py review-ocr data/public/scanned.pdf 2 verified-page-2.txt
python -X utf8 ingest.py load
```

이미 읽은 페이지를 다시 인식하려면 `retry-ocr <파일> <페이지>`를 실행합니다. 이미지 한 장은 1페이지로 처리합니다.

## 동작 확인

| 화면 또는 상태 | 확인할 부분 |
| --- | --- |
| 서버 설정 안내 | 실행 프로세스의 `OPENAI_API_KEY`, `DATABASE_URL` |
| 테이블 없음 또는 검색 오류 | Neon 연결 대상과 `ingest.py init`, `load` 실행 여부 |
| 관련 자료 없음 | 출처 범위, 식품명·코드, BGE 관련도 기준 |
| 응답 지연 | DB·질문 임베딩, BGE 초기 모델 로딩과 CPU 실행, 작성·검수 횟수 |

```powershell
python -X utf8 -m unittest -v
```

저장소의 Dockerfile은 실행 의존성과 BGE 모델을 이미지에 포함합니다. Vercel Container Runtime 설정은 배포용으로 준비돼 있습니다. [Vercel 컨테이너 문서](https://vercel.com/docs/functions/runtimes/container)
