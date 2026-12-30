# 官网无编码的报价行 + 分档价目查询

两类常一起出现的需求：① 用户点名一项**官网目录里没有的服务**（签证加急、签证小费、第三方官费等）；② 用户要「**框架 + 某个档位**」（「工作签新办和延期的框架，公司，雅加达区内」）。官网接口对这两类都不直接给答案，按下面做。

## 一、按规格档位取价（产品目录 API）

`fetch_services.py` 只认 aiCode；同一产品的**档位价格**要去产品目录拿：

```bash
curl -s 'https://server.shanhaimap.com/apis/jeecg-app/app/product/pageList?pageNo=1&pageSize=2000' -o $WORKDIR/prod_all.json
# 搜索：在 JSON 里的 name/productName 里按「ID0226」「工作签」等关键词找产品 id
curl -s "https://server.shanhaimap.com/apis/jeecg-app/app/product/queryById?id=<产品id>" -o $DEP.json
```

读 `result.specList`（规格维度）和 `result.skuList`：每条 sku 有 `specValue`（如 `公司,新办理,雅加达区内`）与 `minPriceForHomeCountry`（本币价）、`numUnitName`（计价单位）。`pageList` 的 `price` 恒为 `null`、`skuList` 不带 aiCode——**aiCode 只能来自官网详情页或历史单**，这一步只用来拿价目表。

实测档位（供对照，取数时仍以接口为准）：

| 产品 | 档位维度 | 区内 / 区外价 |
|---|---|---|
| ID0226 工作签（12个月） | 公司/代表处 × 新办理/身份转让 × 区内/区外 | 公司新办 14,500,000 / 16,500,000；公司转让 18,000,000 / 20,000,000；代表处新办 17,000,000 / 18,000,000；代表处转让 19,000,000 / 20,000,000 |
| ID0227 签证延期 | 商务签/投资签/家属签/落地签/工作签（公司·代表处）× 区内/区外 | 商务签 5,000,000 / 6,000,000；工作签 13,000,000 / 16,500,000；投资签 18,500,000 / 19,500,000；家属签 11,000,000 / 12,000,000 |
| CN0101 ODI 地方新设 | 投资额（1-50/50-100/100-300/300-500 万美金）× 目的地法人股东数（1/2/3） | 28,000／35,000／42,000…（1 个股东起，每加 1 个股东加价；每年份档加价） |

用法：用户只说「框架」时，**每档一行、`quantity` 写 1、`price` 写该档单价**，`note` 写明「按实际人数/年度结算」，顶层 `notes` 把区内/区外对照表摆出来——这样客户能自己套人数。交付回复里写清本单按哪一档报、其它档位多少，别默默替客户选档。

## 二、官网无编码的行（人工行）

**先找 aiCode**：扫全站历史 `quotation*.json` 取该 `code` 的最新 aiCode 试 fetch（有价格/内容就对得上）。仍过期或无此产品时，才走人工行：

1. 把这条服务写进本次 `queried_services.json` 的 `services`（`查询aiCode` 用占位串如 `签证加急-0000000000000000001`，`服务编码` 用 `JJ01`/`FEE01` 这类自编号），`_meta.query_result_file` 指向它——**留空或指向不存在的文件，validate 直接报「Cannot read」**。行上写 `manual_reason`（口径见 主文件 人工行表）。
2. **`服务内容` 必须写成 `check_service_content.parse()` 吃得下的逐行格式**，否则 build 报「流程与接口内容不一致 / 所需资料与接口内容不一致」：

```
基本信息 1. ……
办理时间及流程
1. 办理时间：5-6 个工作日
2. 办理流程：
第一步：……
第二步：……
所需资料
1. ……
交付文件
电子签证（e-Visa）
费用说明
费用包含
1. ……
费用不含
1. ……
```

   要点：`办理时间` 与 `days` 同串（regex 抓到行尾）；`process` 每条**保留「第一步：」前缀**；`documents`/`deliverables`/`fees.include`/`fees.exclude` 每项独占一行、带自己的编号，JSON 里照抄同一串。单行堆在一起（空格分隔）→ 解析成一条巨串，必报不一致。
3. **validate 两个非空要求**：`fees.include` 为空 → 补 `['山海图服务费（审核资料、准备材料和系统申报）']`；`process` 为空（官网原文没有「第X步」的服务，如精算报告、税务审计）→ 自己在内容里补 3–4 步并在 JSON 写同样这几条，两边一致才过核对。
4. 若只有产品 id、没有 aiCode，但官网文字在 `queryById` 的 `publicContent` 里（`content`/`pcContent` 为空时看它）：按上面格式重排 `publicContent` 的「基本信息 / 所需资料 / 交付文件 / 费用包含 / 费用不含」段，再走人工行，内容仍是官网原文而不是自造。
5. `--skip-content-check` 在业务目录不可用（要 `HERMES_ALLOW_CONTENT_BYPASS=1`），不要试图用它过掉不一致。

## 三、追加手工行的脚本要幂等

`make_quotation.py` 若「每次运行都往 `queried_services.json` 里 append 一条手工行」，重跑一次就会变成两行、小计翻倍（build / verify 全绿，因为单内自洽）。append 前先按 `服务编码` 过滤掉旧条目：

```python
Q['services'] = [x for x in Q['services'] if x['服务编码'] != 'JJ02']
```

## 四、查 UAT（测试）环境的服务信息

UAT 与生产是两套独立数据，接口路径完全一致，只换 host：

```bash
BASE=https://uat.shanhaimap.com
curl -s "$BASE/apis/jeecg-app/app/product/pageList?pageNo=1&pageSize=2000" -o uat_all.json   # 全量目录，按 name 在本地过滤（keyword 参数不生效）
curl -s "$BASE/apis/jeecg-app/app/product/queryById?id=<产品id>" -o uat_prod.json
# aiCode 解析：POST $BASE/apis/jeecg-app/app/product/aiCode/resolve，body {"aiCodes":"<单条>"}
```

- UAT 收录与生产不同（实测 UAT 931 条、生产 1112 条），只在一侧出现的服务属正常。**UAT 独有的产品生产就没有，不能出报价单**——报价单只取生产 `server.shanhaimap.com`，UAT 的价一律不得写进客户单。
- 判断有没有 aiCode：在 `queryById` 全响应里搜 `aiCode`（0 命中＝各 SKU 都还没绑码）。**aiCode 不是产品 id、也不是 sku id**——拿这两类 id 去 resolve 一律返回「AI Code 无效」；没绑码就是读不到价，回给用户「需后台给每个 SKU 生成/绑定 aiCode」。
- 价目读 `skuList[].priceConfig`：`currencyCode`（IDR 时为 Rp）、`priceType`（1=阶梯价、0=固定价）、`unitPrice`、`stairPriceList[]`（`numFrom`/`numTo`，`numTo: -1` = 无上限；`unitPriceCNY/USD` 常为 0 或照抄主币种，不可当汇率折算用）、`taxFlag`、`minQuantity/maxQuantity/stepSize`。
- 测试库的阶梯常重叠或不合逻辑（0–2 与 ≥2、≤1 与 ≥1 同时覆盖 1 件；量级跳到 9 万亿），照接口原样报数，另起一句提示「价格与阶梯像测试值」；`content`/`pcContent` 为空、`publicContent` 只有占位值时直说「服务介绍为空」，不要把 `afterSalePolicy`/`invoiceRelated` 的通用模板当成服务内容。
- 交付口径：只回信息核对（产品 id、规格维度与 SKU 组合、币种、单价/阶梯、税标、内容空否、是否绑 aiCode、生产有没有这项），**不替 UAT 出报价单、不写 `quotation.json`**，并说明报价单目前只连生产。

## 五、代付／垫资类服务（房租代付、代缴美金等）

这类也是人工行（官网无编码，`manual_reason: 自定义行`），但**`price` 只写服务费，不写垫付本金**：用户给的「一共 Rp95,000,000 转给房东，其中租金 85,000,000、押金 10,000,000，另收 13% 手续费」→ `price` = 85,000,000 × 13% = 11,050,000（用户说「不含税」就是小计未税，VAT 照主体税率另加），本金/押金一行不列，写进行 `note` 与顶层 `notes`：

- 垫付总额、拆价（租金 + 押金）、还回条件（主体成立并开户后偿还本金 + 服务费）、押金归属与「未退还时谁承担连带责任」——原话里的责任条款要一字不漏写进 `notes`，这是客户签合同前要看的东西。
- `fees.include` 写服务费口径（「代付手续服务费（按代付租金 Rp85,000,000 的 13% 计）」），`fees.exclude` 写「代付本金与押金（另需偿还/由房东退还）、房东税费、银行转账手续费」。
- `process` 按时间线写（确认租约与房东信息 → 签代付协议 → 代付 → 交付付款凭证与房东收据 → 偿还本金 → 期满押金退还），`deliverables` 写付款凭证与房东收据。
- 客户栏给的是对接人（销售总监等个人名）时：照用户写法填 `customer_name`/`contact_name`，在 `_meta.description` 写明其对应的实际公司，交付时提示「正式出合同甲方一般是公司名，要改说一声」。

## 六、口径 `N 条`／`N 个` 的读法

「N 条」= N juta = Rp N,000,000。用户可能写成「142，560，000条」「360条」：带三位分节的长数字以**数字本身**为准（Rp142,560,000），「360条」= Rp360,000,000。一条服务同时给了总价和单价（「1500美金/份 × 6 份」）时 `price` 写合计、单价写进 `note`。价格与期间（几年）对不上时不要静默取一种：按最合理的读法出单，交付回复里一行一条写清「我按 X 理解，不对告诉我」，例如「3 年 × 120,000,000 → 合计 360,000,000」。
