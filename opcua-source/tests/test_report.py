import io
import json
import os
import unittest
from unittest.mock import patch
from opcua_lab.report import read_work_order, NoRedirect


class ReportTests(unittest.TestCase):
    def test_erp_request_is_get_and_returns_only_selected_fields(self):
        response=io.BytesIO(json.dumps({'data':{'name':'WO/1','qty':1200,'produced_qty':20,'unrelated':'omit'}}).encode())
        with patch.dict(os.environ,{'ERP_URL':'http://localhost:8080','ERP_API_KEY':'test-key','ERP_API_SECRET':'test-secret'}), patch('opcua_lab.report.build_opener') as opener:
            fetch=opener.return_value.open
            fetch.return_value=response
            result=read_work_order('WO/1')
            request=fetch.call_args.args[0]
            self.assertEqual(request.method,'GET')
            self.assertTrue(request.full_url.endswith('WO%2F1'))
            self.assertNotIn('unrelated',result)
            self.assertEqual(result['produced_qty'],20)

    def test_redirect_never_forwards_token(self):
        with self.assertRaises(ValueError):
            NoRedirect().redirect_request(None,None,302,'Moved',{},'https://another-host.invalid/')
