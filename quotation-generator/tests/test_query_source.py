import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone, date
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import fetch_services as fetch, query_source as q
from scripts.quotation_schema import validate_and_normalize_data

A, B, C = ('服务-' + str(1000000000000000000+i) for i in range(3))


def response(codes, bad=()):
    return dict(success=True, result={'items': [
        dict(aiCode=c, success=c not in bad, message='过期' if c in bad else 'ok',
             data={'productCode': 'ID0117', 'detail': '基本信息\n服务内容'}) for c in codes]})


class TestQuerySource(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.w = self.root / 'quote'
        self.w.mkdir()
        self.p = self.w / 'query.json'
        self.data = self.w / 'quotation.json'
        self.env = patch.dict(os.environ, {'HERMES_SESSION_USER_ID': ''})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(q._root.cache_clear)

    def run_fetch(self, codes, fn, resume=False, status=0, extra=()):
        args = ['fetch_services.py', '--workdir', str(self.w), *extra, *codes]
        if resume:
            args += ['--resume', str(self.p)]
        out = io.StringIO()
        with patch.object(sys, 'argv', args), patch.object(fetch, '_request_services_once', side_effect=fn), \
                redirect_stdout(out), redirect_stderr(io.StringIO()):
            try:
                fetch.main()
                result = 0
            except SystemExit as exit:
                result = exit.code
        self.assertEqual(result, status, out.getvalue()[:200])
        return json.loads(out.getvalue())

    def save_partial(self):
        d = self.run_fetch([A, B], lambda codes: response(codes, [B]), status=1)
        self.p.write_text(json.dumps(d))
        return d

    def test_resume_only_missing_preserves_time_and_order(self):
        d = self.save_partial()
        with self.assertRaises(ValueError):
            q.read_query(self.p)
        api = Mock(side_effect=response)
        out = self.run_fetch([C, A], api, resume=True)
        api.assert_called_once_with([C])
        self.assertEqual([r['原始输入'] for r in out['services']], [C,A])
        self.assertEqual(out['_query_meta']['fetched_at'],d['_query_meta']['fetched_at'])
        self.p.write_text(json.dumps(out))
        self.assertTrue(q.read_query(self.p)[0]['success'])

    def test_multiple_batches_recover_network_failure(self):
        codes = ['服务-' + str(1000000000000000000+i) for i in range(21)]
        d = self.run_fetch(codes, [response(codes[:20]), fetch.BatchError(
            {'success':False, 'message':'timeout', 'code':-1})], status=1)
        self.assertEqual(len(d['services']), 20)
        self.p.write_text(json.dumps(d))
        api = Mock(side_effect=response)
        out = self.run_fetch(codes,api,resume=True)
        api.assert_called_once_with(codes[-1:])
        self.assertEqual(len(out['services']),21)

    def test_network_error_on_retry_preserves_success(self):
        self.save_partial()
        d = self.run_fetch([A,C],[fetch.BatchError({'success':False,'message':'timeout'})],
                           resume=True,status=1)
        self.assertEqual(d['services'][0]['原始输入'],A)
        self.assertFalse(d['success'])

    def test_subset_requires_explicit_action(self):
        self.save_partial()
        self.run_fetch([A], [], resume=True,status=1)
        self.assertTrue(self.run_fetch([A], [], resume=True,extra=['--allow-subset'])['success'])

    def test_touch_does_not_reset_freshness(self):
        d = self.save_partial()
        d['_query_meta']['fetched_at'] = (datetime.now(timezone.utc)-timedelta(days=2)).isoformat()
        self.p.write_text(json.dumps(d))
        os.utime(self.p,None)
        self.run_fetch([A,B], [], resume=True,status=1)
        with self.assertRaisesRegex(ValueError,'过期'):
            q.read_query(self.p,partial=True,fresh=True)

    def test_owner_and_bound_directory(self):
        d = self.run_fetch([A],response)
        other = self.root / 'other.json'
        other.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,'目录'):
            q.read_query(other)
        d['_query_meta']['workspace_owner']='hermes:bob'
        self.p.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,'用户'):
            q.read_query(self.p)

    def test_hermes_session_boundary_even_for_legacy(self):
        month = self.root/'alice'/'quotation'/date.today().isoformat()[:7]
        month.mkdir(parents=True)
        result = Mock(stdout=json.dumps(dict(ok=True,dir=str(month))))
        with patch.dict(os.environ,{'HERMES_SESSION_USER_ID':'alice'}), \
                patch.object(q.subprocess,'run',return_value=result):
            self.assertEqual(q.checked_path(month/'q.json'),month/'q.json')
            with self.assertRaises(ValueError):
                q.checked_path(self.p)
            (month/'outside').symlink_to(self.w,target_is_directory=True)
            with self.assertRaises(ValueError):
                q.checked_path(month/'outside'/'q.json')

    def test_hermes_unavailable_is_not_local(self):
        with patch.dict(os.environ,{'HERMES_SESSION_USER_ID':'alice'}), \
                patch.object(q.subprocess,'run',side_effect=OSError()):
            with self.assertRaisesRegex(ValueError,'无法确认'):
                q.checked_path(self.p)

    def test_legacy_same_directory_only(self):
        self.p.write_text('{"services":[]}')
        self.assertEqual(q.read_query('query.json',self.data)[0]['services'],[])
        with self.assertRaises(ValueError):
            q.read_query(self.p,partial=True)

    def test_invalid_timestamp_no_legacy_fallback(self):
        d = self.run_fetch([A],response)
        for t in ['invalid',None,'2099-01-01T00:00:00+00:00']:
            d['_query_meta']['fetched_at']=t
            self.p.write_text(json.dumps(d))
            with self.assertRaises(ValueError):
                q.read_query(self.p)

    def test_traversal_symlink_hardlink_and_replica(self):
        other = self.root/'other.json'
        other.write_text('{"services":[{"服务编码":"ID1504"}]}')
        self.p.symlink_to(other)
        hard=self.w/'hard.json'
        os.link(other,hard)
        for name in [str(other),'../other.json',self.p.name,hard.name]:
            with self.assertRaises(ValueError):
                q.read_query(name,self.data)
            data=json.loads((Path(__file__).resolve().parents[1]/'examples/minimal_quotation.json').read_text())
            data['_meta']['manual_rows']['source_query']=name
            with self.assertRaisesRegex(ValueError,'source_query'):
                validate_and_normalize_data(data,str(self.data))

    def test_source_time_overrides_recent_file_time_in_checker(self):
        from scripts import check_service_content as checker
        d = self.run_fetch([A],response)
        d['_query_meta']['fetched_at']=(datetime.now(timezone.utc)-timedelta(days=2)).isoformat()
        self.p.write_text(json.dumps(d))
        self.data.write_text(json.dumps({'_meta':{'query_result_file':self.p.name}}))
        with patch.object(sys,'argv',['check','--data',str(self.data)]),redirect_stdout(io.StringIO()):
            self.assertEqual(checker.main(),1)

    def test_unchanged_price_with_different_code_never_reuses_data(self):
        self.save_partial()
        api=Mock(side_effect=response)
        self.run_fetch([A,C],api,resume=True)
        api.assert_called_once_with([C])

    def test_failed_response_not_recovered_by_changing_success_flag(self):
        d=self.save_partial()
        d['success']=True
        self.p.write_text(json.dumps(d))
        with self.assertRaises(ValueError):
            q.read_query(self.p)

    def test_empty_details_fail(self):
        empty=response([A])
        empty['result']['items'][0]['data']['detail']=''
        self.assertFalse(self.run_fetch([A],[empty],status=1)['success'])
