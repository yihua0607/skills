---
name: quotation-generator
description: >
  根据 aiCode 新建报价单，或基于既有 quotation.json 修改并重建报价单。
  支持 config/entities.json 中配置的签约主体和报价币种。
---

# 山海图报价单生成器

查询服务信息 → 整理结构化数据 → 生成并验证 `.docx`。签约主体、币种、税金、总计、页眉、银行与签名必须一致。

## 底线规则

- **汇率不进客户单**。汇率仅存查询文件和 `_meta`。需要展示原价时写入对应服务 `note`。即使用户要求在备注标汇率，也只列目标币种和原报价，在交付回复中说明规范、汇率和取数日。顶层 `notes` 禁用「汇率、折算、原币种、兑换」。
- **不改生成脚本**：执行报价任务不得修改 build/validate/verify/fetch；业务问题改数据或向用户确认。
- **付款方式只提醒**：脚本只 warning 明显异常，不替用户决定付款条件。
- **重复 aiCode** 默认去重，交付时说明按一件计，可按要求增加数量或独立行。用户随后指定替换重复项时直接追加新服务，顺延 `line_id`，重算并告知新总额。
- **中文报价单字体**：全部使用仿宋（FangSong），含费用条款、表格、页码和签字栏。首页主标题两段均为 20 磅蓝色加粗，居中保留蓝色底线。其余字号沿用生成脚本原值，章节标题 14 磅，信息栏、表格正文和价格 10 磅，备注、费用条款、流程、资料和银行信息 11 磅。费用小标题使用阿拉伯数字、黑色加粗。保留生成脚本的字体和字号，不再执行统一改字体或改字号的后处理。
- **合同号** 可留空。`quote_meta.contract_no` 中英文字母转大写，保留数字、斜杠、连字符等；Word 文本运行设置 `w:caps`，使后续手输字母也显示为大写。

## 签约主体

`config/entities.json` 是主体、别名、模板、税率、币种、银行和页眉的唯一配置源。顶层为主体 key 和 `_meta`，直接按 key 读取。配置维护见[维护说明](docs/maintenance.md)。

银行账户按主体与报价币种匹配。分币种账户写入 `bank_lines_by_currency`，共用银行信息块须在 `bank_lines_currencies` 明列适用币种。银行登记户名与签名不同时，用 `bank_holder_by_currency` 限定对应币种。缺失、冲突或成稿与配置不一致时停止交付，不自动回退。变更配置后运行银行专项测试。

[主体摘要](docs/entities-summary.md)和[银行对照](docs/entity-bank-info.md)供人工查阅。执行时以配置、解析器及脚本校验为准。

用户说法一律交给解析器，不凭记忆映射：

```bash
python3 scripts/resolve_entity.py '请用德音人力报价'
```

- `matched` 使用返回的 `entity`。`ambiguous` 必须确认，`no_match` 除下列明确情形外也要确认。禁止按国家、城市猜测主体。

- 「印尼/印度尼西亚」和「上海公司」是高风险歧义称呼；候选主体以解析器和自动生成摘要为准。
- 「新上海公司信头」或未匹配的「新上海 / 新企业」用 `shanghai_new`（上海山海图新企业咨询有限公司），区别于 `shanghai`（北京山海图科技有限公司上海分公司）。交付时说明主体。
- 仅写法不同且服务与币种唯一指向同一主体时，可直接使用并说明信头。例如 SHANHAIMAP / SHM 配合 ID 编码和 IDR，使用 `jakarta`。多个候选或服务跨主体仍须确认。

## 多项报价仅合并费用与资料，服务内容备注保持详细

两项及以上默认采用方案一「通用说明＋特殊条款」，不用费用表格。使用黑色加粗的「1、费用包含」「2、费用不含」「3、各项服务的特殊费用」。按服务名称说明条件和例外，合并共用资料。详见[费用与资料合并规则](references/fee-consolidation.md)。单项沿用简短格式。

不写“各项价格均为所列数量的合计金额，PPN 在汇总栏单列。”没有其他备注时隐藏报价表下方的备注标题。保留有实质内容的备注、税额和总计。

## 页眉、模板与银行

- 所有主体只使用 `entities.json` 配置的图片页眉，不允许文字页眉回退。
- 银行账户必须按报价币种选择；SWIFT 以 `swift_policy` 为准。
- 更换页眉、修改模板或排查版式时，读取 [references/header-layout.md](references/header-layout.md)，并运行其中列出的测试。
- 图片内容类型缺失时按[分页与版式检查](references/layout-and-pagination.md)补齐声明并复查。

## 场景与工作目录

- **Hermes** 只认本会话 `$HERMES_SESSION_USER_ID`。先执行 `python3 /opt/data/scripts/quotation_workspace.py out --kind quotation --quote-date <YYYY-MM-DD> --json`，仅 `ok: true` 时以返回的 `dir` 为 `QUOTATION_DIR`。不得用显示名、频道、别名或上轮路径代替身份。误写他人目录时不删改原件，在本会话目录重出，交付时说明并按项目根 .hermes 规则 5b 报管理员。
- 本地 Codex 使用当前任务下的独立报价目录。仅处理当前用户本单的数据，禁止跨用户检索。用户明确提供的历史资料只能作为指定资料，不能代替本次接口查询。
- `QUOTATION_DIR` = `<用户工作目录>/quotation/<报价日期 YYYY-MM>/`
- `WORKDIR` = `QUOTATION_DIR/quotation-<YYYYMMDD>-<客户简称>/`
- 命令传绝对路径，`WD`、`OUT` 赋值加引号，文件名不带空格。过程文件放 `WORKDIR`，成稿核对所属月目录。误写到技能根目录的本次产物须删除并按正确路径重出。

- 企业微信附件未送达时，在月目录复制一份短文件名版本（短横线连接，去掉空格、@ 和过长客户全名），用 `MEDIA:<路径>` 指向新文件重发并说明文件名。再次追问时直接发送改名版。

| 场景 | 条件 | 路径 |
|------|------|------|
| 新建 | 用户提供 aiCode，工作区无 `quotation.json` | fetch → organize → validate → build → verify |
| 修改 | 用户未提供 aiCode | 定位旧单 → 保留手改 → 修改数据 → validate → build → verify |
| 追加 | 用户提供 aiCode 且已有 `quotation.json` | 定位旧单 → 保留手改 → fetch 新服务 → 合并 → validate → build → verify |
| 换主体 | 服务和金额不变 | 复制为 `quotation_<主体>.json` → 更新 `_meta.applicable_entity`、税费及付款条件 → 按新 `--entity` 生成并验证 |

换主体时保留服务、数量、`price`，按新配置更新页眉、账户、税率和扣减项。STC 设 `withholding_tax: true`，SLF 仍为 11% VAT。付款条件同步调整（德音/签证办理前 100%，SHM 印尼收票后 5 个工作日内 100%，西安 70%＋30%）。勿让组装脚本的旧常量覆盖新数据。另存带主体名的版本，保留旧稿并说明差异。客户同时变化时文件名加客户简称，明确上一版作废。

修改/追加时，在用户工作目录下查找 `quotation.json` 和同目录 `.docx`，列出候选让用户确认。找不到就要求路径，不从 sample 猜测。旧单保留细节见 [references/edit-existing-quotation.md](references/edit-existing-quotation.md)。

**补充订单**沿用报价格式，只计新增项目。先读[补充订单](references/supplementary-order.md)，核对原合同、嵌入表格、签字页、期间、付款和除外条款。

- **重发完整清单**：以最新清单重新建单，不沿用旧 JSON 改行集。另建 `quotation-<日期>-<客户简称>-<N>项`，文件名带项数，旧版保留。交付时标明对外版本，逐行列明增减项、编码及价格变化，询问其余版本保留或作废。

- **单项后追加少量编码**：默认合并为新单，保留原文件。新文件名列服务、主体、币种、日期，说明项目数和可拆单。重复编码按去重规则处理。粘贴失败时提示分段发送或截图，继续处理已有信息。

- **原行集重出**：保留指定的客户简称和服务名，文件名加 v2、v3 等版本后缀，删除月目录里上一版同内容的 DOCX/PDF，不要同名覆盖。

- **编号**：删除文件名后缀数字时保留服务前缀。build 自动拼接 `code-name`，`name` 不重复写编码。

- **只收到客户或付款等信息**：记下已有字段，简短索取服务名和 19 位 aiCode；收到后沿用已知信息，不猜服务、不重复询问。

- **调序**：重排完整服务对象及 `line_id`（1..N），同步标题、先后关系备注和文件名。金额、税和付款不变，交付时说明总额未变。

- **印尼语版**：先完成中文稿验证，再按[印尼语版说明](references/indonesian-version.md)逐段映射翻译、调整列宽、检查残留中文，不重新建单。

## 查询服务（新建/追加）

```bash
python3 scripts/fetch_services.py --workdir "$WORKDIR" '一般纳税人资格办理-2072286656513949697' > "$WORKDIR/queried_services.json"
```

新建报价须实时查询。查询结果仅供当前用户本单在 24 小时内使用，时间以脚本记录的 fetched_at 为准。不得通过复制、改时间、改成功标记、按服务编码或价格匹配历史资料来补齐查询。旧格式仅兼容核对本单已有文件，不能用于自动续查。

stdout 必须原样存为 `queried_services.json`（不得混入 stderr），它是服务内容、原币种和汇率的权威来源。

编码必须为 `服务名-19位数字编码`，缺服务名时请用户补充。多个编码可分参数或用英文逗号分隔。同名服务换码时，以本次编码为准，先比较价格、数量单位、`days` 和内容要点。保留旧稿，新文件名带规格后缀，交付时列出差异。

API 顶层失败、任一服务失败、空结果或详情不足时停止出单，展示原始错误。面议不属于查询失败，按下方服务价格规则处理。用户明确免费时 `price` 写 0，价格列显示 0，全免费时汇总为 0。行 `note` 写明用户确认免费，交付时说明。

编码失效时列出失败项和接口原话，请用户补充有效编码。保留本单已成功的记录，用 --resume 续查，传入更新后的完整清单。未获用户明确指示不得删去失败项出单。禁止扫描其他用户或历史目录。详见[失败与续查、分享链接及标准错误排查](references/fetch-errors.md)。

## 主体、币种与税金

未指定主体时按原币种匹配 `currency`，唯一候选直接用，IDR 默认 `jakarta`。多候选、多原币种、追加旧单或意图不清时先确认。确认未回复时按原规则使用服务本币、所给编码规格，客户名和合同号留空，交付时逐行列出可调整项。人民币或美元付款不限定中国主体。

报价限主体本币、CNY（RMB）和 USD，以 `allowed_currencies` 为准。`jakarta / sci / deyin / slf / stc` 均支持 IDR、RMB、USD。德音人民币使用 BNI 外币账户，丝路财税与 IDR 共用 BCA。新增主体或币种须由刘旭改配置，出单时不得自行修改。

税金以所选主体配置为准：`vat_rate` 和 `tax_label` 控制加税项；存在 `withholding_tax_rate` 时按该税率扣减；`withholding_tax_required: true` 表示固定扣减，否则必须先询问用户。启用扣减时顶层写 `withholding_tax: true`。

- 扣减额 = `(小计 − 优惠) × 税率`；总计 = `小计 − 优惠 + VAT/SST − 扣减额`。
- 主体未配 `withholding_tax_rate` 而用户要求扣 2% 时，沿用原成稿插行流程。在增值税后、含税总计前补预扣税，按小计 + VAT − 扣减更新总计，并将 JSON 顶层 `withholding_tax` 置 `true`，重跑 verify。

印尼主体（jakarta、sci、deyin、slf、stc）税行用「PPN 11%」，不随报价币种变化。原稿为「增值税 11%」时，在 DOCX 内找到税行标签所在段落，用该段首个 `w:t` 写标签，清空该标签其余文本，复查无「增值税」残留、金额未变且右对齐。中国主体沿用「增值税 6% / 1%」。

## 汇率与价格

换币种必须使用 `scripts/convert_currency.py`，禁止心算；汇率只能来自 `queried_services.json`、既有留档或用户明确提供。外币 → 外币没有直接汇率时向用户索取，**不得估算**。命令、汇率方向、取整和异常处理见 [references/currency-conversion.md](references/currency-conversion.md)。

汇率按服务行返回。CN 编码且 `rateToCny == 1.0` 时按人民币定价，勿直接套用异常的服务币种字段。人民币转印尼盾用同批 IDR 行汇率计算 `price × rate` 并取整，行 `note` 写明原人民币报价。

多种源币种用 `convert_currency.py --query-result … --to RMB --json-only` 逐行换算，同币种保留原价。`_meta.source_currency` 写 `MULTI`，`exchange_rates` 按币种建字典，`description` 逐行说明依据。

换算结果直接写 `services[].price`。生成后向用户展示：API 总价 → 使用汇率 → 换算后总价 → 税金/扣减 → 含税总计。

### 行金额与数量

`services[].price` 始终存本行全部数量的合计。先确定价格来源和计价单位，再写入数据。用户明确指定的价格优先于官网默认价。

| 价格来源 | 写入 `price` 的金额 | 示例 |
|---|---|---|
| 官网 API 的 `服务价格`（`totalPrice`） | 已含接口数量，直接使用；换币时只换算行合计一次 | 商务签 2 人合计 14,000,000，填 14,000,000 |
| 用户明确给出单价 | 单价 × 对应计费数量，只乘一次 | 每季度 2,000,000，4 个季度填 8,000,000 |
| 用户明确给出总价或打包价 | 直接使用总价，人数、月份等不再作乘数 | 12 个月总价 25,000,000，填 25,000,000 |
| 多件价格含义不清，或单价与总价不符 | 先确认计价单位、数量和总价，确认前不猜价 | 「4 个季度，2,000,000」需确认是每季度还是四季度合计 |

官网数量与本次需求不同时，重新获取对应规格和数量的总价，或使用用户确认的单价或总价。不得自行将套餐、分档价按比例拆算。单价和期间可写入 `note_prefix`，生成脚本直接汇总各行 `price`。

用户未另指币种时，口述金额按本单报价币种理解，不重复换汇。例如人民币单指定价格 6,800，按人民币计价。

用户明确加价或按比例收费时，按上表写入指定行合计。行 `note` 说明计价依据，不写「优惠」字样；回复并列官网价、报价及差额。

仅给编码未给价时按官网价折算，不等询价。IDR→RMB 的未税价为印尼盾总价除以本次 `rateToCny`。禁止套用固定、记忆、示例或历史汇率。逐行展示算式，若已有同客户或同区域的可用报价，并列差额供选择，不自行采用旧价。

核对 `_meta.exchange_rates.rateToCny` 与本次查询返回值。validate 和 verify 不核对汇率来源，可用 `quotation-service-resolution` 的 `scripts/audit-rate-consistency.py --months <YYYY-MM>` 复查。

`price` 和服务价格列取整数。增值税、销售税与含税总计按 `ROUND_HALF_UP` 保留两位小数，IDR、VND 取整数。金额不带币种符号。

客户指定小数价时，先以四舍五入的整数生成，成稿再同步调整行价和汇总。指定单行含税价、整单含税目标或合并税栏时，按[特殊金额与版式检查](references/layout-and-pagination.md)处理，复验、渲染并说明改动。

## 整理服务数据

官网服务仅用本次查询结果。历史单只参考版式，不复制价格和服务块。用 `from scripts.check_service_content import parse as parse_content` 提取原文，逐行重建 `documents / deliverables / process / fees / note`。清单不得限条截断或手抄；保留原文标点，按 NFKC 归一化逐条核对。

| API 内容 | 字段 | 规则 |
|----------|------|------|
| 服务编码 | `code` | 必填，从 API 原样抄入，禁止编造 |
| 服务名 | `name` | 不含编号、数量，数量与单位另填。不同国家或规格同名时加括注，名称差异为提示。 |
| 办理时间 | `days` | 单次办理时间，不乘数量 |
| 服务价格 | `price` | 按「行金额与数量」填写。面议、百分比定价见下方。 |
| 基本信息 | `note` | 默认详细模式。脚本按本次 aiCode 提取官网基本信息，选取完整句生成 150–200 字备注。优先保留金额、币种、计费单位、包含数量、加收条件及适用限制。原文不足 150 字按实际内容写，禁止凑字数。 |
| 费用包含 | `fees.include` | 每条一项，不能为空。剥离误粘的变更类型括注，保留费用本身的范围。 |
| 费用不含 | `fees.exclude` / `notes` | 特有项留服务内，共同项移到顶层 |
| 流程 | `process` | 每步一条，保留官网「第一步」等编号。 |
| 交付文件 | `deliverables` | 每项一条，有原编号则沿用，无编号才补，禁止重复编号。 |
| 所需材料 | `documents` | 一个元素一个段落；全角空格表示层级 |

**面议**：先向用户要价，已给价按行合计处理；未给价不暂停整单，`price` 填 0，成稿价格格写「价格面议」，`notes` 和交付回复逐项列明待补。不得拿其他单成交价顶替。用户提供的历史价仅在回复中作参考，确认后方可写入。BPO 或百分比计费可填 0 并在 `note` 和 `notes` 写费率，允许金额过小提示，不虚构固定价。

**标注官网子类别时**：`name` 末尾加 `（specName：specValue）`，多项用 ` / ` 分隔，不加价格、币种或金额。fetch 未输出规格，使用单条 `查询aiCode` 向 `https://server.shanhaimap.com/apis/jeecg-app/app/product/aiCode/resolve` 发送 POST，参数 `{"aiCodes":"<单条>"}`，读取 `result.items[0].data.specSnapshot`。为空时不加后缀，交付时说明。

按月或按人计费时，同步核对 `note`、`fees.include`、`fees.note` 的人数、月数及超额加价，确认无旧数字。用户指定总价且要求数量为 1 时，`quantity=1`，`price` 用指定总价，人数和月数只放 `name` 括注，照常计税。

### 报价日期

每张新单在建目录和 fetch 前用 `curl -sI https://server.shanhaimap.com | grep -i '^date:'` 校对雅加达当天（Asia/Jakarta）。不写死日期，不沿用会话日期或仅依赖本机时钟。改单、重出沿用原日期，客户指定优先。build 日期提示仅供核对。核对 `quote_date`、文件名、工作目录和归档月份，日期错误时重建并删除错日期版，已交付则说明以新件为准。

### 官网行与人工行

官网服务必须用 aiCode，禁止手写替代。查询已有编码而行上缺 `ai_code` 时停止出单（退出码 4）。无法核对的服务需人工确认流程、资料和交付文件。

无 `ai_code` 的行必须写 `manual_reason`，仅允许 `自定义行`、`面议行`、`同编码副本`、`清单档位`、`分享链接`。同编码多行见[内容核对](references/content-check.md)。

`IDNS` 内部编号按[印尼内部编号规则](references/indonesia-product-rules.md)处理。沿用 `同编码副本` 声明，`source_query` 指本目录含该编号占位记录的 `queried_services.json`，`_meta.query_result_file` 设为 null。

整单人工行在 `_meta.manual_rows` 声明上述五类之一的 `scenario`。同编码副本必须声明 `scenario` 和 `source_query`，后者指向存在且覆盖相关编码的完整查询文件。自定义行、面议行可写价目来源说明。

```json
"_meta": { "manual_rows": { "scenario": "同编码副本", "source_query": "queried_services.json" } }
```

核对 build 打印的人工行清单，交付时逐条说明官网行、人工行及其原因。

## 成稿修改范围

| 层 | 范围 | 规则 |
|---|---|---|
| ① 数据层 | 服务名、数量、单价、流程、资料、交付文件和费用 | 依据本次 API 整理数据后用 build 生成，禁止直接改 Word 内容或自行拼单。 |
| ② 呈现层（版式与写法） | 面议行的「价格面议」占位、区间价/待定文字（`3,000,000-6,000,000`）、折扣「原价划线＋折后价」、汇总行增删（`drop-summary`）、互斥档位、清甲方、签字页与分页修复、印尼语/双语逐段对照、合同号大写、小数价写格 | **允许改**，但一律走既有 skill 的脚本：`quotation-docx-postprocessing`（结构改造/汇总行/列宽）、`quotation-docx-inplace-edit`（回传件就地改）、`docx-page-flow-fixes`（分页/签名块）、`format-preserving-translation`（翻译）、`scripts/docx-surgery.py`（定点改某行价格格）。**改完必须重跑 `verify_quotation.py` + 渲染 PDF 逐页复核** |
| ③ 禁止操作 | 手改服务清单、改数值以通过校验、绕过 build 拼装 DOCX | 不得执行。 |

修改价格格、清空汇总、设置面议列宽或修复分页时，按[版式操作指南](references/layout-and-pagination.md)执行。只写服务表 `row.cells[3]`，保护备注列。

交付时逐项说明呈现层改动，包括价格、汇总、留空列及分页。重建后重新应用，核对旧稿中的手改与删除项。

## 解析与清单复核

- 检查费用是否在正文中的「费用包含」处被截断，是否因续行符而粘连。恢复完整句并按语义拆条。接口无费用说明时，用「山海图服务费（…）」概括该服务费。过滤孤立冒号、重复的「费用不含：」等标题。

- `fees.include` 和 `fees.exclude` 均剥离接口序号前缀（`x.split(". ", 1)[-1]`），由模板编号。
- 单位缺失填「项」。工时只有数字时补「个工作日」，核对差异属预期提示。
- 逐行检查 `code` 和 `days`。遇到 `-`，清除原文粗体标记后跨行查找办理时间和单位，补全后重建。官网确无固定工时才保留 `-`，不编造天数。
- 税额已单列时，移除「费用不含」中的同一税项，允许相应差异提示。
- 同一费用同时出现在包含、不含时，保留包含项，删除不含中的同名项。交付时说明冲突并提供按不含处理的选项。
- 服务内容表第五列默认由 `scripts/service_note.py` 在预检与生成时计算，不改原 JSON。指定规格、期间、数量、原价或单价及成交条件写 `note_prefix`，与摘要合计不超过 200 字。换主体、合并费用或压缩分页时均保留备注。手改、全文、复杂表格及收费条件未入选时，按[服务备注规则](references/service-notes.md)复核。

- 同编码多规格、流程为空或小节误截时，查[内容核对](references/content-check.md)。同编码逐变体核对使用 `scripts/per-variant-check.py`。

- 官网缺独立流程标题时，先查粗体拆开的原文。`process` 不能是空列表或空白。原有例外流程用 `HEADINGS` 中的「办理时间及流程」占位，生成后必须补回官网真实步骤。详见 `quotation-service-resolution` 的 internal-codes-and-build-guards。

- 所有签约主体的单项、多项报价都按[资料清单排版规则](references/fee-consolidation.md)生成。每条资料独立写入 `documents`，保留原编号和分类，不用分号拼接。自动识别层级，有歧义时用行首全角空格明确层级。生成后核对分类、续行对齐及跨页表头。
- 同一 `code` 下的不同 `ai_code` 必须分别提取本次内容。核对按 `code` 索引，后项覆盖前项。共用记录时先尝试一单；流程或资料不同导致核对失败时，经确认按规格拆单，保留原查询，各单保留相应记录，服务名用 aiCode 末三位区分。要求同单列示时按[逐变体核对与构建副本](references/content-check.md)执行。
- 小节标题词出现在正文中可能误截。留档原文，仅对误截处作等义处理。基本信息和备注按标题行切分，渲染后核验关键句尾。

- 写入数据前清除续行反斜杠（行尾删除，行中换空格），清理 Markdown。成稿不得残留标记。

- 印尼盾语境中 `rb/ribu` 为千，`jt/juta` 为百万，`M/miliar` 为十亿。`10 M 印尼盾` 写「100 亿印尼盾（10 miliar）」。核查「10 M 印尼盾」「10M 印尼盾」「1000万印尼盾」，勿套用到 USD 或 RMB。详见[边界情况](references/edge-cases.md)。

### 各国产品与分档定价
- [印尼](references/indonesia-product-rules.md)：ID0118 同次多种变更取最高费用和最长时间；PT PMDN 和 PT PMA 共用 ID0117，按公司类型调整资本门槛、KTP/NPWP 等内容。IUJPT 仅适用 KBLI 52311，不适用 52319，目录无 PPJK 产品。

- [新加坡](references/singapore-product-rules.md)：`singapore`，VAT 0%，SGD/RMB/USD，OCBC 双账户。注册及秘书按有/无运营分别为 2,800/2,400 和 1,400/1,000，年审为 800/700。开户实体银行 1,500、电子银行 1,000，实缴资本更新 260，化妆品备案 1,000/SKU，ODI 代报道 220。

- [马来西亚](references/malaysia-product-rules.md)：`malaysia`，MYR/RMB/USD，8% 销售与服务税。MY0503 社保账户注册 1,200/次（13 工作日），MY0507 工资计算及维护 250/月（6 工作日），MY0109 董事变更 200/次（2 工作日），MY0107 营业地址、经营范围变更 800/次（16 工作日）。仅有费用不含时补全包含项。

- [越南](references/vietnam-product-rules.md)：河内、胡志明均使用 `vietnam` 统一页眉，VAT 8%，VND/RMB/USD。VN1402 同名账户按价格判档（基本账户约 3.5M VND，投资账户约 5M VND），两档分行并加后缀。VN1405 区分大陆和非大陆文件并说明另一档差价，VN0101 按省份及办理时间分档。个人控股只写 `note`，两套资料均保留。

忽略 API 中的付款、退款/售后及发票条款。接口「备注」节写 `services[].fees.note`，基本信息写行 `note`。删除 `notes` 和费用备注中关于办理时间不含收集资料的样板免责声明，不改写。其余条目原文保留，顺序重编号。

BPOM 多 SKU 按状态分组、取消按 50% 收费，ODI 按投资额和境外企业数分档，财税按笔数或人数梯度报整年打包价。详见 `quotation-service-resolution` 的「多 SKU 与分档定价」，行 `note` 写明档位条件并注明「超出该梯度按下一档另议」。查档、单价框架、目录外人工行和 UAT 查询见[分档与目录外服务](references/off-catalog-and-tier-pricing.md)。查产品目录 `queryById` 的 `skuList.specValue` 和 `minPriceForHomeCountry`。UAT 只换主机为 `uat.shanhaimap.com`，路径不变，独有产品及价目不得用于报价。

## 数据文件

新建时复制 `examples/sample_quotation.json`，简单场景可参考 `examples/minimal_quotation.json`。

- `_meta`：`schema_version: 2`，记录主体、币种、查询文件和汇率。有 `ai_code` 必填 `query_result_file`。异常及取数说明放 `_meta.description`，不得新增白名单外字段。
- `quote_meta`：标题、日期、客户、合同号及非空付款条件。`title_line1` 放国家或公司名，`title_line2` 概括服务，直接拼接不重复。合计约 17 个汉字以内，「印尼投资」副标题不超过 12 字，PDF 首页确认单行。分期付款截图沿用句式及年月，仅按含税总计重算金额。70/30 时首款为总计 × 0.7，尾款为总计减首款，均四舍五入到两位并复核合计和成稿条款。付款年月早于报价日期时提醒并等确认。

- `services`：唯一服务数据源；`line_id` 唯一，`quantity` 必须显式填写。`price` 填行合计，计算见「行金额与数量」。退款或抵扣需独立负数行时，数据写 0 并加备注，生成后改该行价格及三行汇总为净额，按 `quotation-docx-postprocessing` 配方 T 处理。
- `days` 用本次官网工时。用户指定实际办理时长时采用指定值，在行备注或顶层注明官网工时。要求并行合并计时时不调序，两项都写总时长，第二项注明「与第 N 项同步办理」，`notes` 说明原工时及并行不另加时。允许工时差异提示。
- `discount_amount` 为不超过小计的整数，无优惠填 0。打折保留行原价，优惠额按原价乘折让比例，折后计税。仅要求只报成交价时写折后行价并将优惠额置 0，避免重复折扣，见 `quotation-docx-postprocessing` 配方 C1。
- `withholding_tax`：顶层布尔字段；泰国按确认结果填写，STC 必须为 `true`。
- `notes` 放通用备注、公共费用不含项及用户补充的业务要求，逐条保留编号。额外审核等附加时限只写在此，不改变 `days`，交付时说明。缩进及多行清单见[服务备注规则](references/service-notes.md)。

Schema v2 会检查字段白名单、必填项和分类连续性；字段拼错必须修复。

## 预检、生成与验证

```bash
python3 scripts/validate_data.py --entity xian --data "$WORKDIR/quotation.json"
python3 scripts/check_service_content.py --data "$WORKDIR/quotation.json"      # 强制：与本次接口内容逐条核对
python3 scripts/build_quotation.py --entity xian --data "$WORKDIR/quotation.json" --output "$QUOTATION_DIR/报价单.docx"
python3 scripts/verify_quotation.py --entity xian --input "$QUOTATION_DIR/报价单.docx" --data "$WORKDIR/quotation.json"
```

- 必须依次执行 validate → **check_service_content** → build → verify，不得跳过；validate error 必须修复，warning 根据业务判断。
- build 内置内容核对。内容不一致或查询过期退出 3；缺查询文件又无合规人工声明退出 4。按 `quotation-build-content-check` 处理。业务会话禁止 `--skip-content-check`，管理员例外需环境变量、指定目录并留痕。
- 同名 `--output` 优先保留旧 Word 付款条件。明确要求改用 JSON 条款才传 `--overwrite-payment-terms`。核对生效条款和费用区是否重复，按[重建与版式说明](references/layout-and-pagination.md)复查。

- `check_service_content.py` 把 `quotation.json` 的所需资料 / 交付文件 / 办理时间 / 费用项 与本次 `query_result_file` 里的服务内容逐条归一化比对：**所需资料或交付文件缺条/多条 → 退出码 1，禁止出单**，必须回到本次内容补齐（不得照抄旧块）；费用项差异与办理时间差异按提示处理（通用项允许移到底部备注）。`--strict` 可让费用项差异也阻断。
- `--entity` 必传；目标币种优先级为 `_meta.target_currency` > 主体默认币种。
- 报价人顺序为 `--quoter`（单次）> `quote_meta.quoter_name`（改单及换主体仍生效，空串强制留空）> `HERMES_QUOTER_NAME` > 企业微信通讯录姓名 > 空。核对 build 来源提示；无姓名时不印 userid。

- verify 必须检查页眉、蓝线、银行、签名、服务覆盖、金额公式、字体、A4 和页脚。
- verify 还必须检查合同号的可见文本不含英文小写字母，并确认合同号文本运行包含 `w:caps` 全大写格式。
- 每次 build 后按[分页与版式检查](references/layout-and-pagination.md)处理图片声明和签名孤页，渲染 PDF 逐页检查。目视核对图片内公司名与地址、标题、客户、日期、表格、金额、备注、分页和签字栏。修复后重新验证和渲染，不得为减少页数删减内容。
维护技能时查阅[维护说明](docs/maintenance.md)和[历史问题记录](docs/lessons-learned.md)。正常出单无需加载这两份文档。
企业微信网关执行时读取 [references/wecom-workflow.md](references/wecom-workflow.md)。业务或数据问题应修正 `quotation.json` / `entities.json` 或向用户确认，不提示联系开发者。只有有效数据仍稳定触发脚本异常、配置与成稿矛盾且无法交付时，才报告脚本缺陷。不得绕过校验。
