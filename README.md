# cx-toolkit — 超星学习通 MCP 工具集

超星学习通（泛雅平台）资料获取与 AI 辅助工具。纯 HTTP 逆向，无需浏览器自动化。

合并自两个开源项目：
- **[DanMo661/xuexitong-cli](https://github.com/DanMo661/xuexitong-cli)**（底座：课表/资料区/作业/考试/通知/云盘，只读）
- **[MicroYume/superstar-checker](https://github.com/MicroYume/superstar-checker)**（增强：章节任务点直链、cxsecret 字体反爬解密、作业题目解析、答案暂存）

## 功能

| 工具 | 说明 |
|---|---|
| `qr_begin` / `qr_check` | 扫码登录（免密码，手机 App 确认） |
| `login` | 密码登录（环境变量 CHAOXING_PHONE / CHAOXING_PASSWORD） |
| `list_courses` | 全部课程列表 |
| `list_chapter_files` | **章节任务点**课件文件列表（PPT/PDF/视频 + 直链） |
| `download_chapter_file` | 下载章节任务点文件（自动归档） |
| `list_materials` / `download_material` | **资料区**文件列表 / 下载 |
| `list_homework` / `get_homework_detail` | 作业列表 / 详情 |
| `get_homework_questions` | **作业题目解析**（自动还原字体反爬，已提交作业也能抓） |
| `save_homework` | 答案暂存（**绝不自动提交**） |
| `get_schedule` / `list_exams` / `list_notices` / `list_pan_files` | 课表 / 考试 / 通知 / 云盘 |

## 下载归档规则

所有下载统一进入 `/var/minis/shared/chaoxing_downloads/`，按「课程名/章节名」组织：

```
chaoxing_downloads/
└── <课程名>/
    └── <章节名>/
        └── <文件名>
```

- **默认只下载文档**（PPT/PPTX/PDF/Word），**不下载视频**（除非用户明确要求）
- 视频直链走 `ananas/status` 的 `http` 字段（https mp4），文档走 `download`/`pdf`/`preview`
- 直链签名（`at_`/`ak_`）会过期，下载时按 objectId **实时重新请求**拿新直链
- 文件在 App 沙箱内，手机系统文件管理器无法直接访问，用 `minis://shared/chaoxing_downloads/...` 链接预览

## 安装

```bash
pip install 'mcp<2' requests beautifulsoup4 pycryptodome fonttools
# MCP server 注册（Minis 环境）：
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

# 下载（自动归档）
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

配套 Minis skill：`skills/chaoxing-downloads/SKILL.md`（AI 使用本工具集的完整操作指引与归档规则）。

## 免责声明

仅供个人学习资料归档与作业辅助研究。不得用于违反平台规定或学术诚信的用途。答案仅暂存，提交前务必人工核对。
