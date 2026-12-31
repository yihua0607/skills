# 报价技能维护

仅在维护配置、数据结构或脚本时使用。

- 修改 `config/entities.json` 后运行 `python3 scripts/generate_docs.py`，再加 `--check` 检查。银行配置变化须运行 `tests/test_bank_info.py` 并覆盖全部主体和对应币种。
- 修改 schema 或校验规则时，同步 `examples/*.json` 和测试夹具。声明 `manual_rows.source_query` 的示例须提供配套查询文件或相应的 examples 回退。检查其他技能依赖的清单、分享链接与同编码副本流程，确保人工声明仍有效。
- 用 `python3 -m unittest discover -s tests` 跑全套测试，分别验证违规输入被拒和合法例外放行。
- 排查固定汇率时搜索全部 references，含未直接链接的文件。金额验证不证明历史汇率正确，须另与本次接口返回值比对。
- 业务会话不得使用 `--skip-content-check`。管理员例外需要管理员环境变量、`/opt/data/huaweicloud/` 下的数据并留痕。
