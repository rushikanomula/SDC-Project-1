import shutil
import subprocess
import unittest


class BrowserEscapingTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node is required for the browser escaping check")
    def test_shared_escape_helper_handles_csv_markup(self):
        script = (
            "import fs from 'fs'; const source = fs.readFileSync('static/ui.js','utf8').split(String.fromCharCode(10)).slice(1).join(String.fromCharCode(10)); "
            "const {esc} = await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64')); "
            "const value = esc('<img src=x onerror=alert(1)> & \"quoted\"'); "
            "if (value.includes('<img') || !value.includes('&lt;img') || !value.includes('&quot;')) process.exit(1);"
        )
        result = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node is required for the reviewer rendering check")
    def test_reviewer_labels_escaped_in_history_and_form(self):
        script = r"""
import fs from 'fs';
const uri = text => 'data:text/javascript;base64,' + Buffer.from(text).toString('base64');
const ui = uri(fs.readFileSync('static/ui.js', 'utf8'));
const forms = uri(fs.readFileSync('static/forms.js', 'utf8').replace('"./ui.js"', JSON.stringify(ui)));
globalThis.location = {search: ''};
const workspace = fs.readFileSync('static/review-workspace.js', 'utf8')
    .replace('"./ui.js"', JSON.stringify(ui)).replace('"./forms.js"', JSON.stringify(forms));
const {eventList} = await import(uri(workspace));
const {reviewerFields} = await import(forms);
const name = '<img src=x onerror=alert(1)> "';
const history = eventList([{event_type:'Opened', status:'Pending', reviewer_name:name,
    reviewer_role:'Analyst', recorded_at:'2026-01-01T10:00:00'}], true);
const form = reviewerFields({reviewer_name:name, reviewer_role:'Analyst'});
if (history.includes('<img') || !history.includes('&lt;img') || !history.includes('Analyst (recorded)')) process.exit(1);
if (form.includes('<img') || !form.includes('&quot;') || !form.includes('maxlength="80"') || !form.includes('Role (recorded, not enforced)')) process.exit(2);
"""
        result = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
