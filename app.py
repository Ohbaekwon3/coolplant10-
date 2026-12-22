import math
import os
from collections import Counter, defaultdict

from flask import Flask, flash, redirect, render_template, request, session, url_for
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import UniqueConstraint, func
from sqlalchemy.exc import IntegrityError

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-this-secret")
database_url = os.environ.get("DATABASE_URL", "sqlite:///grade_cut.db")

# Supabase의 PostgreSQL 연결 주소가 postgres://로 시작하면 SQLAlchemy 형식으로 보정
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

CUMULATIVE_RATES = [10, 34, 66, 90, 100]
GRADE_NAMES = [1, 2, 3, 4, 5]


class Score(db.Model):
    __tablename__ = "scores"
    id = db.Column(db.Integer, primary_key=True)
    student_code = db.Column(db.String(32), nullable=False)
    subject = db.Column(db.String(80), nullable=False)
    exam = db.Column(db.String(80), nullable=False)
    score = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("student_code", "subject", "exam", name="uq_student_subject_exam"),
    )


def calculate_analysis(values):
    """점수 목록으로 등급 컷과 등급별 인원을 계산한다. 개인별 점수는 반환하지 않는다."""
    scores = sorted([float(v) for v in values], reverse=True)
    n = len(scores)
    if n == 0:
        return None

    # 누적 비율 위치에 해당하는 점수. 동점자가 있으면 실제 등급별 인원은 목표 비율과 달라질 수 있다.
    cuts = []
    for rate in CUMULATIVE_RATES[:-1]:
        index = max(0, math.ceil(n * rate / 100) - 1)
        cuts.append(scores[index])

    # 동점자는 같은 백분위/등급으로 처리하기 위해 중간 순위를 사용한다.
    counts = Counter()
    i = 0
    while i < n:
        j = i
        while j < n and scores[j] == scores[i]:
            j += 1
        tie_count = j - i
        midrank_percent = (((i + 1) + j) / 2) / n * 100
        if midrank_percent <= 10:
            grade = 1
        elif midrank_percent <= 34:
            grade = 2
        elif midrank_percent <= 66:
            grade = 3
        elif midrank_percent <= 90:
            grade = 4
        else:
            grade = 5
        counts[grade] += tie_count
        i = j

    grade_rows = []
    for grade in GRADE_NAMES:
        grade_rows.append({
            "grade": grade,
            "count": counts.get(grade, 0),
            "percent": round(counts.get(grade, 0) / n * 100, 1),
        })

    return {
        "count": n,
        "average": round(sum(scores) / n, 2),
        "highest": scores[0],
        "lowest": scores[-1],
        "cuts": [
            {"grade": 1, "rate": "상위 10%", "score": cuts[0]},
            {"grade": 2, "rate": "누적 34%", "score": cuts[1]},
            {"grade": 3, "rate": "누적 66%", "score": cuts[2]},
            {"grade": 4, "rate": "누적 90%", "score": cuts[3]},
        ],
        "grade_rows": grade_rows,
    }


@app.before_request
def create_tables():
    # 첫 실행 시 테이블 생성. 실제 운영에서는 별도 마이그레이션을 권장.
    db.create_all()


@app.route("/", methods=["GET", "POST"])
def home():
    if request.method == "POST":
        code = request.form.get("student_code", "").strip()
        if not code or len(code) > 32:
            flash("학번 코드를 올바르게 입력해 주세요.")
            return redirect(url_for("home"))
        # 현재 버전은 학번을 사용자 식별 코드로만 사용한다.
        # 코드만으로 본인 확인이 되는 것은 아니므로 실제 운영 전 학교 인증이 필요하다.
        session["student_code"] = code
        return redirect(url_for("dashboard"))

    if session.get("student_code"):
        return redirect(url_for("dashboard"))
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/dashboard")
def dashboard():
    if not session.get("student_code"):
        return redirect(url_for("home"))

    subjects = [
        row[0] for row in db.session.query(Score.subject)
        .distinct().order_by(Score.subject).all()
    ]
    exams = [
        row[0] for row in db.session.query(Score.exam)
        .distinct().order_by(Score.exam).all()
    ]
    my_count = Score.query.filter_by(student_code=session["student_code"]).count()
    return render_template("dashboard.html", subjects=subjects, exams=exams, my_count=my_count)


@app.route("/submit", methods=["POST"])
def submit_score():
    if not session.get("student_code"):
        return redirect(url_for("home"))

    subject = request.form.get("subject", "").strip()
    exam = request.form.get("exam", "").strip()
    raw_score = request.form.get("score", "").strip()

    if not subject or not exam or len(subject) > 80 or len(exam) > 80:
        flash("과목명과 시험명을 확인해 주세요.")
        return redirect(url_for("dashboard"))

    try:
        score = float(raw_score)
    except (TypeError, ValueError):
        flash("점수는 숫자로 입력해 주세요.")
        return redirect(url_for("dashboard"))

    if not 0 <= score <= 100:
        flash("점수는 0점부터 100점 사이로 입력해 주세요.")
        return redirect(url_for("dashboard"))

    existing = Score.query.filter_by(
        student_code=session["student_code"], subject=subject, exam=exam
    ).first()

    if existing:
        existing.score = score
        flash("기존 제출 점수를 수정했습니다.")
    else:
        db.session.add(Score(
            student_code=session["student_code"],
            subject=subject,
            exam=exam,
            score=score,
        ))
        flash("점수가 제출되었습니다.")

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("저장 중 문제가 발생했습니다. 다시 시도해 주세요.")

    return redirect(url_for("dashboard"))


@app.route("/results")
def results():
    if not session.get("student_code"):
        return redirect(url_for("home"))

    subject = request.args.get("subject", "").strip()
    exam = request.args.get("exam", "").strip()

    subjects = [r[0] for r in db.session.query(Score.subject).distinct().order_by(Score.subject).all()]
    exams = [r[0] for r in db.session.query(Score.exam).distinct().order_by(Score.exam).all()]

    analysis = None
    histogram = []
    if subject and exam:
        values = [
            row[0] for row in db.session.query(Score.score)
            .filter(Score.subject == subject, Score.exam == exam).all()
        ]
        analysis = calculate_analysis(values)

        if values:
            # 10점 단위 점수 분포(집계만 공개)
            buckets = defaultdict(int)
            for value in values:
                bucket = min(int(value // 10) * 10, 90)
                label = f"{bucket}~{bucket + 9}" if bucket < 90 else "90~100"
                buckets[label] += 1
            labels = [f"{i}~{i+9}" for i in range(0, 90, 10)] + ["90~100"]
            histogram = [{"label": label, "count": buckets.get(label, 0)} for label in labels]

    return render_template(
        "results.html",
        subjects=subjects,
        exams=exams,
        selected_subject=subject,
        selected_exam=exam,
        analysis=analysis,
        histogram=histogram,
    )


@app.route("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
