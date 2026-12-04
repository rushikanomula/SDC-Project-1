"""Execute the real frontend helpers under Node to guard website rendering and copy."""

import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node is required for frontend helper checks")
class WebRenderingTests(unittest.TestCase):
    def run_script(self, body):
        setup = r"""
import fs from 'fs';
const uri = text => 'data:text/javascript;base64,' + Buffer.from(text).toString('base64');
const uiSource = fs.readFileSync('static/ui.js', 'utf8');
const uiUri = uri(uiSource);
const ui = await import(uiUri);
const text = '<img src=x onerror=alert(1)> & "quoted"';
"""
        result = subprocess.run(
            ["node", "--input-type=module", "-e", setup + body],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_upload_database_and_review_text_escape_in_shared_helpers(self):
        self.run_script(r"""
for (const value of [text, 'United <Kingdom>', 'Stock "A"', '=Formula & value']) {
  const evidence = ui.evidenceBox({sale:{invoice_type:'Sale', invoice_no:value,
     occurred_at:'2011-01-18T10:01:00', stock_code:value, product_name:value, quantity:1, unit_price:1}});
  const error = ui.formError(value);
  const options = ui.opts([value], value);
  if (evidence.includes('<img') || error.includes('<img') || options.includes('<img')) process.exit(1);
  if (ui.esc(value).includes('"') || ui.esc(value).includes('<')) process.exit(2);
}
""")

    def test_local_fallback_notice_uses_saved_versions(self):
        self.run_script(r"""
if (ui.analysisNotice({model_version:'Local model'})) process.exit(1);
for (const saved of [{model_version:'Hosted unavailable · file'}, {before:{version:'Hosted unavailable · file'}}, {after:{version:'Hosted unavailable · file'}}]) {
 const output = ui.analysisNotice(saved);
 if (!output.includes('Local analysis used') || !output.includes('role="status"')) process.exit(2);
}
""")

    def test_insights_tables_escape_labels_and_handle_empty_results(self):
        self.run_script(r"""
const source = fs.readFileSync('static/insights.js','utf8').replace('"./ui.js"', JSON.stringify(uiUri));
const {timingTable,sensitivityTable} = await import(uri(source));
if (!timingTable([]).includes('No closed reviews yet')) process.exit(1);
const output = timingTable([{priority:text, disposition:text, count:1, median_hours:2}]);
if (output.includes('<img') || !output.includes('&lt;img')) process.exit(2);
const windows = sensitivityTable([{minutes:60,pairs:1,customers:1}],60);
if (!windows.includes('default') || !windows.includes('class="selected"')) process.exit(3);
""")

    def test_cluster_id_does_not_assign_return_activity_label(self):
        self.run_script(r"""
const source = fs.readFileSync('static/reports.js','utf8');
const match = source.match(/function profileStatus\([\s\S]*?\n}\n/);
if (!match) throw Error('Missing profile helper');
const profileStatus = new Function(match[0] + '; return profileStatus;')();
const low = profileStatus({cluster_label:1,evidence:{behaviour:{values:{UnitReturnRate:0,CancellationInvoiceRate:0}}}});
const high = profileStatus({cluster_label:0,evidence:{behaviour:{values:{UnitReturnRate:1,CancellationInvoiceRate:0}}}});
if (low.tone !== 'low' || high.tone !== 'high') process.exit(1);
if (profileStatus({cluster_label:1}).tone !== 'neutral') process.exit(2);
""")
