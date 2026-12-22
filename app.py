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
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

SUBJECTS = [
    "공통국어", "공통영어", "공통수학", "통합사회",
    "통합과학", "한국사", "정보", "기술 가정",
]
EXAMS = [
    f"{semester}학기 {exam}"
    for semester in (1, 2)
    for exam in ("중간고사", "기말고사", "원점수")
]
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
    scores = sorted([float(v) for v in values], reverse=True)
    n = len(scores)
    if not n:
        return None
    cuts = []
    for rate in CUMULATIVE_RATES[:-1]:
        index = max(0, math.ceil(n * rate / 100) - 1)
        cuts.append(scores[index])

    counts = Counter()
    i = 0
    while i < n:
        j = i
        while j < n and scores[j] == scores[i]:
            j += 1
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
        counts[grade] += j - i
        i = j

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
        "grade_rows": [
            {"grade": grade, "count": counts.get(grade, 0),
             "percent": round(counts.get(grade, 0) / n * 100, 1)}
            for grade in GRADE_NAMES
        ],
    }


@app.before_request
def create_tables():
    db.create_all()


@app.route("/", methods=["GET", "POST"])
def home():
    if request.method == "POST":
        grade = request.form.get("grade", "")
        classroom = request.form.get("classroom", "")
        number = request.form.get("number", "")
        if grade != "1" or classroom not in {str(i) for i in range(1, 11)} or number not in {str(i) for i in range(1, 41)}:
            flash("학년, 반, 번호를 목록에서 올바르게 선택해 주세요.")
            return redirect(url_for("home"))
        session["student_code"] = f"{grade}-{int(classroom):02d}-{int(number):02d}"
        return redirect(url_for("dashboard"))
    if session.get("student_code"):
        return redirect(url_for("dashboard"))
    return render_template("login.html", classrooms=range(1, 11), numbers=range(1, 41))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/dashboard")
def dashboard():
    if not session.get("student_code"):
        return redirect(url_for("home"))
    my_count = Score.query.filter_by(student_code=session["student_code"]).count()
    return render_template("dashboard.html", subjects=SUBJECTS, exams=EXAMS, my_count=my_count)


@app.route("/submit", methods=["POST"])
def submit_score():
    if not session.get("student_code"):
        return redirect(url_for("home"))
    subject = request.form.get("subject", "").strip()
    exam = request.form.get("exam", "").strip()
    raw_score = request.form.get("score", "").strip()
    if subject not in SUBJECTS or exam not in EXAMS:
        flash("과목과 시험명을 목록에서 선택해 주세요.")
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
        db.session.add(Score(student_code=session["student_code"],
                             subject=subject, exam=exam, score=score))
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
    analysis = None
    histogram = []
    if subject in SUBJECTS and exam in EXAMS:
        values = [row[0] for row in db.session.query(Score.score)
                  .filter(Score.subject == subject, Score.exam == exam).all()]
        analysis = calculate_analysis(values)
        if values:
            buckets = defaultdict(int)
            for value in values:
                bucket = min(int(value // 10) * 10, 90)
                label = f"{bucket}~{bucket + 9}" if bucket < 90 else "90~100"
                buckets[label] += 1
            labels = [f"{i}~{i+9}" for i in range(0, 90, 10)] + ["90~100"]
            histogram = [{"label": label, "count": buckets.get(label, 0)} for label in labels]
    return render_template("results.html", subjects=SUBJECTS, exams=EXAMS,
                           selected_subject=subject, selected_exam=exam,
                           analysis=analysis, histogram=histogram)


@app.route("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
