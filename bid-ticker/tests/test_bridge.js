// Offline test of the rendered Apps Script bridge (build/Code.gs) with a mocked SpreadsheetApp.
//   node tests/test_bridge.js build/Code.gs
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.argv[2] || 'build/Code.gs', 'utf8');
let fails = 0;
const check = (n, c) => { console.log((c ? 'PASS ' : 'FAIL ') + n); if (!c) fails++; };

function makeSheet(grid, gid, name) {
  // grid[r][c], r=0 is sheet row 1
  return {
    getSheetId: () => gid, getName: () => name,
    getParent: () => ({ getName: () => 'Test Spreadsheet', getSheets: () => [] }),
    getLastRow: () => grid.length, getLastColumn: () => Math.max(...grid.map(r => r.length)),
    getRange: (row, col, nr = 1, nc = 1) => ({
      getValues: () => Array.from({ length: nr }, (_, i) => Array.from({ length: nc }, (_, j) => (grid[row - 1 + i] || [])[col - 1 + j] ?? '')),
      getDisplayValues() { return this.getValues().map(r => r.map(String)); },
      setValue: v => { grid[row - 1][col - 1] = v; },
      getValue: () => grid[row - 1][col - 1],
    }),
  };
}

function run(cfgPatch, grid) {
  let code = src;
  // pin the mapping/layout this harness's mock grid uses, whatever the real render says
  code = code.replace(/COLUMNS:\s*\{[^\n]*\}/, 'COLUMNS: ' + JSON.stringify({ id: 'Ciphertext', postedAt: 'Posted At', status: 'Status', approved: 'Approved', title: 'Title', url: 'Job URL' }));
  cfgPatch = Object.assign({ HEADER_ROW: '1', NEWEST: "'top'", PEEK_ROWS: '15' }, cfgPatch);
  for (const [k, v] of Object.entries(cfgPatch)) code = code.replace(new RegExp(`(${k}:\\s*)[^,\\n]+`), `$1${v}`);
  const sheet = makeSheet(grid, 123, 'Jobs');
  const ss = { getSheets: () => [sheet], getSheetByName: n => (n === 'Jobs' ? sheet : null), getName: () => 'Test Spreadsheet' };
  sheet.getParent = () => ({ getName: () => 'Test Spreadsheet', getSheets: () => [sheet] });
  const ctx = {
    SpreadsheetApp: { openById: () => ss, flush: () => {} },
    LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) },
    ContentService: { MimeType: { JSON: 'json' }, createTextOutput: t => ({ setMimeType: () => JSON.parse(t) }) },
    Logger: { log() {} }, Date, JSON, String, Math, Object, Array, isNaN,
  };
  vm.createContext(ctx); vm.runInContext(code, ctx);
  const key = /KEY:\s*'([^']+)'/.exec(code)[1];
  return { call: p => ctx.doGet({ parameter: Object.assign({ key }, p) }), grid };
}

const now = Date.now(), M = 60000;
const H = ['Posted', 'Posted At', 'Title', 'Ciphertext', 'Status', 'Approved', 'Job URL'];
const topGrid = () => [H,
  ['', new Date(now - 2 * M), 'Newest job', '~new', 'Ready for review', false, 'u1'],
  ['', new Date(now - 30 * M), 'Older job', '~old', 'Ready for review', false, 'u2'],
  ['', new Date(now - 90 * M), 'Oldest', '~oldest', 'Drafting', true, 'u3']];

// ---- newest at top ----
let b = run({ TAB_GID: 'null', TAB_NAME: "'Jobs'", NEWEST: "'top'" }, topGrid());
check('wrong key rejected', b.call({ key: 'nope', action: 'peek' }).error === 'unauthorized');
check('ping', b.call({ action: 'ping' }).ok);
let pk = b.call({ action: 'peek' });
check('peek ok + meta', pk.ok && pk.meta.tab === 'Jobs' && pk.meta.approvedColumn === 'F');
check('top: newest first', pk.rows[0].id === '~new' && pk.rows[0].row === 2);
check('timestamps are epoch ms', Math.abs(pk.rows[0].postedAt - (now - 2 * M)) < 5);
check('approved parsed', pk.rows[2].approved === true && pk.rows[0].approved === false);
check('headers action', b.call({ action: 'headers' }).headers.includes('Ciphertext'));
check('tick non-newest refused', /no longer the newest/.test(b.call({ action: 'tick', id: '~old', requireNewest: 1 }).error));
check('tick wrong status refused', /status/.test(b.call({ action: 'tick', id: '~new', requireNewest: 1, requireStatus: 'Nope' }).error));
let t = b.call({ action: 'tick', id: '~new', requireNewest: 1, requireStatus: 'Ready for review' });
check('tick newest ok + verified', t.ok && t.row === 2 && t.verified && b.grid[1][5] === true);
check('double tick refused', b.call({ action: 'tick', id: '~new', requireNewest: 1 }).error === 'already ticked');
check('unknown id refused', /not found/.test(b.call({ action: 'tick', id: '~zzz' }).error));
check('string TRUE counts as ticked', (() => { const g = topGrid(); g[1][5] = 'TRUE'; return run({ TAB_GID: 'null', TAB_NAME: "'Jobs'" }, g).call({ action: 'peek' }).rows[0].approved; })());

// ---- newest at bottom, with trailing blank rows ----
const botGrid = [H,
  ['', new Date(now - 90 * M), 'Oldest', '~a', 'Ready for review', false, ''],
  ['', new Date(now - 30 * M), 'Older', '~b', 'Ready for review', false, ''],
  ['', new Date(now - 1 * M), 'Newest', '~c', 'Ready for review', false, ''],
  ['', '', '', '', '', false, ''], ['', '', '', '', '', false, '']];
b = run({ TAB_GID: '123', NEWEST: "'bottom'" }, botGrid);
pk = b.call({ action: 'peek' });
check('bottom: newest first, blanks ignored', pk.ok && pk.rows[0].id === '~c' && pk.rows[0].row === 4 && pk.rows.length === 3);
t = b.call({ action: 'tick', id: '~c', requireNewest: 1 });
check('bottom: tick writes the right row', t.ok && t.row === 4 && botGrid[3][5] === true && botGrid[2][5] === false);

// ---- error surfaces ----
b = run({ TAB_GID: '999' }, topGrid());
check('bad gid -> clear error', /gid 999 not found/.test(b.call({ action: 'peek' }).error));
const g2 = topGrid(); g2[0] = ['Posted At', 'Title', 'ID', 'Status', 'Approved'];
b = run({ TAB_GID: 'null', TAB_NAME: "''" }, g2);
check('missing column -> lists headers found', /Missing column\(s\): id = "Ciphertext".*Headers found/.test(b.call({ action: 'peek' }).error));

console.log(fails ? `\n${fails} FAILED` : '\nALL PASS'); process.exit(fails ? 1 : 0);
