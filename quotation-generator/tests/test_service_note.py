import unittest
from scripts.service_note import summarize


class TestServiceNote(unittest.TestCase):
    def test_short(self):
        self.assertEqual(summarize('**基本信息**\n1. 有效期5年。\n**办理时间及流程**\n额外收费99元。')[0], '有效期5年。')

    def test_fees(self):
        source = '基本信息\n' + ''.join(f'第{i}项业务为客户提供相关资料的整理与咨询。' for i in range(20))
        note, _ = summarize(source + '包含5个经营范围，超出部分每个加收3,000,000印尼盾。')
        self.assertTrue(150 <= len(note) <= 200)
        self.assertIn('包含5个经营范围，超出部分每个加收3,000,000印尼盾。', note)

    def test_table(self):
        text = '基础信息\n|类别|金额|\n|---|---|\n|普通|120元|\n|加急|250元|'
        note, _ = summarize(text)
        self.assertIn('类别：加急，金额：250元', note)
        self.assertNotIn('|', note)

    def test_conditions(self):
        note, _ = summarize('基本信息：此项办理时间不含材料准备。\n手续费12.50美元。\n付款方式：预付30%。')
        self.assertIn('办理时间', note)
        self.assertIn('12.50美元', note)
        self.assertNotIn('预付', note)

    def test_prefix(self):
        note, _ = summarize('基本信息\n证书有效期为5年。', prefix='本次办理两项。')
        self.assertEqual(note, '本次办理两项。证书有效期为5年。')

    def test_missing(self):
        self.assertEqual(summarize('资料\n办理流程', '客户指定')[0], '客户指定')

    def test_fee_overflow(self):
        result, warnings = summarize('基本信息\n' + ''.join(f'第{i}项收费100元。' for i in range(40)))
        self.assertLessEqual(len(result), 200)
        self.assertTrue(any('未纳入' in w for w in warnings))
