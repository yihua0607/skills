import unittest
from scripts.document_list import items, rows

class TestDocumentList(unittest.TestCase):
    def test_mixed_markers(self):
        lines = ['1. 股东资料：','A）个人作为股东','（1）护照','或：','B）公司作为股东','（1）营业执照','2. 注册地址']
        result = list(items(lines))
        self.assertEqual([x.marker for x in result], ['1.','（1）','a.','（2）','a.','2.'])
        self.assertEqual(result[3].text,'或：公司作为股东')
        self.assertTrue(result[3].heading)

    def test_groups_and_numbers(self):
        result = list(items(['公司作为股东','1. 公司文件','个人作为股东','1. 证件','2. 照片']))
        self.assertEqual([x.level for x in result], [0,1,0,1,1])
        self.assertEqual(list(items(['1.5 英寸照片']))[0].text,'1.5 英寸照片')

    def test_common_and_distinct(self):
        sample = [dict(name=name,code=code,documents=['1. 商业登记证','2. 公司章程','3. '+doc])
                  for name,code,doc in [('甲','A','护照原件'),('乙','B','护照扫描件')]]
        result = list(rows(sample))
        self.assertEqual([x.text for x in result[0][2]],['商业登记证','公司章程'])
        self.assertEqual(result[1][2][0].marker,'1.')
        self.assertEqual(result[2][2][0].text,'护照扫描件')
