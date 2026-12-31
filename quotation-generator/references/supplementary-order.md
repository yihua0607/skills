# 补充订单

以用户提供的已签合同或协议为依据，沿用报价单格式。

1. 合同号使用用户指定增补号，未指定时给原合同号追加 `-1`。副标题标「补充」或「增补」。
2. 从签字页表格提取甲方公司名称，核对乙方主体（`word/document.xml` 中的 `PIHAK KEDUA / Nama`）。
3. 服务（Jasa）、单价（Harga Satuan）、数量及单位（Qty）、期间（Catatan）及计税公式（Subtotal、PPN、PPH、Total）以原合同的服务明细表为准。不得按前一轮话题推测，也不得挪用其他服务的价格。
4. 只列新增项，金额、增值税、总计仅计新增部分，付款条件沿用原协议（默认 100%）。
5. 顶层备注引用原合同明确排除该项的条款，说明补充计费依据，保留原协议的除外范围，如补缴税款、滞纳金、罚款及复议诉讼。行 `note` 末尾与顶层备注均注明本单服务期间和月数，明确原合同已覆盖且不重复计费的项目。

## 嵌入的服务清单

用 `zipfile.ZipFile(docx)` 提取 `word/embeddings/*.xlsx`，再打开其字节内容，读取 `xl/sharedStrings.xml` 和 `xl/worksheets/sheet*.xml` 还原单元格。无需临时安装 openpyxl。逐项核对 Jasa、Harga Satuan、Qty 和单位、Catatan、Subtotal、PPN、PPH 及 Total。依据 Catatan 区分原合同覆盖期间和增补期间。

## 原合同乙方未配置

- **合同乙方主体不在 `config/entities.json` 时**：不要随便套一个信头当没事。选**带 PPh23 扣减的那档**（`stc`，与原合同明细里的「PPH 所得税 2%」对得上）出单，税额照原合同公式（小计 + PPN 11% − PPh 2%），并在交付回复里明说「系统里没有 <乙方主体> 的信头模板，这份用的是 stc 信头，要换需管理员加主体」。
