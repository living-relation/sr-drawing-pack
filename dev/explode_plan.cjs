// dev runner: node plan.cjs <bundle.js> <copy.glb> <out.json> [hardware json] [one-piece json: [{id, parts}]]
const fs = require('fs'); const vm = require('vm');
const [bundle, glb, out, hwf, onef] = process.argv.slice(2);
const ctx = { console, Date, Math, Map, Set, Float32Array, Uint32Array, Uint16Array, Uint8Array, Int32Array, Float64Array, ArrayBuffer, DataView, TextDecoder, JSON };
vm.createContext(ctx); vm.runInContext(fs.readFileSync(bundle, 'utf8') + ';this.SRExplode=SRExplode;', ctx);
const b = fs.readFileSync(glb); const ab = b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength);
const hw = hwf ? JSON.parse(fs.readFileSync(hwf, 'utf8')) : [];
const one = onef ? JSON.parse(fs.readFileSync(onef, 'utf8')) : [];
const r = ctx.SRExplode.planDrawing(ab, glb, hw, one);
fs.writeFileSync(out, JSON.stringify(r));
console.log(JSON.stringify({parts: r.parts, seconds: r.seconds, variants: r.variants.map(v => [v.id, v.label, v.paths.length, v.lines.simple.length, v.lines.all.length])}));
