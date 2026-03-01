# Food Safety Mailer

식품안전정보원 공공 API에서 12개국 식품 안전 정보를 자동 수집하고, GPT-4o-mini로 요약한 뒤 이메일로 발송하는 시스템

## 파이프라인

```
공공API → 데이터 수집 → SQLite 저장(중복제거) → GPT 요약 → HTML 이메일 발송
```

## 프로젝트 구조

```
├── main.py                  # CLI 진입점
├── config.yaml              # 수집 대상 국가, 스케줄, 메일링 설정
├── .env.example             # 환경변수 템플릿
├── requirements.txt
└── src/
    ├── collector.py          # 식품안전정보원 API 데이터 수집
    ├── database.py           # SQLite DB 관리 (SHA-256 중복 방지)
    ├── summarizer.py         # GPT-4o-mini 뉴스 요약
    ├── mailer.py             # SMTP 이메일 발송 (국가별 그룹핑)
    ├── scheduler.py          # APScheduler 자동화 스케줄링
    └── templates/
        └── weekly_digest.html  # 이메일 HTML 템플릿
```

## 설치 및 실행

```bash
pip install -r requirements.txt

cp .env.example .env
# .env 파일에 API 키 입력
```

```bash
# 데이터 수집
python main.py collect

# 이메일 발송
python main.py send

# 자동화 실행 (수집: 매일 9시, 발송: 매주 월요일 10시)
python main.py run
```

## 환경변수

| 변수 | 설명 |
|------|------|
| `FOODINFO_API_KEY` | 식품안전정보원 API 키 |
| `OPENAI_API_KEY` | OpenAI API 키 (GPT 요약용) |
| `SMTP_HOST` | SMTP 서버 주소 |
| `SMTP_PORT` | SMTP 포트 |
| `SMTP_USER` | 발신 이메일 |
| `SMTP_PASSWORD` | 이메일 앱 비밀번호 |

## 기술 스택

- Python 3.10+
- OpenAI GPT-4o-mini
- SQLite
- APScheduler
- Jinja2
