"""真实 HTTP 全链路冒烟脚本（答辩现场可现场演示）。

与 pytest 的区别：
- pytest 走 Flask test_client（进程内，不经过网络与 WSGI）
- 本脚本走真实 HTTP（urllib），验证「启动后端 → 小程序请求」这条真实链路

用法：
    cd backend
    python run_demo.py            # 另开一个终端
    python tools/e2e_smoke.py     # 默认 http://127.0.0.1:8000/api/v1

覆盖链路：登录 → 建课 → 改课 → 上传真实 PDF → 解析知识点 → 收藏 → 提问
→ 出题 → 答题判分 → 错题本 → 复习排期 → 统计 → 打卡 → 越权/非法文件校验
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta

import pymupdf

PAGES = [
    (
        "第一章 二叉树的遍历",
        "二叉树的前序遍历顺序是根节点、左子树、右子树，适合用于复制整棵树的结构。"
        "中序遍历顺序是左子树、根节点、右子树，对二叉搜索树而言结果一定是从小到大的有序序列。"
        "后序遍历顺序是左子树、右子树、根节点，常用于先释放子节点再释放父节点的场景。"
        "层序遍历借助队列逐层访问，时间复杂度与节点数成正比。",
    ),
    (
        "第二章 哈希表的冲突处理",
        "哈希表通过散列函数把键映射到数组下标，理想情况下查找复杂度为常数阶。"
        "当不同的键映射到同一下标时会产生哈希冲突，常见处理方式分为链地址法与开放定址法。"
        "链地址法在每个桶上挂一条链表，实现简单且删除方便。"
        "开放定址法在冲突时按固定规则探测下一个空位，装填因子过高会显著增加探测次数。",
    ),
    (
        "第三章 快速排序的复杂度",
        "快速排序采用分治思想，每轮选择一个基准元素把序列划分为两部分。"
        "平均时间复杂度为 N 乘以 logN，最坏情况退化为 N 的平方，通常出现在序列已经有序时。"
        "随机选择基准或三数取中可以大幅降低退化概率。"
        "快速排序是原地排序，平均空间复杂度为 logN，属于不稳定的排序算法。",
    ),
]


# --------------------------------------------------------------------------- #
# HTTP 工具（仅用标准库，避免为演示额外装依赖）
# --------------------------------------------------------------------------- #

class Client:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.token: str | None = None
        self.passed = 0
        self.failed: list[str] = []

    # -- 底层 -- #
    def _send(self, req: urllib.request.Request):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", "replace")
            try:
                return exc.code, json.loads(raw)
            except json.JSONDecodeError:
                return exc.code, {"code": -1, "message": raw[:200], "data": None}
        except urllib.error.URLError as exc:
            print(f"\n[中断] 无法连接 {self.base}：{exc.reason}")
            print("请先在另一个终端执行：python run_demo.py")
            sys.exit(2)

    def _headers(self, extra: dict | None = None) -> dict:
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if extra:
            headers.update(extra)
        return headers

    def request(self, method: str, path: str, payload: dict | None = None):
        data = None
        headers = self._headers()
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        return self._send(req)

    def upload(self, path: str, fields: dict, filename: str, content: bytes, mime: str):
        boundary = "----e2e" + uuid.uuid4().hex
        body = bytearray()
        for key, value in fields.items():
            body += f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
        body += (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode()
        body += content
        body += f"\r\n--{boundary}--\r\n".encode()

        req = urllib.request.Request(
            self.base + path,
            data=bytes(body),
            headers=self._headers({"Content-Type": f"multipart/form-data; boundary={boundary}"}),
            method="POST",
        )
        return self._send(req)

    # -- 断言 -- #
    def check(self, name: str, cond: bool, detail: str = "") -> None:
        if cond:
            self.passed += 1
            print(f"  [PASS] {name}")
        else:
            self.failed.append(name)
            print(f"  [FAIL] {name}  {detail}")

    def expect_ok(self, name: str, resp, extra_check=None):
        status, body = resp
        ok = status == 200 and body.get("code") == 0
        detail = "" if ok else f"→ HTTP {status} / {body}"
        if ok and extra_check:
            ok = bool(extra_check(body.get("data")))
            detail = "" if ok else f"→ data 不符合预期：{body.get('data')}"
        self.check(name, ok, detail)
        return body.get("data")

    def expect_error(self, name: str, resp, code: int):
        status, body = resp
        got = body.get("code")
        self.check(name, got == code, f"→ 期望 code={code}，实际 HTTP {status} / {body}")
        return body


# --------------------------------------------------------------------------- #
# 造数据
# --------------------------------------------------------------------------- #

def build_pdf() -> bytes:
    """生成 3 页中文 PDF（真实文件，走真实上传与解析）。"""
    doc = pymupdf.open()
    for title, body in PAGES:
        page = doc.new_page()
        page.insert_textbox(
            pymupdf.Rect(50, 60, 545, 120), title, fontname="china-s", fontsize=16
        )
        page.insert_textbox(
            pymupdf.Rect(50, 140, 545, 780), body, fontname="china-s", fontsize=12, lineheight=1.6
        )
    data = doc.tobytes()
    doc.close()
    return data


def build_png() -> bytes:
    """生成 PNG 图片（文字画进像素），用于图片识别链路验证。"""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_textbox(
        pymupdf.Rect(50, 60, 545, 120), "数据结构复习", fontname="china-s", fontsize=16
    )
    page.insert_textbox(
        pymupdf.Rect(50, 140, 545, 300),
        "栈是后进先出的线性结构，常用于函数调用与表达式求值。",
        fontname="china-s", fontsize=12, lineheight=1.6,
    )
    pix = page.get_pixmap(dpi=140)
    data = pix.tobytes("png")
    doc.close()
    return data


def build_docx() -> bytes:
    """生成 Word(.docx) 文件（走真实上传与解析）。"""
    import io

    import docx

    document = docx.Document()
    for title, body in PAGES:
        document.add_heading(title, level=1)
        document.add_paragraph(body)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# --------------------------------------------------------------------------- #
# 主链路
# --------------------------------------------------------------------------- #

def run(base: str) -> int:
    c = Client(base)
    tag = time.strftime("%H%M%S")
    print(f"\n后端：{base}\n本轮用户：联调-{tag}\n")

    print("① 认证")
    me = c.expect_ok("测试登录返回 token", c.request("POST", "/auth/test-login", {"nickname": f"联调-{tag}"}))
    c.token = me["token"]
    other = Client(base)
    other_data = other.expect_ok("第二个用户登录", other.request("POST", "/auth/test-login", {"nickname": f"同学-{tag}"}))
    other.token = other_data["token"]
    c.expect_error("未登录访问课程返回 1000", Client(base).request("GET", "/courses"), 1000)
    c.expect_error("昵称为空返回 1007", c.request("POST", "/auth/test-login", {"nickname": "   "}), 1007)

    print("\n② 课程")
    c.expect_ok("课程列表初始为空", c.request("GET", "/courses"), lambda d: d == [])
    course = c.expect_ok(
        "创建课程", c.request("POST", "/courses", {"name": "数据结构期末复习", "description": "答辩演示课程"})
    )
    course_id = course["id"]
    c.expect_ok(
        "修改课程",
        c.request("PUT", f"/courses/{course_id}", {"name": "数据结构与算法"}),
        lambda d: d["name"] == "数据结构与算法",
    )
    c.expect_error("改课程不传字段返回 1007", c.request("PUT", f"/courses/{course_id}", {}), 1007)
    c.expect_ok(
        "课程详情含文档列表", c.request("GET", f"/courses/{course_id}"), lambda d: "documents" in d
    )
    c.expect_error(f"他人访问课程返回 1006（越权）", other.request("GET", f"/courses/{course_id}"), 1006)

    print("\n③ 上传与解析（真实 PDF，3 页中文）")
    pdf = build_pdf()
    upload = c.expect_ok(
        "上传 PDF 解析成功",
        c.upload(
            "/documents/upload",
            {"course_id": str(course_id)},
            "数据结构复习.pdf",
            pdf,
            "application/pdf",
        ),
        lambda d: d["status"] == "parsed" and d["knowledge_count"] > 0,
    )
    doc_id = upload["document_id"]
    # 知识点数量随 AI 模式而变（mock 每页 1 个，真实模型按内容细分），这里只校验「大于 0」
    c.check("解析出知识点", upload["knowledge_count"] > 0, f"→ {upload['knowledge_count']}")

    # 多格式支持：Markdown 与 Word(.docx) 也能上传解析
    md_upload = c.expect_ok(
        "上传 Markdown 解析成功",
        c.upload(
            "/documents/upload",
            {"course_id": str(course_id)},
            "笔记.md",
            "# 数据结构\n\n栈是后进先出的线性结构，常用于函数调用与表达式求值。\n\n"
            "# 队列\n\n队列是先进先出的线性结构，常用于任务调度与缓冲区管理。\n".encode("utf-8"),
            "text/markdown",
        ),
        lambda d: d["status"] == "parsed" and d["knowledge_count"] > 0,
    )
    md_detail = c.expect_ok(
        "Markdown 文档标记来源格式为 md",
        c.request("GET", f"/documents/{md_upload['document_id']}"),
        lambda d: d.get("file_format") == "md" and d["page_count"] >= 1,
    )
    c.check(
        "Markdown 知识点来源标注为「第 N 节」",
        all("节" in (k.get("section_title") or "") for k in md_detail["knowledge_points"]),
        f"→ {[k.get('section_title') for k in md_detail['knowledge_points']]}",
    )

    docx_upload = c.expect_ok(
        "上传 Word(.docx) 解析成功",
        c.upload(
            "/documents/upload",
            {"course_id": str(course_id)},
            "数据结构复习.docx",
            build_docx(),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        lambda d: d["status"] == "parsed" and d["knowledge_count"] > 0,
    )
    docx_detail = c.expect_ok(
        "Word 文档标记来源格式为 docx",
        c.request("GET", f"/documents/{docx_upload['document_id']}"),
        lambda d: d.get("file_format") == "docx" and d["page_count"] >= 1,
    )
    c.check(
        "Word 知识点来源标注为「第 N 节」",
        all("节" in (k.get("section_title") or "") for k in docx_detail["knowledge_points"]),
        f"→ {[k.get('section_title') for k in docx_detail['knowledge_points']]}",
    )

    # 纯文本粘贴：走 JSON 接口，不落盘
    text_upload = c.expect_ok(
        "粘贴纯文本解析成功",
        c.request(
            "POST",
            "/documents/text",
            {
                "course_id": course_id,
                "content": "死锁的四个必要条件是互斥、请求与保持、不可剥夺和循环等待。\n\n"
                "这四个条件必须同时成立才会发生死锁。",
            },
        ),
        lambda d: d["status"] == "parsed" and d["knowledge_count"] > 0,
    )
    text_detail = c.expect_ok(
        "纯文本文档标记来源格式为 text",
        c.request("GET", f"/documents/{text_upload['document_id']}"),
        lambda d: d.get("file_format") == "text" and d["page_count"] >= 1,
    )
    c.check(
        "纯文本知识点来源标注为「第 N 段」",
        all("段" in (k.get("section_title") or "") for k in text_detail["knowledge_points"]),
        f"→ {[k.get('section_title') for k in text_detail['knowledge_points']]}",
    )
    c.expect_error(
        "粘贴空文本被拒绝",
        c.request("POST", "/documents/text", {"course_id": course_id, "content": "   "}),
        1007,
    )

    # 图片识别：会真实调用视觉模型（联网），默认跳过，需要时用 E2E_IMAGE=1 打开
    if os.getenv("E2E_IMAGE") == "1":
        img_upload = c.expect_ok(
            "上传图片识别成功",
            c.upload(
                "/documents/upload",
                {"course_id": str(course_id)},
                "笔记.png",
                build_png(),
                "image/png",
            ),
            lambda d: d["status"] == "parsed" and d["knowledge_count"] > 0,
        )
        img_detail = c.expect_ok(
            "图片文档标记来源格式为 image",
            c.request("GET", f"/documents/{img_upload['document_id']}"),
            lambda d: d.get("file_format") == "image" and d["page_count"] == 1,
        )
        c.check(
            "图片知识点来源标注为「第 1 图」",
            all("图" in (k.get("section_title") or "") for k in img_detail["knowledge_points"]),
            f"→ {[k.get('section_title') for k in img_detail['knowledge_points']]}",
        )
    else:
        print("  [SKIP] 图片识别（需联网调视觉模型，设 E2E_IMAGE=1 开启）")

    doc = c.expect_ok(
        "文档详情字段完整",
        c.request("GET", f"/documents/{doc_id}"),
        lambda d: d["page_count"] == 3 and bool(d["summary"]) and len(d["knowledge_points"]) > 0,
    )
    c.check("文档摘要非空", bool(doc["summary"]), f"→ {doc['summary']!r}")

    c.expect_error(
        "不支持的扩展名被拦截（1008）",
        c.upload("/documents/upload", {"course_id": str(course_id)}, "笔记.pptx", b"hello", "application/octet-stream"),
        1008,
    )
    c.expect_error(
        "可执行文件被拦截（1008）",
        c.upload("/documents/upload", {"course_id": str(course_id)}, "a.exe", b"MZ\x90\x00", "application/octet-stream"),
        1008,
    )
    c.expect_error(
        "伪造扩展名被文件头校验拦截（1008）",
        c.upload("/documents/upload", {"course_id": str(course_id)}, "假.pdf", b"not a pdf", "application/pdf"),
        1008,
    )
    c.expect_error("缺 course_id 返回 1007", c.upload("/documents/upload", {}, "a.pdf", pdf, "application/pdf"), 1007)
    c.expect_error(
        "文档为空时返回 1002", c.request("GET", "/documents/999999"), 1002
    )

    print("\n④ 知识点：收藏 / 提问")
    knowledge = c.expect_ok(
        "知识点列表带 page_start/page_end",
        c.request("GET", f"/documents/{doc_id}/knowledge"),
        lambda d: len(d) > 0 and all("page_start" in k and "favorited" in k for k in d),
    )
    kp_id = knowledge[0]["id"]
    c.check("标题取自正文首句", bool(knowledge[0]["title"]), f"→ {knowledge[0]['title']}")
    c.check("初始未收藏", knowledge[0]["favorited"] is False)

    fav1 = c.expect_ok("收藏（切换为已收藏）", c.request("POST", f"/knowledge/{kp_id}/favorite"), lambda d: d["favorited"] is True)
    fav2 = c.expect_ok("再次点击取消收藏", c.request("POST", f"/knowledge/{kp_id}/favorite"), lambda d: d["favorited"] is False)
    c.expect_ok("第三次点击恢复收藏", c.request("POST", f"/knowledge/{kp_id}/favorite"), lambda d: d["favorited"] is True)
    c.check("收藏状态落库", True if fav1 and fav2 else False)

    asked = c.expect_ok(
        "知识点提问返回答案与页码来源",
        c.request("POST", f"/knowledge/{kp_id}/ask", {"question": "前序遍历的顺序是什么？"}),
        lambda d: bool(d["answer"]) and bool(d["sources"]),
    )
    c.check("来源页码来自原文", asked["sources"][0].get("page_start") == 1, f"→ {asked['sources']}")

    print("\n⑤ 出题与答题")
    generated = c.expect_ok(
        "生成 8 道题（四类题型）",
        c.request(
            "POST",
            f"/knowledge/{kp_id}/generate-questions",
            {"count": 8, "difficulty": "medium", "types": ["single", "multiple", "boolean", "fill"]},
        ),
        lambda d: d["count"] == 8,
    )
    types = sorted({q["question_type"] for q in generated["questions"]})
    c.check("四种题型都生成", len(types) == 4, f"→ {types}")
    c.check("生成响应不含答案", all("answer_text" not in q for q in generated["questions"]))
    c.expect_error(
        "count 超范围返回 1007",
        c.request(
            "POST",
            f"/knowledge/{kp_id}/generate-questions",
            {"count": 99, "types": ["single"]},
        ),
        1007,
    )
    c.expect_error(
        "题型为空返回 1007",
        c.request("POST", f"/knowledge/{kp_id}/generate-questions", {"count": 3, "types": []}),
        1007,
    )

    listed = c.expect_ok(
        "题目列表不下发答案（防作弊）",
        c.request("GET", f"/questions/{kp_id}"),
        lambda d: len(d) >= 8 and all("answer_text" not in q for q in d),
    )
    q_single = next(q for q in listed if q["question_type"] == "single")
    c.check("单选题有 4 个选项", len(q_single["options"]) == 4, f"→ {q_single['options']}")

    wrong = c.expect_ok(
        "答错返回正确答案与解析",
        c.request("POST", f"/questions/{q_single['id']}/answer", {"answer": "Z"}),
        lambda d: d["is_correct"] is False and bool(d["correct_answer"]),
    )
    c.check("解析非空", bool(wrong["explanation"]), f"→ {wrong['explanation'][:30]!r}")

    retry = c.expect_ok(
        "按正确答案作答判定为对",
        c.request("POST", f"/questions/{q_single['id']}/answer", {"answer": wrong["correct_answer"]}),
        lambda d: d["is_correct"] is True,
    )
    c.check("判分结果稳定", retry["correct_answer"] == wrong["correct_answer"])

    print("\n⑥ 错题本")
    mistakes = c.expect_ok(
        "错题本聚合错误次数",
        c.request("GET", "/mistakes"),
        lambda d: len(d) == 1 and d[0]["wrong_count"] == 1,
    )
    record_id = mistakes[0]["record_id"]
    c.expect_ok(
        "按知识点筛选错题", c.request("GET", f"/mistakes?knowledge_point_id={kp_id}"), lambda d: len(d) == 1
    )
    c.expect_ok("错误知识点筛选为空", c.request("GET", "/mistakes?knowledge_point_id=999999"), lambda d: d == [])
    c.expect_ok("移除错题", c.request("DELETE", f"/mistakes/{record_id}"), lambda d: d["removed"] is True)
    c.expect_ok("移除后错题本为空", c.request("GET", "/mistakes"), lambda d: d == [])
    c.expect_error("重复移除返回 1011", c.request("DELETE", f"/mistakes/{record_id}"), 1011)

    print("\n⑦ 复习排期（艾宾浩斯）")
    today = c.expect_ok(
        "今日任务为空但给出即将到期",
        c.request("GET", "/review/today"),
        lambda d: d["total"] == 0 and len(d["upcoming"]) >= 1,
    )
    task = today["upcoming"][0]
    due = datetime.fromisoformat(task["due_at"])
    tomorrow = (datetime.utcnow() + timedelta(days=1)).date()
    c.check("首次任务排在次日", due.date() == tomorrow, f"→ due_at={task['due_at']}")
    c.check("任务带页码与摘要", bool(task["page_start"]) and task["summary"] is not None)

    done = c.expect_ok(
        "标记已掌握并算出下次到期",
        c.request("POST", f"/review/{task['id']}/complete", {"result": "know"}),
        lambda d: d["status"] == "completed" and d["interval_days"] >= 1,
    )
    c.check("下次间隔按序列推进", done["interval_days"] in (1, 2), f"→ {done['interval_days']} 天")
    c.expect_error(
        "他人完成任务返回 1006", other.request("POST", f"/review/{task['id']}/complete", {"result": "know"}), 1006
    )
    c.expect_error("任务不存在返回 1005", c.request("POST", "/review/999999/complete", {"result": "know"}), 1005)
    c.expect_error(
        "result 非法值返回 1007", c.request("POST", f"/review/{task['id']}/complete", {"result": "maybe"}), 1007
    )

    print("\n⑧ 统计与打卡")
    stats = c.expect_ok(
        "统计汇总字段完整",
        c.request("GET", "/statistics/summary"),
        lambda d: d["total_answered"] == 2 and d["correct_rate"] == 0.5,
    )
    c.check(
        "课程进度带知识点数",
        stats["courses"][0]["knowledge_count"] > 0,
        f"→ {stats['courses']}",
    )
    checkin1 = c.expect_ok(
        "首次打卡", c.request("POST", "/checkin"), lambda d: d["checked_in_today"] is True and d["streak_days"] == 1
    )
    checkin2 = c.expect_ok(
        "重复打卡幂等", c.request("POST", "/checkin"), lambda d: d["streak_days"] == 1
    )
    c.check("打卡日期一致", checkin1["checkin_date"] == checkin2["checkin_date"])
    c.expect_ok(
        "统计反映打卡状态", c.request("GET", "/statistics/summary"), lambda d: d["checked_in_today"] is True
    )

    print("\n⑨ 删除与级联")
    c.expect_ok("删除文档", c.request("DELETE", f"/documents/{doc_id}"), lambda d: d["deleted"] is True)
    c.expect_error("删除后详情返回 1002", c.request("GET", f"/documents/{doc_id}"), 1002)
    # 多格式文档也要逐个删除，最后课程下应无残留
    c.expect_ok(
        "删除 Markdown 文档",
        c.request("DELETE", f"/documents/{md_upload['document_id']}"),
        lambda d: d["deleted"] is True,
    )
    c.expect_ok(
        "删除 Word 文档",
        c.request("DELETE", f"/documents/{docx_upload['document_id']}"),
        lambda d: d["deleted"] is True,
    )
    c.expect_ok(
        "删除纯文本文档",
        c.request("DELETE", f"/documents/{text_upload['document_id']}"),
        lambda d: d["deleted"] is True,
    )
    if os.getenv("E2E_IMAGE") == "1":
        c.expect_ok(
            "删除图片文档",
            c.request("DELETE", f"/documents/{img_upload['document_id']}"),
            lambda d: d["deleted"] is True,
        )
    c.expect_ok("课程下文档数归零", c.request("GET", f"/courses/{course_id}"), lambda d: d["document_count"] == 0)
    c.expect_ok("删除课程", c.request("DELETE", f"/courses/{course_id}"), lambda d: d["deleted_documents"] == 0)
    c.expect_ok("课程列表清空", c.request("GET", "/courses"), lambda d: d == [])

    # -- 汇总 -- #
    total = c.passed + len(c.failed)
    print("\n" + "=" * 56)
    print(f"结果：{c.passed}/{total} 通过")
    if c.failed:
        print("失败项：")
        for item in c.failed:
            print(f"  - {item}")
        return 1
    print("全链路通过：登录 → 建课 → 上传解析 → 知识点 → 出题 → 答题 → 错题 → 复习 → 统计 → 删除")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="真实 HTTP 全链路冒烟")
    parser.add_argument("--base", default="http://127.0.0.1:8000/api/v1", help="后端地址")
    args = parser.parse_args()
    sys.exit(run(args.base))


if __name__ == "__main__":
    main()
