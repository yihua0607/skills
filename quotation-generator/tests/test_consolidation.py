import unittest
from scripts.consolidation import fee_rows, document_rows, check_tables

class ConsolidationTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(code='A',name='注册',fees=dict(include=['服务费'],exclude=['资料快递费（国际）']),
                 documents=['1. 商业登记证','2. 护照（原件）']),
            dict(code='B',name='签证',fees=dict(include=['服务费','本地快递费'],exclude=['国际快递费']),
                 documents=['1. 公司证件：','（1）商业登记证','（2）税卡','2. 个人证件：','（1）护照（扫描件）']),
            dict(code='C',name='代办',fees=dict(include=['国际快递费'],exclude=['服务费（区外）']),
                 documents=['1. 股东证件：','（1）商业登记证'])]

    def test_scope_and_direction(self):
        f = fee_rows(self.rows)
        self.assertIn(('第 1、2 项','服务费','国际快递费'),f)
        self.assertIn(('3. 代办','国际快递费','服务费（区外）'),f)
        self.assertIn(('2. 签证','本地快递费','—'),f)

    def test_preserve_owner_and_conditions(self):
        d = document_rows(self.rows)
        self.assertEqual(d[0],('共用','第 1、2 项',['商业登记证']))
        self.assertIn('商业登记证',str(d[-1]))
        self.assertIn('护照（扫描件）',str(d[2]))
        self.assertIn('护照（原件）',str(d[1]))

    def test_detect_tampering(self):
        f = fee_rows(self.rows)
        d = [(a,b,''.join(c)) for a,b,c in document_rows(self.rows,legacy=True)]
        self.assertFalse(check_tables(f,d,self.rows))
        self.assertEqual(len(check_tables(f[1:],d[1:],self.rows)),2)

    def test_notes_and_terms(self):
        from scripts.consolidation import clean_note, clauses
        old = '各项价格均为所列数量的合计金额，PPN 在汇总栏单列。'
        self.assertEqual(clean_note(old), '')
        self.assertEqual(clean_note(old+'客户自付邮费。'), '客户自付邮费。')
        terms = list(clauses(self.rows))
        self.assertEqual([p for p,t in terms if not t],
                         ['1、费用包含','2、费用不含','3、各项服务的特殊费用'])
        self.assertIn(('代办　','包含国际快递费。不含服务费（区外）。'),terms)
