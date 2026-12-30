# 报价单印尼语版（在中文成稿上逐段映射翻译）

适用：用户说「弄一份印尼语的」「来印尼文版」。目标＝一份页眉、表格、条款、签名栏与中文版完全一致，文字全部印尼语的 `.docx`。

**不要重建文档，也不要把 `quotation.json` 各字段译成印尼语后重 build**：标签行、表头、条款、银行行都属于模板固定中文，build 出来仍是中文。做法＝先出中文成稿并让它全绿，再在成稿上做逐段文本替换。

## 步骤

1. 中文成稿必须是 validate → build → verify 全绿的那一份；译完**不再动任何数字**。
2. dump 段落：按 `doc.paragraphs` + 每张表每行每格（含嵌套表）的顺序取非空 `p.text.strip()`，用 `p._element.getroottree().getpath(p._element)` 去重，落 `dump.json`（带序号便于逐条核对）。
3. 写译文表 `T`：与 dump **同序、同长度**的印尼语字符串，`M = dict(zip(dump, T))` 并 `assert len(dump) == len(T)`。重复文案会自然折叠成更少的键（实测 122 条 dump → 113 个唯一键），替换后命中的段落数应等于 dump 条数。
4. 应用时保住格式：只写 `runs[0].text`、删掉其余 run，并移除首个 run 上的 `w:caps`（否则合同号/大写属性残留）；无 run 的段落 `add_run`。
5. 术语固定（别自创）：`Nama Perusahaan` / `Kontak Person` / `Informasi Kontak` / `Tanggal Penawaran: <d Month yyyy>` / `No. Kontrak` / `1. Uraian Layanan` / `*Catatan:` / `Biaya termasuk:` / `Biaya tidak termasuk:` / `No. ｜ Uraian Layanan ｜ Jumlah ｜ Harga (Rupiah) ｜ Catatan` / `Subtotal` / `PPN 11%` / `Total Termasuk Pajak` / `Waktu Pengerjaan` / `Proses` / `Dokumen Diserahkan Setelah Layanan Selesai` / `Dokumen dan Informasi yang Dibutuhkan` / `Langkah N: …` / `Penawar: <姓名>` / `Penerima Penawaran:`。服务名保留「IDxxxx-」编码前缀；公司名、银行、SWIFT、地址与 KTP / NPWP / NIB / PKKPR / PPN 等机构缩写不译。
6. 自检：脚本必须打印「残留中文段落 0」；再转 PDF 用 `re.search(r'[\u4e00-\u9fff]', 全文)` 复核（表格单元格里的中文最容易漏）。
7. 业务口径必须同步译全：金额、办理天数、含几个经营范围与超出单价、前置条件、区域差异——客户拿印尼语版就是拿去用的，不能只有中文版带这些备注。

## 坑

- **表头断词**：印尼语表头比中文长，译完常出 `No` / `.`、`Jumla` / `h`、`Pengerja` / `n` 这类劈词。译完必须加一步改列宽（`tblGrid` 的 `gridCol` 与每行 `tcW` 同步改、总和不变），宽度取法见 `docx-page-flow-fixes` 的「对照式双语成稿的分页与列宽」。改完**重新渲染目检**，只查文本查不出劈词。实测可用值（总宽不变、只重新分配）：服务内容表 `[560, 2400, 900, 1900, 4274]`（原 431/2714/765/1835/4289，解决 `No.` 与 `Jumlah` 劈词）、流程表 `[596, 2150, 1300, 3350, 2671]`（原 596/2249/872/3679/2671，解决 `Waktu Pengerjaan` 尾字母掉行；给到 1150 仍差一个字母）。**顺序固定：translate → 改列宽**；translate 一律从中文底稿重新另存，所以任何一次重跑 translate 之后都必须重跑改列宽脚本（否则列宽回退、表头又断词）。
- **页数会增加**：印尼语比中文长约三成（中文 4 页 → 印尼语 5 页属正常）；不要为压页删条款，末页签名块必须完整（以 `PT. SHAN HAI MAP` 收尾）。
- `verify_quotation.py` 按中文标签匹配，对译文版必然报缺标签——它只跑在中文成稿上。印尼语版做结构检查（`fix-docx-content-types.py --check`）+ PDF 目检：页眉、金额三行、签名块、无残留中文。
