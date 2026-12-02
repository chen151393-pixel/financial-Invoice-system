# 企业微信 PC 客户端 RPA 发送通道 · 流程与设计

> 适用范围：财务开票系统"待通知供应商"节点。
> 原型代码：`tools/rpa-poc/`（使用说明见其 README）。

---

## 1. 目标与范围

### 1.1 目标

在"待通知供应商"节点，把**一段开票通知正文 + 若干份采购合同 PDF** 可靠地发送到对应供应商的企业微信外部群，并做到：

- **不误发**：发错群的代价远大于晚发，任何不确定都宁可不发；
- **不重发**：同一条通知在群里最多出现一次；
- **可追溯**：每一步留截图与 OCR 证据，结果可人工核实；
- **可兜底**：通道故障时可切回官方群发或人工登记，不阻塞业务。

### 1.2 为什么需要 RPA 通道

| 场景 | 官方接口情况 | 结论 |
|---|---|---|
| 客户群（有 chat_id） | `externalcontact/add_msg_template` 可创建群发，但需要**群主在手机端确认**后才真正发出，时效与是否发出都不受控 | 可用，但不满足"自动、及时"；保留为兜底 |
| 从个人微信迁移到企微的群 | 不是"客户群"，任何官方接口都**查不到、发不了** | 只能人工或 RPA |

因此新增一个渠道 `channel=rpa`：在一台专用 Windows 虚拟机上运行企微 PC 客户端，登录一个**专用企微成员账号**（只需是群成员，不需要是群主），由程序模拟人工完成"搜索群 → 粘贴 → 发送"。

### 1.3 范围

- 包含：执行机准备、群命名规范、通知编号、发送状态机、后端接口与数据、风控运维、原型脚本。
- 不包含：协议级方案、多账号并发、群内互动（回复、@ 人）、供应商回执解析。
- 单条任务内容：正文（纯文本）+ 0..N 个 PDF；不发图片、链接卡片、小程序。

---

## 2. 为什么只做 UI 层 RPA

**明确禁止**：协议逆向、Hook、DLL 注入、读写进程内存、修改客户端文件，以及把账号托管给第三方"企微机器人"平台。

| 原因 | 说明 |
|---|---|
| 封号风险 | 非官方协议/注入属于腾讯明确打击的外挂行为，特征可被服务端识别，后果是账号被限制或封禁，且可能波及企业主体 |
| 合规 | 违反《企业微信服务协议》；第三方托管意味着把企业账号凭据和供应商群聊内容交给外部，涉及数据出境/泄露与审计问题，财务场景不可接受 |
| 稳定性 | Hook/内存偏移随客户端版本变化，每次升级都可能失效甚至导致崩溃；UI 层方案失效时表现为"找不到元素"，可被检测并安全失败 |
| 可审计 | UI 层操作与人工操作完全一致，每步都能截图留证，出现争议时可还原现场 |

UI 层 RPA 的代价是**慢、脆、无官方回执**，本方案通过"慢节奏 + 严格核对 + 以发送为分界的状态机 + 人工核实"来控制这些代价。

### 2.1 定位技术选型

企微 4.1+ PC 端为 DirectUI 自绘界面，内部控件基本不暴露标准 UI Automation 接口，不能依赖控件树。采用：

| 能力 | 技术 | 用途 |
|---|---|---|
| 顶层窗口 | pywinauto（win32 backend） | 按类名找主窗口、还原、固定位置尺寸、置前、取窗口矩形、枚举同进程弹窗 |
| 界面元素 | OpenCV 模板匹配 | 搜索框、发送按钮、登录二维码页标志、风控提示、发送失败标志 |
| 读字 | RapidOCR（`rapidocr_onnxruntime`，离线） | 会话标题、搜索结果、消息区、输入框内容 |
| 输入 | 剪贴板 | 文本 `CF_UNICODETEXT`、文件 `CF_HDROP` 粘贴；不逐字模拟键入中文 |
| 按键/点击 | pywinauto.mouse / keyboard | Ctrl+V、Ctrl+A、Delete、Enter、点击坐标 |

---

## 3. 总体架构

```mermaid
flowchart LR
    subgraph Linux["后端（Linux Docker）"]
        WF[开票流程<br/>待通知供应商节点] --> DS[通知派发服务<br/>选择渠道]
        DS -->|channel=official| OF[官方群发<br/>add_msg_template]
        DS -->|channel=rpa| JQ[(rpa_jobs<br/>待领取任务)]
        DS -->|channel=manual| MN[人工登记]
        API[RPA Worker API<br/>/api/rpa/*<br/>Bearer Worker 令牌]
        JQ --- API
        API --> LEDGER[(task_notification_deliveries<br/>+ group_guards)]
        API --> EV[(证据存储)]
        API --> ALERT[告警]
        DS -.派发前核对群名.-> WX[企微官方<br/>groupchat/get]
    end
    subgraph Win["执行机（Windows 虚拟机）"]
        W[rpa_poc worker] -->|UI 自动化| C[企业微信 PC 客户端<br/>专用成员账号]
    end
    W -->|HTTPS 主动拉取<br/>claim / files / stage / heartbeat| API
    C -->|消息| G[供应商外部群]
```

要点：

- **Worker 主动拉取**：执行机只出站访问后端 HTTPS，后端不需要也不应能访问 Windows 机器。
- 一台执行机 = 一个 Worker 进程 = 一个企微账号，串行处理。
- 后端负责"发什么、发到哪个群、能不能发"；Worker 只负责"在屏幕上把它安全地做出来并留证据"。

### 3.1 单条任务时序

```mermaid
sequenceDiagram
    participant W as Worker
    participant B as 后端
    participant C as 企微客户端
    W->>B: POST /api/rpa/heartbeat
    W->>B: POST /api/rpa/jobs/claim
    B-->>W: job(leaseToken, groupCode, expectedTitle, message, files…)
    W->>B: GET /files/{docId}（逐个，校验 SHA-256）
    W->>C: 激活窗口、检测登录/弹窗
    W->>C: 搜索群编码、点开会话、OCR 核对标题
    W->>C: OCR 消息区，检查通知编号是否已存在
    W->>C: 粘贴正文、粘贴 PDF、OCR 核对输入框
    W->>B: stage=sending outcome=ok（"即将发送"）
    B-->>W: 200（租约有效）
    Note over W,C: ===== 分界：此后绝不重试 =====
    W->>C: 按发送
    W->>C: 截图 + OCR 核实编号与文件名
    W->>B: stage=verify_sent outcome=ok / unknown（附截图）
```

---

## 4. 执行机准备清单

| # | 项目 | 要求 |
|---|---|---|
| 1 | 虚拟机 | Windows 10/11 或 Server 2019+，4C/8G 以上，专机专用；做好快照 |
| 2 | Windows 账号 | 专用本地用户；开启自动登录（Autologon 或 Winlogon 注册表） |
| 3 | 桌面常驻 | 关闭屏保、锁屏、显示器关闭与睡眠；远程断开时用 `tscon <会话ID> /dest:console` 切回控制台会话，不得直接关闭 RDP 窗口 |
| 4 | 显示 | 固定分辨率（如 1920×1080），缩放固定 100%，不接多显示器 |
| 5 | 时区与时钟 | Asia/Shanghai，NTP 同步 |
| 6 | 企微客户端 | 安装经验证的固定版本；关闭自动升级并用防火墙出站规则阻止升级程序；记录版本号写入 `expected_version` |
| 7 | 企微账号 | 专用企微成员账号，实名归属财务部门；只加入需要通知的供应商群；开启登录保护 |
| 8 | 企微设置 | 发送快捷键 Enter；关闭桌面新消息弹窗；关闭开机自动最小化到托盘以外的干扰 |
| 9 | Python 运行环境 | Python 3.11 x64 + 虚拟环境 + `requirements.txt`（验证后锁定版本） |
| 10 | 启动方式 | 任务计划程序"用户登录时"启动 Worker（不能做成服务，服务在 Session 0 无桌面） |
| 11 | 网络 | 仅放行企微所需域名与后端 API；禁止其他出站 |
| 12 | 安全 | 安装杀毒/EDR 并为 Worker 目录设置白名单；本机仅运维人员可远程登录；Worker 令牌存于用户级环境变量 |
| 13 | 模板与区域 | 按 README 截取模板、校准区域；纳入版本管理（不进代码仓库的图片单独存档） |
| 14 | 监控 | 后端心跳告警；虚拟机层面的存活与磁盘监控 |

---

## 5. 群命名与识别规则

群识别是本方案**最大的风险点**：发错群 = 把一家供应商的合同发给另一家。

### 5.1 命名规范

- 群名格式：`【<群编码>】<供应商简称>-开票`，例如 `【V1023】某某供应商-开票`。
- 群编码：`V` + 4~6 位数字，**全局唯一、永不复用**，与供应商主数据一一对应，登记在后端群映射表中。
- 群名中只允许出现一个 `【…】`；供应商简称避免使用 `【】[]()@` 等符号；整体长度控制在客户端标题栏可完整显示的范围内（建议 ≤ 20 个汉字）。
- 群名由我方维护，群设置为"仅群主/管理员可改群名"；改名必须先改登记再改群。

### 5.2 识别流程

1. **搜索**：用群编码（如 `V1023`）而不是群名搜索，编码短、OCR 稳定。
2. **挑选结果**：在搜索结果中 OCR 出所有行，只接受"规范化后与预期群名完全一致"的唯一一行；若结果被省略号截断，只接受"包含群编码且是预期群名前缀"的唯一一行；**多于一个候选 → 失败（GROUP_AMBIGUOUS）**，没有 → 失败（GROUP_NOT_FOUND）。
3. **打开后核对标题**：OCR 会话标题栏，取包含群编码的那一行，与预期群名**规范化后完全一致**才继续。标题被截断（带省略号）一律视为不一致。
4. **发送前再核对一次标题**，防止粘贴过程中会话被切换。

### 5.3 规范化规则（只消除非语义差异）

| 处理 | 示例 |
|---|---|
| Unicode NFKC（全角转半角） | `ｖ１０２３` → `V1023` |
| 去掉所有空白 | `某某 供应商` → `某某供应商` |
| 括号变体统一为 `【】` | `[V1023]`、`〖V1023〗` → `【V1023】` |
| 字母统一大写 | `v1023` → `V1023` |
| 去掉尾部成员数 | `…-开票(23)` → `…-开票` |
| 去掉尾部外部群标注 | `…-开票@某某企业` → `…-开票` |

不做模糊匹配（编辑距离、相似度）；编码中的数字不做 O/0 容错。宁可误判失败转人工，也不误发。

### 5.4 迁移群与客户群

| 类型 | chat_id | 派发前核对 | 执行机核对 |
|---|---|---|---|
| 客户群 | 有 | 后端调用官方 `externalcontact/groupchat/get`，规范化后比对群名与登记一致才派发 | 标题 OCR 核对 |
| 迁移群 | 无 | 跳过（官方查不到） | **只能靠标题 OCR 核对**，因此命名规范必须严格执行 |

---

## 6. 通知编号规则

- 格式：`N` + `YYYYMMDD` + `-` + 4 位当日序号，例如 `N20261123-0042`，由后端按日序列生成，全局唯一。
- 正文最后一行固定为：`通知编号 N20261123-0042`（Worker 会幂等地确保存在；若编号出现在正文中间则拒绝发送）。
- 一个"逻辑通知"（某任务对某供应商的一次通知）对应一个编号；人工核实"未发出"后再次派发时**沿用同一编号**，由防重发检查兜底。
- 用途：
  - **防重发**：第 6 步 OCR 会话最近消息，若已存在该编号 → 不发送，结果 `unknown / ALREADY_PRESENT`，转人工确认（通常确认为已发送）。
  - **发送后核实**：第 9 步 OCR 消息区，必须识别到该编号与全部文件名才算 `sent`。
  - **人工核实与供应商沟通**：双方可以用编号定位消息。
- OCR 容错仅限：横线变体（`—`、`一`、`－`）与编号中的 `O/0` 混淆；要求编号后不能紧跟数字，避免 `…-00421` 误命中 `…-0042`。

---

## 7. 发送状态机

### 7.1 阶段表

以"**按下发送**"为分界：第 8 步按发送之前任何失败 = `failed`（安全，可重试，需清空输入框）；按发送及之后任何异常或核实不到 = `unknown`（绝不自动重发，转人工看截图核实）。

| # | 阶段（stage） | 动作 | 成功条件 | 失败归类 | 典型错误码 |
|---|---|---|---|---|---|
| 1 | `claim` | 领取任务，获得租约（leaseToken、到期时间） | 返回 job | 无任务则空转 | — |
| 2 | `download` | 下载合同，核对大小与 SHA-256，文件名安全化 | 全部一致 | failed | DOWNLOAD_ERROR、INTEGRITY_MISMATCH |
| 3 | `prepare_window` | 检查桌面可交互、版本；找主窗口、还原、固定位置尺寸、置前；检测登录二维码页、风控提示、未知弹窗 | 前台且无异常 | failed；登录/风控/弹窗/版本不符**同时暂停通道** | DESKTOP_LOCKED、WINDOW_NOT_FOUND、LOGIN_REQUIRED、RISK_DIALOG、UNEXPECTED_POPUP、VERSION_MISMATCH |
| 4 | `open_chat` | Esc 关闭残留浮层 → 模板匹配点搜索框 → 剪贴板粘贴群编码 → OCR 搜索结果挑选唯一匹配行并点击 | 点开会话 | failed（搜索类错误可在本阶段重试） | SEARCH_BOX_NOT_FOUND、GROUP_NOT_FOUND、GROUP_AMBIGUOUS |
| 5 | `verify_title` | OCR 标题栏，规范化后与预期群名完全一致 | 一致 | failed | TITLE_MISMATCH |
| 6 | `dedup_check` | OCR 消息区，检查通知编号是否已存在 | 不存在 | 已存在 → **unknown**（不发送，转人工） | ALREADY_PRESENT |
| 7 | `compose` | 清空输入框 → 粘贴正文（CF_UNICODETEXT）→ 粘贴 PDF（CF_HDROP）→ OCR 输入框核对通知编号与全部文件名 → 再次核对标题 → 再查弹窗 → 确认前台 | 全部通过 | failed（清空输入框） | COMPOSE_MISMATCH、TITLE_MISMATCH、FOREGROUND_LOST |
| 8 | `sending` | 检查租约剩余 ≥ 安全余量 → **先回报 `sending/ok`（即将发送）并得到 200** → 按发送（Enter 或点按钮） | — | 回报失败/租约不足：**failed，未按发送**；按发送时任何异常：**unknown** | LEASE_EXPIRING、REPORT_FAILED、SEND_ACTION_ERROR |
| 9 | `verify_sent` | 等待后多次截图 + OCR 消息区（只读，不做任何重发动作），要求识别到通知编号与全部文件名，且无"发送失败"标志 | 全部满足 → `sent` | **unknown** | VERIFY_NOT_FOUND、SEND_FAILED_MARK |

补充规则：

- 超时与重试只用于第 8 步之前（PoC 中仅搜索/打开会话阶段重试）。第 9 步的多次截图属于"观察"，不涉及任何操作。
- 第 8 步之前失败时，若已进入第 7 步，先清空输入框（Ctrl+A、Delete），避免残留草稿被下一次误发。
- 任意阶段失败都会保存错误现场截图并随回报上传。
- `--dry-run` 只执行到第 7 步，核对通过后清空输入框，不按发送。

### 7.2 状态图

```mermaid
stateDiagram-v2
    [*] --> preparing: claim（获得租约）
    preparing --> preparing: download / prepare_window / open_chat<br/>verify_title / dedup_check / compose（stage=ok）
    preparing --> failed: 第 2~7 步失败<br/>或"即将发送"回报失败 / 租约不足
    preparing --> unknown: dedup_check 发现编号已存在
    preparing --> submitting: stage=sending ok（即将发送）
    submitting --> sent: verify_sent ok
    submitting --> unknown: 按发送异常 / 核实不到 / 发送失败标志<br/>/ 租约过期仍无终态回报
    failed --> [*]: 可重新派发（新租约）
    unknown --> sent: 人工核实已发出
    unknown --> failed: 人工核实未发出（允许重新派发，沿用通知编号）
    sent --> [*]
```

### 7.3 与 Worker 本地行为的对应

| 结果 | 每日计数 | 连续 unknown 计数 | 通道 |
|---|---|---|---|
| sent | +1 | 清零 | 继续 |
| failed（未按发送） | 不变 | 不变 | 继续；若错误码属于暂停类则暂停 |
| unknown（已按发送） | +1 | +1，达到 `max_consecutive_unknown`（默认 2）则暂停 | — |
| unknown（ALREADY_PRESENT，未按发送） | 不变 | +1 | 同上 |

---

## 8. 后端接口与数据

### 8.1 鉴权

- 每台执行机一个独立 **Worker 令牌**（Bearer），后端只存哈希；作用域仅限下列 4 类接口，不能访问任何其他 API。
- 令牌与 `worker_id` 绑定，可在管理端吊销、轮换；可选限制来源 IP。
- 全部走 HTTPS。日志中不记录令牌与 leaseToken。

### 8.2 接口

#### POST `/api/rpa/jobs/claim`

请求体：`{}`（Worker 身份由令牌确定）。

响应（有任务）：

```json
{
  "job": {
    "jobId": "J202611230042-1",
    "leaseToken": "随机不透明字符串",
    "leaseExpiresAt": "2026-11-23T10:15:00+08:00",
    "groupCode": "V1023",
    "expectedTitle": "【V1023】某某供应商-开票",
    "message": "某某供应商您好：……\n通知编号 N20261123-0042",
    "notificationCode": "N20261123-0042",
    "files": [
      {"docId": "D88231", "filename": "采购合同HT2026-001.pdf", "sha256": "…64位小写十六进制…", "size": 182733}
    ]
  }
}
```

无任务：`{"job": null}`（或 204）。

后端规则：

- 通道总开关关闭、Worker 被禁用、Worker 心跳报告 paused 时不派发。
- 同一 Worker 已持有未结束租约时，**返回同一个 job**（claim 幂等，防止网络重试导致多领）。
- 领取时原子地获取**群级守卫**（`task_notification_group_guards`）：同一群同一时刻只有一条在途；拿不到守卫的任务跳过。
- 租约时长默认 15 分钟，v1 不续约（单条任务通常 1~2 分钟）。
- 对有 chat_id 的客户群，派发前调用官方 `externalcontact/groupchat/get` 获取群名，规范化后与 `expectedTitle` 比对，不一致则不派发并告警"群名与登记不一致"；迁移群跳过此步。

#### GET `/api/rpa/jobs/{jobId}/files/{docId}`

- 返回合同字节流（`application/pdf`），仅允许当前持有有效租约的 Worker 下载该任务登记的文件。
- 文件名、大小、SHA-256 以 claim 返回为准，Worker 本地再校验。

#### POST `/api/rpa/jobs/{jobId}/stage`

```json
{
  "leaseToken": "…",
  "stage": "verify_sent",
  "outcome": "unknown",
  "errorCode": "VERIFY_NOT_FOUND",
  "message": "发送后未能核实，转人工",
  "evidence": {
    "screenshots": [{"name": "09_101512_verify_3.png", "contentBase64": "…"}],
    "ocrText": "……消息区 OCR 文本（截断保留末尾）……"
  }
}
```

后端规则：

- `stage ∈ {download, prepare_window, open_chat, verify_title, dedup_check, compose, sending, verify_sent}`，`outcome ∈ {ok, failed, unknown}`。
- **发送前阶段**（含 `sending/ok`）：必须租约有效，否则返回 409，Worker 据此不按发送。
- **`sending/ok`**：台账状态 `preparing → submitting`，记录 `submitted_at`。这是"可能已发出"的分界标记。
- **终态回报**（`failed` / `unknown` / `verify_sent ok`）：租约过期后迟到的终态回报也接受（Worker 有离线补报），但若该记录已被人工处置，则只记事件不改状态。
- 按 `(jobId, stage, outcome)` 幂等。
- 截图解码后存入证据存储，事件表只保存证据 id；单次请求体上限约 3MB。

#### POST `/api/rpa/heartbeat`

```json
{"workerId": "wecom-rpa-01", "loggedIn": true, "clientVersion": "4.1.x.x", "paused": false, "reason": null}
```

- 更新 Worker 状态；`paused=true`、`loggedIn=false`、版本与登记不符、工作时间内超过 5 分钟无心跳 → 告警。

### 8.3 租约过期处理（后端定时任务）

| 租约过期时最后一次回报的阶段 | 台账处理 |
|---|---|
| 未到 `sending/ok` | `failed`（错误码 LEASE_EXPIRED），释放群级守卫，可重新派发 |
| 已有 `sending/ok`，无终态回报 | `unknown`，**保持群级守卫**，等待人工核实 |

### 8.4 复用通知执行台账（channel=rpa）

`task_notification_deliveries` 现有状态在 RPA 渠道下的含义：

| 台账状态 | RPA 含义 |
|---|---|
| `preparing` | 已派发/已领取，处于第 2~7 步 |
| `submitting` | 收到 `sending/ok`，Worker 即将或已经按发送 |
| `pending_confirmation` | RPA 不使用（官方群发等待群主确认时使用） |
| `sent` | `verify_sent/ok`，或人工核实已发出 |
| `failed` | 第 8 步按发送前失败（可重新派发），或人工核实未发出 |
| `unknown` | 按发送后无法确认、或防重发命中；**不自动重发**，进入人工核实队列 |

沿用的既有语义：

- `request_id` 去重：同一逻辑通知只建一条有效台账记录；重新派发生成新的 `rpa_jobs` 尝试，而不是新的逻辑通知。
- 群级守卫 `task_notification_group_guards`：claim 时获取；`sent`/`failed` 释放；`unknown` 保持到人工处置。
- `unknown` 不自动重发；人工核实界面展示截图、OCR 文本、各阶段事件，处置为"已发出 / 未发出（允许重发）"，记录处置人和时间。

### 8.5 需要新增的字段与表

**`task_notification_deliveries` 新增字段**

| 字段 | 类型 | 说明 |
|---|---|---|
| `channel` | 枚举增加 `rpa` | 渠道 |
| `notification_code` | varchar(20)，唯一 | 通知编号 |
| `rpa_last_stage` | varchar(32) | 最近一次回报的阶段 |
| `rpa_attempts` | int | RPA 尝试次数 |
| `submitted_at` | datetime | 收到 `sending/ok` 的时间 |
| `verified_by` / `verified_at` / `verify_note` | | 人工核实信息（若台账已有同类字段则复用） |

**新表**

| 表 | 关键字段 | 说明 |
|---|---|---|
| `supplier_wecom_groups` | `supplier_id`、`group_code`(唯一)、`group_title`、`group_type`(customer/migrated)、`chat_id`(可空)、`enabled`、`last_verified_at` | 供应商与群的登记映射（若已有群映射表，则在其上补字段） |
| `rpa_jobs` | `job_id`、`delivery_id`、`attempt_no`、`worker_id`、`lease_token_hash`、`lease_expires_at`、`status`、`last_stage`、`created_at`、`finished_at` | 每次派发尝试一行 |
| `rpa_job_events` | `job_id`、`stage`、`outcome`、`error_code`、`message`、`ocr_text`、`evidence_ids`(JSON)、`created_at` | 阶段回报流水 |
| `rpa_evidence` | `evidence_id`、`job_id`、`name`、`storage_key`、`size`、`sha256` | 截图证据元数据（文件存对象存储/文件存储） |
| `rpa_workers` | `worker_id`、`token_hash`、`enabled`、`last_heartbeat_at`、`logged_in`、`client_version`、`expected_version`、`paused`、`pause_reason` | Worker 登记与状态 |
| `notification_code_seq` | `biz_date`、`last_seq` | 通知编号日序列（行锁取号） |

**分层落点**（沿用项目约定）

- `controller/rpa_worker_controller.py`：4 个接口，Worker 令牌鉴权依赖。
- `dto/rpa_*.py`：ClaimResponse、StageReport、Heartbeat 等请求/响应模型。
- `service/rpa_dispatch_service.py`：派发、claim、阶段回报处理、租约过期扫描。
- `policy/rpa_policy.py`：渠道选择（官方/RPA/人工）、是否可派发（开关、守卫、群核对）、状态流转合法性。
- `dao/`、`entity/`：对应上表。

### 8.6 渠道选择建议

1. 迁移群：`rpa`（失败或通道暂停时 → 人工登记）。
2. 客户群：默认 `rpa`；通道暂停或该群连续失败时降级为官方 `add_msg_template`（等待群主确认，状态 `pending_confirmation`）或人工登记。
3. 同一逻辑通知任何时刻只允许一个渠道在途（由 request_id 与群级守卫保证）。

---

## 9. 风控与运维

### 9.1 节奏

| 措施 | 默认值 | 说明 |
|---|---|---|
| 工作时间 | 工作日 09:00–12:00、13:30–18:00 | 只在此时间段领取任务 |
| 发送间隔 | 30–90 秒随机 | 每条之间（含失败）都等待 |
| 每日上限 | 60 条 | 按越过发送分界的条数计；计数文件损坏时视为已满 |
| 单实例 | 文件锁 | 同机只允许一个进程操作企微 |
| 总开关 | 配置 `enabled` + 停止文件 + 后端通道开关 | 三处任一关闭即停止领取 |

### 9.2 自动暂停（需人工 `resume`）

- 检测到登录二维码页、验证/风控弹窗、任何未知弹窗、主窗口不存在、版本与固定版本不符；
- 连续 2 条 `unknown`；
- 暂停后心跳上报 `paused=true` 与原因，后端告警；Worker 不再领取任务。

### 9.3 告警

| 告警 | 来源 | 级别 |
|---|---|---|
| 通道暂停 / 未登录 | 心跳 | 高 |
| 工作时间内心跳中断 > 5 分钟 | 后端定时检查 | 高 |
| 新增 unknown 记录 | 台账 | 中（需当天核实） |
| failed 比例异常（如 1 小时内 >30%） | 台账 | 中 |
| 客户群群名与登记不一致 | 派发前核对 | 中 |
| 版本不符 | 心跳 | 高 |

### 9.4 版本固定与回归测试

- 企微客户端关闭自动升级，固定版本写入配置与 `rpa_workers.expected_version`。
- 升级流程：在**测试执行机快照**上升级 → 重新截取模板、校准区域 → 跑回归清单 → 正式机升级 → 更新 `expected_version`。
- 回归清单（每次升级、改模板、改区域、改代码后执行）：
  1. `check`：窗口检测正常、标题 OCR 正确；
  2. 退出登录后 `check`：识别为 LOGIN_REQUIRED 并暂停；
  3. `send --dry-run` 到测试群：输入框核对通过并清空；
  4. 真实发送到测试群（1 个 PDF、3 个 PDF、长文件名、长正文各一次）：结果 `ok`；
  5. 同一编号再发：`ALREADY_PRESENT`；
  6. 预期群名故意写错一个字：`TITLE_MISMATCH`，未粘贴任何内容；
  7. 构造两个同编码群：`GROUP_AMBIGUOUS`；
  8. 发送中断网（企微断网）：结果 `unknown`，不重发；
  9. 人为弹出一个企微设置窗口：`UNEXPECTED_POPUP` 并暂停。

### 9.5 日常运维

- 每日查看：unknown 核实队列、暂停记录、证据目录磁盘占用（建议保留 180 天后归档）。
- 每周：执行机快照、日志归档、令牌有效期检查。
- 企微账号：专人保管手机端，掉线时扫码重新登录后 `resume`。

---

## 10. 风险与边界

| 风险 | 影响 | 应对 |
|---|---|---|
| 封号/限制 | 通道不可用，账号内群关系可能受影响 | 只做 UI 层、慢节奏、每日上限、工作时间、专用账号；检测到风控提示立即暂停；保留官方群发与人工兜底 |
| 界面变化 | 模板/区域失效 | 固定版本、禁止自动升级、回归测试；失效时表现为发送前失败（failed），不会误发 |
| 误发（发错群） | 合同泄露给其他供应商，严重 | 群编码唯一 + 搜索结果唯一性校验 + 标题完全一致（两次）+ 客户群派发前官方核对；任何不确定都 failed |
| 重发 | 供应商收到重复通知 | 以发送为分界的状态机；unknown 不自动重发；发送前 OCR 防重发；通知编号 |
| 漏发/无官方回执 | 无法自动 100% 确认送达 | OCR 核实编号与文件名；unknown 人工核实；可选开通会话内容存档做官方核实 |
| OCR 误识别 | 核对失败或（极小概率）误判 | 只做严格比对，误识别只会导致 failed/unknown 而非误发；关键截图留存 |
| 执行机故障 | 通道中断 | 心跳告警；租约过期自动回收（发送前→failed，发送后→unknown）；快照恢复 |
| 剪贴板被占用/污染 | 粘贴错误内容 | 专机专用；粘贴后 OCR 核对输入框，不一致则 failed |
| 防重发的可见范围 | 只能看到当前屏幕上的最近消息 | 发送间隔内群里大量新消息时可能看不到旧消息；配合台账去重与 unknown 不自动重发 |

### 10.1 可选：会话内容存档做官方核实

企业微信"会话内容存档"可通过官方 SDK 拉取开通存档成员的会话消息（含外部群）。若把 RPA 专用账号纳入存档范围，后端可在 `verify_sent` 之后或人工核实时，按通知编号在存档消息中检索，得到官方侧的发送证据，甚至自动把部分 `unknown` 处置为 `sent`（仅升级为 sent，不用于触发重发）。

注意：该能力需单独购买与开通、需配置存档密钥、被存档成员需同意；与外部联系人的会话会有存档相关提示。需法务与业务评估后再决定，不作为一期依赖。

---

## 11. 实施步骤

| 阶段 | 内容 | 产出/退出条件 |
|---|---|---|
| 0. 准备 | 申请执行机与专用企微账号；整改测试群命名；确定固定企微版本 | 执行机按第 4 节就绪 |
| 1. PoC | 用 `tools/rpa-poc` 在测试群验证：`check`、`send --dry-run`、`send`；完成模板截取与区域校准；跑回归清单 | 连续 50 条测试发送零误发，`ok` 率 ≥ 95%，unknown 均可人工核实 |
| 2. 后端接入 | 新增表与字段、Worker 令牌、4 个接口、租约过期扫描、派发前群名核对、证据存储、人工核实界面、告警 | 接口联调通过；状态流转单测覆盖第 7、8 节规则 |
| 3. Worker 正式化 | 锁定依赖版本；任务计划程序自启；日志与证据归档；按需补充文件粘贴确认框等适配；运维手册 | 7×24 运行一周无异常暂停以外的故障 |
| 4. 小范围试运行 | 选 5~10 个供应商群（含迁移群），每日上限调低（如 20）；每条结果次日抽查 | 两周零误发零重发；unknown 当日核实完毕 |
| 5. 逐步扩大 | 按批次纳入更多群，逐步放开每日上限 | 定期复盘 |

全程保留**官方群发**与**人工登记**两个兜底渠道：通道暂停、执行机故障或单群连续失败时，可在管理端一键改走兜底渠道。

---

## 12. 验收清单

**功能**

- [ ] `check` 能识别主窗口、登录状态、版本，保存截图并 OCR 出当前会话标题
- [ ] `send --dry-run` 执行到第 7 步，输入框核对通过后清空，未按发送
- [ ] `send` 在测试群成功发送正文 + 多个 PDF，结果 `ok`，证据目录完整
- [ ] 正文末尾自动带 `通知编号 N…`，且编号与文件名在发送后被 OCR 核实
- [ ] 同一编号再次发送被防重发拦截（`ALREADY_PRESENT`），未产生第二条消息
- [ ] 群名不一致 / 搜索结果有歧义 / 群不存在时均为 `failed`，未粘贴或已清空输入框
- [ ] SHA-256 不一致时为 `failed`，未操作企微
- [ ] 按发送之后的任何异常、核实不到都为 `unknown`，未重发
- [ ] `sending/ok` 回报失败或租约不足时为 `failed`，未按发送

**风控与运维**

- [ ] 退出登录 / 弹出验证或未知窗口 / 版本不符时通道暂停，心跳上报 `paused`，后端告警
- [ ] 连续 2 条 unknown 自动暂停；`resume` 后恢复
- [ ] 非工作时间、达到每日上限、总开关关闭、停止文件存在时不领取任务
- [ ] 两条之间间隔在 30–90 秒之间
- [ ] 同机启动第二个实例被拒绝
- [ ] 远程断开（tscon）后 Worker 仍可正常截图与发送；锁屏时报告 DESKTOP_LOCKED 而非误操作
- [ ] 日志与本地回报记录中不出现 Worker 令牌与 leaseToken

**后端**

- [ ] Worker 令牌只能访问 4 个 RPA 接口
- [ ] claim 幂等；领取时获取群级守卫，同群不并发
- [ ] 客户群派发前用 `groupchat/get` 核对群名，不一致不派发并告警；迁移群跳过
- [ ] 租约过期：发送前 → failed 并释放守卫；发送后 → unknown 并保持守卫
- [ ] unknown 进入人工核实队列，可查看截图、OCR 文本、阶段事件，并处置为已发出/未发出
- [ ] 台账 `channel=rpa` 状态流转与第 8.4 节一致；官方群发与人工登记兜底可切换

---

## 附录 A：错误码

| 错误码 | 阶段 | 归类 | 是否暂停通道 |
|---|---|---|---|
| DOWNLOAD_ERROR | download | failed | 否 |
| INTEGRITY_MISMATCH | download | failed | 否 |
| DESKTOP_LOCKED | prepare_window | failed | 否（下轮再试） |
| WINDOW_NOT_FOUND | prepare_window | failed | 是 |
| LOGIN_REQUIRED | prepare_window | failed | 是 |
| RISK_DIALOG | prepare_window / compose | failed | 是 |
| UNEXPECTED_POPUP | prepare_window / compose | failed | 是 |
| VERSION_MISMATCH | prepare_window | failed | 是 |
| FOREGROUND_LOST | prepare_window / compose | failed | 否 |
| SEARCH_BOX_NOT_FOUND | open_chat | failed（本阶段可重试） | 否 |
| GROUP_NOT_FOUND | open_chat | failed（本阶段可重试） | 否 |
| GROUP_AMBIGUOUS | open_chat | failed | 否（需整改群名） |
| TITLE_MISMATCH | verify_title / compose | failed | 否 |
| ALREADY_PRESENT | dedup_check | unknown | 计入连续 unknown |
| COMPOSE_MISMATCH | compose | failed | 否 |
| LEASE_EXPIRING | sending（按发送前） | failed | 否 |
| REPORT_FAILED | sending（按发送前） | failed | 否 |
| SEND_ACTION_ERROR | sending（按发送时） | unknown | 计入连续 unknown |
| SEND_FAILED_MARK | verify_sent | unknown | 计入连续 unknown |
| VERIFY_NOT_FOUND | verify_sent | unknown | 计入连续 unknown |
| INTERNAL_ERROR | 任意 | 按阶段：发送前 failed，发送后 unknown | 否 |

## 附录 B：在真实执行机上需优先验证的假设

1. 主窗口类名是否为 `WeWorkWindow`；登录窗口与主窗口是否为不同窗口（影响登录检测）。
2. 向输入框粘贴 `CF_HDROP` 时，所用版本是把文件作为卡片放进输入框（原型按此实现），还是弹出"发送给…"确认框；若为后者，第 7、8 步需要改为在确认框内核对与发送。
3. 正文较长时，输入框 OCR 区域能否同时看到末尾的通知编号行和文件卡片；文件卡片上的文件名截断方式。
4. 发送后消息区中文件消息的呈现（文件名是否完整、上传中状态的显示），以及核实等待时间是否足够。
5. 会话标题栏的显示格式（是否带成员数、外部标注、标签），以及长群名是否被截断。
6. tscon 切回控制台后，截图、剪贴板与按键是否正常。
