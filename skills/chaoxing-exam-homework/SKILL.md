---
name: chaoxing-exam-homework
description: 超星学习通「作业与考试」抓取技能。当用户要求导出/下载某门课的作业、随堂练习、考试题目，或把它们整合成 Word 文档时使用。覆盖随堂练习（mobilelearn 活动接口 + quizDetail2）、章节作业（work/list + 字体反爬解密）、考试（考试列表 status 参数 + 考后查看权限），以及含内嵌图片的 docx 生成。
---

# 超星学习通 作业 / 考试 抓取

> 与 `chaoxing-downloads`（课件下载）互补：那份管**章节任务点课件**，
> 这份管**作业、随堂练习、考试**。两者共用同一个 MCP server `cx-toolkit`。

## 一、三个数据源，别混

| 类型 | 入口 | 说明 |
|---|---|---|
| **章节作业** | `work/list`（mooc1.chaoxing.com/mooc2/work/list） | `list_homework` 看到的 8 份，需翻页 |
| **随堂练习** | `mobilelearn` 活动接口 | Web 端完全看不到，必须走 App 活动接口 |
| **考试** | `exam-ans/exam/test/examcode/examlist` | 列表默认只返回 4 行旧数据，**必须传 `status=3`** |

### 关键坑：作业列表要翻页
`_fetch_homework_items` 默认只取 `pageNum=1`。随堂练习若混在作业列表里会被漏掉，
已改为自动翻页到无新数据为止。

## 二、随堂练习（重点）

Web 端 `/mooc2-ans/visit/interaction`、章节树、资料区**全都拿不到**随堂练习。
它是 App 的活动（activeType=42），走 `mobilelearn.chaoxing.com`。

### 步骤 1：活动列表
```
GET https://mobilelearn.chaoxing.com/v2/apis/active/student/activelist
     ?fid={fid}&courseId={courseid}&classId={clazzid}&showNotStartedActive=0
```
- `fid` 从 `client.fetch_profile()["fid"]` 取（**client 没有 .fid 属性**）
- 数据在 **`data.activeList`**（不是 `dataList`）
- 每个活动：`id`（activeId）、`nameOne`（如"随堂练习11"）、`activeType`、`startTime`、`endTime`、`status`

### 步骤 2：题目详情
```
GET https://mobilelearn.chaoxing.com/v2/apis/quiz/quizDetail2
     ?activeId={id}&DB_STRATEGY=PRIMARY_KEY&STRATEGY_PARA=activeId
```
- 返回 `data.questionlist`
- 每题字段：`type`（0单选/1多选/2填空/3判断/4简答）、`content`（HTML）、
  `options`（**JSON 字符串**，需二次 `json.loads`）、`studentAnswer`、`rightAnswer`、`answerAnalysis`、`score`
- 题干常是 `<img src="https://p.cldisk.com/...">` 纯图片题

参考实现：`Kenxu2022/CXUtils` 的 `Quiz.getQuizProblem`、`Samueli924/chaoxing` 的 `get_activity_list`。

## 三、考试

### 列表必须带 status
```
GET https://mooc1-api.chaoxing.com/exam-ans/exam/test/examcode/examlist?status=3
```
- 不传 status → 只有 4 行陈年旧数据
- `status=3` → **已完成**的考试（期中/期末都在这里）
- 列序：`[0]编号 [1]名称 [2]时间 [3]时长 [4]? [5]考试状态 [6]作答状态 [7]分数 [8]方式`

### 考试通知里带直链
`fetch_notices(keyword="期中")` 的 `attachment` 字段是 JSON，
里面 `att_web.url` 就是 `intoexamorwork` 直链（含 enc 签名），
`examOrWorkId` 是 examId。这条路径比翻列表更可靠。

### 考后能不能看题，取决于教师设置
结果页会明确写「**本试卷考后不允许查看**」。此时：
- `look`、`examnotes`、`reVersionTestStartNew` 等所有入口
  全部 302/跳回交卷结果页，返回「无权限访问」
- `analysis` / `stuAnswerDetail` / `answerCard` 等候选端点均 404

**这是系统级限制，不要反复试**。只能拿到：成绩、领取/提交时间、用时。
要给用户明确说明原因，并建议向老师申请开放考后查看。

## 四、图片题必须下载并内嵌

题目/选项里的 `<img>` 直接下载进 docx，不能只留链接：
1. 正则扫 `content` / `options[].content` / `answerAnalysis` 里的 `src`
2. 用已登录 session `client.get(url)` 下载（p.cldisk.com 需要 cookie）
3. 校验文件头（PNG `\x89PNG` / JPEG `\xff\xd8`），别把错误页当图片存

### docx 图片缩放陷阱
**不能按原图像素 1:1 换算 EMU**——高 DPI 截图会缩到 1cm 高看不清。
正确做法：固定**目标显示宽度**（页宽约 14.6cm），按 `高/宽` 比例算高度，
再对超长截图套一个高度上限（约 7.5e6 EMU ≈ 20cm）。

## 五、生成 docx（不装 python-docx）

沙箱里 `pip install python-docx` 会因 lxml 编译 OOM 被杀。用纯标准库手写 OOXML：
- 必需部件：`[Content_Types].xml`、`_rels/.rels`、`word/document.xml`、
  `word/_rels/document.xml.rels`（**有图片时必需**）、`word/media/*`
- 图片要用 `wp:inline` 绘图，`r:embed` 指向 rId
- **最容易踩的坑**：`<w:pPr>` 忘记闭合，Word 打开就是空白页
- 生成后必须校验：`zipfile` 读每个 xml 部件过 `xml.dom.minidom.parseString`
- 校验清单：XML 全通过、`word/media/` 张数与 `drawing` 数一致、`<w:t>` 文字量非零

## 六、交付规范（用户要求）

- **作业合成一份文档，命名 `作业.docx`**，不按章节拆多个
- 内容顺序：封面 → 随堂练习 1–11 → 章节作业
- 每题保留：题号、题型、题干、选项、我的答案、正确答案、教师批语、分值
- 考试单独一份 `期中考试.docx`
- 存放：挂载文件夹 `/var/minis/mounts/<挂载文件夹>/<课程名>/`
- 给用户的链接用 `minis://mounts/<挂载文件夹>/...`，中文需百分号编码

## 七、已实测验证的能力

在真实课程上全流程跑通过（数据不入库，仅记录能力边界）：

| 项目 | 实测结果 |
|---|---|
| 随堂练习 | 11 份 / 58 题全部抓到，49 张图片题已下载内嵌 |
| 章节作业 | 8 份 / 42 题，含答案与教师批语 |
| 考试记录 | `status=3` 正确拿到已完成考试与成绩 |
| 考后看题 | 教师未开放时，所有入口均被服务端拦截（系统级限制） |
