# 第三方代码与数据来源 / Third-Party Notices

本项目在构建过程中复用了以下开源项目的**代码或数据**，按其许可证要求在此署名。
This project reuses code or data from the following open-source projects;
attributions are provided as required by their licenses.

---

## 1. 代码复用（MIT）—— 必须保留署名

### DanMo661/xuexitong-cli

- 仓库：https://github.com/DanMo661/xuexitong-cli
- 许可证：MIT License
- 版权：Copyright (c) 2026 Wu Jiale
- 本项目中的使用：`src/cx_toolkit/client.py`（会话管理、课程/资料区/作业/考试/通知/云盘接口、
  反爬与 AES 登录处理）、`src/cx_toolkit/server.py` 的底座工具定义、`cli.py`、`qrlogin.py` 的协议流程
- 改动：合并入其他模块、重命名为 `cx_toolkit`、新增章节任务点/随堂练习/导出等功能，
  并修正若干上游字段取值问题

### MicroYume/superstar-checker

- 仓库：https://github.com/MicroYume/superstar-checker
- 许可证：MIT License
- 版权：Copyright (c) 2026 MicroYume
- 本项目中的使用：
  - `src/cx_toolkit/tools/decode.py` —— 作业/测验页面 HTML 解析
  - `src/cx_toolkit/tools/secret_font.py` —— cxsecret 字体反爬解密
  - `src/cx_toolkit/data/font_map_table.json` —— 30,884 条字形轮廓哈希映射表（数据文件，约 1.5 MB）
  - `src/cx_toolkit/tools/chapter_files.py` —— 章节任务点直链提取思路
- 改动：适配本项目的 client 抽象层，修正异常类型与数据路径，新增归档规则

### SocialSisterYi/xuexiaoyi-to-xuexitong-tampermonkey-proxy

- 仓库：https://github.com/SocialSisterYi/xuexiaoyi-to-xuexitong-tampermonkey-proxy
- 许可证：MIT License
- 本项目中的使用：字体反爬解密算法的原始思路（经 superstar-checker 转写）

---

## 2. 仅参考接口协议，未复制代码

以下项目为 **GPL-3.0** 许可证。本项目**未复制其任何源代码**，
仅在开发过程中阅读其实现，用于确认学习通 App 端接口的路径与参数格式
（接口地址、参数名属于协议事实，不构成代码复制）。

### Samueli924/chaoxing

- 仓库：https://github.com/Samueli924/chaoxing
- 许可证：GNU GPL-3.0
- 参考内容：`mobilelearn.chaoxing.com/v2/apis/active/student/activelist`
  活动列表接口的调用方式（见其 `api/base.py` 的 `get_activity_list`）
- 本项目实现：`src/cx_toolkit/tools/quiz.py` 为独立编写，未包含其代码

### Kenxu2022/CXUtils

- 仓库：https://github.com/Kenxu2022/CXUtils
- 许可证：GNU GPL-3.0
- 参考内容：`mobilelearn.chaoxing.com/v2/apis/quiz/quizDetail2`
  随堂练习题目接口的参数（见其 `api.py` 的 `Quiz.getQuizProblem`）
- 本项目实现：同上，独立编写

> 如上游作者认为此处使用方式不当，请提 Issue，将立即调整或移除相关功能。

---

## 3. 许可证全文

MIT 许可证全文见本项目根目录 [LICENSE](LICENSE)；
上游 MIT 项目的原始许可证文本可在各自仓库的 `LICENSE` 文件中查看。

---

## 4. 本项目许可证

本项目整体以 **MIT License** 发布（见 [LICENSE](LICENSE)）。
由于 GPL-3.0 项目未贡献代码，本项目不受 GPL 传染性约束。
