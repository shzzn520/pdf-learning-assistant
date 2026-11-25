"""接口端到端测试：对应 spec AC-01~AC-10 的核心链路（Mock AI，无需真实 PDF 也能造知识点）。"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.extensions import db  # noqa: E402
from app.models import Course, Document, KnowledgePoint, Question, User  # noqa: E402
from conftest import auth  # noqa: E402


def _seed(app, token, with_questions=False):
    """直接造数据，绕开真实 PDF 上传（上传解析另测）。"""
    with app.app_context():
        from app.services.auth_service import current_user  # noqa: F401
        user = db.session.query(User).filter_by(nickname="答题测试").first()
        course = Course(user_id=user.id, name="操作系统", description="考研")
        db.session.add(course)
        db.session.commit()
        doc = Document(course_id=course.id, filename="os.pdf", file_path="uploads_test/os.pdf",
                       file_size=100, status="parsed", page_count=20, summary="操作系统摘要")
        db.session.add(doc)
        db.session.commit()
        kp = KnowledgePoint(document_id=doc.id, title="进程调度", content="进程调度的概念与算法。",
                            summary="调度概念", page_start=12, page_end=13)
        db.session.add(kp)
        db.session.commit()
        ids = {"user": user.id, "course": course.id, "document": doc.id, "knowledge": kp.id}
        if with_questions:
            q1 = Question(knowledge_point_id=kp.id, question_type="single", difficulty="medium",
                          question_text="下面哪项正确？", options_json=["A 对", "B 错"],
                          answer_text="A 对", explanation="见第12页")
            q2 = Question(knowledge_point_id=kp.id, question_type="multiple", difficulty="easy",
                          question_text="哪些正确？", options_json=["A", "B"], answer_text="A,B", explanation="")
            db.session.add_all([q1, q2])
            db.session.commit()
            ids["q1"], ids["q2"] = q1.id, q2.id
        return ids


class TestCourses:
    def test_ac01_create_list_update_delete(self, client, app, token):
        h = auth(token)
        r = client.post("/api/v1/courses", json={"name": "数据结构", "description": "课程"}, headers=h)
        assert r.get_json()["code"] == 0
        cid = r.get_json()["data"]["id"]
        assert any(c["id"] == cid for c in client.get("/api/v1/courses", headers=h).get_json()["data"]["courses"])
        r = client.put(f"/api/v1/courses/{cid}", json={"name": "数据结构（改）", "description": "更新"}, headers=h)
        assert r.get_json()["data"]["name"] == "数据结构（改）"
        r = client.delete(f"/api/v1/courses/{cid}", headers=h)
        assert r.get_json()["data"]["deleted"] is True
        assert not any(c["id"] == cid for c in client.get("/api/v1/courses", headers=h).get_json()["data"]["courses"])

    def test_resource_ownership(self, client, token):
        other = client.post("/api/v1/auth/test-login", json={"nickname": "另一个人"}).get_json()["data"]["token"]
        cid = client.post("/api/v1/courses", json={"name": "我的课"}, headers=auth(token)).get_json()["data"]["id"]
        r = client.get(f"/api/v1/courses/{cid}", headers=auth(other))
        assert r.status_code == 400 and r.get_json()["code"] == 1001


class TestKnowledgeAndQuestions:
    def test_ac03_knowledge_with_page_and_summary(self, client, app, token):
        ids = _seed(app, token)
        r = client.get(f"/api/v1/documents/{ids['document']}/knowledge", headers=auth(token))
        kp = r.get_json()["data"]["knowledge_points"][0]
        assert kp["page_start"] == 12 and kp["page_end"] == 13
        assert kp["summary"] == "调度概念"

    def test_ac04_generate_questions(self, client, app, token):
        ids = _seed(app, token)
        r = client.post(f"/api/v1/knowledge/{ids['knowledge']}/generate-questions",
                        json={"count": 10, "difficulty": "medium", "types": ["single", "multiple"]},
                        headers=auth(token))
        assert r.get_json()["code"] == 0
        assert len(r.get_json()["data"]["questions"]) == 10
        for q in r.get_json()["data"]["questions"]:
            assert q["question_type"] in ("single", "multiple")

    def test_ac05_ac06_answer_and_mistakes(self, client, app, token):
        ids = _seed(app, token, with_questions=True)
        h = auth(token)
        r = client.post(f"/api/v1/questions/{ids['q1']}/answer", json={"answer": "A 对"}, headers=h)
        assert r.get_json()["data"]["is_correct"] is True
        r = client.post(f"/api/v1/questions/{ids['q2']}/answer", json={"answer": "A"}, headers=h)
        assert r.get_json()["data"]["is_correct"] is False
        mistakes = client.get("/api/v1/mistakes", headers=h).get_json()["data"]["mistakes"]
        assert len(mistakes) == 1 and mistakes[0]["wrong_count"] == 1

    def test_ac10_ask_with_sources(self, client, app, token):
        ids = _seed(app, token)
        r = client.post(f"/api/v1/knowledge/{ids['knowledge']}/ask",
                        json={"question": "什么是进程调度？"}, headers=auth(token))
        data = r.get_json()["data"]
        assert data["answer"] and data["sources"]
        assert data["sources"][0]["page_start"] == 12


class TestReviewAndCheckin:
    def test_ac07_ac08_review_flow(self, client, app, token):
        ids = _seed(app, token)
        h = auth(token)
        # 答错生成复习任务
        qid = client.post(f"/api/v1/knowledge/{ids['knowledge']}/generate-questions",
                          json={"count": 1, "difficulty": "easy", "types": ["single"]}, headers=h) \
                      .get_json()["data"]["questions"][0]["id"]
        client.post(f"/api/v1/questions/{qid}/answer", json={"answer": "错误答案"}, headers=h)
        tasks = client.get("/api/v1/review/today", headers=h).get_json()["data"]["tasks"]
        assert len(tasks) >= 1
        tid = tasks[0]["id"]
        r = client.post(f"/api/v1/review/{tid}/complete", json={"is_correct": True}, headers=h)
        assert r.get_json()["data"]["next_due_at"]

    def test_checkin_and_stats(self, client, token):
        h = auth(token)
        r = client.post("/api/v1/checkin", json={}, headers=h)
        assert r.get_json()["data"]["continuous_days"] == 1
        r2 = client.post("/api/v1/checkin", json={}, headers=h)  # 幂等
        assert r2.get_json()["data"]["continuous_days"] == 1
        s = client.get("/api/v1/statistics/summary", headers=h).get_json()["data"]
        assert s["today_checked"] is True and s["total_learning_days"] == 1


class TestDocument:
    def test_upload_rejects_non_pdf(self, client, token):
        h = auth(token)
        cid = client.post("/api/v1/courses", json={"name": "上传测试"}, headers=h).get_json()["data"]["id"]
        r = client.post("/api/v1/documents/upload",
                        data={"course_id": str(cid), "file": (io.BytesIO(b"hello"), "a.txt")},
                        content_type="multipart/form-data", headers=h)
        assert r.status_code == 400 and r.get_json()["code"] == 1007

    def test_ac09_delete_document_cascades(self, client, app, token):
        ids = _seed(app, token, with_questions=True)
        h = auth(token)
        r = client.delete(f"/api/v1/documents/{ids['document']}", headers=h)
        assert r.get_json()["data"]["deleted"] is True
        assert client.get(f"/api/v1/documents/{ids['document']}", headers=h).get_json()["code"] == 1002
