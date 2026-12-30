"""人工行留痕规则（2026-12-12）：没有 aiCode 的行必须声明 manual_reason。

背景：原先「ai_code 置 null + 删 _meta.query_result_file」就能把 aiCode 门禁与
内容核对一起关掉，build 只打两行 warning 照常出单。现在：
- 每行没有 ai_code 必须写 manual_reason（自定义行 / 面议行 / 同编码副本）；
- 带官网产品编码（ID0118、CN0201 …）的行只有「同编码副本」一种例外，
  且必须在 _meta.manual_rows 声明 scenario + source_query，source_query 要真实存在并覆盖这些编码。
"""
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

from scripts.quotation_schema import validate_and_normalize_data


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL_ROOT = ROOT
SAMPLE_QUERY = 'queried_services.sample.json'


class TestManualRows(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, 'examples', 'sample_quotation.json'), encoding='utf-8') as handle:
            self.data = json.load(handle)

    def _plain(self):
        """去掉示例自带的副本声明，回到「官网编码 + ai_code 置空」的原始绕法。"""
        data = copy.deepcopy(self.data)
        data['_meta'].pop('manual_rows', None)
        data['_meta'].pop('query_result_file', None)
        for service in data['services']:
            service['ai_code'] = None
            service.pop('manual_reason', None)
        return data

    # ── 1. 置空 ai_code 却不声明原因 → 拒绝（旧式绕过被堵）──
    def test_null_ai_code_without_reason_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'manual_reason'):
            validate_and_normalize_data(self._plain())

    # ── 2. 官网编码 + 「自定义行」+ 整单声明 → 允许（清单档位/沿用同族编码的人工行都走这条）──
    def test_official_code_with_declared_reason_is_allowed(self):
        data = self._plain()
        for service in data['services']:
            service['manual_reason'] = '自定义行'
        data['_meta']['manual_rows'] = {'scenario': '自定义行'}
        validate_and_normalize_data(data)

    # ── 2b. 逐行写了原因但整单没声明 → 仍然拒绝（「全部置空」必须整体留痕）──
    def test_all_manual_rows_require_order_level_declaration(self):
        data = self._plain()
        for service in data['services']:
            service['manual_reason'] = '自定义行'
        with self.assertRaisesRegex(ValueError, 'manual_rows'):
            validate_and_normalize_data(data)

    # ── 3. 真正的人工行（没有官网编码）→ 通过并保留原因 ──
    def test_manual_row_without_official_code_is_allowed(self):
        data = self._plain()
        data['services'] = [{
            'line_id': '1', 'ai_code': None, 'code': '——', 'name': '样品检测费',
            'quantity': 1, 'unit': '项', 'days': '-', 'price': '1,500',
            'note': '客户指定的第三方检测费，按实际发生结算。',
            'fees': {'include': ['检测服务费']},
            'process': ['送检'], 'deliverables': ['检测报告'], 'documents': ['样品'],
            'manual_reason': '自定义行',
        }]
        data['_meta']['manual_rows'] = {'scenario': '自定义行'}
        normalized = validate_and_normalize_data(data)
        self.assertEqual(normalized['services'][0]['manual_reason'], '自定义行')

    # ── 4. 非法取值 → 拒绝 ──
    def test_unknown_manual_reason_is_rejected(self):
        data = self._plain()
        data['services'][0]['manual_reason'] = '手工行'
        with self.assertRaisesRegex(ValueError, 'manual_reason must be one of'):
            validate_and_normalize_data(data)

    # ── 5. 同编码副本：声明齐全 → 通过 ──
    def test_replica_declaration_with_covering_source_query_is_allowed(self):
        data = self._plain()
        for service in data['services']:
            service['manual_reason'] = '同编码副本'
        data['_meta']['manual_rows'] = {
            'scenario': '同编码副本',
            'source_query': SAMPLE_QUERY,
        }
        validate_and_normalize_data(data)

    # ── 6. 副本但没写来源文件 → 拒绝 ──
    def test_replica_without_source_query_is_rejected(self):
        data = self._plain()
        for service in data['services']:
            service['manual_reason'] = '同编码副本'
        data['_meta']['manual_rows'] = {'scenario': '同编码副本'}
        with self.assertRaisesRegex(ValueError, 'source_query'):
            validate_and_normalize_data(data)

    # ── 7. 来源文件覆盖不到该编码 → 拒绝 ──
    def test_replica_source_query_must_cover_codes(self):
        data = self._plain()
        for service in data['services']:
            service['manual_reason'] = '同编码副本'
        data['_meta']['manual_rows'] = {
            'scenario': '同编码副本',
            'source_query': SAMPLE_QUERY,
        }
        data['services'][0]['code'] = 'ID9999'   # 示例查询文件里没有这个编码
        with self.assertRaisesRegex(ValueError, '未覆盖同编码副本的编码'):
            validate_and_normalize_data(data)

    # ── 8. 已有 aiCode 的行仍带着 manual_reason → 只告警、不阻断 ──
    def test_stale_manual_reason_on_aicode_row_only_warns(self):
        data = copy.deepcopy(self.data)
        data['services'][0]['ai_code'] = '公司注册-2098636528563453953'
        data['_meta']['query_result_file'] = SAMPLE_QUERY
        normalized = validate_and_normalize_data(data)
        self.assertTrue(any('manual_reason 已忽略' in w for w in normalized['warnings']))


class TestManualRowsBuildGate(unittest.TestCase):
    """build 侧同一道闸：官网编码行没有 aiCode 又没有副本声明 → exit 4、不出文档。"""

    def _run_build(self, data, tmpdir, output_name):
        data_path = os.path.join(tmpdir, 'quotation.json')
        with open(data_path, 'w', encoding='utf-8') as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        output = os.path.join(tmpdir, output_name)
        result = subprocess.run(
            [sys.executable, os.path.join(SKILL_ROOT, 'scripts', 'build_quotation.py'),
             '--entity', data['_meta']['applicable_entity'],
             '--data', data_path, '--output', output],
            capture_output=True, text=True, cwd=SKILL_ROOT,
        )
        return result, output

    def test_build_refuses_blank_ai_codes(self):
        with open(os.path.join(ROOT, 'examples', 'sample_quotation.json'), encoding='utf-8') as handle:
            data = json.load(handle)
        data['_meta'].pop('manual_rows', None)
        for service in data['services']:
            service['ai_code'] = None
            service.pop('manual_reason', None)
        with tempfile.TemporaryDirectory() as tmpdir:
            result, output = self._run_build(data, tmpdir, 'gate.docx')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(os.path.exists(output))
        self.assertIn('manual_reason', result.stdout + result.stderr)

    def test_build_accepts_declared_manual_rows_and_reports_them(self):
        with open(os.path.join(ROOT, 'examples', 'sample_quotation.json'), encoding='utf-8') as handle:
            data = json.load(handle)
        with tempfile.TemporaryDirectory() as tmpdir:
            result, output = self._run_build(data, tmpdir, 'ok.docx')
            generated = os.path.exists(output)
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn('同编码副本', result.stdout)
        self.assertTrue(generated)


if __name__ == '__main__':
    unittest.main()
