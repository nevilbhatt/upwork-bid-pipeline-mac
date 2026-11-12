// A small in-memory stand-in for the Google Apps Script services Code.gs uses, so the sheet
// script can be tested offline:  node tests/test_code_gs.js
// Values live in a grid per tab. Formatting calls are accepted and, where a test needs them,
// recorded (formulas, validation, conditional formats, hidden columns).
'use strict';
const vm = require('vm');

function colToNum(s) { let n = 0; for (const ch of s) n = n * 26 + (ch.charCodeAt(0) - 64); return n; }

class Sheet {
  constructor(ss, name) {
    this.ss = ss; this.name = name; this.rows = []; this.maxRows = 1000; this.maxCols = 26;
    this.formulas = {}; this.validation = {}; this.cf = []; this.hidden = new Set(); this.frozen = 0;
  }
  cell(r, c) { return (this.rows[r - 1] || [])[c - 1]; }
  put(r, c, v) {
    while (this.rows.length < r) this.rows.push([]);
    const row = this.rows[r - 1];
    while (row.length < c) row.push('');
    row[c - 1] = v;
    if (r > this.maxRows) this.maxRows = r;
    if (c > this.maxCols) this.maxCols = c;
  }
  getName() { return this.name; }
  setName(n) { this.name = n; return this; }
  getLastRow() {
    for (let r = this.rows.length; r >= 1; r--) {
      if ((this.rows[r - 1] || []).some(v => v !== '' && v !== null && v !== undefined)) return r;
    }
    return 0;
  }
  getLastColumn() {
    let m = 0;
    this.rows.forEach(row => { for (let c = row.length; c >= 1; c--) if (row[c - 1] !== '' && row[c - 1] !== undefined) { m = Math.max(m, c); break; } });
    return m;
  }
  getMaxColumns() { return this.maxCols; }
  getMaxRows() { return this.maxRows; }
  insertColumnsAfter(after, n) { this.maxCols += n; }
  insertRowBefore(r) { this.rows.splice(r - 1, 0, []); this.maxRows++; }
  deleteRow(r) { this.rows.splice(r - 1, 1); }
  deleteRows(r, n) { this.rows.splice(r - 1, n); }
  appendRow(vals) { const r = this.getLastRow() + 1; vals.forEach((v, i) => this.put(r, i + 1, v)); return this; }
  setFrozenRows(n) { this.frozen = n; }
  setColumnWidth() { return this; }
  setColumnWidths() { return this; }
  hideColumns(c, n) { for (let i = 0; i < (n || 1); i++) this.hidden.add(c + i); }
  setConditionalFormatRules(rules) { this.cf = rules; }
  getRange(a, b, nr, nc) {
    if (typeof a === 'string') {
      const m = a.match(/^([A-Z]+)(\d*)(?::([A-Z]+)(\d*))?$/);
      if (!m) throw new Error('mock: bad A1 ' + a);
      const c1 = colToNum(m[1]), r1 = m[2] ? +m[2] : 1;
      const c2 = m[3] ? colToNum(m[3]) : c1;
      const r2 = m[4] ? +m[4] : (m[2] && !m[3] ? r1 : (m[2] && m[3] && !m[4] ? this.maxRows : (m[2] ? r1 : this.maxRows)));
      return new Range(this, r1, c1, r2 - r1 + 1, c2 - c1 + 1);
    }
    if (!(a >= 1) || !(b >= 1)) throw new Error('mock: bad range ' + a + ',' + b);
    return new Range(this, a, b, nr || 1, nc || 1);
  }
  // Test helpers
  header() { return (this.rows[0] || []).map(v => String(v)); }
  colOf(h) { const i = this.header().indexOf(h); if (i < 0) throw new Error('no header ' + h); return i + 1; }
  get(r, h) { return this.cell(r, this.colOf(h)); }
  set(r, h, v) { this.put(r, this.colOf(h), v); }
  findRowById(id) { const c = this.colOf('Job ID'); for (let r = 2; r <= this.getLastRow(); r++) if (this.cell(r, c) === id) return r; return -1; }
}

class Range {
  constructor(sheet, r, c, nr, nc) { Object.assign(this, { sheet, r, c, nr, nc }); }
  getValues() {
    return Array.from({ length: this.nr }, (_, i) => Array.from({ length: this.nc }, (_, j) => {
      const v = this.sheet.cell(this.r + i, this.c + j); return v === undefined || v === null ? '' : v;
    }));
  }
  setValues(vals) {
    if (vals.length !== this.nr || vals.some(row => row.length !== this.nc)) throw new Error(`mock: setValues size ${vals.length}x${vals[0] && vals[0].length} into ${this.nr}x${this.nc}`);
    vals.forEach((row, i) => row.forEach((v, j) => this.sheet.put(this.r + i, this.c + j, v)));
    return this;
  }
  setValue(v) { this.sheet.put(this.r, this.c, v); return this; }
  getValue() { return this.getValues()[0][0]; }
  setFormula(f) { this.sheet.formulas[this.r + ',' + this.c] = f; this.sheet.put(this.r, this.c, '=' + 'formula'); return this; }
  insertCheckboxes() { for (let i = 0; i < this.nr; i++) if (this.sheet.cell(this.r + i, this.c) !== true) this.sheet.put(this.r + i, this.c, false); return this; }
  setDataValidation(rule) { this.sheet.validation[this.c] = rule; return this; }
  copyTo() { return this; }
  sort(spec) {
    const vals = this.getValues();
    const k = spec.column - this.c;
    vals.sort((a, b) => { const x = a[k] instanceof Date ? a[k].getTime() : a[k], y = b[k] instanceof Date ? b[k].getTime() : b[k]; return (x > y ? 1 : x < y ? -1 : 0) * (spec.ascending ? 1 : -1); });
    this.setValues(vals); return this;
  }
}
['setFontWeight', 'setBackground', 'setFontColor', 'setHorizontalAlignment', 'setNumberFormat', 'setWrapStrategy']
  .forEach(m => { Range.prototype[m] = function () { return this; }; });

class Spreadsheet {
  constructor(id, name) { this.id = id; this.name = name; this.sheets = [new Sheet(this, 'Sheet1')]; this.recalc = null; }
  getId() { return this.id; }
  getSheets() { return this.sheets.slice(); }
  getSheetByName(n) { return this.sheets.find(s => s.name === n) || null; }
  getNumSheets() { return this.sheets.length; }
  insertSheet(name, index) {
    if (this.getSheetByName(name)) throw new Error('mock: sheet exists ' + name);
    const s = new Sheet(this, name);
    if (index === undefined) this.sheets.push(s); else this.sheets.splice(index, 0, s);
    return s;
  }
  setRecalculationInterval(v) { this.recalc = v; }
}

function builder(kind) {
  const spec = { kind };
  const b = {
    requireValueInList(list) { spec.list = list; return b; }, requireCheckbox() { spec.checkbox = true; return b; },
    setAllowInvalid() { return b; }, whenFormulaSatisfied(f) { spec.formula = f; return b; },
    setBackground(c) { spec.bg = c; return b; }, setFontColor(c) { spec.fg = c; return b; },
    setRanges(r) { spec.ranges = r; return b; }, build() { return spec; }
  };
  return b;
}

function makeEnv(source) {
  const files = {};
  let n = 0;
  const live = new Spreadsheet('LIVE_SHEET_ID_0123456789', 'Bid sheet');
  files[live.id] = live;
  const props = {};
  const cache = {};
  const triggers = [];
  const lockState = { busy: false };
  const lock = {
    tryLock() { return !lockState.busy; },
    waitLock() { if (lockState.busy) throw new Error('mock: lock busy'); },
    releaseLock() {}
  };
  const ctx = {
    console: { log() {} }, Date, JSON, String, Number, Math, Object, Array, Infinity, isNaN, RegExp, Error,
    SpreadsheetApp: {
      openById: id => { if (!files[id]) throw new Error('mock: no spreadsheet ' + id); return files[id]; },
      create: name => { const s = new Spreadsheet('ARCHIVE_' + (++n), name); files[s.id] = s; return s; },
      newDataValidation: () => builder('validation'),
      newConditionalFormatRule: () => builder('cf'),
      CopyPasteType: { PASTE_FORMAT: 1, PASTE_DATA_VALIDATION: 2 },
      RecalculationInterval: { ON_CHANGE_AND_MINUTE: 'minute' },
      WrapStrategy: { CLIP: 'clip' }
    },
    PropertiesService: {
      getScriptProperties: () => ({
        getProperty: k => (k in props ? props[k] : null), setProperty: (k, v) => { props[k] = String(v); },
        deleteProperty: k => { delete props[k]; }, getProperties: () => Object.assign({}, props),
        setProperties: o => { Object.keys(o).forEach(k => { props[k] = String(o[k]); }); }
      })
    },
    CacheService: {
      getScriptCache: () => ({
        get: k => (k in cache ? cache[k] : null), put: (k, v) => { cache[k] = String(v); }, remove: k => { delete cache[k]; }
      })
    },
    LockService: { getScriptLock: () => lock },
    ContentService: {
      MimeType: { JSON: 'json' },
      createTextOutput: t => ({ text: t, getContent() { return this.text; }, setMimeType() { return this; } })
    },
    Utilities: {
      getUuid: () => 'tok-' + Math.random().toString(36).slice(2),
      formatDate: (d, tz, fmt) => d.toISOString()
    },
    Session: { getScriptTimeZone: () => 'Etc/UTC' },
    ScriptApp: {
      getProjectTriggers: () => triggers.slice(),
      deleteTrigger: t => { const i = triggers.indexOf(t); if (i >= 0) triggers.splice(i, 1); },
      newTrigger: fn => {
        const t = { fn, getHandlerFunction: () => fn };
        const chain = { timeBased: () => chain, everyMinutes: m => { t.every = m + 'm'; return chain; }, everyHours: h => { t.every = h + 'h'; return chain; }, create: () => { triggers.push(t); return t; } };
        return chain;
      }
    }
  };
  vm.createContext(ctx);
  vm.runInContext(source, ctx);
  return { ctx, live, files, props, cache, triggers, lockState };
}

module.exports = { makeEnv, Sheet, Range, Spreadsheet };
