# 币种与汇率换算

仅在切换币种、追加不同币种服务或排查换算差异时读取。

## 核心规则

- 一律使用 `scripts/convert_currency.py`，禁止心算。
- 汇率来自 `queried_services.json`、原报价留档或用户明确提供。
- **汇率每次现场取，绝不用记忆值（刘旭 2026-12-12 定）**：汇率随行市持续变动，任何写死的数字隔几周就会让人民币价差出 10% 以上。一律取本单 `fetch_services.py` 返回的 `人民币兑换服务币种汇率` / `美元兑换服务币种汇率`；不得用记忆值、上一单的汇率、旧单 `_meta.exchange_rates` 里的历史值，也不得套用文档里出现过的数字。**本文与各 reference 里出现的具体汇率数字都只是当时的算术/先例示例**，不能当作当前汇率使用（旧单汇率只可用于事后核对差额）。
- 汇率必须为有限正数；拒绝 0、负数、NaN 和 Infinity。
- 换算结果一律 `ROUND_HALF_UP`：**行价（不含税）取整**；由税率算出的增值税 / 销售税与含税总计保留 2 位小数（IDR / VND 取整到整数）。
- 换算依据写入 `_meta`，不得写进客户可见备注。
- **报价币种政策（2026-12-02 刘旭定）：服务所在主体的本币 + CNY（RMB）+ USD，就这三种**。例：印尼服务 → IDR / CNY / USD；越南服务 → VND / CNY / USD；中国服务 → CNY / USD；泰国 → THB / CNY / USD；马来 → MYR / CNY / USD；新加坡 → SGD / CNY / USD。**外币只有 CNY 和 USD**，不接受第三种外币（如用 SGD 报印尼服务、用 THB 报越南服务都属错单）。
- 落地以 `config/entities.json` 每个主体的 `allowed_currencies` 为准（`build` / `validate` 会校验并拒绝越界币种）：中国系主体是 `RMB / USD`；印尼系五个主体（jakarta / sci / deyin / slf / stc）均为 `IDR / RMB / USD`；泰国 / 越南 / 埃及 / 马来 / 新加坡各为「本币 + RMB + USD」。**德音、丝路财税自 2026-12-02 起开放人民币报价**（德音人民币走 BNI 外币账户 2051075234，丝路财税与印尼盾同一 BCA 账户）。要新增主体或币种找刘旭改配置，不要自己动 `entities.json`。
- 用户要求「按泰铢 / 埃镑 / 越南盾 / 马币 / 新币报价」时：那是**本币报价**，该主体支持就直接报；若客户要的币种不在该主体允许范围内（如要美金主体报人民币、或要第三种外币），如实说明限制并让其选本币 / CNY / USD，原价（「原报价 … 埃镑」）写进各服务 `note`。

`rateToCny` 表示 `1 CNY = N 服务币种`；`rateToUsd` 表示 `1 USD = N 服务币种`。

## 查当前汇率（被问「印尼产品用人民币报价汇率是多少」时）

不要凭记忆、也不要翻旧单的 `_meta.exchange_rates`：`rateToCny` 随行市持续变动，相隔数周同一服务折出的人民币价就能差 10% 以上，**任何写死的数字都会过时**。现场取一次实价：

1. **别用文档里的示例 aiCode**：本技能主文件 / `examples/` / 各 reference 里出现的 aiCode 基本都已作废，直接 fetch 只会回 `AI Code 已过期，请前往产品详情页面重新生成`，拿不到汇率。
2. 从最近更新的真实查询结果里取一个有效码：按 mtime 倒序列出 `<用户目录>/quotation/YYYY-MM/*/queried_services.json`，挑 `success: true` 且 `服务币种 == IDR` 的记录，用它的 `查询aiCode`；同一条记录里带着当时的汇率，可与新拉的值对比确认是否已变。
3. `python3 scripts/fetch_services.py '<服务名-19位码>'` → 读 `人民币兑换服务币种汇率` 与 `美元兑换服务币种汇率`。
4. 回复给三样：① `1 CNY = N 印尼盾`；② 换算方向（印尼盾价 **÷ N**、结果取整）；③ 2–3 个常见服务的换算样例（含取整结果），并提醒同事**别沿用旧单里的汇率**。

人民币定价服务（`CN` 编码）本行 `rateToCny` 恒为 `1.0`，不能当整单汇率用（口径见上节）。

## 常用命令

```bash
# 整批换算
python3 scripts/convert_currency.py \
  --query-result "$WORKDIR/queried_services.json" \
  --to RMB --json-only

# 单笔换算
python3 scripts/convert_currency.py \
  --amount 250000000 --from IDR --to RMB \
  --rateToCny <查询结果中的汇率> --json-only
```

## 换算方向

| 场景 | 处理 |
|------|------|
| 外币 → RMB | 除以该外币的 `rateToCny` |
| 外币 → USD | 除以该外币的 `rateToUsd` |
| RMB/USD → 外币 | 使用同一汇率反向相乘 |
| RMB ↔ USD | 使用一条外币的 `rateToCny` 与 `rateToUsd` 做桥接 |
| 外币 → 外币 | API 没有直接汇率，向用户索取 `1 from = N to`，传 `--cross-rate N`；用户给的是反向汇率（1 to = M from）时取 `1/M` |
| 源币种 = 目标币种 | identity，不换算 |

`rateToCny` / `rateToUsd` 的定义是「外币 ↔ 人民币 / 美元」，所以两侧都不是人民币或美元时（如 THB→VND、MYR→SGD）API 没有汇率数据，脚本会拒绝并提示索取——**必须问用户，不得自己估**。

8 个币种之外的其他币种（如 HKD）只有在显式传 `--rateToCny` / `--rateToUsd` 时才放行；不传则报 `Unknown ... currency`。

## 价格写入

API `服务价格` 已是包含数量的行项总价。`convert_currency.py` 的结果直接写入 `services[].price`，不得再乘 `quantity`。

## 常见异常

- 换算后与官网差 1：脚本按 `ROUND_HALF_UP` 取整（18,400,000 ÷ 2,250 = **8,178**；这里的 2,250 只是算术示例，实际一律用本单 `rateToCny`），不是截断。先与用户确认采用哪个口径，**不要自行改写已交付价格**。
- `rateToCny=1.0` 且标记为 IDR：可能实际是 RMB 定价，展示异常并让用户选择币种。
- IDR 的 `rateToCny` 异常低（如 0.6、4.0 而非千级），且服务编码是 MY/VN/SG/TH/EG 等前缀：可能币种标记错误。**向用户展示异常**，结合服务编码前缀与同批服务汇率的币种一致性判断真实币种，确认后按实际币种换算，并在 `_meta` 注明该异常及判断依据。
- 新加坡元报价：SGD 服务可直接报价；IDR/THB 等转 SGD 属外币→外币，需要 `cross-rate`。
