// Run the real extension in isolated realms; the host selects TZ per process.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const { resolveObjectURL } = require('node:buffer');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../extension/shield.js'), 'utf8');

const probe = `JSON.stringify((() => {
  const dates = ['2026-07-01T07:00:00Z', '2026-11-02T07:00:00Z',
    '2026-03-08T07:00:00Z', '2026-11-01T06:00:00Z', '2026-12-31T23:30:00Z'];
  return dates.map(value => {
    const d = new Date(value);
    const local = new Date(d.getFullYear(), d.getMonth(), d.getDate(),
      d.getHours(), d.getMinutes(), d.getSeconds());
    return { text: d.toString(), time: d.toTimeString(), date: d.toDateString(),
      hour: d.getHours(), offset: d.getTimezoneOffset(), rebuilt: local.getTime(),
      formatted: d.toLocaleString('en-US'),
      zone: Intl.DateTimeFormat().resolvedOptions().timeZone };
  });
})())`;

function realm(globals = {}) {
  const ctx = vm.createContext({
    location: { hostname: 'claude.ai', href: 'https://claude.ai/', ancestorOrigins: [] },
    ...globals,
  });
  vm.runInContext("window = globalThis; self = globalThis; if (!('top' in globalThis)) top = globalThis;", ctx);
  return ctx;
}

async function main() {
  let failures = 0;
  async function check(name, fn) {
    try { await fn(); console.log('PASS ' + name); }
    catch (error) { failures++; console.error('FAIL ' + name + ': ' + error.message); }
  }
  await check('main realm aligns timezone and locale to America/New_York', () => {
    const ctx = realm();
    vm.runInContext(source, ctx);
    const probeResult = JSON.parse(vm.runInContext(probe, ctx));
    for (const item of probeResult) {
      assert.equal(item.zone, 'America/New_York');
      assert.ok(item.offset === 240 || item.offset === 300);
      assert.ok(item.text.includes('GMT-0400') || item.text.includes('GMT-0500'));
    }
  });
  await check('inherited DateTimeFormat options are honored', () => {
    const ctx = realm();
    vm.runInContext(source, ctx);
    assert.equal(vm.runInContext(`new Intl.DateTimeFormat('en-US',
      Object.create({year:'numeric'})).format(new Date('2026-07-01T12:00:00Z'))`, ctx), '2026');
  });
  await check('DateTimeFormat subclasses retain their prototype', () => {
    const ctx = realm();
    vm.runInContext(source, ctx);
    assert.equal(vm.runInContext(`(() => { class Formatter extends Intl.DateTimeFormat {}
      return new Formatter('en-US') instanceof Formatter; })()`, ctx), true);
  });
  await check('explicit timezone and invalid date preserve native behavior', () => {
    const ctx = realm();
    const expression = `JSON.stringify([new Intl.DateTimeFormat('en-US',
      {timeZone:'Pacific/Auckland', hour:'2-digit', hourCycle:'h23'}).format(
      new Date('2026-11-02T07:00:00Z')), new Date(NaN).toString(),
      Number.isNaN(new Date(NaN).getTimezoneOffset())])`;
    const before = vm.runInContext(expression, ctx);
    vm.runInContext(source, ctx);
    assert.equal(vm.runInContext(expression, ctx), before);
  });
  await check('non-protected top site skips shield without modifying globals', () => {
    const ctx = realm({
      location: {
        hostname: 'challenges.cloudflare.com',
        href: 'https://challenges.cloudflare.com/',
        ancestorOrigins: ['https://dashboard.iproyal.com'],
      },
      top: {},
    });
    const before = vm.runInContext('({ dtf: Intl.DateTimeFormat, offset: Date.prototype.getTimezoneOffset })', ctx);
    vm.runInContext(source, ctx);
    const after = vm.runInContext('({ dtf: Intl.DateTimeFormat, offset: Date.prototype.getTimezoneOffset })', ctx);
    assert.strictEqual(after.dtf, before.dtf);
    assert.strictEqual(after.offset, before.offset);
  });
  await check('generated Worker bootstrap aligns timezone to America/New_York', async () => {
    // Only the browser Worker launch boundary is replaced. Capture the merged
    // Blob synchronously inside the constructor because shield.js revokes the
    // temporary URL immediately in finally.
    const ctx = realm({ Blob, URL, setTimeout() {}, Worker: class {
      constructor(url) {
        this.scriptURL = url;
        this.capturedBlob = resolveObjectURL(url);
      }
    } });
    vm.runInContext(source, ctx);
    const workerInstance = vm.runInContext(`(() => {
      const b = new Blob(['self.ranOriginal = true;'], { type: 'application/javascript' });
      const u = URL.createObjectURL(b);
      const w = new Worker(u);
      URL.revokeObjectURL(u);
      return w;
    })()`, ctx);
    assert.ok(workerInstance.capturedBlob, 'merged Blob should be captured');
    const merged = await workerInstance.capturedBlob.text();
    assert.ok(!merged.includes('importScripts('), 'must not use importScripts');
    const worker = realm();
    vm.runInContext(merged, worker);
    assert.equal(worker.ranOriginal, true);
    const probeResult = JSON.parse(vm.runInContext(probe, worker));
    for (const item of probeResult) {
      assert.equal(item.zone, 'America/New_York');
      assert.ok(item.offset === 240 || item.offset === 300);
    }
  });
  process.exitCode = failures ? 1 : 0;
}
main().catch(error => { console.error(error); process.exitCode = 1; });
