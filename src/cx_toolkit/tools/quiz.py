"""随堂练习与考试抓取（App 活动接口）。

Web 端拿不到随堂练习：它是 App 活动（activeType=42），
必须走 mobilelearn 的 activelist + quizDetail2。
考试列表必须带 status=3 才会出现已完成的期中/期末。
"""
from __future__ import annotations

import html as html_mod
import json
import re
from datetime import datetime

MOBILELEARN = "https://mobilelearn.chaoxing.com"
EXAMLIST = "https://mooc1-api.chaoxing.com/exam-ans/exam/test/examcode/examlist"

# activeType → 中文名
ACTIVE_TYPES = {
    "42": "随堂练习", "2": "签到", "3": "投票", "4": "问卷",
    "5": "抢答", "6": "讨论", "23": "直播", "64": "作业",
}

QUIZ_TYPE = {0: "单选题", 1: "多选题", 2: "填空题", 3: "判断题", 4: "简答题"}


def _strip(text: str) -> str:
    """去标签 + 反转义 + 压空白，保留图片 URL 单独返回。"""
    if not text:
        return ""
    t = re.sub(r"<img[^>]*>", "", text)
    t = re.sub(r"<[^>]+>", " ", t)
    for a, b in (("&nbsp;", " "), ("&lt;", "<"), ("&gt;", ">"),
                 ("&amp;", "&"), ("&quot;", '"'), ("&#39;", "'")):
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", t).strip()


def images_in(text: str) -> list[str]:
    return re.findall(r'<img[^>]+src="([^"]+)"', text or "")


def fetch_activities(client, course: dict, fid: str,
                     active_type: str | None = "42") -> list[dict]:
    """课程活动列表（默认只要随堂练习 activeType=42）。"""
    r = client.get(f"{MOBILELEARN}/v2/apis/active/student/activelist", params={
        "fid": fid, "courseId": course["courseid"],
        "classId": course["clazzid"], "showNotStartedActive": 0,
    })
    data = (r.json() or {}).get("data") or {}
    acts = data.get("activeList") or []
    if active_type is not None:
        acts = [a for a in acts if str(a.get("activeType")) == str(active_type)]

    def _key(a: dict):
        """按名称里的数字自然排序（随堂练习2 排在 10 前面）。"""
        name = str(a.get("nameOne") or "")
        m = re.search(r"(\d+)", name)
        return (name[:m.start()] if m else name,
                int(m.group(1)) if m else 0,
                str(a.get("startTime") or ""))

    acts.sort(key=_key)
    return acts


def fetch_quiz(client, active_id) -> dict:
    """随堂练习题目：questionlist 里每题含 type/content/options(JSON串)/学生答案/正确答案。"""
    r = client.get(f"{MOBILELEARN}/v2/apis/quiz/quizDetail2", params={
        "activeId": active_id, "DB_STRATEGY": "PRIMARY_KEY",
        "STRATEGY_PARA": "activeId",
    })
    j = r.json() or {}
    if j.get("result") != 1:
        raise RuntimeError(f"quizDetail2 失败: {str(j.get('msg') or j)[:100]}")
    return j.get("data") or {}


def normalize_quiz(q: dict) -> dict:
    """把原始题对象转成统一结构，options 解析成 [{name, content, images}]。"""
    try:
        raw_opts = json.loads(q.get("options") or "[]")
    except Exception:
        raw_opts = []
    opts = []
    for o in raw_opts:
        content = o.get("content") or ""
        opts.append({
            "name": (o.get("name") or "").strip(),
            "text": _strip(content),
            "images": images_in(content),
        })
    content = q.get("content") or ""
    return {
        "type": QUIZ_TYPE.get(q.get("type"), f"题型{q.get('type')}"),
        "stem": _strip(content),
        "stem_images": images_in(content),
        "options": opts,
        "my_answer": _strip(str(q.get("studentAnswer") or "")),
        "right_answer": _strip(str(q.get("rightAnswer") or "")),
        "analysis": _strip(str(q.get("answerAnalysis") or "")),
        "analysis_images": images_in(str(q.get("answerAnalysis") or "")),
        "score": str(q.get("score") or ""),
    }


def collect_quizzes(client, course: dict, fid: str) -> list[dict]:
    """整门课的所有随堂练习（含题目），按名称排序。"""
    out = []
    for act in fetch_activities(client, course, fid, "42"):
        try:
            data = fetch_quiz(client, act["id"])
        except Exception as e:
            out.append({"name": act.get("nameOne"), "id": act["id"],
                        "error": str(e), "questions": []})
            continue
        qs = [normalize_quiz(q) for q in (data.get("questionlist") or [])]
        out.append({
            "name": act.get("nameOne"),
            "id": act["id"],
            "start": act.get("nameFour"),
            "questions": qs,
        })
    return out


def fetch_exam_list(client, status: str = "3") -> list[dict]:
    """考试列表。status=3 → 已完成的考试（期中/期末都在这里）；
    不传 status 只会返回 4 行陈年旧数据。"""
    r = client.get(EXAMLIST, params={"status": status} if status else {})
    rows = []
    for row in re.findall(r'<tr[^>]*class="dataTr"[^>]*>([\s\S]*?)</tr>', r.text):
        tds = [html_mod.unescape(re.sub(r"<[^>]+>", "", td)).strip()
               for td in re.findall(r"<td[^>]*>([\s\S]*?)</td>", row)]
        if len(tds) >= 9:
            rows.append({
                "index": tds[0], "name": tds[1], "time": tds[2],
                "duration": tds[3], "status": tds[5], "answer": tds[6],
                "score": tds[7], "mode": tds[8],
            })
    return rows


def exam_is_viewable(html_text: str) -> bool:
    """考后结果页会写「本试卷考后不允许查看」——教师权限设置，无法绕过。"""
    return "不允许查看" not in html_text and "无权限访问" not in html_text
