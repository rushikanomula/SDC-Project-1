# Front-end review

The active rendering code in `static/` was reviewed for strings passed to `innerHTML`. The dormant access UI has been moved to `demo/archive/` and is not loaded.

| Data source | Rendering locations | Handling |
| --- | --- | --- |
| Customer country and origin | `app.js` list/detail; `forms.js` edit input; `insights.js` country table | `esc()` before HTML or attribute interpolation |
| Invoice number, stock code and product name | `app.js` order table; `ui.js` evidence card; `insights.js` product table; `forms.js` evidence options; `comparison.js` result | `esc()` before text/attribute interpolation |
| Review notes, note revisions, decision, disposition and error detail | `review-workspace.js`, `reports.js`, `ui.js` dialogs | `esc()` or the shared `formError()` helper before `innerHTML` |
| CSV file name and upload receipt | `ui.js` import dialog | File name uses `esc()`; counts use `num()` |
| Dates, quantities, prices and IDs | All views | Database timestamps are formatted, amounts use numeric formatters, and IDs are numeric route fields |
| Chart values | `charts.js` | A labelled canvas has a collapsible source-data table |

The shared escaping helper is exercised with hostile CSV-like markup in `tests/test_escape.py`. This is a source inspection plus unit check; browser automation and axe/Lighthouse were not available. Both pages have a keyboard skip link, a focusable main region, and labelled chart data. Modal dialogs use the browser's native `<dialog>.showModal()` behavior. No claim of a full keyboard or contrast audit is made here. Key CSS token pairs: muted text on surface 5.40:1, primary text on surface 8.66:1, light background on primary 8.16:1. The warm cancellation token on white is 3.36:1 and should not be used for small text without darkening.
