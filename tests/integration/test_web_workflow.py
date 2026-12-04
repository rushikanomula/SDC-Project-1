"""Enable with RD_TEST_DB=isolated and MYSQLD_PATH; never touches an existing database."""

import os
import unittest


@unittest.skipUnless(
    os.getenv("RD_TEST_DB") == "isolated", "Set RD_TEST_DB=isolated for disposable MySQL checks"
)
class MySQLWebsiteTests(unittest.TestCase):
    def test_real_http_workflow_and_new_website_tools(self):
        import csv
        import io
        import json
        from urllib.request import urlopen

        from backend.db import connect
        from backend.migrations import upgrade
        from checks.verify_workflow import scratch_database, verify, verify_upload, web_server

        with scratch_database(), web_server() as base:
            verify(base)
            verify_upload(base)
            cn = connect()
            cur = cn.cursor(buffered=True)
            try:
                upgrade(cur)
                upgrade(cur)
                cn.commit()
            finally:
                cur.close()
                cn.close()
            with urlopen(base + "/api/insights/rule-sensitivity") as response:
                data = json.load(response)
            self.assertEqual([row["minutes"] for row in data["items"]], [15, 30, 60, 120])
            self.assertGreaterEqual(data["items"][2]["pairs"], 1)
            with urlopen(base + "/api/insights/review-timing") as response:
                data = json.load(response)
            self.assertTrue(data["items"])
            with urlopen(base + "/api/reviews/export.csv?scope=archived&q=12346") as response:
                rows = list(csv.DictReader(io.StringIO(response.read().decode("utf-8-sig"))))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["customer_id"], "12346")
