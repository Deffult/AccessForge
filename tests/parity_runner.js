// Node helper for test_static_parity.py: reads {site, cases} on stdin, prints engine results as JSON.
const fs = require('fs'), vm = require('vm'), path = require('path');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const sandbox = { window: {}, self: {}, TextEncoder, TextDecoder, console };
sandbox.self = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(input.site, 'assets.js'), 'utf8'), sandbox);
vm.runInContext(fs.readFileSync(path.join(input.site, 'engine.js'), 'utf8'), sandbox);
const E = sandbox.AFEngine;
E.setAssets(sandbox.window.AF_ASSETS);
const out = input.cases.map(c => {
  try { const r = E.process(c); return { ok: true, notes: r.notes, analysis: r.analysis, html: r.html, language: r.language, direction: r.direction, sections: r.sections, title: r.title }; }
  catch (e) { return { ok: false, error: String(e.message) }; }
});
const zipOk = (() => { const z = E.pack(input.cases[0]); return { size: z.length, sig: Array.from(z.slice(0, 4)) }; })();
process.stdout.write(JSON.stringify({ out, zipOk }));
