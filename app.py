import os
from datetime import datetime
from collections import Counter

from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import UniqueConstraint
from werkzeug.middleware.proxy_fix import ProxyFix

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-before-deployment")
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

database_url = os.environ.get("DATABASE_URL", "sqlite:///grade_cut.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
elif database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}
db = SQLAlchemy(app)

GRADE_LEVEL = 1
CLASS_NUMBERS = list(range(1, 11))
STUDENT_NUMBERS = list(range(1, 41))

SUBJECTS = [
    "국어",
    "수학",
    "영어",
    "사회",
    "과학",
    "정보",
    "기술가정",
    "한국사",
]

EXAMS = [
    "1학기 중간고사",
    "1학기 기말고사",
    "1학기 학기말",
    "2학기 중간고사",
    "2학기 기말고사",
    "2학기 학기말",
]


def build_student_code(class_no: int, student_no: int) -> str:
    return f"{GRADE_LEVEL}{class_no:02d}{student_no:02d}"


class Score(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_code = db.Column(db.String(40), nullable=False, index=True)
    subject = db.Column(db.String(80), nullable=False, index=True)
    exam = db.Column(db.String(100), nullable=False, index=True)
    score = db.Column(db.Float, nullable=False)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    __table_args__ = (UniqueConstraint("student_code", "subject", "exam", name="uq_student_subject_exam"),)


def grade_for_rank(rank, total):
    pct = rank / total
    if pct <= 0.10:
        return 1
    if pct <= 0.34:
        return 2
    if pct <= 0.66:
        return 3
    if pct <= 0.90:
        return 4
    return 5


def analyze(rows):
    if not rows:
        return None
    scores = sorted([r.score for r in rows], reverse=True)
    n = len(scores)

    def cutoff(p):
        idx = max(0, min(n - 1, int((n * p) + 0.999999) - 1))
        return scores[idx]

    grade_counts = Counter()
    for row in rows:
        higher = sum(1 for s in scores if s > row.score)
        equal = sum(1 for s in scores if s == row.score)
        midrank = higher + (equal + 1) / 2
        grade_counts[grade_for_rank(midrank, n)] += 1

    buckets = Counter(int(round(r.score / 10.0) * 10) for r in rows)
    distribution = [{"range": f"{max(0, b-5)}~{b+5}", "count": buckets[b]} for b in sorted(buckets)]
    return {
        "count": n,
        "cutoffs": {10: cutoff(0.10), 34: cutoff(0.34), 66: cutoff(0.66), 90: cutoff(0.90)},
        "grade_counts": {g: grade_counts[g] for g in range(1, 6)},
        "distribution": distribution,
    }


@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        raw_grade = request.form.get("grade", str(GRADE_LEVEL)).strip()
        raw_class = request.form.get("class_no", "").strip()
        raw_number = request.form.get("student_no", "").strip()
        try:
            grade = int(raw_grade)
            class_no = int(raw_class)
            student_no = int(raw_number)
            if grade != GRADE_LEVEL:
                raise ValueError("grade")
            if class_no not in CLASS_NUMBERS or student_no not in STUDENT_NUMBERS:
                raise ValueError("range")
        except ValueError:
            flash("현재는 1학년만 지원하며, 반(1~10)과 번호(1~40)를 올바르게 선택해 주세요.")
            return redirect(url_for("login"))

        session["student_code"] = build_student_code(class_no, student_no)
        session["student_label"] = f"{grade}학년 {class_no}반 {student_no}번"
        return redirect(url_for("dashboard"))

    if session.get("student_code"):
        return redirect(url_for("dashboard"))

    return render_template(
        "login.html",
        grade=GRADE_LEVEL,
        class_numbers=CLASS_NUMBERS,
        student_numbers=STUDENT_NUMBERS,
    )


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():
    if not session.get("student_code"):
        return redirect(url_for("login"))

    if request.method == "POST":
        subject = request.form.get("subject", "").strip()
        exam = request.form.get("exam", "").strip()
        raw_score = request.form.get("score", "").strip()
        try:
            score = float(raw_score)
            if subject not in SUBJECTS or exam not in EXAMS or not (0 <= score <= 100):
                raise ValueError()
        except ValueError:
            flash("과목·시험을 선택하고 점수는 0~100 사이 숫자로 입력해 주세요.")
            return redirect(url_for("dashboard"))

        row = Score.query.filter_by(student_code=session["student_code"], subject=subject, exam=exam).first()
        if row:
            row.score = score
        else:
            row = Score(student_code=session["student_code"], subject=subject, exam=exam, score=score)
            db.session.add(row)
        db.session.commit()
        flash("점수가 저장되었습니다.")
        return redirect(url_for("dashboard"))

    mine = Score.query.filter_by(student_code=session["student_code"]).order_by(Score.exam, Score.subject).all()
    return render_template(
        "dashboard.html",
        mine=mine,
        subjects=SUBJECTS,
        exams=EXAMS,
        student_label=session.get("student_label", session["student_code"]),
    )


@app.route("/results")
def results():
    if not session.get("student_code"):
        return redirect(url_for("login"))

    subject = request.args.get("subject", "").strip()
    exam = request.args.get("exam", "").strip()
    pairs = db.session.query(Score.subject, Score.exam).distinct().order_by(Score.exam, Score.subject).all()
    rows = []
    stats = None
    if subject in SUBJECTS and exam in EXAMS:
        rows = Score.query.filter_by(subject=subject, exam=exam).all()
        stats = analyze(rows)

    return render_template(
        "results.html",
        pairs=pairs,
        subjects=SUBJECTS,
        exams=EXAMS,
        subject=subject,
        exam=exam,
        stats=stats,
    )


@app.cli.command("init-db")
def init_db():
    db.create_all()
    print("Database tables created.")


with app.app_context():
    db.create_all()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
