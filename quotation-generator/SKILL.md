---
name: quotation-generator
description: >
  根据 aiCode 新建报价单，或基于既有 quotation.json 修改并重建报价单。
  支持 config/entities.json 中配置的签约主体和报价币种。
---

# 山海图报价单生成器

查询服务信息 → 整理结构化数据 → 生成并验证 `.docx`。签约主体、币种、税金、总计、页眉、银行与签名必须一致。

## 底线规则

以下四条横跨整个流程，没有单独的章节可依附；其余约束在各章节就地说明。

- **客户可见单不出现汇率**：汇率只写入查询文件和 `_meta`，不得出现折算或兑换说明。需要给客户看原价时写进**各服务 `note`**（如「原报价 5,500 元/份」「原报价 3,500 埃镑/份」），**不要写顶层 `notes`**——validate 对 `notes` 有禁用词（汇率／折算／原币种／兑换），命中即 error 阻断出单。
- **不改生成脚本**：执行报价任务不得修改 build/validate/verify/fetch；业务问题改数据或向用户确认。
- **付款方式只提醒**：脚本只 warning 明显异常，不替用户决定付款条件。
- **重复 aiCode 不累加**：相同 aiCode 默认去重，用户明确要求多一行时才新增独立行项。
- **合同编号只使用英文大写字母**：`quote_meta.contract_no` 写入前统一把英文字母转换为大写；成稿中的合同号运行格式必须包含 Word 的全大写属性，使后续手工输入的小写字母也以大写显示。合同编号中的数字、斜杠、连字符等非字母字符保持原样。

## 签约主体

`config/entities.json` 是主体、别名、模板、税率、币种、银行和页眉配置的唯一数据源。修改配置后运行 `python3 scripts/generate_docs.py`，再运行同一命令加 `--check`。

[docs/entities-summary.md](docs/entities-summary.md)（主体）和 [docs/entity-bank-info.md](docs/entity-bank-info.md)（银行）是自动生成的**人工阅读版**——执行任务时不要读，一律以 `entities.json`、解析器输出和脚本校验为准。

用户说法一律交给解析器，不凭记忆映射：

```bash
python3 scripts/resolve_entity.py '请用德音人力报价'
```

- `matched`：使用返回的 `entity`；`ambiguous` / `no_match`：向用户确认。
- 禁止按国家或城市自行猜测主体；`ambiguous` 必须向用户确认。
- 「印尼/印度尼西亚」和「上海公司」是高风险歧义称呼；候选主体以解析器和自动生成摘要为准。

## 页眉、模板与银行

- 所有主体只使用 `entities.json` 配置的图片页眉，不允许文字页眉回退。
- 银行账户必须按报价币种选择；SWIFT 以 `swift_policy` 为准。
- 更换页眉、修改模板或排查版式时，读取 [references/header-layout.md](references/header-layout.md)，并运行其中列出的测试。

## 场景与工作目录

- `QUOTATION_DIR` = `<用户工作目录>/quotation/<报价日期 YYYY-MM>/`
- `WORKDIR` = `QUOTATION_DIR/quotation-<YYYYMMDD>-<客户简称>/`
- 命令一律传绝对路径；过程文件放 `WORKDIR`；不得写进 skill 根目录。

| 场景 | 条件 | 路径 |
|------|------|------|
| 新建 | 用户提供 aiCode，工作区无 `quotation.json` | fetch → organize → validate → build → verify |
| 修改 | 用户未提供 aiCode | 定位旧单 → 保留手改 → 修改数据 → validate → build → verify |
| 追加 | 用户提供 aiCode 且已有 `quotation.json` | 定位旧单 → 保留手改 → fetch 新服务 → 合并 → validate → build → verify |
| 换主体 | 用户说「改成 XX 公司签 / 印尼律所签」（服务与金额不变） | 复制 `quotation.json` 为 `quotation_<主体>.json` → 只改 `_meta.applicable_entity` → `--entity <新 key>` 重 build → 用新实体 verify → 新文件名带主体 |

**换主体时的变与不变**：页眉、银行账户、`vat_rate` / 扣减项全部随 `entities.json` 里新主体的配置自动换（律所 SLF 同样是 11% VAT，别因为“律所”就以为不开发票）；服务行、数量、`price`、付款条件文字**一字不改**。主体换了就**另存新文件**（`报价单-<服务>-<新主体>-<币种>-<日期>.docx`），旧主体版留在原地不删，并在回复里说明两份的差别只有签约主体；客户名如果也变了（客户刚改口说“客户是另一家”），文件名额外带上客户简称（`…-PTANLUN-…`）并在回复里明确「上一版作废，以本版为准」——两份只差客户名的单同时在客户手上，发错的风险比改一次文件高得多。

修改/追加时，在用户工作目录下查找 `quotation.json` 和同目录 `.docx`，列出候选让用户确认。找不到就要求路径，不从 sample 猜测。旧单保留细节见 [references/edit-existing-quotation.md](references/edit-existing-quotation.md)。

**出印尼语版**：用户要「印尼文版／印尼语的」「弄一份印尼语的」时**不要重建文档**——先在中文成稿上跑完 validate → build → verify，再按 [references/indonesian-version.md](references/indonesian-version.md) 逐段映射翻译、改列宽、复核无残留中文。

## 查询服务（新建/追加）

```bash
python3 scripts/fetch_services.py '一般纳税人资格办理-2072286656513949697' > "$WORKDIR/queried_services.json"
```

**每次出单（新建、改单、重出）都必须当场重新调用 `fetch_services.py` 拉取涉及的全部服务——官网内容经常更新，`queried_services.json` 只在「同一单、同一次会话（24 小时内）」内复用；跨单、跨天、或从别处（他人目录、历史单目录）拷来的查询结果一律不得使用**，否则报价单会印出过期内容（旧价格、旧资料清单、旧办理时间）。`check_service_content.py` 会校验查询结果的拉取时间，超过 24 小时直接判失败。

stdout 必须原样存为 `queried_services.json`（不得混入 stderr），它是服务内容、原币种和汇率的权威来源。aiCode 必须是完整的 `服务名-19位数字编码`，只给 19 位编码时先向用户补服务名；多个 aiCode 可分参数或用英文逗号传入。

**失败即中断**：API 顶层失败、任一服务失败、空结果或详情不足时，展示原始错误并停止，不得只用成功项继续。**价格面议不是 fetch 失败**：先向用户要价（用户当次给了价就用它，不得拿其他报价单同服务的价格顶替），用户没给价就按「价格面议」占位继续出单，交付时逐项列出待补价格。aiCode 校验、分享链接、stderr 污染等排查见 [references/fetch-errors.md](references/fetch-errors.md)。

## 主体、币种与税金

用户未指定主体时，按服务原币种筛选 `currency` 相同的主体：只有一个候选时使用该主体；多个候选、多个服务币种、追加旧单或意图不明时先确认。IDR 未指定主体时默认 `jakarta`。指定主体后，目标币种必须在其 `allowed_currencies` 中；人民币或美元付款不代表必须使用中国主体。

**报价币种政策（刘旭 2026-12-02 定）：服务所在主体的本币 + CNY（RMB）+ USD，就这三种。** 印尼服务 → IDR / CNY / USD；越南服务 → VND / CNY / USD；中国服务 → CNY / USD；泰国 / 埃及 / 马来 / 新加坡同理（本币 + CNY + USD）。**外币只认 CNY 和 USD**——用 SGD 报印尼单、用 THB 报越南单都属错单。落地以 `entities.json` 各主体的 `allowed_currencies` 为准（`validate` / `build` 会拒绝越界币种，不要靠记忆）；**印尼系五个主体（`jakarta` / `sci` / `deyin` / `slf` / `stc`）均支持 `IDR / RMB / USD`**（德音、丝路财税自 2026-12-02 起开放人民币：德音人民币走 BNI 外币账户，丝路财税与印尼盾同一 BCA 账户）；新增主体或币种须由刘旭改配置，不得自行修改。换算与外币缺失时的处理见 [references/currency-conversion.md](references/currency-conversion.md)。

税金以所选主体配置为准：`vat_rate` 和 `tax_label` 控制加税项；存在 `withholding_tax_rate` 时按该税率扣减；`withholding_tax_required: true` 表示固定扣减，否则必须先询问用户。启用扣减时顶层写 `withholding_tax: true`。

- 扣减额 = `(小计 − 优惠) × 税率`；总计 = `小计 − 优惠 + VAT/SST − 扣减额`。

## 汇率与价格

换币种必须使用 `scripts/convert_currency.py`，禁止心算；汇率只能来自 `queried_services.json`、既有留档或用户明确提供。外币 → 外币没有直接汇率时向用户索取，**不得估算**。命令、汇率方向、取整和异常处理见 [references/currency-conversion.md](references/currency-conversion.md)。

换算结果直接写 `services[].price`。生成后向用户展示：API 总价 → 使用汇率 → 换算后总价 → 税金/扣减 → 含税总计。

**金额取整口径（2026-12-12 刘旭定）**：① **服务不含税价格（`services[].price` / 成稿价格列）一律取整**——所有币种都不带小数；② **按税率算出来的增值税 / 销售税与含税总计保留 2 位小数**（`ROUND_HALF_UP`，如 `1,909.98`），不要四舍五入成整数，也不要因为「整数好看」把税抹平；③ **印尼盾（IDR）和越南盾（VND）不显示小数**——这两项的税额与含税总计取整到整数；④ 所有金额不带币种符号。

## 整理服务数据

**铁律（2026-10-21）：服务内容唯一来源是本次 `fetch_services.py` 返回的「服务内容」——禁止复用历史 `quotation.json` 里的服务块，也不得用非本次拉取的 `queried_services.json`。** 官网内容**经常更新**，旧数据可能已被截断、丢层级、价格/办理时间已变（真实事故：同一服务，同事单的所需资料每项都少几条，客户按单准备会漏件）。历史单只允许参考**版式**，价格与内容一律以本次接口为准，`documents` / `deliverables` / `process` / `fees` / `note` 必须按本次内容重建；建完必须跑 `check_service_content.py` 逐条核对（见下节）。

| API 内容 | 字段 | 规则 |
|----------|------|------|
| 服务编码 | `code` | 必填，从 API 原样抄入，禁止编造 |
| 服务名 | `name` | 基础服务名不带数量，数量和单位分别写 `quantity` / `unit` |
| 办理时间 | `days` | 单次办理时间，不乘数量 |
| 服务价格 | `price` | API 价格已含数量，不得再乘；**面议时必须向用户要价（2026-12-12 刘旭定）：不得拿其他报价单里同一服务的价格直接顶替**——那是别的客户谈下来的价，印上去客户会据此要求对齐；用户当次给了价就直接用它（不写 0、不加「面议」字样），用户没给价就按「价格面议」占位出单（`price` 填 0、成稿价格格写「价格面议」、顶层 `notes` 与交付回复逐项列出待补），不要停下整张单等回答；站内历史价只能作为「参考价」在回复里说明、由用户确认后才写进单子；BPO/百分比定价可填 0 并在 `note` 和顶层 `notes` 写明费率（价格过小的 warning 可忽略，不得把百分比伪造成固定金额） |
| 基本信息 | `note` | 摘要 100–250 字，保留必要金额和限制 |
| 费用包含 | `fees.include` | 每条一项，不能为空 |
| 费用不含 | `fees.exclude` / `notes` | 特有项留服务内，共同项移到顶层 |
| 流程 | `process` | 每步一条，**保留官网的「第一步：…」编号**（客户按步骤执行时更清楚，2026-11-17 刘旭要求；不要剥掉编号） |
| 交付文件 | `deliverables` | 每项一条，多项编号 |
| 所需材料 | `documents` | 一个元素一个段落；全角空格表示层级 |

**报价日期口径（2026-12-02 刘旭定）**：**新出单**用当天（Asia/Jakarta）；**复制旧单改单/重出**时**沿用原报价日期，不要改成今天**；客户指定日期按客户要求。build 会打印一行 `📅 报价日期 …`（与今天相差几天会附带说明），仅作核对，**不代表要改**。

「当天」必须现场向服务器校对（`curl -sI https://server.shanhaimap.com | grep -i '^date:'`），**不要用会话上下文里的 Started 日期或启动时间推算**——长会话/断线重连后它可能与真实日期相差数周，照它出单会把报价日期和 `quotation/YYYY-MM/` 归档月份一起写错。

**每行都要有 aiCode（2026-11-17）**：官网服务必须用 aiCode 出单，**不得手写服务行替代**。`build_quotation.py` 现在会检查：①本次查询结果里有的编码、行上却没写 `ai_code` → **直接停止出单**（退出码 4）；②有官网编码但本单没取回官网内容、或纯自定义行（如测试费）→ **明确提示**「无法与官网核对，请人工确认流程/所需资料/交付」。真实事故：某单把 POSTEL 认证写成手工行，流程缩成 4 步（官网 10 步）、办理时间空白（官网 55 个工作日）、所需资料 4 条（官网 15 条）、交付只剩证书（官网 3 项）。

**清单不得截断（2026-11-12）**：`documents` / `process` / `deliverables` 必须按本次官网内容**全量**写入，禁止任何「最多取 N 条」的截断逻辑（真实错单：某单用自写脚本 `lines(docs, 12)` 把所需资料一刀切到 12 条，官网实际 31 条，客户按单准备会漏件）。出单**只能用 `build_quotation.py` + `verify_quotation.py`**，build 内置的核对不许绕过（`--skip-content-check` 需管理员环境变量，且留痕）。

**成稿能不能改：分三层（2026-12-12 刘旭定，取代原来「不得手改 DOCX」的一句禁令）**

| 层 | 范围 | 规则 |
|---|---|---|
| ① 数据层（内容） | 服务名、数量、单价、`process` 流程、`documents` 所需资料、`deliverables` 交付文件、`fees` 费用包含/不含 | **只能由本次 API 内容经 build 生成**。禁止在 docx 上手改或自写脚本拼数据——这正是「资料只留 12 条」「流程缩成 4 步」那类错单的成因，也会让 `check_service_content` / `verify` 失去意义 |
| ② 呈现层（版式与写法） | 面议行的「价格面议」占位、区间价/待定文字、折扣「原价划线＋折后价」、汇总行增删、互斥档位、清甲方、签字页与分页修复、印尼语/双语逐段对照、合同号大写、小数价写格 | **允许改**，但一律走既有 skill 的脚本（`quotation-docx-postprocessing`、`quotation-docx-inplace-edit`、`docx-page-flow-fixes`、`format-preserving-translation` 等），**改完必须重跑 `verify_quotation.py` + 渲染 PDF 逐页复核** |
| ③ 永远禁止 | 手改服务内容清单、改数值让 validate/verify 变绿、绕过 build 直接拼一份 docx | 违反即等于绕开核对，按错单处理 |

⚠️ 改价格格别用 `set-price-cell-text.py` 通配整表（它会把 5 列的流程表也一起改），按表头判据定点改：`hdr[0]=='序号' and hdr[1]=='服务内容' and hdr[4]=='备注'`（流程表是 `hdr[2]=='办理时间'`），改完断言命中行数 == 待改行数。

**呈现层改完要留痕**：交付回复里点明改了哪几处（哪几行价格格写成「价格面议/区间」、删了哪几行汇总、哪些列留空、分页做了哪一步），否则下一个接着改的人会把成稿与 `quotation.json` 对不上当成数据错误，反复重建又把手改抹掉。

**人工行必须写明原因（2026-12-12）**：没有 `ai_code` 的行**必须**写 `manual_reason`，取值五类——`自定义行`（测试费、客户指定的第三方费用等）/ `面议行`（官网无 aiCode 的面议服务）/ `同编码副本`（同一单内同编码多行，做法见 [references/content-check.md](references/content-check.md)）/ `清单档位`（清单型报价单按产品目录规格列行、没有 aiCode）/ `分享链接`（服务端本身无 aiCode 的分享链接产品）。缺这一项 validate 直接拒（`services[N] has no ai_code: add manual_reason …`），build 退出码 2/4、不出文档；build 会把人工行清单打印出来，交付回复里逐条说明哪些是官网服务、哪些是人工行。

**整单全是人工行时还要整体声明**：所有行都没有 `ai_code` → 必须在 `_meta.manual_rows` 写明 `scenario`（上面五类之一），否则 validate 拒绝——「ai_code 全部置 null + 删 `query_result_file`」这条绕过通路就是靠这一项封堵的。**只有 `scenario: 同编码副本` 要求 `source_query` 指向真实存在、且覆盖这些编码的完整查询结果**：

```json
"_meta": {"schema_version": 2, "manual_rows": {"scenario": "同编码副本", "source_query": "queried_services.json"}}
```

**核对对齐技巧与同编码双规格（详见 [references/content-check.md](references/content-check.md)）**：

- 写 `quotation.json` 时直接 `from scripts.check_service_content import parse as parse_content`，把 API 原文的 `documents` / `process` / `deliverables` / `fees.include` 原样取出写入，**不要手抄**——核对做 NFKC 归一化后逐条比对，全角/半角逗号、顿号与逗号、冒号的差异都会判「缺条/多条」而退出码 1。
- **同一个 `code` 下挂两个 `ai_code`（如「公司股东文件」与「个人股东文件」两套流程资料）**：核对按服务编码建索引、**后一条覆盖前一条**，所以两行只能与同一条记录对齐。**先按一单试**：两行内容本就共用同一条接口记录、或规范成同一条即可通过时，一单出完事（结论：不必拆）。只有在两行确属**两套流程/资料**、按一单必报「缺 N 条 / 多 N 条」时，才**按规格拆成两张单**（拆单口径先与用户确认，各张的 `queried_services.json` 只保留本单引用的记录、其余留档 `queried_services_raw.json`，服务名用「服务名-aiCode末三位」区分）。⚠️ `--skip-content-check` 在业务目录一律拒绝，不要试图用它蒙过去。
- 若原文把「所需资料」写进办理时间说明（「以所需资料收集完全后开始算起」），parse 会截错资料段、成稿资料表印出残句而 validate/verify 全绿——修正办法见 [references/content-check.md](references/content-check.md)「「所需资料」出现在办理时间说明里 → parse 截错资料段」。

**续行反斜杠**：官网服务内容用「行尾 `\`」表示续行（如 `1. 山海图服务费\2. 资料快递费（本地）`）。写进 `quotation.json` 前必须清掉，否则会原样印在客户单上。出单流程已在归一化阶段自动清理（行尾 `\` 删除、行中 `\` 替换为空格），`verify_quotation.py` 也会在成稿里检出残留并报错；手工核对时也要注意别把 `\` 贴进去。

**markdown 语法**：官网内容/AI 摘要里常带 markdown（`| 表格 |`、`**加粗**`、`# 标题`、`` `代码` ``、`*备注`、`- 列表`），Word 里会变成客户看不懂的竖线和星号。出单流程会自动转换（表格 → 中文句子如「工伤险（JKK）：公司 0.24%-1.74%」；其余标记删掉），`verify_quotation.py` 也会检出残留并报错。**备注（`note`）里不要放表格**，本就该用文字表达。

**印尼语数字单位**：`rb`/`ribu` = 千、`jt`/`juta` = 百万、**`M`/`miliar` = 10 亿**。官网写「10 M 印尼盾」时，中文必须写「**100 亿印尼盾（10 miliar）**」——不得写成「1000 万」（把 `M` 当 million 会差 100 倍）。**仅印尼盾 IDR 语境适用**（`10M USD`/`10M RMB` 不按此处理）；按上面铁律重建内容后仍要搜 `10 M 印尼盾`/`10M 印尼盾`/`1000万印尼盾` 三种写法复核。详见 [references/edge-cases.md](references/edge-cases.md)。

忽略 API 中的付款、退款/售后和发票条款。`notes` 不得包含「上述办理时间不包括收集材料……」样板免责声明；直接删除，不要改写。详细原因见 [references/edge-cases.md](references/edge-cases.md)。

## 数据文件

新建时复制 `examples/sample_quotation.json`，简单场景可参考 `examples/minimal_quotation.json`。

- `_meta`：至少包含 `schema_version: 2`；记录主体、币种、查询文件和汇率。只要服务有 `ai_code`，就必须配置 `query_result_file`。
- `quote_meta`：标题、日期、客户、合同号和非空付款条件。
- `quote_meta.contract_no`：允许为空；非空时英文字母统一规范为大写，生成结果不得出现小写英文字母。
- `services`：唯一服务数据源；`line_id` 唯一，`quantity` 必须显式填写。
- `discount_amount`：整数，无优惠填 0，不得超过小计。
- `withholding_tax`：顶层布尔字段；泰国按确认结果填写，STC 必须为 `true`。
- `notes`：通用备注和公共费用不含项。

Schema v2 会检查字段白名单、必填项和分类连续性；字段拼错必须修复。

## 预检、生成与验证

```bash
python3 scripts/validate_data.py --entity xian --data "$WORKDIR/quotation.json"
python3 scripts/check_service_content.py --data "$WORKDIR/quotation.json"      # 强制：与本次接口内容逐条核对
python3 scripts/build_quotation.py --entity xian --data "$WORKDIR/quotation.json" --output "$QUOTATION_DIR/报价单.docx"
python3 scripts/verify_quotation.py --entity xian --input "$QUOTATION_DIR/报价单.docx" --data "$WORKDIR/quotation.json"
```

- 必须依次执行 validate → **check_service_content** → build → verify，不得跳过；validate error 必须修复，warning 根据业务判断。
- **这道核对已内置在 `build_quotation.py` 里**（即使会话上下文是旧规则也绕不过）：内容不一致或查询结果过期时 build 直接退出码 3、不出文档；排障时可用 `--skip-content-check` 跳过。
- `check_service_content.py` 把 `quotation.json` 的所需资料 / 交付文件 / 办理时间 / 费用项 与本次 `query_result_file` 里的服务内容逐条归一化比对：**所需资料或交付文件缺条/多条 → 退出码 1，禁止出单**，必须回到本次内容补齐（不得照抄旧块）；费用项差异与办理时间差异按提示处理（通用项允许移到底部备注）。`--strict` 可让费用项差异也阻断。
- `--entity` 必传；目标币种优先级为 `_meta.target_currency` > 主体默认币种。
- **签名栏「报价人」**：默认取「当前使用者」——在**企业微信会话**里生成时填该使用者的通讯录姓名，**不在企业微信环境**（命令行/CI 等）则留空；取不到姓名也留空（绝不把 userid 印到客户可见文档上）。build 会打印一行 `报价人：…（来源）`。
  **用户可改**：用户说「报价人写 XXX」时，把姓名写进 `quote_meta.quoter_name`（**持久生效，后续改单/换主体重出仍是该姓名**）；一次性指定可用 `--quoter <姓名>`（优先级最高），环境变量 `HERMES_QUOTER_NAME` 次之。`quote_meta.quoter_name` 显式写空串 = 该单强制不写报价人。取值优先级：`--quoter` > `quote_meta.quoter_name` > `HERMES_QUOTER_NAME` > 企微会话姓名 > 空。
- verify 必须检查页眉、蓝线、银行、签名、服务覆盖、金额公式、字体、A4 和页脚。
- verify 还必须检查合同号的可见文本不含英文小写字母，并确认合同号文本运行包含 `w:caps` 全大写格式。
- 目视复核图片内公司名/地址、标题、客户、日期、表格和分页。

企业微信网关执行时读取 [references/wecom-workflow.md](references/wecom-workflow.md)。业务或数据问题应修正 `quotation.json` / `entities.json` 或向用户确认，不提示联系开发者。只有有效数据仍稳定触发脚本异常、配置与成稿矛盾且无法交付时，才报告脚本缺陷。不得绕过校验。
