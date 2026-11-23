---
name: chaoxing-downloads
description: 超星学习通（cx-toolkit MCP）资料获取技能。当用户要求下载学习通课程课件/PPT/PDF、解析作业题目、用 AI 作答作业、查看课程/章节/作业列表时使用。包含扫码登录、章节任务点文件列出与下载、作业题目解析（含字体反爬解密）、答案暂存，以及下载文件的归档规则（只下文档不下视频、按课程/章节分类存放）。
version: 1.0.0
---

# 超星<挂载文件夹>获取（cx-toolkit）

通过已注册的 Minis MCP server `cx-toolkit` 操作超星学习通。工具已就绪，直接调用 `minis-mcp-cli call cx-toolkit <tool> ...` 即可。

## 能力清单

| 工具 | 用途 |
|---|---|
| `qr_begin` / `qr_check` | 扫码登录（免密码）：生成二维码 → 用户手机 App 扫码确认 → 检查结果 |
| `login` | 密码登录（环境变量 CHAOXING_PHONE / CHAOXING_PASSWORD） |
| `list_courses` | 列出全部课程（含 courseid/clazzid/cpi） |
| `list_chapter_files course=...` | 列出课程【章节任务点】内全部课件文件（PPT/PDF/视频），含直链、所属章节 |
| `download_chapter_file course=... index=N` | 下载章节任务点文件，自动归档 |
| `list_materials` / `download_material` | 课程【资料区】文件列出/下载（老师单独上传的附件） |
| `list_homework` / `get_homework_detail` | 作业列表 / 单份作业详情（截止时间/得分） |
| `get_homework_questions course=... [work_id=...]` | 解析作业全部题目（**自动还原字体反爬乱码**），已提交作业也能抓（含答案） |
| `save_homework course=... answers={...}` | 暂存答案（**绝不自动提交**，提醒用户人工核对后手动提交） |
| `get_schedule` / `list_notices` / `list_exams` / `list_pan_files` | 课表 / 通知 / 考试 / 云盘 |

## 下载归档规则（重要，必须遵守）

所有下载文件统一放入 **挂载的外部文件夹 `/var/minis/mounts/<挂载文件夹>/`**（对应手机本地文件夹，退出 App 后文件仍在手机里，可用系统文件管理器访问），自动按「课程名/章节名」组织：

```
<挂载文件夹>/
└── <课程名>/
    └── <章节名>/
        └── <文件名>
```

具体规则：
1. **默认只下载文档类**（PPT/PPTX/PDF/Word/图片），**不下载视频**（mp4/flv/avi 等）。用户明确要求下视频才下。
2. 下载后必须**清理视频残留**：若测试下载时产生了视频文件，立即删除。
3. 章节名/课程名含非法字符（`\ / : * ? " < > |`）时替换为下划线。
4. 已下载的文件给用户展示 Markdown 链接：`[文件名](minis://mounts/<挂载文件夹>/课程名/章节名/文件名)`，中文文件名需百分号编码。这些文件在手机本地（挂载的外部文件夹），用户也可用系统文件管理器直接打开。实际挂载路径用 `_default_save_dir()` 探测，不要把用户自定义的挂载名写死进代码/文档。
5. 下载完成验证文件头：`.ppt` 应为 OLE（`d0cf11e0`），`.pptx` 应为 ZIP（`504b0304`）。
5. 下载完成验证文件头：`.ppt` 应为 OLE（`d0cf11e0`），`.pptx` 应为 ZIP（`504b0304`）。

## 关键流程

### 登录（首次使用）
```bash
minis-mcp-cli call cx-toolkit qr_begin
# 把返回的 minis://attachments/chaoxing_qr.png 图片展示给用户
# 用户扫码确认后：
minis-mcp-cli call cx-toolkit qr_check
```
或密码登录：配置环境变量 CHAOXING_PHONE / CHAOXING_PASSWORD 后 `minis-mcp-cli call cx-toolkit login`。

### 找文件并下载
```bash
# 1. 确认课程名（可用关键词）
minis-mcp-cli call cx-toolkit list_courses

# 2. 列出章节任务点文件（找到目标章节/文件及序号）
minis-mcp-cli call cx-toolkit list_chapter_files course="课程名"

# 3. 按序号下载（自动归档到 chaoxing_downloads/课程名/章节名/）
minis-mcp-cli call cx-toolkit download_chapter_file course="课程名" index=N
```

### 解析作业题目（AI 辅助作答）
```bash
minis-mcp-cli call cx-toolkit list_homework course="课程名"
minis-mcp-cli call cx-toolkit get_homework_questions course="课程名" [work_id=作业ID]
# 拿到题目后 AI 直接作答，再：
minis-mcp-cli call cx-toolkit save_homework course="课程名" answers='{"1":"A","2":"BC","3":"true"}'
# 必须提醒用户：答案仅暂存，需在学习通 App/网页人工核对后手动提交
```

## 技术要点（排障用）

- **直链签名会过期**：`list_chapter_files` 拿到的直链 URL 带时间戳签名（`at_`/`ak_`），过几分钟失效。下载时工具会用 objectId **实时重新请求** `ananas/status` 拿新直链，所以"列表后稍等再下载"仍可用。
- **视频 vs 文档直链**：视频用 status 的 `http` 字段（https mp4），文档用 `download`/`pdf`/`preview`。视频下载失败 404 时检查是否该字段。
- **字体反爬**：作业题干汉字被超星替换为生僻码点，`get_homework_questions` 自动用字形轮廓哈希还原，AI 看到的题目已是正常文字。
- **已提交作业**：也能解析题目（含页面里的参考答案），当复习资料用。
- **MCP 改动后要刷新**：改完 server.py 代码，先 `minis-mcp-cli refresh cx-toolkit` 再调用，否则跑的是旧进程。
- **mcp 版本**：项目用 FastMCP（mcp 1.x），系统若升到 mcp 2.x 会崩，需 `pip install 'mcp<2'`。
