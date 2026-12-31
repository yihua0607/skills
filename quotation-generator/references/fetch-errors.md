# 服务查询与错误排查

仅在 fetch、aiCode、接口结果或 `queried_services.json` 异常时读取。

## aiCode

- 只接受完整的 `服务名-19位数字编码`。
- 纯 19 位编码要求用户补服务名。
- 输入格式不合法时，先请用户核对原始编码，禁止截断、补位、猜码。
- 服务名中的空格必须与数据库一致，例如 `JSHK 账户维护` 不能写成 `JSHK账户维护`。
- 名称不匹配或编码无效时，请用户从对应规格详情页复制完整编码。不得从历史订单反查。
- 山海图分享链接（`#/products/productDetailInner?sharingRecordId=xxx`）里的 `sharingRecordId` 不是 aiCode，不能用于 resolve API（返回「AI Code 无效」），除 resolve 外的产品接口都需要登录。**不要反复尝试不同的 aiCode 组合**，直接告知用户分享链接不可用，要求提供完整 aiCode；若是规格化产品（如 ODI 按投资额/股东数定价），同时确认所选规格和价格。
- 只给服务编码（如 `ID1938`）时：`curl "https://server.shanhaimap.com/apis/jeecg-app/app/product/pageList?pageNo=1&pageSize=2000"` 全量拉取（`keyword` 参数不生效，本地按 `name` 过滤），再 `queryById?id=<产品id>` 读 `specList` / `skuList` 拿规格与价格；但成单仍必须拿到每个规格的完整 aiCode。
- **产品能查到、resolve 却一律「AI Code 无效」**：说明该产品尚未生成 aiCode（新上架常见）。不要继续试「产品名+skuId / 产品名+productId / 去前缀」等组合，直接请用户提供官网复制的完整 aiCode；确无 aiCode 时按「官网服务缺 aiCode」规则停止出单，不得手写服务行替代。
## 查询失败与补码

网络超时、HTTP 408、429 和服务端异常最多尝试 3 次。编码过期或无效时列出失败编码和原始错误，等待用户补码。不得搜索其他用户、历史单、同价产品或最长记录代替失败项。不得将失败的官网行改成人工行或手动把 success 改为 true。

部分失败时，原文件仍是失败状态。保留 stdout 到当前工作目录，未补齐前不得出单。续查时传入本单全部目标编码，只有用户明确要求减少服务时才能加 --allow-subset 并移除未完成项。使用不同输出名，避免 shell 在读取前截断旧文件。

~~~bash
python3 scripts/fetch_services.py --workdir "$WORKDIR" --resume "$WORKDIR/queried_services.json" "$VALID_CODE" "$NEW_CODE" > "$WORKDIR/retry.json"
~~~

成功后把 quotation.json 的 _meta.query_result_file 指向 retry.json。再次失败时从最新失败文件继续，仍用新的输出名。仅复用同一用户、同一目录且完整编码一致的成功项；合并结果沿用最早保留的查询时间。超过 24 小时、来源不明或未绑定目录时整批重新查询。仅旧版文件核对允许使用文件修改时间并提示，不可作为新查询证明。
- **同一 `code` 的多个码内容完全一致、只有价格不同时，不要自己编档位维度**：实测 ODI「地方新设」5 个价（28,000 / 30,000 / 40,000 / 50,000 / 面议）正文一字不差，价格维度的含义只在官网产品页的规格名里。处理：按用户点名的那个维度落档，交付回复里明说「这几个码正文一致、只有价格不同，我按 X 对应当前档；若你们是按 Y 分档（股东数/投资额），告诉我对应关系我重排」；用户若回一句「就都按股东数 2、各投资额单列」，即改成一维固定、另一维逐档列行的价格表（见 `quotation-docx-postprocessing` 的互斥档位配方）。
- **resolve 返回的 `aiCodes` 参数是字符串不是数组**：传 `{'aiCodes': ['服务名-编码']}` 会报 `Cannot deserialize value of type java.lang.String from Array value (token JsonToken.START_ARRAY)`，随后 `raw['result']` 为 None 触发 `TypeError: 'NoneType' object is not subscriptable`。要批量就把多个编码用英文逗号拼成一个字符串、或逐条循环传 `{'aiCodes': '服务名-编码'}`。

## 批量查询

多个 aiCode 可分参数或用英文逗号传入。脚本会按首次出现顺序去重，每批最多 20 个，并在合并后核对缺失、额外和重复结果。

- ⚠️ 把多个码用**换行**拼成一个 argv 传进去（`fetch_services.py "$(printf 'a-111\nb-222')"`）会被当成一个无效 aiCode：脚本不报错、`services` 为空，看着像「整批都过期」。逐个传独立参数（`'a-111' 'b-222'`）或用英文逗号拼。

完整 stdout 保存为 `queried_services.json`。不得把 stderr 合并进去。

## 失败边界

以下情况立即中断：

- API 顶层 `success: false`：原样展示 `message`。
- 任一服务内部失败：列出 aiCode 和原始错误，不得只用成功项继续。
- 顶层成功但没有服务。
- 服务详情为空，或仅返回“点击对应规格查看业务完整详情”等引导语。

价格面议或缺价不是 fetch 失败：先向用户要价；用户当次给了价就用它，**不得拿其他报价单里同一服务的价格直接顶替**（用户主动提供的历史价只能作为「参考价」告知、由用户确认）；用户没给价就按「价格面议」占位继续（`price` 0 + 成稿价格格写「价格面议」+ 备注逐项列待补）。

## stderr 污染 JSON

`markdownify` 缺失时，警告写到 stderr，正常 `>` 重定向不会污染 JSON。只有使用 `2>&1` 才会混入。

`convert_currency.py` 报 `Cannot read query result file` 时：

1. 首行不是 `{`：重新 fetch，只把 stdout 写入文件；如确需合流，按内容过滤 `^⚠️`。
2. 首行是 `{`：文件未写完整或 fetch 失败，重新查询。

不要用 `tail -n +2` 盲删首行，正常 JSON 第一行就是 `{`。

## 其他返回异常

- `Missing price or currency` / `Cannot parse price`：保留查询结果，向用户索取价格。
- Markdown 章节格式不一致：按 [edge-cases.md](edge-cases.md) 的“Markdown 章节格式不一致导致提取失败”处理。
- API 币种与服务编码明显矛盾：按 [currency-conversion.md](currency-conversion.md) 的“常见异常”处理，不得自行猜测。
