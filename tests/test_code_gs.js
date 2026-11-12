// Offline tests for the sheet script (apps-script/Code.gs.template), against an in-memory mock
// of Google's services. No Google account, no network.  Run:  node tests/test_code_gs.js
'use strict';
const fs = require('fs'), path = require('path'), assert = require('assert');
const { makeEnv } = require('./gas_mock');

const TEMPLATE = fs.readFileSync(path.join(__dirname, '..', 'apps-script', 'Code.gs.template'), 'utf8');
const HOOK = 'hookkey_ABCDEFGHJKLMNPQRSTUV', PIPE = 'pipekey_ABCDEFGHJKLMNPQRSTUV';
function render(over = {}) {
  const v = Object.assign({
    SHEET_ID: 'LIVE_SHEET_ID_0123456789', PIPELINE_KEY: PIPE, HOOK_KEY: HOOK, OWNER_NAME: 'Sam K.',
    NTFY_TOPIC: 'ubp-test', NTFY_HEALTH_TOPIC: 'ubp-test-health', ARCHIVE_NAME: 'Test ARCHIVE',
    MAX_JOB_AGE_HOURS: '6', UPHUNT_SILENT_HOURS: '3', LOW_RATE_MAX: '15', STRONG_RATING: '4.5', STRONG_SPEND: '10000'
  }, over);
  let s = TEMPLATE;
  Object.keys(v).forEach(k => { s = s.split('{{' + k + '}}').join(v[k]); });
  const left = s.match(/\{\{[A-Z_]+\}\}/g);
  if (left) throw new Error('unfilled: ' + left.join(','));
  return s;
}

const M = 60000, H = 3600000;
let jobN = 0;
function upjob(over = {}) {
  jobN++;
  return Object.assign({
    ciphertext: '~01test' + jobN, jobUrl: 'https://www.upwork.com/jobs/~01test' + jobN,
    title: 'Shopify store speed fix ' + jobN, description: 'Our Shopify store is slow. Job number ' + jobN + '.',
    publishTime: new Date(Date.now() - 2 * M).toISOString(), jobListenerName: 'Test feed', matchingScore: 8,
    jobType: 'HOURLY', budget: { hourlyMin: 30, hourlyMax: 50 },
    client: { location: { country: 'United States' }, stats: { score: 4.9, totalAssignments: 12, totalCharges: { amount: 25000 } }, paymentMethodVerified: true },
    skills: [{ name: 'Shopify' }], screeningQuestions: [{ position: 0, question: 'Have you done this before?' }]
  }, over);
}

function setupEnv(over) {
  const env = makeEnv(render(over));
  env.ctx.installAll();
  env.jobs = env.live.getSheets()[0];
  env.hook = (job, k = HOOK) => JSON.parse(env.ctx.doPost({ postData: { contents: JSON.stringify(job) }, parameter: { k } }).getContent());
  env.q = body => JSON.parse(env.ctx.doPost({ postData: { contents: JSON.stringify(Object.assign({ key: PIPE, host: 'TEST', role: body.role || 'draft' }, body)) }, parameter: {} }).getContent());
  return env;
}

const tests = [];
const test = (name, fn) => tests.push([name, fn]);

// ---------- layout ----------
test('installAll lays out a new sheet: timers in A and B, data from C', () => {
  const e = setupEnv();
  const j = e.jobs;
  assert.strictEqual(j.getName(), 'Jobs');
  assert.strictEqual(j.cell(1, 3), 'Received');
  assert.strictEqual(j.cell(1, 4), 'Posted At');
  assert.strictEqual(j.colOf('Status'), 19);
  assert.match(e.jobs.formulas['1,1'], /^=ARRAYFORMULA\(IF\(ROW\(D:D\)=1,"Posted"/);
  assert.match(e.jobs.formulas['1,2'], /ROW\(C:C\)=1,"In sheet"/);
  assert.ok(j.hidden.has(3) && j.hidden.has(4), 'date columns hidden');
  assert.strictEqual(j.frozen, 1);
  assert.strictEqual(j.cf.length, 3);
  assert.ok(j.cf.every(r => r.formula.includes('$D1') && r.formula.includes('$S1="New"') && r.formula.includes('ROW()>1')));
  assert.deepStrictEqual(Array.from(j.cf, r => r.bg), ['#E6F4EA', '#FEF7E0', '#FCE8E6']);
  assert.ok(j.validation[19].list.includes('Retry'), 'status dropdown has Retry');
  assert.ok(j.validation[j.colOf('Approved')].checkbox, 'approved is a checkbox');
  assert.deepStrictEqual(e.live.getSheets().map(s => s.getName()), ['Jobs', 'Workers', 'Watcher', 'Inbox']);
  assert.deepStrictEqual(e.triggers.map(t => t.fn + ':' + t.every).sort(), ['cleanup:1h', 'watchdog:5m']);
  assert.strictEqual(e.live.recalc, 'minute');
});

test('installAll is safe to run twice and never re-lays a sheet with jobs', () => {
  const e = setupEnv();
  e.hook(upjob());
  e.ctx.installAll();
  assert.strictEqual(e.jobs.getLastRow(), 2);
  assert.strictEqual(e.triggers.length, 2, 'no duplicate triggers');
});

// ---------- webhook ----------
test('webhook refuses a wrong or missing key', () => {
  const e = setupEnv();
  assert.strictEqual(e.hook(upjob(), 'nope').error, 'forbidden');
  assert.strictEqual(e.hook(upjob(), '').error, 'forbidden');
  assert.strictEqual(e.jobs.getLastRow(), 1);
});

test('a blank HOOK_KEY refuses everything, even an empty key', () => {
  const e = setupEnv({ HOOK_KEY: '' });
  assert.strictEqual(e.hook(upjob(), '').error, 'forbidden');
  assert.strictEqual(e.jobs.getLastRow(), 1);
});

test('a blank PIPELINE_KEY refuses the watcher', () => {
  const e = setupEnv({ PIPELINE_KEY: '' });
  const r = JSON.parse(e.ctx.doPost({ postData: { contents: JSON.stringify({ action: 'claim', key: '' }) }, parameter: {} }).getContent());
  assert.strictEqual(r.error, 'forbidden');
});

test('a job lands at the top under the right headers, timers untouched', () => {
  const e = setupEnv();
  const a = upjob(), b = upjob();
  assert.ok(e.hook(a).ok); assert.ok(e.hook(b).ok);
  const j = e.jobs;
  assert.strictEqual(j.get(2, 'Job ID'), b.ciphertext, 'newest on top');
  assert.strictEqual(j.get(3, 'Job ID'), a.ciphertext);
  assert.strictEqual(j.get(2, 'Status'), 'New');
  assert.strictEqual(j.get(2, 'Budget'), '$30 to $50/hr');
  assert.strictEqual(j.get(2, 'Client Country'), 'United States');
  assert.strictEqual(j.get(2, 'Payment Verified'), 'Yes');
  assert.strictEqual(j.get(2, 'Screening Questions'), '1. Have you done this before?');
  assert.strictEqual(j.get(2, 'Approved'), false);
  assert.ok(j.get(2, 'Posted At') instanceof Date);
  assert.ok(JSON.parse(j.get(2, 'Raw')).title === b.title);
  assert.ok(!j.cell(2, 1) && !j.cell(2, 2), 'nothing written into the timer columns');
});

test('duplicates and reposts are not added', () => {
  const e = setupEnv();
  const a = upjob();
  e.hook(a);
  assert.ok(e.hook(a).duplicate);
  const repost = upjob({ title: a.title, description: a.description });
  const r = e.hook(repost);
  assert.ok(r.duplicate && r.repost_of === a.ciphertext);
  assert.strictEqual(e.jobs.getLastRow(), 2);
});

test('low hourly rate from a weak client is dropped; a strong client or no rate is kept', () => {
  const e = setupEnv();
  const weak = upjob({ budget: { hourlyMin: 5, hourlyMax: 10 }, client: { stats: { score: 4.0, totalCharges: { amount: 500 } } } });
  assert.ok(e.hook(weak).skipped);
  const strong = upjob({ budget: { hourlyMin: 5, hourlyMax: 10 }, client: { stats: { score: 4.8, totalCharges: { amount: 20000 } } } });
  assert.ok(e.hook(strong).ok && !e.hook(strong).skipped);
  const noRate = upjob({ budget: {} });
  assert.ok(e.hook(noRate).ok);
  assert.strictEqual(e.jobs.getLastRow(), 3);
});

test('LOW_RATE_MAX = 0 turns the low-rate rule off', () => {
  const e = setupEnv({ LOW_RATE_MAX: '0' });
  const weak = upjob({ budget: { hourlyMin: 5, hourlyMax: 10 }, client: { stats: { score: 1, totalCharges: 0 } } });
  assert.ok(!e.hook(weak).skipped);
  assert.strictEqual(e.jobs.getLastRow(), 2);
});

test('jobs wait in the Inbox while the sheet is busy, then move in on the next claim', () => {
  const e = setupEnv();
  e.lockState.busy = true;
  const r = e.hook(upjob());
  assert.ok(r.queued);
  assert.strictEqual(e.jobs.getLastRow(), 1);
  assert.strictEqual(e.live.getSheetByName('Inbox').getLastRow(), 2);
  e.lockState.busy = false;
  e.q({ action: 'claim', stages: ['submit'], role: 'submit' });
  assert.strictEqual(e.jobs.getLastRow(), 2);
  assert.strictEqual(e.live.getSheetByName('Inbox').getLastRow(), 1);
});

// ---------- queue ----------
test('full path: claim draft, complete, approve, claim submit, submitted', () => {
  const e = setupEnv();
  const a = upjob({ publishTime: new Date(Date.now() - 20 * M).toISOString() });
  const b = upjob({ publishTime: new Date(Date.now() - 1 * M).toISOString() });
  e.hook(a); e.hook(b);
  let c = e.q({ action: 'claim', stages: ['draft'] });
  assert.strictEqual(c.job.id, b.ciphertext, 'newest posted is drafted first');
  assert.strictEqual(c.job.stage, 'draft');
  const row = e.jobs.findRowById(b.ciphertext);
  assert.strictEqual(e.jobs.get(row, 'Status'), 'Processing');
  assert.strictEqual(e.jobs.get(row, 'Attempts'), 1);
  assert.ok(e.q({ action: 'complete_draft', id: c.job.id, token: c.job.token, decision: 'draft', letter: 'Hey!', answers: '1. Yes', bid: '$50/hr', notes: 'Score 9' }).ok);
  assert.strictEqual(e.jobs.get(row, 'Status'), 'Ready for review');
  assert.strictEqual(e.jobs.get(row, 'Cover Letter'), 'Hey!');
  // Not approved yet: the submit worker gets nothing.
  assert.strictEqual(e.q({ action: 'claim', stages: ['submit'], role: 'submit' }).job, null);
  e.jobs.set(row, 'Approved', true);
  c = e.q({ action: 'claim', stages: ['submit'], role: 'submit' });
  assert.strictEqual(c.job.stage, 'submit');
  assert.strictEqual(c.job.letter, 'Hey!');
  assert.strictEqual(e.jobs.get(row, 'Status'), 'Submitting');
  assert.ok(e.q({ action: 'complete_submit', id: c.job.id, token: c.job.token, result: 'submitted', connects: 12, video: 'Yes', video_link: 'https://x.wistia.com/s/abc' }).ok);
  assert.strictEqual(e.jobs.get(row, 'Status'), 'Submitted');
  assert.strictEqual(e.jobs.get(row, 'Connects'), 12);
  assert.ok(e.jobs.get(row, 'Submitted At') instanceof Date);
  assert.strictEqual(e.jobs.get(row, 'Video'), 'Yes');
  assert.strictEqual(e.jobs.get(row, 'Video link'), 'https://x.wistia.com/s/abc');
});

test('an approved submit is picked before any draft', () => {
  const e = setupEnv();
  const a = upjob(); e.hook(a);
  let c = e.q({ action: 'claim', stages: ['draft'] });
  e.q({ action: 'complete_draft', id: c.job.id, token: c.job.token, decision: 'draft', letter: 'L', bid: '$1' });
  e.jobs.set(e.jobs.findRowById(a.ciphertext), 'Approved', true);
  e.hook(upjob());
  c = e.q({ action: 'claim' });
  assert.strictEqual(c.job.stage, 'submit');
});

test('a skip is marked Skipped with the reason, then archived by the cleanup', () => {
  const e = setupEnv();
  const a = upjob(); e.hook(a);
  const c = e.q({ action: 'claim', stages: ['draft'] });
  e.q({ action: 'complete_draft', id: c.job.id, token: c.job.token, decision: 'skip', skip_reason: 'Score 2: no paid work' });
  const row = e.jobs.findRowById(a.ciphertext);
  assert.strictEqual(e.jobs.get(row, 'Status'), 'Skipped');
  assert.strictEqual(e.jobs.get(row, 'Notes'), 'Score 2: no paid work');
  e.ctx.cleanup();
  assert.strictEqual(e.jobs.findRowById(a.ciphertext), -1, 'gone from the live tab');
  const arch = e.files[e.props.archive_id].getSheets()[0];
  assert.strictEqual(arch.getName(), 'Archive');
  assert.strictEqual(arch.getLastRow(), 2);
  assert.strictEqual(arch.cell(2, arch.colOf('Archive Reason')), 'Skipped');
});

test('a wrong token is refused: the claim was lost', () => {
  const e = setupEnv();
  e.hook(upjob());
  const c = e.q({ action: 'claim', stages: ['draft'] });
  const r = e.q({ action: 'complete_draft', id: c.job.id, token: 'stale', decision: 'draft', letter: 'x' });
  assert.ok(!r.ok && /claim lost/.test(r.error));
});

test('three failed drafts mark the job Failed; a release does not count', () => {
  const e = setupEnv();
  const a = upjob(); e.hook(a);
  let c = e.q({ action: 'claim', stages: ['draft'] });
  e.q({ action: 'release', stage: 'draft', id: c.job.id, token: c.job.token, reason: 'usage limit' });
  const row = e.jobs.findRowById(a.ciphertext);
  assert.strictEqual(e.jobs.get(row, 'Attempts'), 0);
  for (let i = 0; i < 3; i++) {
    c = e.q({ action: 'claim', stages: ['draft'] });
    e.q({ action: 'fail', stage: 'draft', id: c.job.id, token: c.job.token, error: 'boom ' + i });
  }
  assert.strictEqual(e.jobs.get(row, 'Status'), 'Failed');
});

test('a failed submit goes back to approved only when nothing could have reached Upwork', () => {
  const e = setupEnv();
  const a = upjob(); e.hook(a);
  let c = e.q({ action: 'claim', stages: ['draft'] });
  e.q({ action: 'complete_draft', id: c.job.id, token: c.job.token, decision: 'draft', letter: 'L', bid: '$1' });
  const row = e.jobs.findRowById(a.ciphertext);
  e.jobs.set(row, 'Approved', true);
  c = e.q({ action: 'claim', stages: ['submit'], role: 'submit' });
  e.q({ action: 'fail', stage: 'submit', id: c.job.id, token: c.job.token, safe_to_retry: true, error: 'no_connects' });
  assert.strictEqual(e.jobs.get(row, 'Status'), 'Ready for review');
  c = e.q({ action: 'claim', stages: ['submit'], role: 'submit' });
  e.q({ action: 'fail', stage: 'submit', id: c.job.id, token: c.job.token, error: 'unknown' });
  assert.strictEqual(e.jobs.get(row, 'Status'), 'Check manually');
});

test('stale claims recover: a draft goes back to New, a submit to Check manually', () => {
  const e = setupEnv();
  const a = upjob(), b = upjob(); e.hook(a); e.hook(b);
  let c = e.q({ action: 'claim', stages: ['draft'] });
  const ra = e.jobs.findRowById(c.job.id);
  e.jobs.set(ra, 'Claimed At', new Date(Date.now() - 20 * M));
  c = e.q({ action: 'claim', stages: ['submit'], role: 'submit' });
  assert.strictEqual(e.jobs.get(ra, 'Status'), 'New');
  const rb = e.jobs.findRowById(b.ciphertext === e.jobs.get(ra, 'Job ID') ? a.ciphertext : b.ciphertext);
  e.jobs.set(rb, 'Status', 'Submitting');
  e.jobs.set(rb, 'Claim Token', 't');
  e.jobs.set(rb, 'Claimed At', new Date(Date.now() - 20 * M));
  e.q({ action: 'claim', stages: ['submit'], role: 'submit' });
  assert.strictEqual(e.jobs.get(rb, 'Status'), 'Check manually');
});

test('a New job older than MAX_JOB_AGE_HOURS expires instead of being drafted', () => {
  const e = setupEnv();
  const old = upjob({ publishTime: new Date(Date.now() - 7 * H).toISOString() });
  e.hook(old);
  const c = e.q({ action: 'claim', stages: ['draft'] });
  assert.strictEqual(c.job, null);
  assert.strictEqual(e.jobs.get(e.jobs.findRowById(old.ciphertext), 'Status'), 'Expired');
});

test('Retry: a drafted row goes back to review, a failed one to New, a submitted one stays', () => {
  const e = setupEnv();
  const a = upjob(), b = upjob(), s = upjob(); e.hook(a); e.hook(b); e.hook(s);
  const ra = e.jobs.findRowById(a.ciphertext), rb = e.jobs.findRowById(b.ciphertext), rs = e.jobs.findRowById(s.ciphertext);
  e.jobs.set(ra, 'Status', 'Check manually'); e.jobs.set(ra, 'Cover Letter', 'Drafted letter');
  e.jobs.set(rb, 'Status', 'Failed'); e.jobs.set(rb, 'Attempts', 3);
  e.jobs.set(rs, 'Status', 'Submitted'); e.jobs.set(rs, 'Submitted At', new Date());
  [ra, rb, rs].forEach(r => e.jobs.set(r, 'Status', 'Retry'));
  const pausedAt = Date.now() - 1000;
  const hb = e.q({ action: 'heartbeat', state: 'paused', detail: 'out of Connects', role: 'submit' });
  assert.ok(hb.retry_at > pausedAt, 'a paused worker hears about the Retry');
  e.q({ action: 'claim', stages: ['submit'], role: 'submit' });
  assert.strictEqual(e.jobs.get(ra, 'Status'), 'Ready for review');
  assert.match(e.jobs.get(ra, 'Last Error'), /^Retry picked/);
  assert.strictEqual(e.jobs.get(rb, 'Status'), 'New');
  assert.strictEqual(e.jobs.get(rb, 'Attempts'), 0);
  assert.strictEqual(e.jobs.get(rs, 'Status'), 'Submitted');
});

test('cleanup keeps open and approved rows, archives old submitted ones', () => {
  const e = setupEnv();
  const a = upjob(), b = upjob(), c = upjob(); e.hook(a); e.hook(b); e.hook(c);
  const ra = e.jobs.findRowById(a.ciphertext), rb = e.jobs.findRowById(b.ciphertext), rc = e.jobs.findRowById(c.ciphertext);
  e.jobs.set(ra, 'Status', 'Submitted'); e.jobs.set(ra, 'Submitted At', new Date(Date.now() - 30 * H)); e.jobs.set(ra, 'Received', new Date(Date.now() - 31 * H));
  e.jobs.set(rb, 'Status', 'Ready for review'); e.jobs.set(rb, 'Approved', true); e.jobs.set(rb, 'Drafted At', new Date(Date.now() - 72 * H)); e.jobs.set(rb, 'Received', new Date(Date.now() - 72 * H));
  e.ctx.cleanup();
  assert.strictEqual(e.jobs.findRowById(a.ciphertext), -1, 'old submitted archived');
  assert.ok(e.jobs.findRowById(b.ciphertext) > 0, 'approved draft kept');
  assert.ok(e.jobs.findRowById(c.ciphertext) > 0, 'new job kept');
});

// ---------- watchdog and alerts ----------
test('watchdog flags a silent worker and the alert reaches the next worker that checks in', () => {
  const e = setupEnv();
  e.q({ action: 'heartbeat', state: 'running', role: 'draft' });
  e.q({ action: 'heartbeat', state: 'running', role: 'submit' });
  e.q({ action: 'claim', stages: ['draft'], relay: true });   // empties the "Watchdog is on" alert
  const k = e.live.getSheetByName('Workers');
  k.put(2, 2, new Date(Date.now() - 20 * M));                   // draft worker silent for 20 min
  e.ctx.watchdog();
  const r = e.q({ action: 'claim', stages: ['submit'], role: 'submit', relay: true });
  assert.ok(r.outbox.some(a => a.title === 'Bid watcher is down'), JSON.stringify(r.outbox));
  const again = e.q({ action: 'heartbeat', state: 'running', role: 'submit', relay: true });
  assert.strictEqual(again.outbox.length, 0, 'each alert is handed over once');
});

test('a worker without relay never swallows the alerts', () => {
  const e = setupEnv();
  const r = e.q({ action: 'heartbeat', state: 'test', role: 'all' });
  assert.strictEqual(r.outbox, undefined);
  const r2 = e.q({ action: 'heartbeat', state: 'running', role: 'draft', relay: true });
  assert.ok(r2.outbox.some(a => a.title === 'Watchdog is on'));
});

test('extra columns in front never shift the data: columns are found by the Posted At header', () => {
  const e = setupEnv();
  // Simulate a third timer column inserted at A: shift every row right by one.
  e.jobs.rows = e.jobs.rows.map(r => [''].concat(r));
  const a = upjob(); e.hook(a);
  assert.strictEqual(e.jobs.cell(1, 5), 'Posted At');
  assert.strictEqual(e.jobs.get(2, 'Job ID'), a.ciphertext);
  const c = e.q({ action: 'claim', stages: ['draft'] });
  assert.strictEqual(c.job.title, a.title);
});

// ---------- run ----------
let failed = 0;
for (const [name, fn] of tests) {
  try { fn(); console.log('PASS  ' + name); }
  catch (err) { failed++; console.log('FAIL  ' + name + '\n      ' + (err && err.stack ? err.stack.split('\n').slice(0, 3).join('\n      ') : err)); }
}
console.log(`\n${tests.length - failed} of ${tests.length} passed`);
process.exit(failed ? 1 : 0);
