"""Regression checks for the row-total contract shared by fetch, FX and Word."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.fetch_services import normalize_record
from scripts.convert_currency import batch_convert


class LineTotalTests(unittest.TestCase):
    def test_api_and_currency_conversion_keep_quantity_in_total(self):
        record = normalize_record('商务签-1000000000000000001', True, 'ok', {
            'productName': '商务签', 'currencyCode': 'IDR', 'totalPrice': '14000000',
            'executeUnit': {'quantity': 2, 'unitName': '人'}, 'rateToCny': '2500',
        })
        self.assertEqual(record['服务数量'], 2)
        self.assertEqual(record['服务价格'], '14000000')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'query.json'
            path.write_text(json.dumps({'success': True, 'services': [record]}))
            self.assertEqual(batch_convert(str(path), 'RMB')[0]['converted'], '5600')

    def test_word_uses_prepared_line_total_once(self):
        # Unit prices are extended before writing JSON. Word receives totals only.
        for qty, unit, total in [(2, '人', 14000000), (4, '季度', 2000000 * 4),
                                 (12, '月', 25000000)]:
            with self.subTest(quantity=qty), tempfile.TemporaryDirectory() as tmp:
                data = json.loads((ROOT / 'examples/minimal_quotation.json').read_text())
                data['_meta'].update(applicable_entity='jakarta', target_currency='IDR')
                data['services'][0].update(quantity=qty, unit=unit, price=total)
                src, doc = Path(tmp)/'quotation.json', Path(tmp)/'output.docx'
                src.write_text(json.dumps(data))
                for tool, args in [('validate_data', []), ('build_quotation', ['--output', doc]),
                                   ('verify_quotation', ['--input', doc])]:
                    result = subprocess.run([sys.executable, '-B', ROOT/'scripts'/(tool+'.py'),
                                             '--entity', 'jakarta', '--data', src, *args],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                with ZipFile(doc) as z:
                    table = ET.fromstring(z.read('word/document.xml')).find('.//{*}tbl')
                matrix = [[''.join(t.text or '' for t in c.iterfind('.//{*}t'))
                           for c in r.findall('{*}tc')] for r in table.findall('{*}tr')]
                self.assertEqual(matrix[1][2:4], [f'{qty} {unit}', f'{total:,}'])
                self.assertIn(f'{total:,}', next(r for r in matrix if '小计' in ''.join(r)))
