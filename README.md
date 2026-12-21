# 교내 등급 컷 예측 웹사이트 (1차 버전)

## 포함 기능
- 학번 코드 입력 및 세션 로그인
- 과목·시험별 점수 제출 및 본인 제출 점수 수정
- 전체 제출 데이터 기반 예상 등급 컷 계산
- 등급별 집계 인원과 점수 분포 공개
- 개인별 점수 및 학번은 결과 화면에 표시하지 않음
- SQLite 로컬 개발 / PostgreSQL 배포 지원

## 1. 로컬 실행
Python 3.10 이상을 권장합니다.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

브라우저에서 http://127.0.0.1:5000 접속

## 2. 가상 데이터 생성
다른 터미널에서 가상환경을 활성화한 뒤 실행합니다.

```bash
python seed_demo.py
```

데모 학번은 DEMO001부터 DEMO120까지입니다.
로그인 후 '수학' 또는 다른 과목, '2학기 기말고사'를 선택해 결과를 확인합니다.

## 3. Supabase PostgreSQL 연결
1. Supabase에서 프로젝트를 생성합니다.
2. Project Settings의 Database에서 연결 문자열을 확인합니다.
3. 배포 환경변수 `DATABASE_URL`에 PostgreSQL 연결 문자열을 등록합니다.
4. `SECRET_KEY`에는 충분히 길고 임의적인 문자열을 설정합니다.
5. 앱이 처음 실행될 때 테이블이 생성됩니다.

네트워크 환경에 따라 Supabase의 direct connection 또는 session pooler 주소를 사용하세요.
비밀번호에 특수문자가 있으면 URL 인코딩이 필요할 수 있습니다.

## 4. Render 배포 개요
1. 이 폴더를 GitHub 저장소에 올립니다.
2. Render에서 New > Web Service로 저장소를 연결합니다.
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `gunicorn app:app`
5. 환경변수 `DATABASE_URL`, `SECRET_KEY`를 설정합니다.
6. 배포 후 `/health`에 접속해 `{"status":"ok"}`가 나오는지 확인합니다.

무료 요금제의 제공 여부와 제한은 바뀔 수 있으므로 배포 시점의 요금 조건을 확인하세요.
Render의 임시 디스크에 SQLite를 저장하지 마세요. 실제 운영 데이터는 PostgreSQL에 저장해야 합니다.

## 중요한 운영 전 확인사항
- 현재 학번 코드는 입력한 문자열일 뿐, 본인 인증 수단이 아닙니다. 다른 학생이 타인의 학번을 입력할 수 있습니다.
- 실제 학교에서 운영하기 전 학교의 승인, 개인정보 처리 기준, 보관 기간, 삭제 절차를 확인하세요.
- 실명, 전화번호 등 불필요한 개인정보는 수집하지 마세요.
- 현재는 과목·시험 이름을 자유 입력하므로 표기가 다르면 통계가 분리됩니다. 실제 운영에서는 관리자가 과목·시험 목록을 미리 등록하는 방식이 좋습니다.
- 동점자는 같은 등급으로 분류합니다. 따라서 등급별 실제 인원 비율이 10/24/32/24/10과 정확히 일치하지 않을 수 있습니다.
- 이 프로그램은 제출된 점수 표본을 이용한 추정치이며 공식 등급 컷이 아닙니다.
- 현재 코드는 초기 프로토타입입니다. CSRF 방어, 관리자 기능, 인증 강화, 데이터 백업, 접근 제한 등을 추가한 뒤 실제 학생에게 공개해야 합니다.
