# 官网内容核对（check_service_content）对齐要点

仅在写服务数据、核对报「缺条/多条」，或遇到同一 `code` 多规格时读取。

## 核对口径

`check_service_content.py` 把 `quotation.json` 与本次 `query_result_file` 逐条比对：

- 归一化：NFKC（全角→半角、兼容字符折叠）→ 去掉行首编号（`1.`、`（1）`、`a.`、`第X步`）→ 去掉所有空白 → `\` 变空格。
- **`documents` / `deliverables` / `process` 任一清单缺一条或多一条 = 退出码 1，禁止出单**；`fees.include` / `exclude` 与办理时间差异默认只告警（`--strict` 时费用项也阻断）。
- 归一化不等于「标点等价」：全角逗号 `，` 与顿号 `、` 与半角 `,` 是三个不同字符；全角冒号、括号的位置不同也会判缺条。**手抄清单是最常见的失败原因**。

正确做法是让脚本自己解析，再把结果原样落盘：

```python
import sys; sys.path.insert(0, '/opt/data/skills/quotation-generator')
from scripts.check_service_content import parse as parse_content
p = parse_content(record['服务内容'])   # record 来自本次 fetch 的 queried_services.json
# p = {'days','process','documents','deliverables','include','exclude'}
```

把 `p` 里的清单原样写进 `quotation.json`：不重新断行、不把子项合回父项、不改标点；`days` 写与原文一致的值（写成整数只产生告警，可接受，长说明移进服务 `note`）。

## 同编码双规格（同一个 `code`、两个 `ai_code`、内容不同）

核对脚本用 `{服务编码: 记录}` 建索引，**后一条覆盖前一条**；`quotation.json` 里两行同 `code` 时会同时与「最后一条」比对，其中一行必然「缺 N 条 / 多 N 条」→ build 退出码 3。`--skip-content-check` 需要管理员环境变量且数据必须在管理员目录，业务目录一律拒绝，不要尝试。

- 判据：两个 aiCode 的 `服务编码` 相同，但 `process` / `documents` 是两套（例：公司股东的文件走贸促会公证 30 个工作日、个人股东的个人授权书走线上视频公证 16 个工作日，价格相同）。
- 处理：**按规格拆成两张报价单**（拆单口径先与用户确认）。每张工作目录各放一份 `queried_services.json`，**只保留本单真正引用的服务记录**；被排除的记录另存 `queried_services_raw.json` 留档。
- 成稿里同名服务用「服务名-aiCode 末三位」区分（`…领事认证（含公证）-905` / `-290`），并在各自 `note` 首句写明适用规格（公司股东文件／个人股东文件）——客户才知道两份差别在哪。
- 价格相同的两个规格**也要分行**：合并成一行会让其中一类客户拿到错误的办理步骤和资料清单。

### 同一单里必须保留两行同 `code` 时：构建副本（不拆单）

用户要一张单里同时列同一编码的两个口径时，不要为了过核对把单拆开再合并——**逐行核对 + 走副本 build（必须留痕）**：

1. 复制本次 `queried_services.json`，每个变体各存一份只含该条记录的 `q_<变体>.json`，再从 `quotation.json` 复制出只含该变体行的 `check_rowN.json` 逐份跑 `check_service_content.py --data …`，每份都打印「核对通过」即证明数据没问题。
2. **正式 build 走副本**：复制 `quotation.json` 为 `quotation_build.json`，删 `_meta.query_result_file`、把各行 `ai_code` 置 `null`，**并给每一行加 `manual_reason: "同编码副本"`、在 `_meta.manual_rows` 声明 `{"scenario": "同编码副本", "source_query": "<完整查询结果文件名>"}`**（2026-12-12 起强制：没有这份声明，validate 会按「官网编码缺 aiCode」拒绝，build 退出码 4）——`source_query` 指向的完整查询结果必须真实存在且覆盖这些编码，它是这条例外的证据链。用它 build；`verify_quotation.py` 仍用完整 `quotation.json`。
3. 交付回复点明「这两行是同一编码的两个口径，客户二选一」，避免客户以为要付两次。

**无 aiCode 的其他人工行**（自定义行/面议行/清单档位/分享链接）同样必须写 `manual_reason`，取值见主文件「人工行必须写明原因」；整单全是人工行时还要在 `_meta.manual_rows` 写明 `scenario`。

## 「所需资料」出现在办理时间说明里 → parse 截错资料段

原文形如「办理时间：30个工作日（以上的办理时间以所需资料收集完全后开始算起。不包含快递时间）」时，`section()` 按**首次**出现的「所需资料」切段，`documents` 会被解析成「收集完全后开始算起。不包含快递时间）」这类残句。核对双方用同一 parse，所以 **build 能通过、validate/verify 全绿，只有 PDF 里的资料表能看到错误**。

- 识别：成稿「所需资料及信息清单」里某服务的资料列是办理时间的残句。
- 处理顺序：① 先把 `queried_services.json` 另存 `queried_services_raw.json` 留档；② 把源记录该处措辞收干净（「以所需资料收集完全后开始算起」→「以资料收集完全后开始算起」，语义不变）；③ `quotation.json` 的 `documents` 填按官网原文整理的正确条目（子项一行一条）；④ 重跑 build，确认打印「所需资料与接口一致（N 条）」。
- 交付前必须渲染看图：这类错误所有文字校验都查不出来。
