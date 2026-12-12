// dev runner: node explode_lines.cjs <explode-editor.js> <copy.glb> <in.json> <out.json>
// in.json: {paths: {solid: steps}, shown, holds, blocks, picks}; writes the 3D explode window's smart lines
// (SRExplode3D.linesFor, ADR-128) for those steps, without a browser.
const fs = require('fs'); const vm = require('vm');
const [bundle, glb, inf, out] = process.argv.slice(2);
const ctx = { console, Date, Math, Map, Set, WeakMap, Symbol, Promise, Float32Array, Uint32Array, Uint16Array, Uint8Array, Int8Array,
              Int16Array, Int32Array, Float64Array, Uint8ClampedArray, ArrayBuffer, DataView, TextDecoder, JSON, Object, Array,
              Number, String, Boolean, Error, TypeError, RangeError, parseInt, parseFloat, isFinite, Reflect, Proxy };
ctx.self = ctx; ctx.window = ctx;
vm.createContext(ctx); vm.runInContext(fs.readFileSync(bundle, 'utf8') + ';this.SRExplode3D=SRExplode3D;', ctx);
const b = fs.readFileSync(glb); const ab = b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength);
const a = JSON.parse(fs.readFileSync(inf, 'utf8'));
const r = ctx.SRExplode3D.linesFor(ab, glb, a.paths, a.shown, a.holds || [], a.blocks || [], a.picks || {});
fs.writeFileSync(out, JSON.stringify(r));
