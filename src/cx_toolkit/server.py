# -*- coding: utf-8 -*-
"""MCP 工具层：把 ChaoxingClient 的结构化数据渲染成可读文本。

工具与旧版单文件版完全同名同参，已注册过的 MCP 客户端配置无需改动。
"""

from __future__ import annotations

import functools
import os
from datetime import datetime, timedelta

from mcp.server.fastmcp import FastMCP

from .client import (ChaoxingClient, strip_tags, week_in_schedule, ms_to_date)
from . import __version__

mcp = FastMCP("xuexitong", instructions=(
    "学习通(超星)只读查询工具：课表（含真实日期/导出 .ics 日历）、课程、资料（递归搜索）、"
    "作业（含截止时间/得分/全课程截止看板）、考试、章节进度（含全课程进度总览）、"
    "通知（含关键词搜索）、云盘、个人资料。本服务只做查询，"
    "不提供签到/刷课/答题等任何写入功能。未登录时所有工具会自动尝试用 "
    "config.json 或环境变量里的凭据登录。"
))

_WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


@functools.lru_cache(maxsize=1)
def _client() -> ChaoxingClient:
    """进程内共享一个客户端（连接复用 + cookie 持久化）。"""
    return ChaoxingClient()


def _fmt(exc: Exception) -> str:
    """把异常压成单行短消息，避免多行噪声进对话。"""
    return " ".join(str(exc).split()) or exc.__class__.__name__


# ---------------------------------------------------------------- 登录 / 资料 / 课表 / 课程

@mcp.tool()
def login(phone: str = "", password: str = "") -> str:
    """登录学习通（手机号+密码），成功后会话持久化到本地，供其他工具使用。
    不传参数时自动使用 config.json 或环境变量 CHAOXING_PHONE/CHAOXING_PASSWORD 中的凭据。"""
    s = _client()
    res = s.login(phone or None, password or None)
    if not res.ok:
        return "登录失败：" + res.msg
    name = ""
    try:
        profile = s.fetch_profile()
        name = profile.get("name") or ""
    except Exception:
        pass
    return f"登录成功：{name or phone or '已配置账号'}"


@mcp.tool()
def qr_begin() -> str:
    """扫码登录（免密码）第一步：生成二维码 PNG 并立即返回图片路径。

    用户用学习通 App「扫一扫」确认后，调 qr_check 拿登录结果。
    二维码约 150 秒有效，过期后重新调用本工具。
    """
    from .tools.qrlogin import qr_begin as _begin, ScanLoginError
    s = _client()
    try:
        res = _begin(s, qr_out="/var/minis/attachments/chaoxing_qr.png")
    except ScanLoginError as e:
        return f"扫码登录失败: {e}"
    except Exception as e:
        return f"扫码登录异常: {_fmt(e)}"
    return (f"二维码已生成，请用学习通 App 扫一扫：minis://attachments/chaoxing_qr.png\n"
            f"（二维码约 150 秒有效，扫码确认后告诉我「扫好了」或调 qr_check）")


@mcp.tool()
def qr_check() -> str:
    """扫码登录第二步：检查手机扫码后的登录结果。

    已成功则会话已落盘，其他工具可直接使用；未完成则返回当前状态。
    """
    from .tools.qrlogin import qr_check as _check
    res = _check()
    if res["ok"]:
        return f"扫码登录成功！uid={res.get('uid', '')}，会话已保存，可以开始用了。"
    return f"扫码登录未完成：{res['msg']}"


@mcp.tool()
def get_profile() -> str:
    """查询个人资料：姓名、学校、uid、fid、当前学年学期。
    学习通个人中心的学号字段接口已停用，故不含学号。"""
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        p = s.fetch_profile()
        lines = [f"姓名: {p['name']}", f"学校: {p['school']}",
                 f"uid:  {p['uid']}", f"fid:  {p['fid']}"]
        if p.get("schoolYear"):
            lines.append(f"课表学期: {p['schoolYear']} 学年第 {p['semester']} 学期")
        return "\n".join(lines)
    except Exception as e:
        return f"查询个人资料失败: {_fmt(e)}"


@mcp.tool()
def get_schedule(week: int = 0) -> str:
    """查询本学期课表。week 不传或传 0 返回全学期汇总（同一节课合并成
    周次区间；首次需逐周拉取，稍慢，结果缓存 10 分钟）；传周数（如 3）
    只返回第 3 周的课，并给出每个安排的真实日期。
    星期按服务端协议"周一=1"解释（用下发 day 字段交叉验证过）。"""
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        data = s.fetch_schedule(week) if week else s.fetch_schedule_full()
    except Exception as e:
        return f"课表接口请求失败: {_fmt(e)}"
    cur = data["curriculum"]
    week_now = cur.get("realCurrentWeek") or cur.get("currentWeek")
    head = (f"学期 {cur.get('schoolYear')} 第 {cur.get('semester')} 学期 | "
            f"当前第 {week_now} 周 | 学号用户 {cur.get('userName')}")
    first_monday = None
    try:
        if cur.get("firstWeekDate"):
            first_monday = ms_to_date(cur["firstWeekDate"])
    except Exception:
        pass
    if first_monday and week_now:
        span0 = first_monday + timedelta(days=(int(week_now) - 1) * 7)
        head += f" | 本周 {span0:%m-%d} ~ {span0 + timedelta(days=6):%m-%d}"
    if week:
        head += f" | 筛选：第 {week} 周"
        if not first_monday:
            head += "（缺学期起始日，无法显示日期）"
    else:
        head += " | 全学期汇总"
    lines = [head]
    rows = []
    for les in data["lessons"]:
        weeks_str = str(les.get("weeks") or "")
        if week and not week_in_schedule(weeks_str, week):
            continue
        begin = int(les.get("beginNumber") or 0)
        length = int(les.get("length") or 1)
        dow = int(les.get("dayOfWeek") or 1)  # 1=周一 … 7=周日
        weekday = _WEEKDAYS[(dow - 1) % 7]
        when = ""
        if week and first_monday:
            when = f"{first_monday + timedelta(days=(week - 1) * 7 + dow - 1):%m-%d} "
        rows.append({
            "课名": les.get("name") or les.get("displayCourseName") or "?",
            "星期": weekday,
            "节次": (f"第{begin}-{begin + length - 1}节" if length > 1 else f"第{begin}节"),
            "教室": les.get("location") or "",
            "老师": les.get("teacherName") or "",
            "周次": weeks_str,
            "when": when,
        })
    rows.sort(key=lambda x: (_WEEKDAYS.index(x["星期"]),
                             int("".join(ch for ch in x["节次"] if ch.isdigit()) or 0)))
    for r in rows:
        lines.append(f"{r['when']}{r['星期']} {r['节次']:>8} | {r['课名']} | "
                     f"{r['教室']} | {r['老师']} | 周{r['周次']}")
    if not rows:
        lines.append(f"（第 {week} 周无课）" if week else "（本学期课表为空）")
    return "\n".join(lines)


@mcp.tool()
def export_schedule_ics(save_dir: str, filename: str = "课表.ics") -> str:
    """把本学期课表导出为 .ics 日历文件（可导入手机/电脑日历 App），
    覆盖全学期所有周次的课。日期与上下课钟点均取自学校在服务端配置的
    学期起始日与真实节次表，每节课自带 30 分钟前提醒。save_dir 为绝对路径。"""
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        from .client import build_ics
        data = s.fetch_schedule_full()
        ics = build_ics(data["lessons"], data["curriculum"],
                        cal_name=f"课表-{data['curriculum'].get('schoolYear', '')}")
    except Exception as e:
        return f"生成日历失败: {_fmt(e)}"
    try:
        os.makedirs(save_dir, exist_ok=True)
        path = os.path.join(save_dir, filename)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(ics)
    except Exception as e:
        return f"写入文件失败: {_fmt(e)}"
    events = ics.count("BEGIN:VEVENT")
    return (f"已导出: {path}\n共 {events} 节课（含 30 分钟前提醒）。"
            f"导入日历 App 时选择该文件即可；时间为学校节次表的真实上下课时间。")


@mcp.tool()
def list_courses() -> str:
    """列出我学的全部课程（含课程ID/班级ID/cpi，供资料与作业工具使用）。"""
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        courses = s.fetch_courses()
    except Exception as e:
        return f"课程列表请求失败: {_fmt(e)}"
    lines = [f"共 {len(courses)} 门课（课名 | 老师 | courseid/clazzid/cpi）"]
    for c in sorted(courses, key=lambda c: -int(c["courseid"])):
        lines.append(f"{c['name']} | {c['teacher']} | {c['courseid']}/{c['clazzid']}/{c['cpi']}")
    return "\n".join(lines)


# ---------------------------------------------------------------- 资料

@mcp.tool()
def list_materials(course: str, folder_data_id: int = 0, folder_enc: str = "") -> str:
    """列出某门课的资料区文件。course 为课名关键词（如 "实践设计课"）。
    不传 folder 参数返回第一层；返回中每个 [文件夹] 带 dataId/enc，
    再以这两个值调用本工具即可进入该文件夹。"""
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        found = s.find_course(course)
        if not found:
            return f"未找到包含「{course}」的课程，请用 list_courses 查看课名"
        items = s.fetch_materials(found, folder_data_id, folder_enc)
    except Exception as e:
        return f"查询资料失败: {_fmt(e)}"
    where = "第一层" if not folder_data_id else f"文件夹 {folder_data_id}"
    lines = [f"《{found['name']}》资料区（{where}）:"]
    for it in items:
        if it["type"] == "afolder":
            lines.append(f"[文件夹] {it['name']} → 再调本工具: "
                         f"folder_data_id={it['data_id']}, folder_enc={it['enc']}")
        else:
            lines.append(f"[{it['type']}] {it['name']} → "
                         f"download_material(course=课名, data_id={it['data_id']})")
    if not items:
        lines.append("（此层无内容）")
    return "\n".join(lines)


@mcp.tool()
def find_materials(course: str, keyword: str, max_depth: int = 2) -> str:
    """在课程资料区按关键词递归搜索文件/文件夹名（不分大小写），
    最多下钻 max_depth 层。返回相对路径与下载提示，省去一层层翻文件夹。"""
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        found = s.find_course(course)
        if not found:
            return f"未找到包含「{course}」的课程，请用 list_courses 查看课名"
        hits = s.fetch_materials_recursive(found, keyword, max(1, max_depth))
    except Exception as e:
        return f"搜索资料失败: {_fmt(e)}"
    lines = [f"《{found['name']}》资料区搜索「{keyword}」: 命中 {len(hits)} 项"]
    for it in hits:
        if it["type"] == "afolder":
            lines.append(f"[文件夹] {it['path']} → 可用 list_materials 进入后逐个下载")
        else:
            lines.append(f"[{it['type']}] {it['path']} → "
                         f"download_material(course=课名, data_id={it['data_id']})")
    if not hits:
        lines.append("（无命中，可加大 max_depth 或换关键词）")
    return "\n".join(lines)


@mcp.tool()
def download_material(course: str, data_id: int, save_dir: str, filename: str = "") -> str:
    """下载资料区文件到本地。course 为课名关键词（同 list_materials），
    data_id 来自 list_materials 的返回；save_dir 为绝对路径。大文件流式写盘。"""
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        found = s.find_course(course)
        if not found:
            return f"未找到包含「{course}」的课程"
        res = s.download_material(found, data_id, save_dir, filename)
    except Exception as e:
        return f"下载失败: {_fmt(e)}"
    return f"已保存: {res['path']} ({res['size']} 字节)"


# ---------------------------------------------------------------- 作业 / 考试 / 章节

@mcp.tool()
def list_homework(course: str) -> str:
    """查询某门课的作业列表（序号/作业名/提交状态/完成进度）。
    course 为课名关键词（如 "数字电路"）。要看某份作业的截止时间和得分，
    用返回的序号调用 get_homework_detail。"""
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        found = s.find_course(course)
        if not found:
            return f"未找到包含「{course}」的课程，请用 list_courses 查看课名"
        data = s.fetch_homework(found)
    except Exception as e:
        return f"查询作业失败: {_fmt(e)}"
    lines = [f"《{found['name']}》作业列表:"]
    if data["progress"]:
        lines.append(f"完成进度: {data['progress'][0]}/{data['progress'][1]}")
    for it in data["items"]:
        lines.append(f"{it['index']:>2}. {it['title']} | {it['status'] or '状态未知'}")
    if not data["items"]:
        lines.append("（本课程暂无作业）")
    else:
        lines.append("提示: 需要某份作业的截止时间/得分时，"
                     "调用 get_homework_detail(course=课名, index=序号)")
    return "\n".join(lines)


@mcp.tool()
def get_homework_detail(course: str, index: int) -> str:
    """查询单份作业的详情：题量 / 满分 / 作答起止时间（含截止时间）/ 得分。
    course 为课名关键词；index 为 list_homework 返回的作业序号（从 1 起）。"""
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        found = s.find_course(course)
        if not found:
            return f"未找到包含「{course}」的课程，请用 list_courses 查看课名"
        d = s.fetch_homework_detail(found, index)
    except IndexError as e:
        return str(e) + "，请先调用 list_homework 查看有效序号"
    except Exception as e:
        return f"查询作业详情失败: {_fmt(e)}"
    lines = [f"《{found['name']}》作业 {index}: {d['title'] or '?'}",
             f"状态: {d['status'] or '未知'}"]
    if d["question_count"] is not None:
        lines.append(f"题量: {d['question_count']}")
    if d["full_score"] is not None:
        lines.append(f"满分: {d['full_score']}")
    if d["start_time"] or d["deadline"]:
        lines.append(f"作答时间: {d['start_time'] or '?'} 至 {d['deadline'] or '?'}"
                     + ("（已截止）" if d["deadline"] else ""))
    if d["score"] is not None:
        lines.append(f"得分: {d['score']}")
    return "\n".join(lines)


@mcp.tool()
def get_homework_deadlines(course: str = "", horizon_days: int = 90) -> str:
    """待完成作业截止看板：扫全部课程（或 course 指定一门）里尚未提交的作业，
    逐份取截止时间，按「未来（近→远）→ 已过期 → 截止未知」排序。
    已完成/已提交（待批阅）的不计入；horizon_days 只看未来 N 天内截止的。
    需要逐份请求详情页，课程多时耗时较长。"""
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        rows = s.fetch_deadline_overview(course or None, horizon_days)
    except Exception as e:
        return f"查询截止看板失败: {_fmt(e)}"
    today = datetime.now().date()
    lines = [f"待完成作业 {len(rows)} 项"
             + (f"（课程筛选：{course}）" if course else "（全部课程）") + ":"]
    for r in rows:
        if r["deadline_dt"] is not None:
            delta = (r["deadline_dt"].date() - today).days
            when = (f"{r['deadline']}（剩 {delta} 天）" if delta >= 0
                    else f"{r['deadline']}（已过期 {-delta} 天）")
        elif r["deadline"]:
            when = f"{r['deadline']}（截止时间解析失败）"
        else:
            when = "截止未知（详情页未给出）"
        lines.append(f"{when} | {r['course']} | {r['title']} | {r['status']}")
    if not rows:
        lines.append("（没有未完成的作业）")
    return "\n".join(lines)


@mcp.tool()
def get_progress_overview() -> str:
    """全部课程的章节任务点完成进度一览，按未完成任务点数从多到少排序，
    快速发现哪门课还剩任务没完成。单门课的逐章明细用 list_chapters。
    需逐课请求章节页，课程多时耗时较长。"""
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        rows = s.fetch_progress_overview()
    except Exception as e:
        return f"查询进度总览失败: {_fmt(e)}"
    rows.sort(key=lambda r: (r["total"] - r["done"]) if r["done"] is not None else -1,
              reverse=True)
    lines = [f"全课程任务点进度（{len(rows)} 门课，未完成多的在前）:"]
    ok_cnt = 0
    for r in rows:
        if r["done"] is None:
            lines.append(f"{r['course']} | {r['error'] or '无进度数据'}")
        else:
            done, total = r["done"], r["total"]
            pct = f"{done * 100 // total}%" if total else "-"
            mark = "✓" if done == total else " "
            lines.append(f"{mark}{r['course']} | {done}/{total}（{pct}）未完成 {total - done}")
            ok_cnt += 1
    if ok_cnt == 0:
        lines.append("（没有任何课程返回进度数据）")
    return "\n".join(lines)


@mcp.tool()
def list_exams() -> str:
    """查询考试列表（全校全部考试安排）：名称/时间/时长/考试状态/作答状态/分数。"""
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        rows = s.fetch_exams()
    except Exception as e:
        return f"查询考试列表失败: {_fmt(e)}"
    lines = [f"共 {len(rows)} 场考试（名称 | 时间 | 时长min | 考试状态 | 作答状态 | 分数 | 方式）"]
    for tds in rows:
        lines.append(f"{tds[1]} | {tds[2]} | {tds[3]} | {tds[4]} | {tds[5]} | {tds[6]} | {tds[7]}")
    if not rows:
        lines.append("（无考试安排）")
    return "\n".join(lines)


@mcp.tool()
def list_chapters(course: str) -> str:
    """查询某门课的章节列表与任务点完成进度（学习进度统计）。
    course 为课名关键词。返回章节树和每个小节的任务点状态。"""
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        found = s.find_course(course)
        if not found:
            return f"未找到包含「{course}」的课程，请用 list_courses 查看课名"
        data = s.fetch_chapters(found)
    except Exception as e:
        return f"查询章节失败: {_fmt(e)}"
    lines = [f"《{found['name']}》章节与任务点进度:"]
    if data["progress"]:
        done, total = data["progress"]
        pct = f"（{done * 100 // total}%）" if total else ""
        lines.append(f"总进度: 已完成任务点 {done}/{total}{pct}")
    if data["nodes"]:
        lines.extend(text for _, text in data["nodes"])
    else:
        lines.append("（本课程无章节内容）")
    return "\n".join(lines)


# ---------------------------------------------------------------- 通知 / 云盘

@mcp.tool()
def list_notices(unread_only: bool = False, limit: int = 20, keyword: str = "") -> str:
    """查询通知中心（收件箱）：作业/考试/教师/学校通知。
    keyword 在客户端按标题+正文过滤（搜索范围=最近约 100 条，服务端
    不支持关键词参数）；unread_only=True 只看未读；limit 控制返回条数
    （每条含标题/发送人/时间/正文摘要，摘要 160 字）。"""
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        items = s.fetch_notices(limit=limit, unread_only=unread_only, keyword=keyword)
    except Exception as e:
        return f"查询通知失败: {_fmt(e)}"
    lines = [f"通知中心（共取到 {len(items)} 条"
             + (", 仅未读" if unread_only else "")
             + (f", 关键词「{keyword}」" if keyword else "") + "）:"]
    for it in items:
        read_mark = "" if it.get("isread") else "[未读] "
        title = (it.get("title") or "").strip()
        content = strip_tags(it.get("content") or "")[:160]
        imgs = len(it.get("imgs") or [])
        lines.append(f"- {read_mark}{title} | {it.get('createrName')} | {it.get('completeTime')}"
                     + (f"（附图 {imgs} 张）" if imgs else "")
                     + (f"\n  摘要: {content}" if content else ""))
    if not items:
        lines.append("（无通知）")
    return "\n".join(lines)


@mcp.tool()
def list_pan_files(folder_id: str = "") -> str:
    """列出个人云盘文件。不传 folder_id 返回根目录；文件夹条目带 id，
    以该 id 作为 folder_id 再调本工具即可进入子文件夹。"""
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        data = s.fetch_pan_files(folder_id)
    except Exception as e:
        return f"查询云盘失败: {_fmt(e)}"
    lines = [f"个人云盘（{data['where']}，共 {data['total']} 项）:"]
    for it in data["items"]:
        if it["kind"] == "file":
            lines.append(f"[文件] {it['name']} | {it['size']}")
        else:
            lines.append(f"[文件夹] {it['name']} → 再调本工具: folder_id={it['id']}")
    if not data["items"]:
        lines.append("（此层无内容）")
    return "\n".join(lines)


# ---------------------------------------------------------------- 章节任务点课件（并入自 superstar-checker）

def _find_course_dict(s, course: str) -> dict:
    """按课名找课程（courseid/clazzid/cpi 三件套）。"""
    courses = s.fetch_courses()
    if not courses:
        raise RuntimeError("未找到任何课程（可能未登录或账号无课程）")
    hit = None
    for c in courses:
        if course and (course in c["name"] or c["name"] in course):
            hit = c
            break
    if not hit and course:
        # 精确匹配失败 → 用第一个课程兜底（查询类工具可以宽容）
        hit = courses[0]
    if not hit:
        raise RuntimeError(f"未找到包含「{course}」的课程")
    return hit


def _default_save_dir() -> str:
    """自动探测挂载的外部文件夹作为下载目录（不写死用户自定义的挂载名）。

    优先取 /var/minis/mounts/ 下第一个可写的挂载点；无挂载时退回 shared。
    """
    import os
    mounts_root = "/var/minis/mounts"
    try:
        for name in sorted(os.listdir(mounts_root)):
            p = os.path.join(mounts_root, name)
            if os.path.isdir(p) and os.access(p, os.W_OK):
                return p
    except OSError:
        pass
    return "/var/minis/shared/chaoxing_downloads"


@mcp.tool()
def list_chapter_files(course: str = "", max_items: int = 100) -> str:
    """列出课程【章节任务点】里的全部课件文件（PPT/PDF/视频/文档）及其直链。

    与 list_materials（资料区）互补：资料区是老师单独上传的附件，
    章节任务点是嵌在章节知识点里的课件。
    返回 名称/类型/所属章节/文件大小/是否可下载/直链。
    """
    from .tools.chapter_files import ChapterMaterials
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        c = _find_course_dict(s, course)
        cm = ChapterMaterials(s)
        files = cm.list_chapter_files(c, max_items=max_items)
    except Exception as e:
        return f"获取章节任务点文件失败: {_fmt(e)}"
    if not files:
        return "该课程章节任务点里没有发现课件文件（或章节页结构变化）"
    lines = [f"课程「{c['name']}」章节任务点文件（共 {len(files)} 个）:"]
    for i, f in enumerate(files, 1):
        size = f.get("filesize") or ""
        dl = "✓可下载" if f.get("downloadable") else "✗仅预览"
        lines.append(
            f"{i}. [{f['kind']}] {f['name']} | {size} | {dl} | 章节:{f['chapter']}")
        if f.get("url"):
            lines.append(f"   直链: {f['url']}")
    return "\n".join(lines)


@mcp.tool()
def download_chapter_file(course: str = "", index: int = 0,
                          save_dir: str = "",
                          filename: str = "") -> str:
    """下载课程【章节任务点】里的课件文件到本地目录。

    index 是 list_chapter_files 结果里的序号；也可直接传直链 URL。
    save_dir 留空时自动用挂载的外部文件夹（手机本地目录）。
    下载后返回本地路径与大小。资料区文件请用 download_material。
    """
    from .tools.chapter_files import ChapterMaterials
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    if not save_dir:
        save_dir = _default_save_dir()
    try:
        c = _find_course_dict(s, course)
        cm = ChapterMaterials(s)
        files = cm.list_chapter_files(c)
        if index < 1 or index > len(files):
            return f"序号越界：list_chapter_files 共 {len(files)} 个文件（index 从 1 开始）"
        target = files[index - 1]
        if not target.get("url"):
            return f"该文件（{target['name']}）无可用直链，无法下载"
        # 自动按「课程名/章节名」归类：文件名传 章节名/文件名
        chap = (target.get("chapter") or "").strip()
        fname = filename or (f"{chap}/{target['name']}" if chap else target["name"])
        res = cm.download_chapter_file(c, target["url"],
                                       save_dir, fname,
                                       object_id=target.get("object_id", ""))
        return f"已下载: {res['path']}（{res['size']} 字节）"
    except Exception as e:
        return f"下载章节任务点文件失败: {_fmt(e)}"


@mcp.tool()
def get_homework_questions(course: str = "", work_id: str = "") -> str:
    """解析单份作业的全部题目（自动还原超星字体反爬乱码）。

    返回每题的 类型/题干/选项，供 AI 直接作答。
    不传 work_id 时自动选该课程第一份未提交的作业。
    """
    from .tools.homework import fetch_homework_questions
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        c = _find_course_dict(s, course)
        data = fetch_homework_questions(s, c, work_id=work_id)
    except Exception as e:
        return f"解析作业题目失败: {_fmt(e)}"
    lines = [f"作业「{data.get('title') or data['work_id']}」共 {len(data['questions'])} 题:"]
    for i, q in enumerate(data["questions"], 1):
        opts = "\n    ".join(f"  {o}" for o in q["options"]) if q["options"] else "（无选项）"
        lines.append(f"{i}. [{q['type_name']}] {q['title']}\n    选项:\n    {opts}")
    lines.append("\n作答后调用 save_homework 暂存答案（不会自动提交）。")
    return "\n".join(lines)


@mcp.tool()
def save_homework(course: str = "", work_id: str = "", answers: dict = None) -> str:
    """暂存作业答案（不自动提交！）。

    answers: {题目序号: 答案}，如 {"1": "A", "2": "BC", "3": "true"}。
    单选/多选给选项字母，判断给 true/false，填空多空用 | 分隔。
    暂存后必须提醒用户在学习通 App/网页人工核对后手动提交。
    """
    from .tools.homework import save_homework as _save
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    if not answers:
        return "请提供 answers 字典：{\"1\": \"A\", ...}"
    try:
        c = _find_course_dict(s, course)
        res = _save(s, c, work_id, answers)
        return f"已暂存 {res['answered']} 题答案（未提交）。请在学习通核对后手动提交。"
    except Exception as e:
        return f"暂存答案失败: {_fmt(e)}"


@mcp.tool()
def list_quizzes(course: str = "") -> str:
    """列出课程的【随堂练习】（App 活动，activeType=42）及每份题目数。

    Web 端看不到随堂练习，本工具走 mobilelearn 活动接口，需要登录。
    返回 序号/名称/题目数/开始时间，并给出可用 get_quiz_questions 的 active_id。
    """
    from .tools import quiz as qz
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        c = _find_course_dict(s, course)
        fid = s.fetch_profile()["fid"]
        acts = qz.fetch_activities(s, c, fid, "42")
        if not acts:
            return f"课程「{c['name']}」没有随堂练习活动。"
        lines = [f"课程「{c['name']}」随堂练习（共 {len(acts)} 份）:"]
        for i, a in enumerate(acts, 1):
            lines.append(f"{i}. {a.get('nameOne')} | active_id={a.get('id')} | {a.get('nameFour') or ''}")
        return "\n".join(lines)
    except Exception as e:
        return f"列出随堂练习失败: {_fmt(e)}"


@mcp.tool()
def get_quiz_questions(course: str = "", active_id: str = "",
                       index: int = 0) -> str:
    """解析单份【随堂练习】的全部题目（含选项、我的答案、正确答案、分值）。

    active_id 来自 list_quizzes；也可用 index（list_quizzes 的序号，从 1 起）。
    图片题会以 [图片] URL 标注，供下载内嵌。
    """
    from .tools import quiz as qz
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        c = _find_course_dict(s, course)
        fid = s.fetch_profile()["fid"]
        if not active_id:
            acts = qz.fetch_activities(s, c, fid, "42")
            if not acts:
                return f"课程「{c['name']}」没有随堂练习。"
            if not (1 <= index <= len(acts)):
                return f"index 超出范围（1–{len(acts)}）"
            active_id = str(acts[index - 1]["id"])
        data = qz.fetch_quiz(s, active_id)
        qs = [qz.normalize_quiz(q) for q in (data.get("questionlist") or [])]
        out = [f"随堂练习（active_id={active_id}）共 {len(qs)} 题:"]
        for i, q in enumerate(qs, 1):
            out.append(f"\n{i}. [{q['type']}] {q['stem']}")
            for u in q["stem_images"]:
                out.append(f"   [图片] {u}")
            for o in q["options"]:
                if o["name"] and o["text"]:
                    out.append(f"   {o['name']}. {o['text']}")
                for u in o["images"]:
                    out.append(f"   [图片] {u}")
            if q["my_answer"]:
                out.append(f"   我的答案: {q['my_answer']}")
            if q["right_answer"]:
                out.append(f"   正确答案: {q['right_answer']}")
            if q["score"]:
                out.append(f"   （{q['score']} 分）")
        return "\n".join(out)
    except Exception as e:
        return f"解析随堂练习失败: {_fmt(e)}"


@mcp.tool()
def list_exams_done(course: str = "") -> str:
    """列出【已完成】的考试（期中/期末等），含成绩与作答状态。

    走 examlist 的 status=3——不传 status 只会看到几行陈年旧数据。
    注意：题目能否查看取决于教师是否开放「考后查看」，本工具只给列表与成绩。
    """
    from .tools import quiz as qz
    s = _client()
    lg = s.ensure_login()
    if not lg.ok:
        return lg.msg
    try:
        rows = qz.fetch_exam_list(s, "3")
        if not rows:
            return "没有已完成的考试记录。"
        lines = [f"已完成考试（共 {len(rows)} 场）:"]
        for r in rows:
            lines.append(f"{r['index']}. {r['name']} | {r['time']} | "
                         f"{r['duration']}min | {r['answer']} | {r['score']} 分")
        return "\n".join(lines)
    except Exception as e:
        return f"列出考试失败: {_fmt(e)}"


def main() -> None:
    """stdio 入口（python -m xuexitong_mcp / xuexitong-mcp 命令）。"""
    mcp.run()


if __name__ == "__main__":
    main()
