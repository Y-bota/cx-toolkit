# -*- coding: utf-8 -*-
"""作业题目级解析（并入自 superstar-checker）：列表 -> 题目（解字体反爬）-> 答案暂存。

与 xuexitong-cli 的作业模块分工：
- xuexitong-cli 自带：作业列表/详情/截止看板（fetch_homework / fetch_homework_detail）
- 本模块补充：题目级解析（含 cxsecret 字体反爬还原）、答案暂存（save_homework，不自动提交）

HTTP 层复用 xuexitong 的 ChaoxingClient（自动重登/缓存/反爬处理）。
"""

import re
from urllib.parse import urljoin

from ..client import hidden_value
from . import decode as cxdecode
from . import secret_font

MOOC1 = "https://mooc1.chaoxing.com"
MOOC2_ANS = "https://mooc2-ans.chaoxing.com"

# MCP server 进程内缓存：work_id -> 作答页状态
_WORK_CACHE: dict[str, dict] = {}
# work_id -> 详情页 URL（来自列表）
_LIST_CACHE: dict[str, str] = {}


def _get_work_enc(client, c: dict) -> str:
    """课程中间页 302 链后，从最终页面提取 workEnc。"""
    resp = client.get(f"{MOOC1}/visit/stucoursemiddle", params={
        "courseid": c["courseid"], "clazzid": c["clazzid"], "cpi": c["cpi"],
        "ismooc2": "1", "v": "2",
    }, headers={"Referer": f"{MOOC2_ANS}/mooc2-ans/visit/interaction"})
    m = re.search(r'id="workEnc"[^>]*value="([^"]+)"', resp.text) or \
        re.search(r"value=\"([0-9a-f]{32})\"[^>]*id=\"workEnc\"", resp.text)
    if not m:
        m = re.search(r"enc=([0-9a-f]{32})", str(resp.url))
    if not m:
        raise RuntimeError("未能从课程页提取 workEnc（页面结构可能变化）")
    return m.group(1)


def fetch_homework_questions(client, c: dict, work_id: str = "",
                             detail_url: str = "") -> dict:
    """抓取单份作业的完整题目（自动解字体反爬）。

    入参：course 字典 c（courseid/clazzid/cpi）+ work_id 或 detail_url。
    返回 {work_id, title, questions:[{id,type,type_name,title,options}]}
    """
    # 1. 先拿作业列表（含详情 URL），按 work_id 匹配
    if not detail_url:
        items = _fetch_homework_items(client, c)
        if not items:
            raise RuntimeError("该课程没有作业或作业列表为空")
        hit = None
        if work_id:
            hit = next((it for it in items if str(it.get("work_id")) == str(work_id)), None)
        if not hit:
            # 没给 work_id 时：取第一份待办（未提交）作业
            hit = next((it for it in items if "未" in it["status"] or "待" in it["status"]), None) \
                or items[0]
        detail_url = hit.get("detail_url") or hit.get("url") or ""
        work_id = work_id or hit.get("work_id", "")
    if not detail_url.startswith("http"):
        detail_url = urljoin(MOOC1, detail_url)

    # 2. 抓作答页
    resp = client.get(detail_url, headers={"Referer": f"{MOOC1}/mooc2/work/list"})
    parsed = cxdecode.parse_work_page(resp.text)
    if not parsed["questions"]:
        raise RuntimeError("作业页未解析到题目（可能已提交/已关闭，或页面结构变化）")
    _WORK_CACHE[str(work_id)] = {
        "action": parsed["action"],
        "hidden": parsed["hidden"],
        "questions": parsed["questions"],
        "page_url": str(resp.url),
    }
    # 补充标题
    title = ""
    m = re.search(r"<title>([^<]*)</title>", resp.text)
    if m:
        title = re.sub(r"\s+", " ", m.group(1)).strip()
    return {"work_id": str(work_id), "title": title, "questions": parsed["questions"]}


def _fetch_homework_items(client, c: dict) -> list[dict]:
    """作业列表（含 work_id / 详情 URL / 状态），兼容 xuexitong 的 enc 签名。

    自动翻页，合并所有页的作业（第 2 页起多为随堂练习）。
    """
    page = client.get(f"{MOOC1}/visit/stucoursemiddle", params={
        "courseid": c["courseid"], "clazzid": c["clazzid"], "cpi": c["cpi"],
        "ismooc2": "1", "v": "2",
    }, headers={"Referer": f"{MOOC2_ANS}/mooc2-ans/visit/interaction"})
    enc = hidden_value(page.text, "workEnc")
    if not enc:
        raise RuntimeError("课程页未生成作业签名（workEnc），可能未开放作业功能")
    items: list[dict] = []
    seen: set[str] = set()
    for pagenum in range(1, 20):
        r = client.get(f"{MOOC1}/mooc2/work/list", params={
            "courseId": c["courseid"], "classId": c["clazzid"], "cpi": c["cpi"],
            "ut": "s", "enc": enc, "pageNum": str(pagenum),
        }, headers={"Referer": f"{MOOC2_ANS}/mooc2-ans/mycourse/stu"})
        page_items = cxdecode.parse_work_list(r.text)
        new = [it for it in page_items if str(it.get("work_id")) not in seen]
        if not new:
            break
        for it in new:
            seen.add(str(it.get("work_id")))
        items.extend(new)
    return items


def save_homework(client, c: dict, work_id: str, answers: dict) -> dict:
    """暂存答案到作答页（POST 回填隐藏字段 + 答案）。

    注意：仅暂存，不提交！用户必须在学习通 App/网页核对后手动提交。
    answers: {题目id或序号: 答案字符串}，单选/多选传选项字母，
    判断 true/false，填空多空用 | 分隔。
    """
    state = _WORK_CACHE.get(str(work_id))
    if not state:
        # 未缓存作答页 → 先抓
        fetch_homework_questions(client, c, work_id=work_id)
        state = _WORK_CACHE.get(str(work_id))
    if not state:
        raise RuntimeError("作答页状态缺失，请先调用 fetch_homework_questions")

    questions = state["questions"]
    data = dict(state["hidden"])  # 隐藏字段原样回填
    for i, q in enumerate(questions, start=1):
        ans = None
        if str(i) in answers:
            ans = answers[str(i)]
        elif q["id"] and str(q["id"]) in answers:
            ans = answers[str(q["id"])]
        if ans is None:
            continue
        data[f"answerwqbid{i}"] = q["id"]
        data[f"answertype{i}"] = q["type"]
        data[f"answer{i}"] = _format_answer(q["type"], ans)

    post_url = urljoin(MOOC1, state["action"])
    resp = client.post(post_url, data=data, headers={
        "Referer": state["page_url"],
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest",
    })
    text = resp.text
    if "error" in text.lower() and "成功" not in text:
        raise RuntimeError(f"暂存失败：{text[:200]}")
    return {"ok": True, "msg": "答案已暂存（未提交）。请在学习通 App/网页人工核对后手动提交",
            "answered": sum(1 for k in answers if k in
                            {str(i) for i in range(1, len(questions) + 1)}
                            or k in {str(q["id"]) for q in questions})}


_TRUE_WORDS = {"true", "对", "正确", "t", "√", "a", "yes", "1", "是"}
_FALSE_WORDS = {"false", "错", "错误", "f", "×", "x", "b", "no", "0", "否"}


def _format_answer(qtype: str, raw) -> str:
    if isinstance(raw, (list, tuple)):
        raw = "".join(str(x) for x in raw)
    text = str(raw).strip()
    if qtype in ("0", "1"):  # 单选/多选：只保留选项字母
        return "".join(re.findall(r"[A-Za-z]", text)).upper()
    if qtype == "3":  # 判断：true/false
        low = text.lower()
        if low in _TRUE_WORDS or low.startswith("t") or low.startswith("对"):
            return "true"
        if low in _FALSE_WORDS or low.startswith("f") or low.startswith("错"):
            return "false"
        raise RuntimeError(f"判断题答案无法识别：{text!r}（请给 true/false）")
    if qtype in ("4",):  # 填空：多空用 | 分隔
        parts = [p.strip() for p in text.split("|")]
        return "|".join(parts)
    return text  # 简答/论述等文本题


def fetch_quiz_questions(client, c: dict, knowledge_id: str = "") -> dict:
    """章节随堂测验题目（mooc-ans/api/work，自动解字体反爬）。"""
    resp = client.get(f"{MOOC1}/mooc-ans/api/work", params={
        "knowledgeid": knowledge_id, "num": "0", "cpi": c["cpi"],
        "ut": "s", "clazzid": c["clazzid"], "courseid": c["courseid"],
        "v": "2025-0424-1038-3",
    }, headers={"Referer": f"{MOOC1}/mooc-ans/mycourse/studentstudy"})
    parsed = cxdecode.parse_work_page(resp.text)
    return {"questions": parsed["questions"]}
