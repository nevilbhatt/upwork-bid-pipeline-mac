// Local stand-in for the Google web app, for end-to-end testing without Google.
// Serves the rendered build/Code.gs (mocked SpreadsheetApp) at http://127.0.0.1:<port>/exec
//   node tests/fake_bridge.js build/Code.gs 47900
const fs = require('fs'), vm = require('vm'), http = require('http'), url = require('url');
const src = fs.readFileSync(process.argv[2] || 'build/Code.gs', 'utf8'), port = +(process.argv[3] || 47900);
const now = Date.now(), M = 60000;
const grid = [['Posted', 'Posted At', 'Title', 'Ciphertext', 'Status', 'Score', 'Bid', 'Feed', 'Job URL', 'Approved'],
  ['', new Date(now - 1 * M), 'Fresh test job (fake bridge)', '~fresh', 'Ready for review', '9', '$40/hr', 'Test feed', 'https://example.com/1', false],
  ['', new Date(now - 40 * M), 'Older test job', '~older', 'Ready for review', '7', '$500 fixed', 'Test feed', 'https://example.com/2', false],
  ['', new Date(now - 200 * M), 'Oldest test job', '~oldest', 'Submitted', '8', '$30/hr', 'Test feed', 'https://example.com/3', true]];
const sheet = {
  getSheetId: () => 0, getName: () => 'Jobs', getLastRow: () => grid.length, getLastColumn: () => grid[0].length,
  getRange: (r, c, nr = 1, nc = 1) => ({
    getValues: () => Array.from({ length: nr }, (_, i) => Array.from({ length: nc }, (_, j) => (grid[r - 1 + i] || [])[c - 1 + j] ?? '')),
    getDisplayValues() { return this.getValues().map(x => x.map(String)); },
    setValue: v => { grid[r - 1][c - 1] = v; console.log(`WRITE row ${r} col ${c} = ${v}`); }, getValue: () => grid[r - 1][c - 1] }),
};
const ss = { getSheets: () => [sheet], getSheetByName: () => sheet, getName: () => 'Fake Spreadsheet' };
sheet.getParent = () => ({ getName: () => 'Fake Spreadsheet', getSheets: () => [sheet] });
const ctx = { SpreadsheetApp: { openById: () => ss, flush() {} }, LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) },
  ContentService: { MimeType: { JSON: 1 }, createTextOutput: t => ({ setMimeType: () => t }) }, Logger: { log() {} },
  Date, JSON, String, Math, Object, Array, isNaN };
vm.createContext(ctx); vm.runInContext(src, ctx);
http.createServer((req, res) => {
  const q = url.parse(req.url, true);
  if (q.pathname === '/add') {   // simulate a new row landing at the top: /add?age=1
    grid.splice(1, 0, ['', new Date(Date.now() - (+q.query.age || 0) * M), 'New row ' + Date.now() % 1e5, '~' + Date.now(), q.query.status || 'Ready for review', '8', '$1', 'Test feed', 'https://example.com', false]);
    res.end('added'); return;
  }
  res.setHeader('Content-Type', 'application/json'); res.end(ctx.doGet({ parameter: q.query }));
}).listen(port, '127.0.0.1', () => console.log('fake bridge on ' + port));
