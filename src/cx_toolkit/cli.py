# -*- coding: utf-8 -*-
"""cx-toolkit CLI：命令行快速操作（登录/课程/章节任务点文件/作业题目）。"""

from __future__ import annotations

import argparse
import os
import sys

from .client import ChaoxingClient
from .tools.chapter_files import ChapterMaterials
from .tools.homework import fetch_homework_questions


def _client() -> ChaoxingClient:
    return ChaoxingClient()


def cmd_login(args) -> None:
    phone = args.phone or os.environ.get("CHAOXING_PHONE", "")
    password = args.password or os.environ.get("CHAOXING_PASSWORD", "")
    if not phone or not password:
        print("缺少凭据：用 --phone/--password 或设置环境变量 CHAOXING_PHONE/CHAOXING_PASSWORD")
        sys.exit(1)
    c = _client()
    res = c.login(phone, password)
    print("登录成功" if res.ok else f"登录失败: {res.msg}")
    sys.exit(0 if res.ok else 1)


def cmd_courses(args) -> None:
    c = _client()
    lg = c.ensure_login()
    if not lg.ok:
        print(f"未登录: {lg.msg}")
        sys.exit(1)
    for co in c.fetch_courses():
        print(f"- {co['name']} | {co['teacher']} | courseid={co['courseid']} "
              f"clazzid={co['clazzid']} cpi={co['cpi']}")


def _find_course(c, keyword: str) -> dict:
    courses = c.fetch_courses()
    hit = None
    for co in courses:
        if keyword and (keyword in co["name"] or co["name"] in keyword):
            hit = co
            break
    if not hit:
        hit = courses[0]
    return hit


def cmd_chapter_files(args) -> None:
    c = _client()
    lg = c.ensure_login()
    if not lg.ok:
        print(f"未登录: {lg.msg}")
        sys.exit(1)
    co = _find_course(c, args.course)
    cm = ChapterMaterials(c)
    files = cm.list_chapter_files(co, max_items=args.max_items)
    print(f"课程「{co['name']}」章节任务点文件（共 {len(files)} 个）:")
    for i, f in enumerate(files, 1):
        size = f.get("filesize") or ""
        dl = "✓可下载" if f.get("downloadable") else "✗仅预览"
        print(f"{i}. [{f['kind']}] {f['name']} | {size} | {dl} | 章节:{f['chapter']}")
        if args.urls and f.get("url"):
            print(f"   直链: {f['url']}")


def cmd_download(args) -> None:
    c = _client()
    lg = c.ensure_login()
    if not lg.ok:
        print(f"未登录: {lg.msg}")
        sys.exit(1)
    co = _find_course(c, args.course)
    cm = ChapterMaterials(c)
    files = cm.list_chapter_files(co)
    if args.index < 1 or args.index > len(files):
        print(f"序号越界：共 {len(files)} 个文件（index 从 1 开始）")
        sys.exit(1)
    target = files[args.index - 1]
    if not target.get("url"):
        print(f"该文件（{target['name']}）无可用直链，无法下载")
        sys.exit(1)
    save_dir = args.save_dir
    os.makedirs(save_dir, exist_ok=True)
    res = cm.download_chapter_file(co, target["url"], save_dir,
                                   args.filename or target["name"])
    print(f"已下载: {res['path']}（{res['size']} 字节）")


def cmd_homework(args) -> None:
    c = _client()
    lg = c.ensure_login()
    if not lg.ok:
        print(f"未登录: {lg.msg}")
        sys.exit(1)
    co = _find_course(c, args.course)
    data = fetch_homework_questions(c, co, work_id=args.work_id or "")
    print(f"作业「{data.get('title') or data['work_id']}」共 {len(data['questions'])} 题:")
    for i, q in enumerate(data["questions"], 1):
        opts = "\n    ".join(f"  {o}" for o in q["options"]) if q["options"] else "（无选项）"
        print(f"{i}. [{q['type_name']}] {q['title']}")
        if opts:
            print(f"    选项:\n    {opts}")


def main() -> None:
    p = argparse.ArgumentParser(prog="cx-toolkit", description="超星学习通工具")
    sub = p.add_subparsers(dest="cmd")

    p_login = sub.add_parser("login", help="登录")
    p_login.add_argument("--phone", default="")
    p_login.add_argument("--password", default="")
    p_login.set_defaults(fn=cmd_login)

    p_courses = sub.add_parser("courses", help="列出课程")
    p_courses.set_defaults(fn=cmd_courses)

    p_cf = sub.add_parser("chapter-files", help="列出章节任务点文件")
    p_cf.add_argument("--course", default="")
    p_cf.add_argument("--max-items", type=int, default=100)
    p_cf.add_argument("--urls", action="store_true", help="显示直链")
    p_cf.set_defaults(fn=cmd_chapter_files)

    p_dl = sub.add_parser("download", help="下载章节任务点文件")
    p_dl.add_argument("--course", default="")
    p_dl.add_argument("--index", type=int, required=True)
    p_dl.add_argument("--save-dir", default="./downloads")
    p_dl.add_argument("--filename", default="")
    p_dl.set_defaults(fn=cmd_download)

    p_hw = sub.add_parser("homework", help="解析作业题目")
    p_hw.add_argument("--course", default="")
    p_hw.add_argument("--work-id", default="")
    p_hw.set_defaults(fn=cmd_homework)

    args = p.parse_args()
    if not getattr(args, "fn", None):
        p.print_help()
        sys.exit(1)
    args.fn(args)


if __name__ == "__main__":
    main()
