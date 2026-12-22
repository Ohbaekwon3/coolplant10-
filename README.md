# 등급 컷 분석 웹사이트 v2

## 로컬 실행
```bash
python -m pip install -r requirements.txt
python app.py
```
브라우저에서 `http://127.0.0.1:5000` 접속.

## Render 배포
- Build Command: `pip install -r requirements.txt`
- Start Command: `gunicorn app:app`
- Environment Variables:
  - `SECRET_KEY`: 길고 임의적인 비밀 문자열
  - `DATABASE_URL`: Supabase의 PostgreSQL 연결 URI

앱은 `postgres://` 또는 `postgresql://` URI를 `postgresql+psycopg://`로 바꿔 psycopg 3 드라이버를 사용합니다. Supabase에서 제공하는 URI를 그대로 DATABASE_URL에 넣으면 됩니다.

## 데이터 관련 주의
- 로컬에서 생성한 SQLite 데이터는 Supabase로 자동 이전되지 않습니다.
- 학번 입력은 단순한 식별 코드이며 실제 본인 인증이 아닙니다.
- 실제 학생 점수를 수집하기 전 학교의 승인, 접근 통제, 개인정보 처리 방침 및 보안 검토가 필요합니다.
- 현재 분석은 제출된 표본을 바탕으로 한 추정치이며 공식 등급 컷이 아닙니다.
