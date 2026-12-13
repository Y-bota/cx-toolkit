# cx-toolkit — 超星学习通 MCP 工具集

> 中文介绍 · [English](#english) · 中文优先

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**这是什么 / What is this**

一个 **MCP（Model Context Protocol）服务器**，把超星学习通（泛雅平台）的课程数据接口
包装成 25 个可被 AI 助手直接调用的工具。纯 HTTP 协议实现，不用浏览器自动化，
可以在手机上的 AI 客户端（如 Minis）里直接说「帮我把这门课的作业导出来」就能跑。

适合自用与学习研究：资料归档、作业题目整理、进度查看。

**仓库状态**

| 项 | 说明 |
|---|---|
| 语言 / 依赖 | Python 3.10+；`mcp<2`、`requests`、`beautifulsoup4`、`pycryptodome`、`fonttools` |
| 规模 | 约 3.3k 行 Python + 1.5 MB 字形映射数据 |
| 工具数 | 25 个 MCP 工具 |
| 许可证 | [MIT](LICENSE)，第三方代码署名见 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) |
| 状态 | 可用。已在真实账号上跑通登录、课件下载、作业/随堂练习导出全流程 |
| 不包含 | 任何账号 cookie、学号、姓名或个人课程数据（凭据只存本地且已 gitignore） |

**目录结构**

```
cx-toolkit/
├── src/cx_toolkit/
│   ├── client.py           # 会话/登录/课程/资料/作业/考试/通知/云盘接口
│   ├── server.py           # 25 个 MCP 工具定义（FastMCP）
│   ├── cli.py              # 命令行入口
│   ├── docx_builder.py     # 纯标准库生成含内嵌图片的 Word
│   ├── data/               # 字形轮廓哈希映射表（字体反爬解密用）
│   └── tools/
│       ├── chapter_files.py  # 章节任务点课件直链提取
│       ├── quiz.py           # 随堂练习 + 考试记录（App 活动接口）
│       ├── homework.py       # 章节作业题目解析
│       ├── decode.py         # 页面 HTML 解析
│       ├── secret_font.py    # 字体反爬解密
│       └── qrlogin.py        # 扫码登录协议
├── skills/                 # 配套 Minis 技能（AI 操作指引）
├── LICENSE
└── THIRD-PARTY-NOTICES.md
```

**用途 / Purpose**

cx-toolkit 是一个基于纯 HTTP 逆向的超星学习通（泛雅平台）MCP 工具集，让你可以用自然语言让 AI 助手完成：

- **下载课程资料**：列出并下载章节任务点里的课件（PPT/PDF/视频）与课程资料区附件
- **作业与随堂练习导出**：章节作业题目解析（自动还原字体反爬乱码）、随堂练习（App 活动接口）、含图片题的 Word 导出
- **考试记录**：已完成考试的列表与成绩（含期中/期末）
- **AI 辅助作答**：AI 直接作答后暂存答案（绝不自动提交，保证学术诚信）
- **学习信息查询**：课表、作业截止、考试安排、通知、云盘

无需浏览器自动化，纯 HTTP 协议实现，轻量低耗。

## 功能一览

| 工具 | 说明 |
|---|---|
| `qr_begin` / `qr_check` | 扫码登录（免密码，手机 App 扫码确认） |
| `login` | 密码登录（环境变量 CHAOXING_PHONE / CHAOXING_PASSWORD） |
| `list_courses` | 全部课程列表 |
| `list_chapter_files` | **章节任务点**课件文件列表（PPT/PDF/视频 + 直链） |
| `download_chapter_file` | 下载章节任务点文件（自动归档到挂载文件夹） |
| `list_materials` / `download_material` | **资料区**文件列表 / 下载 |
| `list_homework` / `get_homework_detail` | 作业列表 / 详情（截止/得分） |
| `get_homework_questions` | **作业题目解析**（自动还原字体反爬，已提交也能抓） |
| `save_homework` | 答案暂存（**绝不自动提交**） |
| `list_quizzes` / `get_quiz_questions` | **随堂练习**列表 / 题目解析（App 活动接口，Web 端看不到） |
| `list_exams_done` | **已完成考试**列表与成绩（含期中/期末） |
| `get_schedule` / `list_exams` / `list_notices` / `list_pan_files` | 课表 / 考试 / 通知 / 云盘 |

## 作业 / 随堂练习 / 考试 抓取要点

三类数据入口完全不同，容易踩坑：

| 类型 | 入口 | 关键 |
|---|---|---|
| 章节作业 | `mooc2/work/list` | **必须翻页**，否则会漏 |
| 随堂练习 | `mobilelearn` 活动接口 | Web 端完全看不到，是 App 活动（`activeType=42`） |
| 考试 | `exam-ans/.../examlist` | **必须传 `status=3`**，否则只有几行旧数据 |

- 随堂练习列表：`/v2/apis/active/student/activelist` → 数据在 `data.activeList`
- 随堂练习题目：`/v2/apis/quiz/quizDetail2` → `data.questionlist`（`options` 是 JSON 字符串需二次解析）
- 考后能否看题取决于教师设置：若页面写「本试卷考后不允许查看」，任何入口都会被退回结果页（系统级限制）

Word 导出用纯标准库手写 OOXML（`docx_builder.py`），不依赖 python-docx；图片按目标宽度等比缩放后内嵌。

## 借鉴的开源项目 / Credits

本项目的骨架与核心模块来自下面两个 **MIT** 开源项目，按许可证要求保留署名：

| 项目 | 许可证 | 本项目复用了什么 |
|---|---|---|
| **[DanMo661/xuexitong-cli](https://github.com/DanMo661/xuexitong-cli)**<br><sub>Copyright (c) 2026 Wu Jiale</sub> | MIT | `client.py` 的会话管理与课程/资料/作业/考试/通知/云盘接口、`server.py` 底座工具、CLI、扫码登录协议 |
| **[MicroYume/superstar-checker](https://github.com/MicroYume/superstar-checker)**<br><sub>Copyright (c) 2026 MicroYume</sub> | MIT | `decode.py` 页面解析、`secret_font.py` 字体反爬解密、`data/font_map_table.json` 字形映射表、章节任务点直链提取 |

字体解密算法的原始出处：
**[SocialSisterYi/xuexiaoyi-to-xuexitong-tampermonkey-proxy](https://github.com/SocialSisterYi/xuexiaoyi-to-xuexitong-tampermonkey-proxy)**（MIT）

以下 **GPL-3.0** 项目**仅用于确认接口协议格式，未复制任何代码**：

| 项目 | 许可证 | 仅参考了什么 |
|---|---|---|
| **[Samueli924/chaoxing](https://github.com/Samueli924/chaoxing)** | GPL-3.0 | `activelist` 活动列表接口的路径与参数 |
| **[Kenxu2022/CXUtils](https://github.com/Kenxu2022/CXUtils)** | GPL-3.0 | `quizDetail2` 题目接口的路径与参数 |

随堂练习功能的 `tools/quiz.py` 为独立编写。逐条说明见
**[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)**。

若你是上述项目的作者并认为使用方式需要调整，请提 Issue。

## 下载归档规则

所有下载统一进入挂载的外部文件夹 `/var/minis/mounts/<挂载文件夹>/`，按「课程名/章节名」组织：

```
<挂载文件夹>/
└── <课程名>/
    └── <章节名>/
        └── <文件名>
```

- **默认只下载文档**（PPT/PPTX/PDF/Word），**不下载视频**（除非用户明确要求）
- 视频直链走 `ananas/status` 的 `http` 字段（https mp4），文档走 `download`/`pdf`/`preview`
- 直链签名（`at_`/`ak_`）会过期，下载时按 objectId **实时重新请求**拿新直链
- 文件保存在挂载的外部文件夹（手机本地），退出 App 后仍可访问；默认下载路径由 `_default_save_dir()` 自动探测挂载点

## 安装

```bash
pip install 'mcp<2' requests beautifulsoup4 pycryptodome fonttools
# 注册 MCP server（Minis 环境）：
minis-mcp-cli add --name cx-toolkit --command python3 \
  --args "-m cx_toolkit.server" --env "PYTHONPATH=/path/to/cx-toolkit/src"
```

## 使用（MCP）

```bash
# 登录（扫码）
minis-mcp-cli call cx-toolkit qr_begin
minis-mcp-cli call cx-toolkit qr_check

# 列出章节任务点文件
minis-mcp-cli call cx-toolkit list_chapter_files course="课程名"

# 下载（自动归档到挂载文件夹）
minis-mcp-cli call cx-toolkit download_chapter_file course="课程名" index=1

# 解析作业题目（AI 作答）
minis-mcp-cli call cx-toolkit get_homework_questions course="课程名" work_id="123"
minis-mcp-cli call cx-toolkit save_homework course="课程名" answers='{"1":"A"}'
```

## 技术要点

- **字体反爬**：作业题干汉字被替换为生僻码点（font-cxsecret），内置 30836 字形轮廓哈希映射表自动还原
- **mcp 版本**：用 FastMCP（mcp 1.x），系统升 mcp 2.x 会崩 → `pip install 'mcp<2'`
- **凭据安全**：会话 cookie 存本地 `session_cookies.json`（已 gitignore），不进对话/仓库
- **已提交作业**：`get_homework_questions` 也能解析（含参考答案），可当复习资料

## Skill

配套 Minis skill（两份，职责分开）：

- `skills/chaoxing-downloads/SKILL.md` — **课件下载**：章节任务点/资料区文件的列出与下载、归档规则
- `skills/chaoxing-exam-homework/SKILL.md` — **作业与考试**：随堂练习、章节作业、考试记录的抓取，以及含图片题的 Word 导出

## 免责声明

仅供个人学习资料归档与作业辅助研究。不得用于违反平台规定或学术诚信的用途。答案仅暂存，提交前务必人工核对。

---

<a name="english"></a>

# cx-toolkit — Chaoxing (Superstar) Learning Platform MCP Toolkit

> English version · Chinese preferred

**Purpose**

cx-toolkit is a pure-HTTP-reverse-engineering MCP toolkit for the Chaoxing (Superstar / 学习通) learning platform. It lets you instruct an AI assistant in natural language to:

- **Download course materials**: list & download courseware (PPT/PDF/videos) from chapter task points and course material folders
- **Export homework & in-class quizzes**: homework question extraction with automatic font-anti-crawler decryption; in-class quizzes via the mobile app activity API; Word export with embedded question images
- **Exam records**: completed exams (midterm/final) with scores
- **AI-assisted answering**: AI answers questions, answers are **saved as draft only — never auto-submitted** (academic integrity)
- **Study info queries**: timetable, homework deadlines, exams, notices, cloud drive

No browser automation — pure HTTP protocol, lightweight.

## Feature List

| Tool | Description |
|---|---|
| `qr_begin` / `qr_check` | QR-code login (password-free, confirm in mobile app) |
| `login` | Password login (env `CHAOXING_PHONE` / `CHAOXING_PASSWORD`) |
| `list_courses` | List all courses |
| `list_chapter_files` | List courseware files (PPT/PDF/video + direct links) in **chapter task points** |
| `download_chapter_file` | Download chapter task-point files (auto-archived to mounted folder) |
| `list_materials` / `download_material` | List / download files in course **material area** |
| `list_homework` / `get_homework_detail` | Homework list / detail (deadline, score) |
| `get_homework_questions` | **Parse homework questions** (auto font-anti-crawler decrypt; works on submitted ones) |
| `save_homework` | Save answers as draft (**never auto-submit**) |
| `list_quizzes` / `get_quiz_questions` | **In-class quizzes** list / question parsing (mobile app activity API — invisible on web) |
| `list_exams_done` | **Completed exams** with scores (midterm/final) |
| `get_schedule` / `list_exams` / `list_notices` / `list_pan_files` | Timetable / exams / notices / cloud drive |

## Homework / Quiz / Exam Fetching Notes

The three sources are entirely different entry points — easy to get wrong:

| Type | Endpoint | Key point |
|---|---|---|
| Chapter homework | `mooc2/work/list` | **Must paginate**, otherwise items are missed |
| In-class quiz | `mobilelearn` activity API | Invisible on web — it's an app activity (`activeType=42`) |
| Exam | `exam-ans/.../examlist` | **Must pass `status=3`**, otherwise only a few stale rows |

- Quiz list: `/v2/apis/active/student/activelist` → data lives in `data.activeList`
- Quiz questions: `/v2/apis/quiz/quizDetail2` → `data.questionlist` (`options` is a JSON string needing a second parse)
- Whether a finished exam's questions are viewable depends on the teacher's setting: when the page says "本试卷考后不允许查看", every entry point redirects to the result page (server-side restriction)

Word export is hand-written OOXML using only the standard library (`docx_builder.py`), no python-docx dependency; images are embedded after scaling to a target width.

## Credits

The skeleton and core modules come from these two **MIT**-licensed projects;
attributions are retained as required by their licenses:

| Project | License | What this project reuses |
|---|---|---|
| **[DanMo661/xuexitong-cli](https://github.com/DanMo661/xuexitong-cli)**<br><sub>Copyright (c) 2026 Wu Jiale</sub> | MIT | Session management and course/material/homework/exam/notice/cloud-drive APIs in `client.py`, base tools in `server.py`, CLI, QR-login protocol |
| **[MicroYume/superstar-checker](https://github.com/MicroYume/superstar-checker)**<br><sub>Copyright (c) 2026 MicroYume</sub> | MIT | Page parsing (`decode.py`), font anti-crawler decryption (`secret_font.py`), glyph map data (`data/font_map_table.json`), chapter task-point link extraction |

Original source of the font decryption algorithm:
**[SocialSisterYi/xuexiaoyi-to-xuexitong-tampermonkey-proxy](https://github.com/SocialSisterYi/xuexiaoyi-to-xuexitong-tampermonkey-proxy)** (MIT)

The following **GPL-3.0** projects were **consulted only to confirm API protocol
formats — no code was copied**:

| Project | License | What was consulted |
|---|---|---|
| **[Samueli924/chaoxing](https://github.com/Samueli924/chaoxing)** | GPL-3.0 | Path and parameters of the `activelist` activity endpoint |
| **[Kenxu2022/CXUtils](https://github.com/Kenxu2022/CXUtils)** | GPL-3.0 | Path and parameters of the `quizDetail2` question endpoint |

The quiz feature (`tools/quiz.py`) is independently written. See
**[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)** for details.

If you are an author of the projects above and believe the usage should be
adjusted, please open an Issue.

## Download Archive Rules

All downloads go into the mounted external folder `/var/minis/mounts/<mount>/`, organized by `course/chapter`:

```
<mount>/
└── <course>/
    └── <chapter>/
        └── <filename>
```

- **Documents only by default** (PPT/PPTX/PDF/Word); videos only if explicitly requested
- Video direct links use the `http` field of `ananas/status` (https mp4); documents use `download`/`pdf`/`preview`
- Direct-link signatures (`at_`/`ak_`) expire; downloads re-fetch fresh links by objectId in real time
- Files persist in the mounted external folder (device-local, survives app exit); default path auto-detected by `_default_save_dir()`

## Install

```bash
pip install 'mcp<2' requests beautifulsoup4 pycryptodome fonttools
# Register MCP server (Minis environment):
minis-mcp-cli add --name cx-toolkit --command python3 \
  --args "-m cx_toolkit.server" --env "PYTHONPATH=/path/to/cx-toolkit/src"
```

## Usage (MCP)

```bash
# Login via QR code
minis-mcp-cli call cx-toolkit qr_begin
minis-mcp-cli call cx-toolkit qr_check

# List chapter task-point files
minis-mcp-cli call cx-toolkit list_chapter_files course="CourseName"

# Download (auto-archive to mounted folder)
minis-mcp-cli call cx-toolkit download_chapter_file course="CourseName" index=1

# Parse homework questions (AI answering)
minis-mcp-cli call cx-toolkit get_homework_questions course="CourseName" work_id="123"
minis-mcp-cli call cx-toolkit save_homework course="CourseName" answers='{"1":"A"}'
```

## Technical Notes

- **Font anti-crawler**: question text uses obfuscated codepoints (font-cxsecret); built-in 30,836 glyph-contour-hash mapping auto-decrypts
- **mcp version**: uses FastMCP (mcp 1.x); upgrading to mcp 2.x breaks → `pip install 'mcp<2'`
- **Credential safety**: session cookies stored locally in `session_cookies.json` (gitignored), never in chat/repo
- **Submitted homework**: `get_homework_questions` also parses it (incl. reference answers) for review

## Skill

Companion Minis skills (two, with separate scopes):

- `skills/chaoxing-downloads/SKILL.md` — **courseware download**: listing & downloading chapter task-point / material-area files, archive rules
- `skills/chaoxing-exam-homework/SKILL.md` — **homework & exams**: fetching in-class quizzes, chapter homework and exam records, plus Word export with question images

## Disclaimer

For personal study material archiving & homework assistance only. Not for violating platform ToS or academic integrity. Answers are drafts — always verify manually before submitting.
