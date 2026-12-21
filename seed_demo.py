"""가상 데이터 120명분 생성: python seed_demo.py"""
import random
from app import app, db, Score

random.seed(42)
subjects = ["수학", "국어", "통합과학", "영어"]
exam = "2학기 기말고사"

with app.app_context():
    db.create_all()
    # 기존 동일 시험의 데모 데이터만 지우고 다시 생성
    Score.query.filter(Score.student_code.like("DEMO%"), Score.exam == exam).delete(synchronize_session=False)
    for student_no in range(1, 121):
        code = f"DEMO{student_no:03d}"
        for subject in subjects:
            # 과목마다 평균과 편차가 다른 가상 점수
            mean = {"수학": 72, "국어": 76, "통합과학": 81, "영어": 68}[subject]
            score = max(0, min(100, round(random.gauss(mean, 13), 1)))
            db.session.add(Score(
                student_code=code,
                subject=subject,
                exam=exam,
                score=score,
            ))
    db.session.commit()
    print("가상 데이터 120명 × 4과목 생성 완료")
