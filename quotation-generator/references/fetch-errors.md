# 服务查询与错误排查

仅在 fetch、aiCode、接口结果或 `queried_services.json` 异常时读取。

## aiCode

- 只接受完整的 `服务名-19位数字编码`。
- 纯 19 位编码要求用户补服务名。
- **用户贴来的码是 20 位（多粘了一位）**：fetch 报 `Cannot parse aiCode from input: … Expected 服务名-19位编码`。**一份带坏码的批次会整批失败**（`success:false`、其余有效码也没取回）——先把坏码摘出来单独报，其余码另起一次 fetch 照常取数（不要因为一个格式错的码把整单停掉）。坏码可试**去掉末位的 19 位截断码**再 fetch：fetch 成功只说明该码存在，**还要逐项核对返回的 `服务编码` / `服务名称` / `服务数量` / `服务单位` 与用户点名的服务一致**（同名服务常挂多档价/多规格），一致就用它出单并在回复里写明「你发的是 20 位、系统识别不了，我按同服务名的 19 位码 <码> 取数（IDxxxx，数量 N）；手上若是别的码发我重取」；对不上就回到「要用户给正确编码」，不要凑一个相近的码硬填。
- 服务名中的空格必须与数据库一致，例如 `JSHK 账户维护` 不能写成 `JSHK账户维护`。
- **「AI Code 无效」可能是名称对不上，不是码作废**：用户常把规格/说明写进括号后缀再拼码（「印尼公司银行开户（首席代表为印尼籍）-2137…」），而官网服务名往往不带这个括注（实为 `公司银行开户`）。这种情况 fetch 报「AI Code 无效」，**而只传 19 位编码给 resolve 也同样返回「AI Code 无效」**（该接口必须「服务名-编码」成对，纯码不能当有效性判据）。处置顺序：① 去掉括注、用基础服务名重试（同码不同名）；② 从站内存档搜同码的 `查询aiCode` / `服务名称` 看官网标准名；③ 仍失败才说「名称对不上」并请用户从产品页复制完整 aiCode。**不要把「名称不匹配」当成「编码失效」报给用户，更不要因此停单或改用别的服务**——用户听到码失效会去换服务，原本要的那项就丢了；真要建议替代也要先说明「码本身可能是好的、只是名称对不上」。
- 山海图分享链接（`#/products/productDetailInner?sharingRecordId=xxx`）里的 `sharingRecordId` 不是 aiCode，不能用于 resolve API（返回「AI Code 无效」），除 resolve 外的产品接口都需要登录。**不要反复尝试不同的 aiCode 组合**，直接告知用户分享链接不可用，要求提供完整 aiCode；若是规格化产品（如 ODI 按投资额/股东数定价），同时确认所选规格和价格。
- 只给服务编码（如 `ID1938`）时：`curl "https://server.shanhaimap.com/apis/jeecg-app/app/product/pageList?pageNo=1&pageSize=2000"` 全量拉取（`keyword` 参数不生效，本地按 `name` 过滤），再 `queryById?id=<产品id>` 读 `specList` / `skuList` 拿规格与价格；但成单仍必须拿到每个规格的完整 aiCode。
- **产品能查到、resolve 却一律「AI Code 无效」**：说明该产品尚未生成 aiCode（新上架常见）。不要继续试「产品名+skuId / 产品名+productId / 去前缀」等组合，直接请用户提供官网复制的完整 aiCode；确无 aiCode 时按「官网服务缺 aiCode」规则停止出单，不得手写服务行替代。
- **整批「AI Code 已过期，请前往产品详情页面重新生成」时不要猜价出单**：这批编码是官网重新生成后作废的旧码，`success:false` + 每行 `查询成功: false`。处理套路：① 把**全部失效编码按用户给的顺序列回**给他重新生成（用户会一次性贴回全量新码，不要一条条催）；② 顺手把每个服务在官网的**规格选项**一并列出来（如「仓库选址：租赁/买卖」「工作签：公司/代表处 × 新办理/身份转让 × 雅加达区内/区外」「API：API-U/API-P」），让他重新生成时确认所选规格——旧码里的 `specSnapshot` 已随码失效，拿不到他当初选的那档。
- **整批过期时可以从站内历史回捞同规格的新码再用它照常 fetch**（不是拿旧内容顶替）：扫全站存档 `*/quotation/*/*/queried_services.json`，按 `服务编码 + 服务价格` 配对，取 19 位码最大的那条 `原始输入`（`s['原始输入'].split('-')[-1]` 排序取最大），用它重新跑 `fetch_services.py` 拿**本次**内容——fetch 能成功就说明官网已按该码复核过，内容/价格仍是现取的，可以照常 build；仍报过期就回到上面「列回给用户重新生成」的套路。**必须价格一致才配对**：同一 `code` 常挂十几档价（本地/外资/代表处、区内/区外、新办/年审），抓错档就是报错价——不确定哪档时先按用户点名的规格去 `queryById` 的 `skuList` 对价。
- **用户原样重发的那批过期码，若整串 `查询aiCode` 在站内存档里能找到当时的原始记录（同串码＝同规格），直接用它出单，不必再回捞别的码**：按 `查询aiCode` 逐字相等检索（`glob('/opt/data/*/quotation/*/*/queried_services*.json')`，比按 `服务编码+服务价格` 配对更准——同串码就是用户当时选的那档，不会抓错档）；命中后把那些记录按 `服务编码` 过滤成一份新的 `queried_services.json`（顶层 `success`/`partial_failure` 顺带置 `true`/`false`），其余行照常，`check_service_content` 会按 `code` 对上。同一批全部命中就一次出完，不要逐项追问。交付回复必须写明「这 N 个码当前接口已过期，用的是它们在 <存档单日期> 有效期内的接口原文，价格与你口述的 X 一致；官网若已调价，把新码发我重取」——来源不能让客户自己猜。
- **同一 `code` 的多个码内容完全一致、只有价格不同时，不要自己编档位维度**：实测 ODI「地方新设」5 个价（28,000 / 30,000 / 40,000 / 50,000 / 面议）正文一字不差，价格维度的含义只在官网产品页的规格名里。处理：按用户点名的那个维度落档，交付回复里明说「这几个码正文一致、只有价格不同，我按 X 对应当前档；若你们是按 Y 分档（股东数/投资额），告诉我对应关系我重排」；用户若回一句「就都按股东数 2、各投资额单列」，即改成一维固定、另一维逐档列行的价格表（见 `quotation-docx-postprocessing` 的互斥档位配方）。
- **一批里个别码「AI Code 无效」、其余正常**：逐条重试一次确认不是振荡，仍无效就把失效的这几个按用户给的顺序列回（可顺便附上该服务在官网的规格，如「建筑技术专员：1 个 PJT 技术负责人 / 2 个 PJSK 技术专员」「8 份中国商事文件海牙认证」），其余有效项先把价格表给出来。**用户把同一批失效码原样重发**（说明他没重新生成）时不要每轮都再 fetch 一遍、也不要悄悄删掉这几行装作没看见：直说「这几个码仍是失效状态」，给两条路——① 重新生成后发我补入；② 如他说先出，可按该服务官网公开的标准价 × 常规配置计入，但必须在 `_meta.description` 与交付回复里逐项标明「官网码失效、按官网标准价暂计、待新码核价」，不得把暂计值说成官网已核价。
  - **暂计行的内容段要有来源才能过核对**：这几行仍带 `code`，`check_service_content.py` 会按 code 比对；把历史单里同 `code` 的查询记录（同规格）追加进本单 `queried_services.json`、顶层 `success` 置 `true`、`partial_failure` 置 `false`，否则 build 要报找不到该编码（按 `code` 建索引）。同一 `code` 出两行不同规格（如建筑技术专员 PJT / PJSK）时，两行各挂一条对应的历史记录，行名括号里标规格（`（技术证书：PJT 技术负责人）` / `（技术证书：PJSK 技术专员）`），交付回复里说明规格是常规配置假设。
- **产品页兜底（用户只报服务名 / 站内码已过期）**：`product/pageList?pageNo=&pageSize=&keyword=<服务名>`（**GET**，POST 返回 405）查 `id` / `specList`，`product/queryById?id=` 拿正文与规格。`skuList` 的 `price` 可以是 null，但 `minPriceForHomeCountry`（本币价）与 `minPrice`（人民币参考价）实测常带值（马来西亚变更财务年结日 500 MYR、新加坡 ODI 代报道 220 SGD，都与站内同服务先例价分毫不差）——**采用前必须与站内同服务先例价对上：金额一致才可用，对不上或字段为空就停下来问用户要码**，不能拿它当「官网已核价」。
  - 内容取哪份：优先该 `code` 在站内 `queried_services.json` 存档里的 **API 正文**（同编码取 `服务内容` 最长的一条，通常带「（国内政府盖章原件）」「（复印件）」这类完整限定）；产品页 `publicContent` 常是精简版（限定语被删），只作交叉确认。
  - 价格/内容来源写进 `_meta.description`，并在交付回复里说清「该项官网码已过期、按官网产品页标准价列示，有新码可发我做逐项核对版」。
  - 兜底行 `ai_code` 写 `null`（只保留 `code`），`_meta.query_result_file` 指向只含「本次实时取数行」的 `queried_services.json`；这样出来的单在 build 会因混排行被内容核对拦下，处置见 [content-check.md](content-check.md) 的「一单里部分服务无 aiCode」。
- **resolve 返回的 `aiCodes` 参数是字符串不是数组**：传 `{'aiCodes': ['服务名-编码']}` 会报 `Cannot deserialize value of type java.lang.String from Array value (token JsonToken.START_ARRAY)`，随后 `raw['result']` 为 None 触发 `TypeError: 'NoneType' object is not subscriptable`。要批量就把多个编码用英文逗号拼成一个字符串、或逐条循环传 `{'aiCodes': '服务名-编码'}`。
- **拼装/合并 `queried_services.json` 后要修顶层 `success`**：把旧记录并进新查询结果（新码失效、沿用同服务旧记录时）若原文件带 `success: false` / `partial_failure: true`，validate 会报 `_meta.query_result_file reports failure: ok` 直接拦住 build——补上缺失记录后把 `success` 置 `true`、`partial_failure` 置 `false`，再跑 validate。前提是每一行服务确实都有一条与其 `code` 对应的记录可供 `check_service_content.py` 核对。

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

价格面议或缺价不是 fetch 失败：先向用户要价；用户当次给了价就用它，**不得拿其他报价单里同一服务的价格直接顶替**（历史价只能作为「参考价」告知、由用户确认）；用户没给价就按「价格面议」占位继续（`price` 0 + 成稿价格格写「价格面议」+ 备注逐项列待补）。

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
