# 本地代码与工作树第一轮清理盘点

2026-12-08 后续状态：用户审阅后已授权清理，工作树结果见第六节，文档与开发基线整理见第七节。第一至第五节保留盘点当时的事实，不代表清理后的工作树数量或当前待办。

以本地 `test` 的 `68e1eeeb683e1d11254ae53a923b6a2041ee0423` 为比较基线。用户要求先审阅再处理，本轮只新增本报告与盘点证据，不删除、归档、合并、提交、重置或迁移任何现有成果。

本报告是带时间的现状记录，不新增业务规则，不替代 AGENTS.md、架构文档或模块 README。所有处置均为候选建议，执行前需要重新检查状态。

采集起始时间：`2026-12-08T12:01:50.283917+08:00`（北京时间）。扫描期间其他聊天可能继续写入，文件数量与内容并非原子快照。

| 范围 | 本轮结果 |
| --- | --- |
| 登记工作树 | 13 个，包含当前主目录 |
| 本地分支 | 36 个 |
| 当前工作区 | 68 条状态记录：50 个已跟踪修改、16 个新增源码/测试/文档、output/ 与 tmp/ 两个聚合项；暂存区为空 |
| 未跟踪产物 | Git 可见且未忽略的 output/ 与 tmp/ 文件共 20,193 个；数量在增长 |
| 主目录已跟踪文件 | 1731 个，其中 Markdown 78 个 |
| 远端比较 | 未 fetch；只使用本地缓存引用，不能据此确认远端最新状态 |

缓存 `origin/test` 为 `a021d63d10485f09e59a5a4021a93e92db69bb7f`。与固定基线比较，缓存远端独有 1 个提交、本地基线独有 4 个提交；其中远端侧提交在 `git cherry` 中为补丁等价。保留本地 test 基线，不据此执行拉取、合并或推送。

## 一 工作树处置表

“落后/额外”是固定 test 基线与工作树 HEAD 的提交历史差异，不包含未提交内容；补丁等价来自 git cherry，不代表该工作树全部文件相同。“清洁”仅指已跟踪和未忽略文件，仍须保护必要的被忽略文件并检查任务是否在运行。

| 工作树标识 | HEAD 与分支 | 落后/额外 | 未提交状态条数 | 提交内容判断 | 候选处置 |
| --- | --- | --- | ---: | --- | --- |
| 主目录 | `68e1eeeb` · `test` | 0/0 | 68 | 固定比较基线 | 保留：用户指定基线，且有其他进行中任务共用目录 |
| 37b0 | `bda2a807` · `codex/publish-customs-approved-20261126` | 24/0 | 5 | HEAD 已包含在 test 历史 | 保留并单独审查缺金额规则；不能按 HEAD 已合入就归档 |
| 48b0 | `63fb0e75` · `detached HEAD` | 255/0 | 1 | HEAD 已包含在 test 历史 | 保留 RPA 原型；先决定交付位置和用途，再考虑归档 |
| 5a92 | `0a55c702` · `codex/concise-task-history` | 9/0 | 2 | HEAD 已包含在 test 历史 | 核对来源字段修复与新版合同测试；保留差异证据后再考虑归档 |
| asset-recovery-push | `a021d63d` · `detached HEAD` | 4/1 | 0 | 1 个补丁等价，0 个非等价提交 | 优先归档候选；聊天空闲，执行前复查状态及运行任务 |
| ccc4 | `67af5f53` · `codex/customs-approved-card` | 27/1 | 0 | 1 个补丁等价，0 个非等价提交 | 优先归档候选；先核实旧聊天状态和必要本地文件 |
| cdda | `63fb0e75` · `detached HEAD` | 255/0 | 8 | HEAD 已包含在 test 历史 | 保留旧收汇原型；先确认是否需要保留设计成果 |
| d478 | `06f9502a` · `detached HEAD` | 30/1 | 0 | 0 个补丁等价，1 个非等价提交 | 保留待比对：有非补丁等价提交，不能直接删除 |
| db1c | `5ddd727e` · `codex/declaration-amplitude-gross-margin` | 8/0 | 0 | HEAD 已包含在 test 历史 | 优先归档候选；执行前核实任务状态 |
| e59c | `4f4e42a4` · `codex/settlement-overview` | 32/0 | 1 | HEAD 已包含在 test 历史 | 保留未跟踪清库 SQL 作为待核实运维文件，禁止执行 |
| ffa7 | `e3e3be22` · `codex/fix-customs-import-blank-format` | 27/0 | 0 | HEAD 已包含在 test 历史 | 优先归档候选；执行前核实任务状态 |
| invoice-upload-limit-fix | `c75be643` · `codex/fix-invoice-upload-limits` | 7/4 | 25 | 4 个补丁等价，0 个非等价提交 | 保留：合同相关未提交成果较多，与主目录部分重合 |
| hide-sales-contract-download | `98b7266a` · `codex/hide-sales-contract-download-20261126` | 26/0 | 0 | HEAD 已包含在 test 历史 | 优先归档候选；通过工作树管理处理，不递归删除 outputs/git |

归档候选共 5 个：asset-recovery-push、ccc4、db1c、ffa7、hide-sales-contract-download；其余 6 个附加工作树保留或待比对。当前目录单独保留。本轮未执行归档。

### 工作树完整路径与未提交成果

- `C:/Users/Admin/.codex/worktrees/37b0/caiwufapiaoxitonghedui`
  - 未忽略的未跟踪文件：3 个。
  - ` M backend/modules/source/README.md`
  - ` M backend/modules/source/policy/optional_field_policy.py`
  - ` M backend/tests/test_source_missing_purchase_price.py`
  - `?? .impeccable/`
  - `?? backend/tests/test_source_missing_purchase_amount.py`
  - 已忽略的本地配置/依赖目录存在项：`frontend/node_modules`。仅检查存在性，没有读取凭据。
- `C:/Users/Admin/.codex/worktrees/48b0/caiwufapiaoxitonghedui`
  - 未忽略的未跟踪文件：35 个。
  - `?? rpa-notifier/`
- `C:/Users/Admin/.codex/worktrees/5a92/caiwufapiaoxitonghedui`
  - 未忽略的未跟踪文件：0 个。
  - ` M backend/modules/source/dao/customs_declaration_dao.py`
  - ` M backend/tests/source/test_contract_references.py`
  - 已忽略的本地配置/依赖目录存在项：`node_modules`、`frontend/node_modules`。仅检查存在性，没有读取凭据。
- `C:/Users/Admin/.codex/worktrees/asset-recovery-push/caiwufapiaoxitonghedui`
  - 未忽略的未跟踪文件：0 个。
- `C:/Users/Admin/.codex/worktrees/ccc4/caiwufapiaoxitonghedui`
  - 未忽略的未跟踪文件：0 个。
  - 已忽略的本地配置/依赖目录存在项：`node_modules`、`frontend/node_modules`。仅检查存在性，没有读取凭据。
- `C:/Users/Admin/.codex/worktrees/cdda/caiwufapiaoxitonghedui`
  - 未忽略的未跟踪文件：4 个。
  - ` M app/layout.tsx`
  - ` M app/page.tsx`
  - ` M package.json`
  - ` M tests/rendered-html.test.mjs`
  - `?? app/remittance-data.ts`
  - `?? app/remittance-overview.tsx`
  - `?? app/remittance.css`
  - `?? tests/remittance-data.test.mjs`
  - 已忽略的本地配置/依赖目录存在项：`node_modules`。仅检查存在性，没有读取凭据。
- `C:/Users/Admin/.codex/worktrees/d478/caiwufapiaoxitonghedui`
  - 未忽略的未跟踪文件：0 个。
  - 已忽略的本地配置/依赖目录存在项：`node_modules`、`frontend/node_modules`。仅检查存在性，没有读取凭据。
- `C:/Users/Admin/.codex/worktrees/db1c/caiwufapiaoxitonghedui`
  - 未忽略的未跟踪文件：0 个。
  - 已忽略的本地配置/依赖目录存在项：`node_modules`、`frontend/node_modules`。仅检查存在性，没有读取凭据。
- `C:/Users/Admin/.codex/worktrees/e59c/caiwufapiaoxitonghedui`
  - 未忽略的未跟踪文件：1 个。
  - `?? docs/mysql/reset-business-data-keep-identity.sql`
  - 已忽略的本地配置/依赖目录存在项：`node_modules`、`frontend/node_modules`。仅检查存在性，没有读取凭据。
- `C:/Users/Admin/.codex/worktrees/ffa7/caiwufapiaoxitonghedui`
  - 未忽略的未跟踪文件：0 个。
  - 已忽略的本地配置/依赖目录存在项：`node_modules`、`frontend/node_modules`。仅检查存在性，没有读取凭据。
- `C:/Users/Admin/.codex/worktrees/invoice-upload-limit-fix/caiwufapiaoxitonghedui`
  - 未忽略的未跟踪文件：837 个。
  - ` M backend/app.py`
  - ` M backend/integrations/netsuite/subpo_contract.py`
  - ` M backend/modules/review/README.md`
  - ` M backend/modules/review/public.py`
  - ` M backend/modules/source/README.md`
  - ` M backend/modules/source/dao/customs_declaration_dao.py`
  - ` M backend/modules/source/mapper/contract_excel_mapper.py`
  - ` M backend/modules/source/mapper/contract_layout_mapper.py`
  - ` M backend/modules/source/policy/contract_excel_policy.py`
  - ` M backend/modules/source/service/contract_service.py`
  - ` M backend/modules/source/templates/subpo_contract.xlsx`
  - ` M backend/modules/source/templates/subpo_contract_origin.json`
  - ` M backend/modules/task/README.md`
  - ` M backend/modules/task/service/contract_context_reader.py`
  - ` M backend/tests/source/test_contract_excel.py`
  - ` M backend/tests/source/test_contract_references.py`
  - ` M backend/tests/source/test_contract_template.py`
  - ` M backend/tests/test_local_contract_excel.py`
  - `?? backend/modules/review/dao/customs_contract_dao.py`
  - `?? backend/modules/review/service/contract_reader.py`
  - `?? backend/modules/source/mapper/contract_stamp_mapper.py`
  - `?? backend/modules/source/policy/contract_line_policy.py`
  - `?? backend/tests/source/test_contract_context_sqlite.py`
  - `?? backend/tests/source/test_contract_customs_lines.py`
  - `?? tmp/`
  - 已忽略的本地配置/依赖目录存在项：`node_modules`。仅检查存在性，没有读取凭据。
- `D:/ai/feiShu/Financial-Invoice-System/caiwufapiaoxitonghedui/outputs/git/hide-sales-contract-download`
  - 未忽略的未跟踪文件：0 个。

### 关键工作树差异

- `37b0`：未提交的 optional_field_policy.py 将子采购行含税总额缺失改为允许保存未知值；同步修改原关键字段测试，另有 test_source_missing_purchase_amount.py。它属于业务规则变更，不是普通清理；须单独确认金额缺失时的审核和下游保护。`.impeccable/` 也尚未归类。
- `48b0`：35 个未跟踪文件位于 rpa-notifier/，不是空目录；不能按旧基线或目录名丢弃。
- `5a92`：来源 DAO 补 ns_account/ns_internal_id 的文件与当前主目录字节相同；旧测试仍调用 ContractContextReader.numbers，当前主目录已调整为 read，测试需对照新契约迁移。
- `cdda`：旧 app/ 原型下的收汇页面、样式、数据和测试均未提交；它不属于当前 React + Vite 正式模块，但是否保留其设计成果仍需判断。
- `d478`：06f9502a 是海关审核通过统计与筛选，git cherry 为 +。主目录已有相近能力，不能据此推断该提交完全无用；需逐项核对测试与行为是否已被替代。
- `e59c`：docs/mysql/reset-business-data-keep-identity.sql 是未跟踪运维 SQL。本轮仅记录文件名，不读取或执行其中的清库操作。
- `invoice-upload-limit-fix`：4 个独有历史提交均为补丁等价，但还有 25 条未提交记录、837 个未跟踪文件。模板、印章映射、合同策略和测试均须保留，不能因为提交等价就直接归档。
- 跨工作树只对两侧均存在的相关变动文件进行了 SHA-256 字节比对：30 项中 21 项相同、9 项不同。相同仅证明比对时点的文件字节相同，不证明整个工作树已合入。不同项见本地 evidence.json。

### 本地分支补充

36 个本地分支中，32 个其他分支的 HEAD 已在 test 历史内；codex/customs-approved-card 和 codex/fix-invoice-upload-limits 的额外提交均补丁等价；develop 仍有 1 个非补丁等价提交 1e2003e9（柠檬云授权回调）。develop 先保留并核对其后续实现。本轮不以“落后”或“已合入”直接删除分支，也未核实各远端最新内容。

### 关联聊天与并行写入

以下仅来自本次最近 50 个聊天的列表，不是完整历史枚举；空闲和未加载不等于任务已经完成。

| 聊天原名 | 列表状态 | 目录 | 本轮处理 |
| --- | --- | --- | --- |
| 整理本地项目与工作树 | active | 当前主目录 | 本次盘点 |
| 增加海关回执导入抬头筛选 | active | 当前主目录 | 有并行写入，G1 视为在研成果 |
| 查找问题原因 | idle | asset-recovery-push | 不打断、不归档聊天 |
| 子采购合同生成 | idle | invoice-upload-limit-fix | 对照 G2 保留未提交成果 |
| 查找申报幅度计算公式 | notLoaded | db1c | 归档候选执行前复查 |
| 精简流转记录 | notLoaded | 5a92 | 保留来源修复与旧测试的差异 |

## 二 未提交改动归属

归属按文件差异与调用关系推断，不能据此认定作者或历史聊天所有权。下列 66 个文件均保留；output/ 和 tmp/ 作为聚合产物在第四节单列。

| 分组 | 功能与模块 | 文件数 | 建议保存单元和验证范围 |
| --- | --- | ---: | --- |
| G0 | 混合装配与文档 | 3 | app.py、review/task README 跨功能，后续按差异块拆分，不能整文件互相覆盖 |
| G1 | review 抬头 + sync 选项 + shared UI | 38 | 0059 迁移、回执/作业 title、查询筛选与统计、SearchSelect、加载/失败/取消；含旧迁移测试的恢复 |
| G2 | source/review/task 合同海关行口径 | 15 | 海关版本/来源身份、逐行金额、Decimal 分摊、合同日期与模板；须保留金额与身份专项测试 |
| G3 | task 指定合同补存 | 5 | 固定 11 个任务/16 份合同工具、独立 Service、SQLite/MySQL 专项及运维说明；本轮不执行 |
| G4 | settlement 模型配置 | 3 | ASCII 密钥校验、启用/关闭边界与中文错误；不访问真实模型 |
| G5 | task 流转记录界面 | 2 | 滚动限高、长文字和键盘焦点；后续单独运行前端检查并预览 |

### 全部文件明细

M 表示已跟踪修改，?? 表示尚未跟踪；新增文件没有包含在 git diff 的增删统计中。

| 文件 | 状态 | 分组 | 差异规模 |
| --- | --- | --- | --- |
| [backend/app.py](../../backend/app.py) | M | G0 | +4/−2 |
| [backend/modules/review/README.md](../../backend/modules/review/README.md) | M | G0 | +12/−0 |
| [backend/modules/task/README.md](../../backend/modules/task/README.md) | M | G0 | +8/−0 |
| [backend/migrations/versions/0059_review_customs_titles.py](../../backend/migrations/versions/0059_review_customs_titles.py) | ?? | G1 | 新增文件 |
| [backend/modules/review/controller/customs_receipt_controller.py](../../backend/modules/review/controller/customs_receipt_controller.py) | M | G1 | +5/−1 |
| [backend/modules/review/dao/customs_import_job_dao.py](../../backend/modules/review/dao/customs_import_job_dao.py) | M | G1 | +3/−1 |
| [backend/modules/review/dao/customs_receipt_dao.py](../../backend/modules/review/dao/customs_receipt_dao.py) | M | G1 | +2/−0 |
| [backend/modules/review/dto/customs_receipt_dto.py](../../backend/modules/review/dto/customs_receipt_dto.py) | M | G1 | +2/−0 |
| [backend/modules/review/entity/customs_import_job.py](../../backend/modules/review/entity/customs_import_job.py) | M | G1 | +2/−0 |
| [backend/modules/review/entity/customs_receipt.py](../../backend/modules/review/entity/customs_receipt.py) | M | G1 | +3/−0 |
| [backend/modules/review/mapper/customs_receipt_mapper.py](../../backend/modules/review/mapper/customs_receipt_mapper.py) | M | G1 | +2/−0 |
| [backend/modules/review/service/customs_import_service.py](../../backend/modules/review/service/customs_import_service.py) | M | G1 | +8/−2 |
| [backend/modules/review/service/customs_receipt_service.py](../../backend/modules/review/service/customs_receipt_service.py) | M | G1 | +38/−6 |
| [backend/modules/review/vo/customs_import_vo.py](../../backend/modules/review/vo/customs_import_vo.py) | M | G1 | +11/−0 |
| [backend/modules/review/vo/customs_receipt_vo.py](../../backend/modules/review/vo/customs_receipt_vo.py) | M | G1 | +4/−0 |
| [backend/modules/sync/README.md](../../backend/modules/sync/README.md) | M | G1 | +2/−0 |
| [backend/modules/sync/service/lemon_account_service.py](../../backend/modules/sync/service/lemon_account_service.py) | M | G1 | +14/−0 |
| [backend/modules/sync/service/lemon_binding_service.py](../../backend/modules/sync/service/lemon_binding_service.py) | M | G1 | +4/−0 |
| [backend/tests/settlement/test_consignee_registry.py](../../backend/tests/settlement/test_consignee_registry.py) | M | G1 | +2/−0 |
| [backend/tests/test_customs_import_job_migration.py](../../backend/tests/test_customs_import_job_migration.py) | M | G1 | +2/−3 |
| [backend/tests/test_customs_import_jobs.py](../../backend/tests/test_customs_import_jobs.py) | M | G1 | +9/−2 |
| [backend/tests/test_customs_titles.py](../../backend/tests/test_customs_titles.py) | ?? | G1 | 新增文件 |
| [backend/tests/test_customs_titles_api.py](../../backend/tests/test_customs_titles_api.py) | ?? | G1 | 新增文件 |
| [docs/architecture/database.md](../../docs/architecture/database.md) | M | G1 | +2/−0 |
| [docs/mysql/current-data-dictionary.md](../../docs/mysql/current-data-dictionary.md) | M | G1 | +16/−0 |
| [docs/mysql/schema-map.md](../../docs/mysql/schema-map.md) | M | G1 | +5/−4 |
| [docs/ui-components.md](../../docs/ui-components.md) | M | G1 | +2/−0 |
| [frontend/src/modules/review/README.md](../../frontend/src/modules/review/README.md) | M | G1 | +2/−0 |
| [frontend/src/modules/review/components/CustomsImportDialog.tsx](../../frontend/src/modules/review/components/CustomsImportDialog.tsx) | M | G1 | +25/−4 |
| [frontend/src/modules/review/components/CustomsImportJobs.tsx](../../frontend/src/modules/review/components/CustomsImportJobs.tsx) | M | G1 | +1/−0 |
| [frontend/src/modules/review/components/CustomsReceiptRow.tsx](../../frontend/src/modules/review/components/CustomsReceiptRow.tsx) | M | G1 | +2/−1 |
| [frontend/src/modules/review/components/CustomsSearchForm.tsx](../../frontend/src/modules/review/components/CustomsSearchForm.tsx) | M | G1 | +28/−1 |
| [frontend/src/modules/review/components/customs-match.css](../../frontend/src/modules/review/components/customs-match.css) | M | G1 | +10/−0 |
| [frontend/src/modules/review/customs-api.ts](../../frontend/src/modules/review/customs-api.ts) | M | G1 | +11/−3 |
| [frontend/src/modules/review/customs-types.ts](../../frontend/src/modules/review/customs-types.ts) | M | G1 | +7/−0 |
| [frontend/src/modules/review/pages/CustomsMatchPage.tsx](../../frontend/src/modules/review/pages/CustomsMatchPage.tsx) | M | G1 | +18/−7 |
| [frontend/src/modules/review/useCustomsTitles.ts](../../frontend/src/modules/review/useCustomsTitles.ts) | ?? | G1 | 新增文件 |
| [frontend/src/shared/components/ui/SearchSelect.tsx](../../frontend/src/shared/components/ui/SearchSelect.tsx) | ?? | G1 | 新增文件 |
| [frontend/src/shared/components/ui/index.ts](../../frontend/src/shared/components/ui/index.ts) | M | G1 | +1/−0 |
| [frontend/src/shared/components/ui/search-select.css](../../frontend/src/shared/components/ui/search-select.css) | ?? | G1 | 新增文件 |
| [frontend/tests/customs-import.test.mjs](../../frontend/tests/customs-import.test.mjs) | M | G1 | +52/−1 |
| [backend/integrations/netsuite/subpo_contract.py](../../backend/integrations/netsuite/subpo_contract.py) | M | G2 | +1/−1 |
| [backend/modules/review/dao/customs_contract_dao.py](../../backend/modules/review/dao/customs_contract_dao.py) | ?? | G2 | 新增文件 |
| [backend/modules/review/public.py](../../backend/modules/review/public.py) | M | G2 | +1/−0 |
| [backend/modules/review/service/contract_reader.py](../../backend/modules/review/service/contract_reader.py) | ?? | G2 | 新增文件 |
| [backend/modules/source/README.md](../../backend/modules/source/README.md) | M | G2 | +7/−11 |
| [backend/modules/source/policy/contract_excel_policy.py](../../backend/modules/source/policy/contract_excel_policy.py) | M | G2 | +37/−107 |
| [backend/modules/source/policy/contract_line_policy.py](../../backend/modules/source/policy/contract_line_policy.py) | ?? | G2 | 新增文件 |
| [backend/modules/source/service/contract_service.py](../../backend/modules/source/service/contract_service.py) | M | G2 | +5/−5 |
| [backend/modules/task/service/contract_context_reader.py](../../backend/modules/task/service/contract_context_reader.py) | M | G2 | +11/−9 |
| [backend/tests/source/test_contract_context_sqlite.py](../../backend/tests/source/test_contract_context_sqlite.py) | ?? | G2 | 新增文件 |
| [backend/tests/source/test_contract_customs_lines.py](../../backend/tests/source/test_contract_customs_lines.py) | ?? | G2 | 新增文件 |
| [backend/tests/source/test_contract_excel.py](../../backend/tests/source/test_contract_excel.py) | M | G2 | +68/−10 |
| [backend/tests/source/test_contract_references.py](../../backend/tests/source/test_contract_references.py) | M | G2 | +16/−13 |
| [backend/tests/source/test_contract_template.py](../../backend/tests/source/test_contract_template.py) | M | G2 | +15/−6 |
| [backend/tests/test_local_contract_excel.py](../../backend/tests/test_local_contract_excel.py) | M | G2 | +31/−0 |
| [backend/modules/task/repair_contracts_20261126.py](../../backend/modules/task/repair_contracts_20261126.py) | ?? | G3 | 新增文件 |
| [backend/modules/task/service/contract_recovery_service.py](../../backend/modules/task/service/contract_recovery_service.py) | ?? | G3 | 新增文件 |
| [backend/tests/test_contract_recovery_mysql.py](../../backend/tests/test_contract_recovery_mysql.py) | ?? | G3 | 新增文件 |
| [backend/tests/test_task_contract_recovery.py](../../backend/tests/test_task_contract_recovery.py) | ?? | G3 | 新增文件 |
| [docs/contract-recovery-20261126.md](../../docs/contract-recovery-20261126.md) | ?? | G3 | 新增文件 |
| [backend/core/config.py](../../backend/core/config.py) | M | G4 | +5/−0 |
| [backend/modules/settlement/README.md](../../backend/modules/settlement/README.md) | M | G4 | +1/−0 |
| [backend/tests/settlement/test_settlement_bill_model.py](../../backend/tests/settlement/test_settlement_bill_model.py) | M | G4 | +28/−0 |
| [frontend/src/modules/task/components/TaskHistory.tsx](../../frontend/src/modules/task/components/TaskHistory.tsx) | M | G5 | +6/−1 |
| [frontend/src/modules/task/pages/task-detail.css](../../frontend/src/modules/task/pages/task-detail.css) | M | G5 | +9/−1 |

G1 的 0059 是新增迁移文件，是否已在某个业务环境执行未核实。它和当前实体、DTO、DAO、Service、界面及数据字典应成组保留；不能因尚未跟踪就删除或修改已执行环境的迁移历史。G2 中的 review/public.py 是合同门面；review README 还混有应收看板只读门面的补充说明，后续保存时需逐块归属。

## 三 文档冲突与断言盘点

P1 表示会直接误导开发或业务边界，应先统一；P2 表示导航、索引、历史与现状混杂。以下为静态证据，不表示生产部署和真实联调已验收。

| 编号 | 优先级 | 冲突或混淆 | 位置与对照证据 | 下一轮建议 |
| --- | --- | --- | --- | --- |
| D01 | P1 | AGENTS 仍按第 4 步过渡期安排旧模块，架构却已记录 4e 完成 | [AGENTS.md](../../AGENTS.md) 第 17 行；[docs/architecture/README.md](../../docs/architecture/README.md) 第 7、204 行；当前后端无旧 business/reconciliation/audit 模块 | 将稳定约束与已完成迁移记录分开，移走过期时态 |
| D02 | P1 | 架构允许一单多票，当前整单规则禁止 | [docs/architecture/README.md](../../docs/architecture/README.md) 第 19 行及主流程；[docs/matching-whole-order-rules.md](../../docs/matching-whole-order-rules.md) 第 10、63 行；[backend/modules/matching/README.md](../../backend/modules/matching/README.md) 第 39 行标题附近 | 当前规则统一到 matching 模块，架构只引用；历史分配边界继续保留 |
| D03 | P1 | 架构仍称单管理员且角色暂不设计，identity 已有飞书、角色及页面权限 | [docs/architecture/README.md](../../docs/architecture/README.md) 第 20 行；[README.md](../../README.md) 第 24 行；[backend/modules/identity/README.md](../../backend/modules/identity/README.md) 第 5、7 行 | 描述当前身份和页面权限，并区分尚未细分的业务操作权限 |
| D04 | P1 | 根 README 和索引仍称 NS 定时计划未接入，当前代码已有计划与持久批次 | [README.md](../../README.md) 第 25 行；[docs/README.md](../../docs/README.md) 第 3、5 行；[backend/modules/sync/README.md](../../backend/modules/sync/README.md) 第 15–35 行；[backend/app.py](../../backend/app.py) 第 611–614 行 | 改为“代码已接入，启用和目标环境验收分别核实”，不声称生产已运行 |
| D05 | P1 | 根 README 称尚无 NS 写入能力，专用 writeback 已有执行入口 | [README.md](../../README.md) 第 35 行；[docs/ns-writeback-prepare.md](../../docs/ns-writeback-prepare.md) 第 3–5 行；[backend/modules/writeback/controller/task_controller.py](../../backend/modules/writeback/controller/task_controller.py) 第 36–43 行 | 区分旧执行器归档与新专用实现；保留写入开关、目标锁、审计和未知结果保护 |
| D06 | P2 | 功能模块和文档导航遗漏 settlement/writeback | [AGENTS.md](../../AGENTS.md) 功能归属；[docs/architecture/README.md](../../docs/architecture/README.md) 模块表；[docs/README.md](../../docs/README.md) 业务模块表；实际存在前后端 settlement/writeback 模块 | 补全模块职责与只读依赖入口，不另建第二份架构 |
| D07 | P1 | 数据库索引写“当前 26 张、422 字段”，当前生成图写 79 张实体表、59 个迁移 | [docs/README.md](../../docs/README.md) 第 18 行；[docs/mysql/schema-map.md](../../docs/mysql/schema-map.md) 第 7 行；[backend/tests/test_schema_map.py](../../backend/tests/test_schema_map.py) 第 54、60 行 | 基线 24/26 张标明历史；当前计数由生成图负责，运行既有生成一致性检查 |
| D08 | P2 | 索引仍写双库边界，目录文档正文已明确统一业务 MySQL | [docs/README.md](../../docs/README.md) 第 21 行；[docs/project-structure.md](../../docs/project-structure.md) 第 21 行 | 修改索引摘要，历史双库方案留在 history |
| D09 | P2 | 索引仍称免费版商品明细待调研，根 README 已称专业/免费版均接入 | [docs/README.md](../../docs/README.md) 免费版方案条目；[README.md](../../README.md) 第 32 行；sync 模块说明 | 核对免费版适配及测试后统一文字，区分代码接入与真实账套验收 |
| D10 | P2 | 忽略清单日期久远，tmp/output 未覆盖；outputs 内又有工作树、备份和被引用资料 | [docs/ignored-files.md](../../docs/ignored-files.md)；[.gitignore](../../.gitignore)；[docs/README.md](../../docs/README.md) 引用 outputs/pl-lookup-example 的部署说明 | 按目录用途更新忽略与保留规则，不能统一删除 outputs |
| D11 | P1 待核实 | 当前 G2 合同改按真实海关行，matching 文档仍描述 NS 合同行按品名单位合并 | [backend/modules/source/README.md](../../backend/modules/source/README.md) 第 9 行；[backend/modules/matching/README.md](../../backend/modules/matching/README.md) 第 24–28 行；[docs/matching-whole-order-rules.md](../../docs/matching-whole-order-rules.md) 第 3.1 节 | 这是在研改动与现行规则的衔接问题，先核对匹配行为与样例，不能仅改文档声称兼容 |

### 断言与兼容入口

| 对象 | 已查证事实 | 处置建议 |
| --- | --- | --- |
| 旧逐行匹配接口 | [docs/matching-whole-order-rules.md](../../docs/matching-whole-order-rules.md) 第 90 行明示保留原因；[backend/modules/matching/controller/matching_controller.py](../../backend/modules/matching/controller/matching_controller.py) 仍登记 candidates/query、allocations、replace；[backend/tests/test_ledger_http.py](../../backend/tests/test_ledger_http.py) 仍调用旧分配入口 | 仅列后续退役候选；先核实外部调用方和规则保护、迁移测试，不删除整个 controller 或通用分配状态服务 |
| 旧合同 reader 测试 | 5a92 的未提交测试调用 numbers；当前 G2 改为 read，并绑定当前海关审核版本 | 按契约迁移测试，不能直接把旧测试覆盖回当前目录 |
| 文案与 HTML 断言 | [frontend/tests/customs-import.test.mjs](../../frontend/tests/customs-import.test.mjs) 对未完成/失败不得显示成功等有业务含义的断言；task-followup 有顺序和展示断言 | 保留真实结果、可访问性和操作含义保护；仅在需求变化后修订绑定旧措辞的断言 |
| 架构与生成一致性断言 | [backend/tests/test_architecture.py](../../backend/tests/test_architecture.py) 检查私有模块导入与循环；[backend/tests/test_schema_map.py](../../backend/tests/test_schema_map.py) 检查字典完整性与生成图 | 保留；注释中的旧模块时态可整理，但不能放宽检查掩盖问题 |
| 37b0 的缺金额断言调整 | 未提交变更从原关键字段参数中去掉 amount，并新增缺金额专项文件 | 单独业务审查后决定是否接收；不作为机械删除过时断言处理 |

本轮没有证明任何现行业务测试整体无用，因此没有将其列入可直接删除清单。

## 四 可删除候选项与保留边界

以下均未删除。“可再生候选”仍要求停止相关进程并在审阅后逐项处理；“待核实”不能按目录名批量删除。容量为文件逻辑字节合计，不等于最终可释放磁盘空间。

| 路径 | 文件数与逻辑容量 | 分类与依据 | 删除前条件 |
| --- | --- | --- | --- |
| `tmp/` | 119,721 / 8.297 GiB | 待核实：包含测试库、代码发布副本、依赖和合同预览；不是纯日志 | 按子目录提取独有代码、必要样本与验收证据，检查运行任务后逐项处理 |
| `output/` | 1 / 0.000 GiB | 保留：有 1 份业务合同 PDF，不是编译产物 | 核实原件、交付用途和独立备份，先统一目录命名 |
| `dist/` | 90 / 0.004 GiB | 可再生候选：旧根目录产物；正式构建路径是 frontend/dist，core/config.py 与 Dockerfile 均指向后者 | 核实没有手工启动的旧服务依赖根 dist |
| `frontend/dist/` | 85 / 0.001 GiB | 可再生候选，但属于当前正式页面产物 | 停用正在托管的服务，保留重建能力；不作为首批清理重点 |
| `.pytest_cache/` | 未知（无法读取） | 可再生缓存，目录读取被拒绝，大小未知 | 停止测试，取得读取权限后核实范围 |
| `.ruff_cache/` | 3 / 0.000 GiB | 可再生代码检查缓存 | 确认无检查进程正在使用 |
| `backend/.pytest_cache/` | 未知（无法读取） | 可再生缓存，目录读取被拒绝，大小未知 | 停止测试，取得读取权限后核实范围 |
| `backend/.ruff_cache/` | 27 / 0.000 GiB | 可再生代码检查缓存 | 确认无检查进程正在使用 |
| `backend/.tmp/` | 21,704 / 5.444 GiB，部分统计 | 待核实：隔离测试与代码副本；2 个子目录读取被拒绝，统计为已读部分 | 核实未读目录、未归档代码及必要证据后逐项处理 |
| `backend/work/` | 13 / 0.000 GiB | 可再生候选：当前可读部分是 pytest-cache-lemon* 缓存 | 确认缓存用途、无活动测试，按已核实子目录处理 |
| `work/` | 756 / 0.068 GiB | 待核实：测试与采购预览混合，已由 Git 忽略 | 预览和本地证据先归类；不要按日期直接删除 |

tmp 与 backend/.tmp 的已读文件合计至少约 13.740 GiB。Git 未忽略文件计数约 2 万，而目录实际含更多已忽略依赖、缓存和副本，两者不是同一统计口径。

### 优先逐项核实的大目录

| 父目录 | 子目录 | 已读文件数 | 逻辑容量 |
| --- | --- | ---: | --- |
| `tmp` | `update-test-20261204` | 8,476 | 1.768 GiB |
| `tmp` | `pytest-contract-release-20261207` | 1,648 | 1.177 GiB |
| `tmp` | `price-full-api-unrestricted-20261119` | 1,170 | 0.881 GiB |
| `tmp` | `whole-order-regression-65a11cd9b6484f10b73d82f8c29793ff` | 858 | 0.473 GiB |
| `tmp` | `publish-approved-66fe613a70304a3aac2aba926d1d6f4a` | 20,190 | 0.285 GiB |
| `backend/.tmp` | `task-query-performance-20261126` | 1,783 | 1.215 GiB |
| `backend/.tmp` | `dual-full-shards` | 1,130 | 0.783 GiB |
| `backend/.tmp` | `all-permissions-20261112` | 1,006 | 0.637 GiB |
| `backend/.tmp` | `notification-full-shard-1-20261126` | 414 | 0.303 GiB |
| `backend/.tmp` | `notification-full-shard-3-20261126` | 396 | 0.273 GiB |

tmp、backend/.tmp、work、backend/work 的可读遍历范围未发现 .git 文件或目录，但这不能证明内部代码副本没有独有成果，也不覆盖读取失败的目录。

### 明确保留或只列退役候选

| 对象 | 保留原因与退出条件 |
| --- | --- |
| `.env*`、secrets/、data/ | 本地配置、私钥和持久业务数据，未读取凭据；不是缓存 |
| outputs/db-backups/、outputs/ns-writeback-audit-20261027/ | 目录用途涉及备份与审计，只列存在性；不得随输出目录统一删除 |
| outputs/pl-lookup-example/ | docs/README.md 仍链接部署说明，必须先迁移有效资料并修复引用 |
| outputs/git/hide-sales-contract-download/ | 已登记工作树，必须按工作树流程处理 |
| SuiteScripts/、tests/ns-pl-lookup.test.mjs | ignored-files.md 明确记录本地 NS 共用脚本和专项测试依赖；忽略不等于无用 |
| node_modules/、frontend/node_modules/、.venv/ | 依赖可重建，但当前开发/检查需要；不列第一批删除目标 |
| backend/migrations/ | 已执行历史不可重写或删除；0059 与在研抬头功能成组保留 |
| docs/history/ | 历史记录有用途，解决方式是标注替代关系和默认阅读范围，不批量销毁 |
| task 合同补存脚本、Service、文档和测试 | 有明确 CLI、README、测试引用；确认修复完成、无需再次运维并保存证据后，才讨论整组退役 |
| 旧匹配逐行接口和配套测试 | 仍有注册和调用；退出条件见第三节，未满足前不删 |
| rpa-notifier/、旧收汇原型、e59c 运维 SQL | 尚未提交的独立成果；需决定保留与归档用途，不直接恢复到正式业务目录 |

本轮没有确认可直接删除的正式业务源码。未执行清库 SQL、合同补存、NS 回写、数据库迁移、任何真实外部业务调用或依赖安装。

## 五 后续处理顺序与本轮验证

后续顺序：先保护六个脏的附加工作树和当前 66 个文件；核实五个归档候选的任务状态及本地保留项；按 G0–G5 保存或整合成果；统一 D01–D11 文档口径；最后逐目录处理可再生产物。每一步处理前重新盘点，用户审阅本报告后再决定执行范围。

本轮执行：全部 13 个工作树的只读状态检查、固定 test 提交祖先关系和补丁等价比对、36 个分支差异、文件 diff/引用检查、30 项跨树字节比对、指定产物目录的文件数和逻辑容量统计。没有运行 build/lint/业务测试，因为没有修改业务实现；不将静态盘点表述为功能、并发、页面或生产验收通过。

采集限制：两处 pytest 缓存和 backend/.tmp 的两个子目录读取被拒绝；目录占用未做全盘统计，未核实操作系统进程占用；最近聊天列表不是完整历史；未核实远端最新提交、业务数据库迁移状态、生产 NS/共享盘状态；未对全仓每个函数和断言进行逐项审查。

报告写入后核验：本地 test 提交未变化，原有状态条目未被移除，仅新增本报告的未跟踪条目。与初始文件摘要比较，backend/tests/test_customs_titles_api.py 在并行开发期间发生变化；本次盘点未修改或覆盖该文件。报告链接按本地实际路径逐项核实，详情见 verification.json。

本地原始证据（位于已忽略目录，不包含凭据正文）：

- [Git 与目录盘点快照](../../outputs/cleanup-inventory-20261208/inventory.json)。
- [跨树文件与临时目录补充证据](../../outputs/cleanup-inventory-20261208/evidence.json)。
- [报告链接与文件变化核验](../../outputs/cleanup-inventory-20261208/verification.json)。
- [只读采集脚本](../../outputs/cleanup-inventory-20261208/collect_inventory.py)、[补充采集脚本](../../outputs/cleanup-inventory-20261208/enrich_inventory.py)、[报告生成脚本](../../outputs/cleanup-inventory-20261208/build_report.py)。

## 六 用户确认后的清理结果

用户确认：以当前本地 test 为基线，其他工作树中尚未进入 test 的成果，除企微 RPA 外均可清理。随后另行明确授权删除 32 个旧 codex/ 本地分支，并保存、退出占用旧表格的 WPS 后完成残留清理。

| 对象 | 清理前 | 清理后 |
| --- | --- | --- |
| 登记工作树 | 13 个 | 2 个：当前主目录 test 与 48b0 企微 RPA |
| 其他工作树目录 | 11 个 | 已全部移除，包括 WPS 占用解除后的 3 个残留目录 |
| 本地分支 | 36 个 | 4 个：test、main、develop、payment |
| 旧 codex/ 分支 | 32 个 | 逐 SHA、祖先或补丁等价核验后删除；没有修改远端分支 |
| 主目录原有业务源码与未提交成果 | 保留 | 本次没有修改、合并、暂存或提交 |
| 企微 RPA | 48b0 下的原有成果 | 保留原工作树，67 个受保护文件摘要一致 |
| 根 dist、根及 backend 的 Ruff 缓存 | 旧构建与可再生缓存 | 已清理；frontend/dist、当前前端依赖与 Python 环境保留 |
| tmp、output | 未忽略，搜索噪声较多 | 增加根目录忽略规则，内容继续保留；没有批量删除测试库或合同 PDF |

工作树由其他聊天持有，应用归档工具无法在本聊天接管，因此使用 Git 原生移除，并在移除前验证恢复 ZIP、保存提交引用。部分旧目录存在指向主项目或运行时依赖的 Junction，只解除旧目录内的链接，未删除链接目标。WPS 占用的表格没有被强行关闭，待用户确认退出后再删除残留。

### 恢复资料

- [工作树与原分支位置清单](../../outputs/cleanup-inventory-20261208/recovery/manifest.json)：11 个工作树的原路径、HEAD、恢复 ZIP 与 SHA-256，以及原有 36 个分支位置。
- 每个工作树的 ZIP 包含已跟踪变更文件、非忽略未跟踪文件、二进制补丁和 metadata.json。它不是整仓副本，不包含被忽略的依赖、输出和缓存。
- 工作树原提交另存于 `refs/archive/local-cleanup-20261208/<工作树标识>`。主项目未提交改动没有放入这些恢复包，也没有被重置。
- [分支清理记录](../../outputs/cleanup-inventory-20261208/branch-removal.json)、[表格占用解除后的残留清理结果](../../outputs/cleanup-inventory-20261208/residual-removal.json)、[最终保护校验](../../outputs/cleanup-inventory-20261208/cleanup-verification.json)。

恢复包及证据放在已忽略的 outputs/cleanup-inventory-20261208 下，不作为当前代码或业务规则参与默认开发搜索。需要恢复时先读取 manifest 和对应 ZIP 的 metadata.json，按记录的提交重建工作树，再恢复其中的文件；不要同时重复应用补丁和同一份文件覆盖。

### 验证范围

核对 test 分支和 HEAD 未变；逐文件核对主目录清理前保存的摘要，只有本次预期修改的 .gitignore、docs/ignored-files.md 与本报告发生变化；企微 RPA 的 67 个文件摘要一致，主项目前端依赖入口仍存在。验证全部 11 个旧工作树路径均不存在，Git 仅登记两个保留工作树，本地分支仅剩四个。

本次只调整忽略规则、文档及本地 Git/文件产物，执行文档链接检查、差异空白检查和摘要验证，没有运行业务构建或测试，没有执行数据库迁移、清库、NS 回写或共享盘操作。第一轮列出的文档规则冲突及旧业务接口没有在本次工作树清理中实施修改。

## 七 文档统一与开发基线保存

用户随后要求统一有效文档与 AI 指令，并连续完成目标。此阶段接续第六节，不将第一轮“只盘点、未提交、未测试”的状态当作当前结论。

### 有效入口与历史替代

- [协作规范](../../AGENTS.md) 规定执行流程、搜索范围与冲突处理；[文档索引](../README.md) 汇总当前模块入口；[架构](../architecture/README.md) 规定模块边界，业务规则由各模块 README 维护。
- 旧双实现过渡方案移到[迁移历史](architecture-v2-transition.md)，旧逐行匹配说明移到[匹配历史](matching-line-allocation.md)，均标记现行规则与退出条件。没有批量删除历史资料、兼容接口或仍有用途的测试。
- 原“writeback 已移出主线”“旧模块仍并行”“新表全部测试数据可重建”等规则，已按当前专用回写、已完成模块切换和现有业务台账保护边界修正。
- 默认不把 outputs、临时目录、恢复引用和其他工作树当作正式实现；需要追溯时按明确入口读取。未声称文档整理能代替业务确认或保证意图识别永不出错。

### 已保存的本地成果

| 提交 | 内容 |
| --- | --- |
| `176eba96` | 文档有效范围、历史替代与本地清理入口 |
| `b6d53dcf` | 保存既有提单识别密钥校验与规则降级成果 |
| `cc3981af` | 统一项目虚拟环境下的数据库升级提示 |
| `ef55ef27` | 保存既有海关行合同与定向补存成果；修复 PDF/XLSX 格式归档，解除 task 与 matching 的模块循环，增加模块级依赖检查 |
| `cf2c15da` | 保存流转记录独立滚动与键盘访问成果 |
| `f4d1216b` | 固定 LF 检出约定，消除 Windows 与现有格式工具的换行差异 |
| `26099fdb`、`d0d977c9` | 回退检查区分空账套目录与已有数据证据，保留精确表集合和已有抬头禁止删除的验证；并行任务的 TABLES 新增项仍未混入提交 |

格式化后核对 Git 内容差异：大多数前端和脚本变化仅是工作区换行，刷新索引后无需生成大批格式提交；行为修改单独保存，没有放宽 lint、格式或测试规则。提交均在本地 test，不推送、不合并远端。

### 验证与保留边界

- 第一遍后端全集：2448 通过、245 跳过；后续修正后，从 `f4d1216b` 提交生成无凭据的隔离源码快照复验合同、任务、模块依赖及迁移：169 通过、8 跳过。跳过项需要另配 MySQL，不能当作通过。
- 最后的两处回退断言修正同步到上述隔离快照，再验证 0059 基线兼容性：22 通过、7 跳过，见[基线兼容复验](../../outputs/baseline-20261208/saved-final.log)。
- 独立 MySQL 8.4.9 专项：合同补存与网页/第二执行者互斥、事务失败后缓存恢复、人工保存与双消费者只下载一次，共 3 项通过。实例为本轮临时创建，已正常关闭并清除数据目录及临时凭据；未连接业务 MySQL。
- 流转记录仅做合成数据组件验收：桌面与 390 像素小屏无横向溢出，非空列表可聚焦并键盘滚动，空状态不增加焦点。没有将组件预览表述为整站或生产验收。
- 文档本地链接与锚点、Git 差异、两工作树/四分支及 RPA 的 67 个文件摘要均再次核对；详细证据见 [基线核验](../../outputs/baseline-20261208/verification.json)、[隔离代码测试](../../outputs/baseline-20261208/saved-code.log)、[MySQL 专项](../../outputs/baseline-20261208/mysql-tests.log)。
- 统一 check 的 lint、后端 Ruff、类型、架构、格式与构建阶段通过；启动脚本 37、前端 303、NS 脚本 42 项均通过。后端第二遍为 2449 通过、245 跳过、3 失败：执行期间新增 `0060` 导致已加载的旧表清单/实体快照与磁盘迁移/生成文档不一致，并暴露目录回退预期未同步。随后核对两处空表回退预期，保留非空目录拒绝删除和精确表集合断言；重新加载当前代码，受影响的四个测试文件全部复验通过，36 通过、10 跳过。原始 check 退出非零，不将其写成一次性全绿；结果见 [check 日志](../../outputs/baseline-20261208/final-check.log)、[失败项复验](../../outputs/baseline-20261208/final-regressions.log)。
- 11 份旧工作树 ZIP 的 SHA-256 与恢复引用再次验证完整，见[恢复资料核验](../../outputs/baseline-20261208/recovery-verification.json)。

此阶段另一个聊天开始新增同步账套目录及 `0060` 迁移，并修改相关模块、数据库说明和回执抬头页面。这些功能变化没有混入上述提交或被重置；本轮仅补齐空表回退测试。工作区有并行未提交改动不等于清理遗漏。旧工作树和分支的恢复资料仍按第六节保留。

合同生成已按实际海关行组织，matching 仍按 NS 子采购品名/单位分组，整体业务衔接仍需独立确认；本轮没有擅自更改匹配金额或分组规则。未执行真实 NS 回写、合同批量补存、共享盘写入、生产数据库升级或部署。
