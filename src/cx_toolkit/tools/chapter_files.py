# -*- coding: utf-8 -*-
"""章节任务点课件下载（并入自 superstar-checker 的纯 HTTP 逆向实现）。

超星有两个文件入口：
1. 课程"资料区"（coursedata/stu-datalist + downloadData）—— xuexitong-cli 已覆盖
2. 章节任务点卡片（mooc-ans/knowledge/cards -> ananas/status 直链）—— 本模块

本模块负责入口 2：递归章节树 -> 每节 knowledge/cards 取任务卡片 ->
ananas/status 拿直链（download/pdf/preview），带会话 cookie 防 403。
"""

import re

from ..client import ChaoxingClient  # noqa

MOOC1 = "https://mooc1.chaoxing.com"
MOOC2_ANS = "https://mooc2-ans.chaoxing.com"


def attachment_kind(att: dict) -> str:
    """把附件映射为 video/audio/document/work/read/other。"""
    if att.get("card_type") == "workid" or att.get("type") == "workid" or att.get("workid"):
        return "work"
    prop = att.get("property") or {}
    if att.get("type") in ("video",) or (isinstance(prop, dict) and prop.get("type") == "video"):
        return "video"
    if att.get("type") in ("audio",) or (isinstance(prop, dict) and prop.get("type") == "audio"):
        return "audio"
    if att.get("type") in ("document", "doc") or "document" in str(att.get("card_type", "")):
        return "document"
    if att.get("type") == "read" or att.get("card_type") == "read":
        return "read"
    if att.get("objectId") and att.get("job"):
        return "media"
    return "other"


def parse_chapter_nodes(html: str) -> list[dict]:
    """解析 mooc2-ans/mycourse/studentcourse 章节树，返回拍平的 knowledge_id 列表。"""
    # 用 xuexitong-cli 已解析的 HTML 文本做兜底；这里按 superstar 的结构化解析
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    items = []
    for unit in soup.select("div.chapter_unit"):
        chapter_title = ""
        chapter_head = unit.find(["h2", "h3", "div"], class_=re.compile("chapter"))
        if chapter_head:
            chapter_title = chapter_head.get_text(" ", strip=True)
        for li in unit.find_all("li"):
            knowledge_id = None
            for div in li.find_all("div", id=re.compile(r"^cur\d+$")):
                knowledge_id = re.match(r"^cur(\d+)$", div.get("id", "")).group(1)
                break
            if not knowledge_id:
                continue
            title_el = li.select_one("a.clicktitle") or li.find("a")
            title = title_el.get_text(" ", strip=True) if title_el else ""
            tips = li.select_one("span.bntHoverTips")
            items.append({
                "knowledge_id": knowledge_id,
                "title": re.sub(r"\s+", " ", title),
                "chapter": re.sub(r"\s+", " ", chapter_title),
                "finished": bool(tips and "已完成" in tips.get_text(strip=True)),
            })
    return items


class ChapterMaterials:
    """挂到 ChaoxingClient 上的章节任务点附件能力。"""

    def __init__(self, client: ChaoxingClient):
        self.client = client

    def list_chapter_files(self, c: dict, max_chapters: int = 50,
                           max_items: int = 200) -> list[dict]:
        """遍历课程章节，收集所有任务点附件的下载直链。

        返回 [{name, kind, chapter, title, url, filesize, downloadable}]
        """
        # 1. 章节树
        chapter_page = self.client.get(URL_CHAPTER_SELF, params={
            "courseid": c["courseid"], "clazzid": c["clazzid"], "cpi": c["cpi"],
            "ut": "s", "fromMiddle": 1, "t": int(__import__("time").time() * 1000)})
        html = chapter_page.text
        if "没有此页面访问权限" in html:
            raise RuntimeError("章节页签名校验失败，请稍后重试")
        chapters = parse_chapter_nodes(html)
        if not chapters:
            # 兜底：走 xuexitong-cli 自己的章节解析（虽然不含 knowledge_id）
            raise RuntimeError("未能从章节页解析出任务点（页面结构可能变化）")

        seen, results = set(), []
        for ch in chapters[:max_chapters]:
            if len(results) >= max_items:
                break
            try:
                attachments = self._fetch_cards(c, ch["knowledge_id"])
            except Exception:
                continue
            for att in attachments:
                if len(results) >= max_items:
                    break
                kind = attachment_kind(att)
                if kind not in ("document", "media", "video", "audio", "other"):
                    continue
                prop = att.get("property") or {}
                object_id = att.get("objectId") or (
                    prop.get("objectid") if isinstance(prop, dict) else "")
                if not object_id or object_id in seen:
                    continue
                seen.add(object_id)
                name = (prop.get("name") or prop.get("title") or object_id) \
                    if isinstance(prop, dict) else object_id
                meta = self._object_status(object_id)
                # 视频用 http 字段（https mp4 直链），文档用 download/pdf/preview
                url = meta.get("http") or meta.get("download") or meta.get("pdf") \
                    or meta.get("preview") or ""
                results.append({
                    "name": name,
                    "kind": kind,
                    "chapter": ch["chapter"],
                    "title": ch["title"],
                    "object_id": object_id,
                    "url": url,
                    "filesize": meta.get("filesize", ""),
                    "downloadable": bool(meta.get("download") or meta.get("pdf")
                                         or meta.get("http")),
                })
        return results

    def _fetch_cards(self, c: dict, knowledge_id: str) -> list[dict]:
        """遍历 num=0..6 抓取知识点的全部任务卡片（mArg 内嵌 JSON）。"""
        attachments, seen = [], set()
        for num in range(7):
            resp = self.client.get(f"{MOOC1}/mooc-ans/knowledge/cards", params={
                "clazzid": c["clazzid"], "courseid": c["courseid"],
                "knowledgeid": knowledge_id, "ut": "s", "cpi": c["cpi"],
                "num": num, "mooc2": "1", "v": "2025-0424-1038-3",
            }, headers={"Referer": f"{MOOC1}/mooc-ans/mycourse/studentstudy"})
            m_arg = _parse_marg(resp.text)
            if not m_arg:
                break
            for att in m_arg.get("attachments") or []:
                key = (att.get("jobid"), att.get("objectId"), att.get("cardid"))
                if key in seen:
                    continue
                seen.add(key)
                attachments.append(att)
        return attachments

    def _object_status(self, object_id: str) -> dict:
        """ananas/status 拿文件直链（download/pdf/preview）。"""
        # k 参数 = 学校 fid（登录 cookie 里有）
        fid = self.client.session.cookies.get("fid", "")
        resp = self.client.get(f"{MOOC1}/ananas/status/{object_id}", params={
            "k": fid, "flag": "normal",
        }, headers={"Referer": f"{MOOC1}/ananas/modules/document/index.html"})
        if resp.status_code != 200:
            return {}
        try:
            return resp.json()
        except ValueError:
            return {}

    def download_chapter_file(self, c: dict, url: str, save_dir: str,
                              filename: str = "", object_id: str = "") -> dict:
        """下载章节任务点文件（带会话 cookie + Referer 防 403）。

        有 object_id 时实时重新请求 ananas/status 拿最新直链（签名会过期），
        避免用列表时拿到的旧签名导致 404。自动按「课程名/章节名」组织子目录：
        save_dir/课程名/章节名/文件名。
        """
        import os
        # 有 object_id：实时取最新直链
        # 文档优先 download（原始文件）→ pdf → preview；
        # 视频优先 http（mp4 流）。http 字段对文档指向 cs.cldisk.com 的老域名，
        # 该域名已失效（NXDOMAIN），不能再对文档使用。
        if object_id:
            meta = self._object_status(object_id)
            want = (filename or meta.get("filename") or "").lower()
            is_video = want.endswith((".mp4", ".flv", ".avi", ".mov", ".m3u8", ".wmv"))
            order = ("http", "download", "pdf", "preview") if is_video \
                else ("download", "pdf", "preview", "http")
            fresh = ""
            for key in order:
                cand = meta.get(key) or ""
                if cand.startswith("http"):
                    fresh = cand
                    break
            if fresh:
                url = fresh
                filename = filename or meta.get("filename") or ""
        if not url or not url.startswith("http"):
            raise RuntimeError(f"无效的下载直链: {url!r}")
        # 课程名/章节名组织目录（清洗非法字符）
        def _clean_dirname(s: str) -> str:
            return re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(s or "").strip()) or ""
        parts = [_clean_dirname(c.get("name", ""))]
        # 尝试从文件名反查章节（文件名以"章节:xxx"格式在列表里，但下载时只有 c）
        # 用传入的 filename 里的章节前缀（server 层会传"章节名/文件名"）
        if "/" in filename:
            chap, fname_only = filename.split("/", 1)
            parts.append(_clean_dirname(chap))
            filename = fname_only
        parts = [p for p in parts if p]
        target_dir = os.path.join(save_dir, *parts) if parts else save_dir
        os.makedirs(target_dir, exist_ok=True)
        fname = filename or url.rsplit("/", 1)[-1].split("?")[0] or "download.bin"
        # 清洗文件名中的非法字符
        fname = re.sub(r'[\\/:*?"<>|]', "_", fname)
        # 视频直链走 https（http 明文可能被 CDN 拒）
        if url.startswith("http://") and ".mp4" in url:
            url = "https://" + url[len("http://"):]
        path = os.path.join(target_dir, fname)
        r = self.client.session.get(
            url, headers={"Referer": f"{MOOC1}/ananas/modules/document/index.html"},
            stream=True, timeout=(10.0, 120.0))
        if r.status_code != 200:
            raise RuntimeError(f"直链下载失败: HTTP {r.status_code}")
        total = 0
        with open(path, "wb") as f:
            for chunk in r.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
                    total += len(chunk)
        return {"path": path, "size": total, "url": url}


# 章节页 URL 常量（与 client.py 保持一致）
URL_CHAPTER_SELF = "https://mooc2-ans.chaoxing.com/mooc2-ans/mycourse/studentcourse"


def _parse_marg(html: str) -> dict | None:
    """从 knowledge/cards 页面提取内嵌 mArg JSON（宽松处理尾逗号）。"""
    import json
    match = re.search(r"mArg\s*=\s*\{(.*?)\};", html, re.S)
    if not match:
        return None
    raw = "{" + match.group(1) + "}"
    try:
        return json.loads(raw)
    except ValueError:
        raw = re.sub(r",\}", "}", re.sub(r",\]", "]", raw))
        try:
            return json.loads(raw)
        except ValueError:
            return None
