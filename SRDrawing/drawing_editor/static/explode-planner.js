// SR Drawing explode planner (ADR-123): sparkCAD's explode planner, groups and smart lines (IAP commit 871a774dbb200307cfdc99e091938dc2344a9bde,
// apps/spark_cad/src/features/viewer3d/data) and tools/explode_bundle/drawing.ts. Built by tools/explode_bundle/build.sh.
// sha256 of the sparkCAD files:
//   17f30571e24cd7f17779b775ea76dd319de283d723e6801c494085a0c45ae711  cad-model.ts
//   6b95dbf1dd82e145a0799f6cb987ce2dd3a79c2dd965f226c4dac321da0b2e5a  explode-plan.ts
//   efb26c150d7c5460b2af7cea014144d9f9efc9f32d8aa7b1bc1f931aa459b6c3  explode-groups.ts
//   c111cbedb59009df05845ca10173bde4ed0fd1d5353ed643b67ac56e6f0b601c  explode-file.ts
//   17a7306d872de0255be3936c781073b80cb158f1db19699edd00931d97e80041  explode-steps.ts
//   3afb6ae9e0a2f069fc1aba15551239ed203e86817842535138843d4f0698db05  view-copy.ts
var SRExplode = (() => {
  var __defProp = Object.defineProperty;
  var __getOwnPropDesc = Object.getOwnPropertyDescriptor;
  var __getOwnPropNames = Object.getOwnPropertyNames;
  var __hasOwnProp = Object.prototype.hasOwnProperty;
  var __defNormalProp = (obj, key, value) => key in obj ? __defProp(obj, key, { enumerable: true, configurable: true, writable: true, value }) : obj[key] = value;
  var __export = (target, all) => {
    for (var name in all)
      __defProp(target, name, { get: all[name], enumerable: true });
  };
  var __copyProps = (to, from, except, desc) => {
    if (from && typeof from === "object" || typeof from === "function") {
      for (let key of __getOwnPropNames(from))
        if (!__hasOwnProp.call(to, key) && key !== except)
          __defProp(to, key, { get: () => from[key], enumerable: !(desc = __getOwnPropDesc(from, key)) || desc.enumerable });
    }
    return to;
  };
  var __toCommonJS = (mod) => __copyProps(__defProp({}, "__esModule", { value: true }), mod);
  var __publicField = (obj, key, value) => __defNormalProp(obj, typeof key !== "symbol" ? key + "" : key, value);

  // tools/explode_bundle/drawing.ts
  var drawing_exports = {};
  __export(drawing_exports, {
    EXPLODE_FILE_VERSION: () => EXPLODE_FILE_VERSION,
    planDrawing: () => planDrawing
  });

  // tools/explode_bundle/iap/data/cad-model.ts
  function partIdsUnder(n) {
    return [...n.partIds, ...n.children.flatMap(partIdsUnder)];
  }
  function splitLumps(model, maxPieces = 64) {
    const parts = [];
    const ids = /* @__PURE__ */ new Map();
    let changed = false;
    for (const p of model.parts) {
      const got = lumpsOf(p, maxPieces);
      if (got.length < 2) {
        parts.push(p);
        continue;
      }
      changed = true;
      const out = got.map((q, k) => ({ ...q, id: k === 0 ? p.id : `${p.id}.${k}`, name: `${p.name} (${k + 1})` }));
      parts.push(...out);
      ids.set(p.id, out.map((q) => q.id));
    }
    if (!changed) return model;
    const walk = (n) => ({ ...n, partIds: n.partIds.flatMap((id) => ids.get(id) ?? [id]), children: n.children.map(walk) });
    return { root: walk(model.root), parts };
  }
  function lumpsOf(part, maxPieces) {
    const pos = part.positions;
    const idx = part.index;
    const nV = pos.length / 3;
    const nT = idx.length / 3;
    if (nT < 2) return [];
    let min = Infinity;
    let max = -Infinity;
    for (let i = 0; i < pos.length; i++) {
      if (pos[i] < min) min = pos[i];
      if (pos[i] > max) max = pos[i];
    }
    const tol = Math.max((max - min) * 1e-6, 1e-9);
    const par = new Int32Array(nV);
    const keys = /* @__PURE__ */ new Map();
    for (let v = 0; v < nV; v++) {
      const k = `${Math.round(pos[v * 3] / tol)},${Math.round(pos[v * 3 + 1] / tol)},${Math.round(pos[v * 3 + 2] / tol)}`;
      const w = keys.get(k);
      par[v] = w ?? v;
      if (w === void 0) keys.set(k, v);
    }
    const find = (x) => {
      while (par[x] !== x) {
        par[x] = par[par[x]];
        x = par[x];
      }
      return x;
    };
    const join = (a, b) => {
      const ra = find(a);
      const rb = find(b);
      if (ra !== rb) par[rb] = ra;
    };
    for (let t = 0; t < nT; t++) {
      join(idx[t * 3], idx[t * 3 + 1]);
      join(idx[t * 3], idx[t * 3 + 2]);
    }
    const lump = /* @__PURE__ */ new Map();
    const box = [];
    const triLump = new Int32Array(nT);
    for (let t = 0; t < nT; t++) {
      const r = find(idx[t * 3]);
      let l = lump.get(r);
      if (l === void 0) {
        l = box.length;
        lump.set(r, l);
        box.push([Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity]);
        if (box.length > maxPieces * 8) return [];
      }
      triLump[t] = l;
      const b = box[l];
      for (let e = 0; e < 3; e++) {
        const v = idx[t * 3 + e] * 3;
        for (let k = 0; k < 3; k++) {
          if (pos[v + k] < b[k]) b[k] = pos[v + k];
          if (pos[v + k] > b[k + 3]) b[k + 3] = pos[v + k];
        }
      }
    }
    if (box.length < 2) return [];
    const grp = Int32Array.from(box, (_, i) => i);
    const gfind = (x) => {
      while (grp[x] !== x) x = grp[x];
      return x;
    };
    const near = Math.max(tol * 10, 1e-3);
    for (let i = 0; i < box.length; i++)
      for (let j = i + 1; j < box.length; j++) {
        const a = box[i];
        const b = box[j];
        const within = (x, y) => [0, 1, 2].every((k) => x[k] >= y[k] - near && x[k + 3] <= y[k + 3] + near);
        if (within(a, b) || within(b, a)) {
          const gi = gfind(i);
          const gj = gfind(j);
          if (gi !== gj) grp[Math.max(gi, gj)] = Math.min(gi, gj);
        }
      }
    const order = /* @__PURE__ */ new Map();
    for (let t = 0; t < nT; t++) {
      const g = gfind(triLump[t]);
      if (!order.has(g)) order.set(g, order.size);
      triLump[t] = order.get(g);
    }
    const n = order.size;
    if (n < 2 || n > maxPieces) return [];
    const tris = Array.from({ length: n }, () => []);
    const faces = Array.from({ length: n }, () => []);
    const inFace = new Uint8Array(nT);
    for (const f of part.faces) {
      const first = Math.max(0, f.first);
      const last = Math.min(nT - 1, f.last);
      if (last < first) continue;
      const l = triLump[first];
      const start = tris[l].length;
      for (let t = first; t <= last; t++) {
        if (inFace[t]) continue;
        inFace[t] = 1;
        tris[triLump[t]].push(t);
      }
      if (tris[l].length > start) faces[l].push({ first: start, last: tris[l].length - 1 });
    }
    for (let t = 0; t < nT; t++) if (!inFace[t]) tris[triLump[t]].push(t);
    return tris.map((ts, l) => {
      const map = /* @__PURE__ */ new Map();
      const index = new Uint32Array(ts.length * 3);
      ts.forEach((t, i) => {
        for (let e = 0; e < 3; e++) {
          const v = idx[t * 3 + e];
          let m = map.get(v);
          if (m === void 0) {
            m = map.size;
            map.set(v, m);
          }
          index[i * 3 + e] = m;
        }
      });
      const positions = new Float32Array(map.size * 3);
      const normals = part.normals ? new Float32Array(map.size * 3) : null;
      for (const [v, m] of map)
        for (let k = 0; k < 3; k++) {
          positions[m * 3 + k] = pos[v * 3 + k];
          if (normals) normals[m * 3 + k] = part.normals[v * 3 + k];
        }
      return { color: part.color, positions, normals, index, faces: faces[l] };
    });
  }

  // tools/explode_bundle/iap/data/view-copy.ts
  var GLB_MAGIC = 1179937895;
  var CHUNK_JSON = 1313821514;
  var CHUNK_BIN = 5130562;
  var FLOAT = 5126;
  var UINT = 5125;
  function isViewCopy(bytes) {
    return bytes.byteLength >= 12 && new DataView(bytes).getUint32(0, true) === GLB_MAGIC;
  }
  var IDENTITY = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
  function mul4(a, b) {
    const out = new Array(16);
    for (let c = 0; c < 4; c++)
      for (let r = 0; r < 4; r++) {
        let s = 0;
        for (let k = 0; k < 4; k++) s += a[k * 4 + r] * b[c * 4 + k];
        out[c * 4 + r] = s;
      }
    return out;
  }
  function readViewCopy(bytes, fileName) {
    const bad = (why) => new Error(`${fileName}: the 3D view copy is damaged (${why}). Download the STEP to open it in CAD.`);
    if (!isViewCopy(bytes)) throw bad("not glTF");
    const dv = new DataView(bytes);
    if (dv.getUint32(4, true) !== 2) throw bad("glTF version");
    const total = Math.min(dv.getUint32(8, true), bytes.byteLength);
    let json = null;
    let bin = null;
    for (let at = 12; at + 8 <= total; ) {
      const len = dv.getUint32(at, true);
      const type = dv.getUint32(at + 4, true);
      const start = at + 8;
      if (start + len > total) throw bad("chunk size");
      if (type === CHUNK_JSON) json = JSON.parse(new TextDecoder().decode(new Uint8Array(bytes, start, len)));
      else if (type === CHUNK_BIN) bin = { offset: start, length: len };
      at = start + len + (4 - len % 4) % 4;
    }
    if (!json || !bin) throw bad("missing chunk");
    const g = json;
    const binChunk = bin;
    const accessorArray = (i, want) => {
      const a = g.accessors?.[i];
      const v = a ? g.bufferViews?.[a.bufferView] : void 0;
      if (!a || !v || a.componentType !== want) throw bad("accessor");
      const n = a.count * (a.type === "VEC3" ? 3 : 1);
      const off = binChunk.offset + (v.byteOffset ?? 0) + (a.byteOffset ?? 0);
      if (off % 4 !== 0 || off + n * 4 > binChunk.offset + binChunk.length) throw bad("buffer range");
      return want === FLOAT ? new Float32Array(bytes, off, n) : new Uint32Array(bytes, off, n);
    };
    const meshCache = /* @__PURE__ */ new Map();
    const meshData = (mi) => {
      let m = meshCache.get(mi);
      if (m) return m;
      const gm = g.meshes?.[mi];
      const prim = gm?.primitives[0];
      if (!gm || !prim) throw bad("mesh");
      const pos = accessorArray(prim.attributes.POSITION, FLOAT);
      const index = accessorArray(prim.indices, UINT);
      const flat = gm.extras?.brepFaces ?? [];
      const faces = [];
      for (let k = 0; k + 1 < flat.length; k += 2) faces.push({ first: flat[k], last: flat[k + 1] });
      const c = prim.material !== void 0 ? g.materials?.[prim.material]?.pbrMetallicRoughness?.baseColorFactor : void 0;
      m = { name: (gm.name ?? "").trim(), pos, index, faces, color: c && c.length >= 3 ? [c[0], c[1], c[2]] : null };
      meshCache.set(mi, m);
      return m;
    };
    const parts = [];
    const nodes = g.nodes ?? [];
    const walk = (ni, parent, id, depth) => {
      const n = nodes[ni];
      if (!n || depth > 64) throw bad("node tree");
      const world = n.matrix && n.matrix.length === 16 ? mul4(parent, n.matrix) : parent;
      const partIds = [];
      if (n.mesh !== void 0) {
        const m = meshData(n.mesh);
        const out = new Float32Array(m.pos.length);
        const w = world;
        for (let v = 0; v < m.pos.length; v += 3) {
          const x = m.pos[v], y = m.pos[v + 1], z = m.pos[v + 2];
          out[v] = w[0] * x + w[4] * y + w[8] * z + w[12];
          out[v + 1] = w[1] * x + w[5] * y + w[9] * z + w[13];
          out[v + 2] = w[2] * x + w[6] * y + w[10] * z + w[14];
        }
        const pid = `p${parts.length}`;
        parts.push({ id: pid, name: (n.name ?? "").trim() || m.name || `Part ${parts.length + 1}`, color: m.color, positions: out, normals: null, index: m.index, faces: m.faces });
        partIds.push(pid);
      }
      return { id, name: (n.name ?? "").trim(), partIds, children: (n.children ?? []).map((c, k) => walk(c, world, `${id}.${k}`, depth + 1)) };
    };
    const roots = g.scenes?.[g.scene ?? 0]?.nodes ?? [];
    const tops = roots.map((r, k) => walk(r, IDENTITY, `n.${k}`, 0));
    let root = tops.length === 1 ? { ...tops[0], id: "n" } : { id: "n", name: "", partIds: [], children: tops };
    while (root.partIds.length === 0 && root.children.length === 1) root = { ...root.children[0], name: root.children[0].name || root.name };
    if (!root.name) root = { ...root, name: fileName };
    if (parts.length === 0) throw new Error(`${fileName}: the 3D view copy holds no solids.`);
    return splitLumps({ root, parts });
  }
  var BROWSER_READ_MAX_BYTES = 40 * 1024 * 1024;

  // tools/explode_bundle/iap/data/explode-groups.ts
  function autoGroups(model) {
    let top = model.root;
    while (top.children.length === 1 && top.partIds.length === 0) top = top.children[0];
    const out = [];
    for (const c of top.children) {
      const ids = partIdsUnder(c);
      if (ids.length >= 2) out.push({ id: `sub:${c.id}`, name: c.name || "Subassembly", partIds: ids });
    }
    return out.length >= 2 ? out : [];
  }
  function listedGroup(g, isHardware, hardwareName) {
    return g.partIds.length >= 3 && !hardwareName(g.name) && !g.partIds.every(isHardware);
  }
  function subModel(model, ids) {
    const keep = new Set(ids);
    const prune = (n) => {
      const children = n.children.map(prune).filter((c) => c !== null);
      const partIds = n.partIds.filter((id) => keep.has(id));
      return children.length || partIds.length ? { ...n, children, partIds } : null;
    };
    return {
      root: prune(model.root) ?? { ...model.root, children: [], partIds: [] },
      parts: model.parts.filter((p) => keep.has(p.id))
    };
  }
  function rigidPaths(paths, groups) {
    const out = new Map(paths);
    const len = (v) => Math.hypot(v[0], v[1], v[2]);
    const same = (a, b) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]) < 1e-6 * (1 + len(a));
    for (const g of groups) {
      const ps = g.partIds.map((id) => paths.get(id)).filter((p) => !!p);
      if (ps.length === 0) continue;
      const common = [];
      for (let i = 0; ; i++) {
        const vs = ps.map((p) => p[i]);
        if (vs.some((v) => !v)) break;
        const v0 = vs[0];
        if (vs.every((v) => same(v, v0))) {
          common.push(v0);
          continue;
        }
        const l0 = len(v0);
        const unit = [v0[0] / l0, v0[1] / l0, v0[2] / l0];
        if (l0 > 0 && vs.every((v) => len(v) > 0 && v[0] * unit[0] + v[1] * unit[1] + v[2] * unit[2] > 0.999 * len(v))) {
          const m = Math.min(...vs.map((v) => len(v)));
          common.push([unit[0] * m, unit[1] * m, unit[2] * m]);
        }
        break;
      }
      for (const id of g.partIds) if (paths.has(id)) out.set(id, common);
    }
    return out;
  }

  // tools/explode_bundle/iap/data/explode-plan.ts
  var dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  var scale = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
  var add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  var neg = (a) => [-a[0], -a[1], -a[2]];
  function norm(a) {
    const l = Math.hypot(a[0], a[1], a[2]) || 1;
    return [a[0] / l, a[1] / l, a[2] / l];
  }
  function cross(a, b) {
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  }
  function basis(d) {
    const t = Math.abs(d[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0];
    const u = norm(cross(d, t));
    return [u, cross(d, u)];
  }
  var emptyBox = () => ({ min: [Infinity, Infinity, Infinity], max: [-Infinity, -Infinity, -Infinity] });
  function boxCenter(b) {
    return [(b.min[0] + b.max[0]) / 2, (b.min[1] + b.max[1]) / 2, (b.min[2] + b.max[2]) / 2];
  }
  function growBox(b, o) {
    for (let k = 0; k < 3; k++) {
      b.min[k] = Math.min(b.min[k], o.min[k]);
      b.max[k] = Math.max(b.max[k], o.max[k]);
    }
  }
  var shiftBox = (b, v) => ({ min: add(b.min, v), max: add(b.max, v) });
  var boxDiag = (b) => Math.hypot(b.max[0] - b.min[0], b.max[1] - b.min[1], b.max[2] - b.min[2]);
  var boxVolume = (b) => Math.max(1e-9, b.max[0] - b.min[0]) * Math.max(1e-9, b.max[1] - b.min[1]) * Math.max(1e-9, b.max[2] - b.min[2]);
  var boxesOverlap = (a, b, pad) => [0, 1, 2].every((k) => a.min[k] < b.max[k] - pad && b.min[k] < a.max[k] - pad);
  function span(b, d) {
    let lo = 0;
    let hi = 0;
    for (let k = 0; k < 3; k++) {
      const a = b.min[k] * d[k];
      const c = b.max[k] * d[k];
      lo += Math.min(a, c);
      hi += Math.max(a, c);
    }
    return [lo, hi];
  }
  function shadowsOverlap(a, b, d, pad) {
    for (const u of basis(d)) {
      const [a0, a1] = span(a, u);
      const [b0, b1] = span(b, u);
      if (a1 + pad <= b0 || b1 + pad <= a0) return false;
    }
    return true;
  }
  var EDGE = 1e-4;
  var SINK_MM = 1;
  var BLOCK_SHARE = 0.01;
  function vertexNormals(part) {
    const p = part.positions;
    const ix = part.index;
    const nv = p.length / 3;
    const weld = new Int32Array(nv);
    const seen = /* @__PURE__ */ new Map();
    const q = 1e3;
    for (let i = 0; i < nv; i++) {
      const k = `${Math.round(p[i * 3] * q)},${Math.round(p[i * 3 + 1] * q)},${Math.round(p[i * 3 + 2] * q)}`;
      const w = seen.get(k);
      if (w === void 0) {
        seen.set(k, i);
        weld[i] = i;
      } else weld[i] = w;
    }
    const acc = new Float64Array(p.length);
    for (let t = 0; t + 2 < ix.length; t += 3) {
      const a = ix[t] * 3, b = ix[t + 1] * 3, c = ix[t + 2] * 3;
      const e1x = p[b] - p[a], e1y = p[b + 1] - p[a + 1], e1z = p[b + 2] - p[a + 2];
      const e2x = p[c] - p[a], e2y = p[c + 1] - p[a + 1], e2z = p[c + 2] - p[a + 2];
      let nx = e1y * e2z - e1z * e2y, ny = e1z * e2x - e1x * e2z, nz = e1x * e2y - e1y * e2x;
      const l = Math.hypot(nx, ny, nz);
      if (l === 0) continue;
      nx /= l;
      ny /= l;
      nz /= l;
      for (const v of [ix[t], ix[t + 1], ix[t + 2]]) {
        const w = weld[v] * 3;
        acc[w] = acc[w] + nx;
        acc[w + 1] = acc[w + 1] + ny;
        acc[w + 2] = acc[w + 2] + nz;
      }
    }
    const n = new Float32Array(p.length);
    for (let i = 0; i < nv; i++) {
      const w = weld[i] * 3;
      const l = Math.hypot(acc[w], acc[w + 1], acc[w + 2]) || 1;
      n[i * 3] = acc[w] / l;
      n[i * 3 + 1] = acc[w + 1] / l;
      n[i * 3 + 2] = acc[w + 2] / l;
    }
    return n;
  }
  var PartRays = class {
    constructor(part) {
      __publicField(this, "tri");
      __publicField(this, "nodeBox");
      __publicField(this, "nodeA");
      __publicField(this, "nodeB");
      __publicField(this, "box");
      const p = part.positions;
      const ix = part.index;
      const n = Math.floor(ix.length / 3);
      const raw = new Float32Array(n * 9);
      const cen = new Float32Array(n * 3);
      for (let t = 0; t < n; t++) {
        for (let v = 0; v < 3; v++) {
          const i = ix[t * 3 + v] * 3;
          raw[t * 9 + v * 3] = p[i];
          raw[t * 9 + v * 3 + 1] = p[i + 1];
          raw[t * 9 + v * 3 + 2] = p[i + 2];
        }
        for (let k = 0; k < 3; k++) cen[t * 3 + k] = (raw[t * 9 + k] + raw[t * 9 + 3 + k] + raw[t * 9 + 6 + k]) / 3;
      }
      const order = new Int32Array(n);
      for (let t = 0; t < n; t++) order[t] = t;
      const cap = Math.max(1, 2 * n);
      this.nodeBox = new Float32Array(cap * 6);
      this.nodeA = new Int32Array(cap);
      this.nodeB = new Int32Array(cap);
      let used = 0;
      const LEAF = 4;
      const build = (lo, hi) => {
        const id = used++;
        let x0 = Infinity, y0 = Infinity, z0 = Infinity, x1 = -Infinity, y1 = -Infinity, z1 = -Infinity;
        const c0 = [Infinity, Infinity, Infinity];
        const c1 = [-Infinity, -Infinity, -Infinity];
        for (let i = lo; i < hi; i++) {
          const t = order[i];
          for (let v = 0; v < 3; v++) {
            const x = raw[t * 9 + v * 3], y = raw[t * 9 + v * 3 + 1], z = raw[t * 9 + v * 3 + 2];
            if (x < x0) x0 = x;
            if (y < y0) y0 = y;
            if (z < z0) z0 = z;
            if (x > x1) x1 = x;
            if (y > y1) y1 = y;
            if (z > z1) z1 = z;
          }
          for (let k = 0; k < 3; k++) {
            c0[k] = Math.min(c0[k], cen[t * 3 + k]);
            c1[k] = Math.max(c1[k], cen[t * 3 + k]);
          }
        }
        this.nodeBox.set([x0, y0, z0, x1, y1, z1], id * 6);
        if (hi - lo <= LEAF) {
          this.nodeA[id] = lo;
          this.nodeB[id] = hi - lo;
          return id;
        }
        const ext = [c1[0] - c0[0], c1[1] - c0[1], c1[2] - c0[2]];
        const ax = ext[0] >= ext[1] && ext[0] >= ext[2] ? 0 : ext[1] >= ext[2] ? 1 : 2;
        const mid = lo + hi >> 1;
        const sub = Array.from(order.subarray(lo, hi)).sort((a, b2) => cen[a * 3 + ax] - cen[b2 * 3 + ax]);
        order.set(sub, lo);
        const l = build(lo, mid);
        const r = build(mid, hi);
        this.nodeA[id] = -l - 1;
        this.nodeB[id] = r;
        return id;
      };
      if (n > 0) build(0, n);
      this.tri = new Float32Array(n * 9);
      for (let i = 0; i < n; i++) this.tri.set(raw.subarray(order[i] * 9, order[i] * 9 + 9), i * 9);
      const b = this.nodeBox;
      this.box = n > 0 ? { min: [b[0], b[1], b[2]], max: [b[3], b[4], b[5]] } : emptyBox();
    }
    /**
     * The first surface a ray meets after `eps`. `enter` says whether the ray
     * goes into the part there (false: it started inside and is leaving).
     */
    first(ox, oy, oz, d, eps, last = false) {
      if (this.tri.length === 0) return null;
      const [dx, dy, dz] = d;
      const ix = dx !== 0 ? 1 / dx : Infinity;
      const iy = dy !== 0 ? 1 / dy : Infinity;
      const iz = dz !== 0 ? 1 / dz : Infinity;
      const nb = this.nodeBox;
      let best = last ? -Infinity : Infinity;
      let enter = false;
      const stack = [0];
      const T = this.tri;
      while (stack.length) {
        const id = stack.pop();
        const o = id * 6;
        let tmin = eps;
        let tmax = last ? Infinity : best;
        if (dx === 0) {
          if (ox < nb[o] || ox > nb[o + 3]) continue;
        } else {
          let a = (nb[o] - ox) * ix, b = (nb[o + 3] - ox) * ix;
          if (a > b) [a, b] = [b, a];
          if (a > tmin) tmin = a;
          if (b < tmax) tmax = b;
          if (tmin > tmax) continue;
        }
        if (dy === 0) {
          if (oy < nb[o + 1] || oy > nb[o + 4]) continue;
        } else {
          let a = (nb[o + 1] - oy) * iy, b = (nb[o + 4] - oy) * iy;
          if (a > b) [a, b] = [b, a];
          if (a > tmin) tmin = a;
          if (b < tmax) tmax = b;
          if (tmin > tmax) continue;
        }
        if (dz === 0) {
          if (oz < nb[o + 2] || oz > nb[o + 5]) continue;
        } else {
          let a = (nb[o + 2] - oz) * iz, b = (nb[o + 5] - oz) * iz;
          if (a > b) [a, b] = [b, a];
          if (a > tmin) tmin = a;
          if (b < tmax) tmax = b;
          if (tmin > tmax) continue;
        }
        const A = this.nodeA[id];
        if (A < 0) {
          stack.push(-A - 1, this.nodeB[id]);
          continue;
        }
        for (let i = A, end = A + this.nodeB[id]; i < end; i++) {
          const q = i * 9;
          const ax = T[q], ay = T[q + 1], az = T[q + 2];
          const e1x = T[q + 3] - ax, e1y = T[q + 4] - ay, e1z = T[q + 5] - az;
          const e2x = T[q + 6] - ax, e2y = T[q + 7] - ay, e2z = T[q + 8] - az;
          const px = dy * e2z - dz * e2y, py = dz * e2x - dx * e2z, pz = dx * e2y - dy * e2x;
          const det = e1x * px + e1y * py + e1z * pz;
          const l1 = e1x * e1x + e1y * e1y + e1z * e1z;
          const l2 = e2x * e2x + e2y * e2y + e2z * e2z;
          if (det * det <= 1e-10 * l1 * l2) continue;
          const inv = 1 / det;
          const sx = ox - ax, sy = oy - ay, sz = oz - az;
          const u = (sx * px + sy * py + sz * pz) * inv;
          if (u < EDGE || u > 1 - EDGE) continue;
          const qx = sy * e1z - sz * e1y, qy = sz * e1x - sx * e1z, qz = sx * e1y - sy * e1x;
          const v = (dx * qx + dy * qy + dz * qz) * inv;
          if (v < EDGE || u + v > 1 - EDGE) continue;
          const t = (e2x * qx + e2y * qy + e2z * qz) * inv;
          if (t > eps && (last ? t > best : t < best)) {
            best = t;
            enter = det > 0;
          }
        }
      }
      return Number.isFinite(best) ? { t: best, enter } : null;
    }
  };
  var Planner = class {
    constructor(model, up, samples, hidden, trace) {
      this.up = up;
      this.samples = samples;
      this.hidden = hidden;
      this.trace = trace;
      __publicField(this, "rays", /* @__PURE__ */ new Map());
      __publicField(this, "parts");
      __publicField(this, "units", []);
      __publicField(this, "offsets", /* @__PURE__ */ new Map());
      __publicField(this, "paths", /* @__PURE__ */ new Map());
      __publicField(this, "holds", /* @__PURE__ */ new Map());
      __publicField(this, "eps");
      this.parts = new Map(model.parts.map((p) => [p.id, p]));
      const all = emptyBox();
      for (const p of model.parts) growBox(all, this.ray(p.id).box);
      this.eps = Math.max(1e-4, boxDiag(all) * 2e-6);
    }
    ray(id) {
      let r = this.rays.get(id);
      if (!r) {
        r = new PartRays(this.parts.get(id));
        this.rays.set(id, r);
      }
      return r;
    }
    piece(name, node, partIds) {
      const box = emptyBox();
      for (const id of partIds) growBox(box, this.ray(id).box);
      const per = Math.max(16, Math.floor(this.samples / Math.max(1, partIds.length)));
      const pts = [];
      const of = [];
      partIds.forEach((id, pi) => {
        const part2 = this.parts.get(id);
        const pos = part2.positions;
        const ix = part2.index;
        const nv = pos.length / 3;
        const nrm = vertexNormals(part2);
        const pb = this.ray(id).box;
        const thin = Math.min(pb.max[0] - pb.min[0], pb.max[1] - pb.min[1], pb.max[2] - pb.min[2]);
        const pull = Math.min(SINK_MM, 0.15 * thin);
        const step = Math.max(1, Math.floor(nv / (per / 2)));
        for (let i = 0; i < nv; i += step) {
          pts.push(pos[i * 3] - nrm[i * 3] * pull, pos[i * 3 + 1] - nrm[i * 3 + 1] * pull, pos[i * 3 + 2] - nrm[i * 3 + 2] * pull);
          of.push(pi);
        }
        const nt = Math.floor(ix.length / 3);
        if (nt === 0) return;
        const cum = new Float64Array(nt);
        let total = 0;
        for (let t = 0; t < nt; t++) {
          const A = ix[t * 3] * 3, B = ix[t * 3 + 1] * 3, C = ix[t * 3 + 2] * 3;
          const n = cross([pos[B] - pos[A], pos[B + 1] - pos[A + 1], pos[B + 2] - pos[A + 2]], [pos[C] - pos[A], pos[C + 1] - pos[A + 1], pos[C + 2] - pos[A + 2]]);
          total += Math.hypot(n[0], n[1], n[2]);
          cum[t] = total;
        }
        const m = Math.ceil(per / 2);
        for (let j = 0; j < m; j++) {
          const target = (j + 0.5) / m * total;
          let lo = 0, hi = nt - 1;
          while (lo < hi) {
            const mid = lo + hi >> 1;
            if (cum[mid] < target) lo = mid + 1;
            else hi = mid;
          }
          const A = ix[lo * 3] * 3, B = ix[lo * 3 + 1] * 3, C = ix[lo * 3 + 2] * 3;
          let u = j * 0.6180339887 % 1, v = (j * 0.7548776662 + 0.31) % 1;
          if (u + v > 1) [u, v] = [1 - u, 1 - v];
          const e1 = [pos[B] - pos[A], pos[B + 1] - pos[A + 1], pos[B + 2] - pos[A + 2]];
          const e2 = [pos[C] - pos[A], pos[C + 1] - pos[A + 1], pos[C + 2] - pos[A + 2]];
          const fn = norm(cross(e1, e2));
          pts.push(
            pos[A] + u * e1[0] + v * e2[0] - fn[0] * pull,
            pos[A + 1] + u * e1[1] + v * e2[1] - fn[1] * pull,
            pos[A + 2] + u * e1[2] + v * e2[2] - fn[2] * pull
          );
          of.push(pi);
        }
      });
      const pa = principalAxes(pts);
      const part = partIds.length === 1 ? this.parts.get(partIds[0]) : null;
      const turned = part ? turnAxis(part) : null;
      const round = turned ?? pa.round;
      return {
        name,
        node,
        partIds,
        box,
        samples: Float32Array.from(pts),
        sampleOf: Int32Array.from(of),
        axes: pa.axes,
        round,
        head: part && round ? headEnd(part, round) : null
      };
    }
    /** how badly `b` is in the way of `a` moving along d */
    blocking(a, b, d) {
      const hit = { count: 0, rear: -Infinity };
      const [a0] = span(a.box, d);
      const [, b1] = span(b.box, d);
      if (b1 <= a0 + this.eps || !shadowsOverlap(a.box, b.box, d, this.eps)) return hit;
      const cast = (from, into, dir, own) => {
        const s = from.samples;
        const rs = into.partIds.map((id) => this.ray(id));
        for (let i = 0; i < s.length; i += 3) {
          let best = null;
          for (const r of rs) {
            const h = r.first(s[i], s[i + 1], s[i + 2], dir, this.eps);
            if (h && (!best || h.t < best.t)) best = h;
          }
          if (best?.enter) {
            hit.count++;
            if (own) hit.rear = Math.max(hit.rear, -(s[i] * dir[0] + s[i + 1] * dir[1] + s[i + 2] * dir[2] + best.t));
          }
        }
      };
      cast(a, b, d, true);
      cast(b, a, neg(d), false);
      return hit;
    }
    /** Explode one level of the tree. Returns the pieces' exploded outline. */
    level(pieces, depth) {
      const out = emptyBox();
      if (pieces.length === 0) return out;
      const frame = emptyBox();
      for (const p of pieces) growBox(frame, p.box);
      const diag = boxDiag(frame) || 1;
      let anchor = pieces[0];
      for (const p of pieces) if (boxVolume(p.box) > boxVolume(anchor.box)) anchor = p;
      const remaining = new Set(pieces);
      const removed = [];
      const guides = /* @__PURE__ */ new Map();
      const need = (p, q) => Math.max(2, Math.ceil(BLOCK_SHARE * (p.samples.length + q.samples.length) / 3));
      const dirsOf = /* @__PURE__ */ new Map();
      const block = /* @__PURE__ */ new Map();
      const dirs = (p) => {
        let ds = dirsOf.get(p);
        if (!ds) {
          ds = [];
          const cands = [this.up, [1, 0, 0], [0, 1, 0], [0, 0, 1], ...p.axes, ...p.round ? [p.round] : []];
          for (const c of cands) {
            for (const s of [c, neg(c)]) {
              const n = norm(s);
              if (!ds.some((e) => dot(e, n) > 0.99)) ds.push(n);
            }
          }
          dirsOf.set(p, ds);
        }
        return ds;
      };
      const hits = (p, k, q) => {
        let byDir = block.get(p);
        if (!byDir) block.set(p, byDir = /* @__PURE__ */ new Map());
        let byPiece = byDir.get(k);
        if (!byPiece) byDir.set(k, byPiece = /* @__PURE__ */ new Map());
        let h = byPiece.get(q);
        if (!h) byPiece.set(q, h = this.blocking(p, q, dirs(p)[k]));
        return h;
      };
      let cand = /* @__PURE__ */ new Map();
      const near = (p, k) => {
        let byDir = cand.get(p);
        if (!byDir) cand.set(p, byDir = []);
        let list = byDir[k];
        if (!list) {
          const d = dirs(p)[k];
          const [a0] = span(p.box, d);
          list = [];
          for (const q of remaining) {
            if (q === p) continue;
            const [, q1] = span(q.box, d);
            if (q1 > a0 + this.eps && shadowsOverlap(p.box, q.box, d, this.eps)) list.push(q);
          }
          byDir[k] = list;
        }
        return list;
      };
      const opposite = (p, k) => {
        const d = dirs(p)[k];
        return dirs(p).findIndex((e) => dot(e, d) < -0.99);
      };
      const blocks = (p, k, q) => hits(p, k, q).count >= need(p, q);
      const blockedBy = (p, k, loose = false) => {
        for (const q of near(p, k)) {
          if (!remaining.has(q) || !blocks(p, k, q)) continue;
          if (loose && p.round && Math.abs(dot(p.round, dirs(p)[k])) > 0.99 && p.partIds.length === 1 && boxVolume(p.box) < boxVolume(q.box)) {
            const o = opposite(p, k);
            if (o >= 0 && blocks(p, o, q)) continue;
          }
          return true;
        }
        return false;
      };
      const guided = (p, d) => (guides.get(p) ?? []).some((g) => dot(g, d) > 0.99);
      const seat = (p, k) => {
        const o = opposite(p, k);
        if (o < 0) return null;
        let best = null;
        let key = -Infinity;
        const cands = [];
        for (const q of near(p, o)) {
          if (!remaining.has(q) || q === p || !blocks(p, o, q)) continue;
          const v = hits(p, o, q).rear;
          cands.push({ q, rear: v });
          if (q.head && !p.head) continue;
          if (v > key) {
            key = v;
            best = q;
          }
        }
        if (p.head && best) {
          const [lo, hi] = span(p.box, p.head);
          const tol = Math.max(1, 0.2 * (hi - lo));
          for (const c of cands) if (c.rear >= key - tol && boxVolume(c.q.box) > boxVolume(best.box)) best = c.q;
        }
        return best;
      };
      const addGuide = (q, g) => {
        const list = guides.get(q) ?? [];
        if (!list.some((e) => dot(e, g) > 0.99)) guides.set(q, [...list, g]);
        const ds = dirs(q);
        for (const s of [g, neg(g)]) if (!ds.some((e) => dot(e, s) > 0.99)) ds.push(s);
      };
      const takeOff = (p, k, stuck) => {
        const d = dirs(p)[k];
        const on = seat(p, k) ?? anchor;
        removed.push({ p, d, stuck, on });
        if (p.head) {
          addGuide(on, d);
          const o = opposite(p, k);
          if (o >= 0 && remaining.has(on)) {
            const seatRear = hits(p, o, on).rear;
            let into = null;
            let r = -Infinity;
            for (const q of near(p, o)) {
              if (q === on || !remaining.has(q) || !blocks(p, o, q)) continue;
              const v = hits(p, o, q).rear;
              if (v < seatRear && v > r) {
                r = v;
                into = q;
              }
            }
            if (into && into !== anchor) addGuide(into, neg(d));
          }
          this.trace?.(`screw ${p.name} out ${d.map((x) => x.toFixed(2)).join(",")}: ` + (o >= 0 ? near(p, o).filter((q) => remaining.has(q)).map((q) => `${q.name.slice(0, 14)} n${hits(p, o, q).count} rear${hits(p, o, q).rear.toFixed(1)}`).join(" ") : ""));
        }
        if (this.trace && guides.has(p) && !guided(p, d))
          for (const g of guides.get(p)) {
            const kg = dirs(p).findIndex((e) => dot(e, g) > 0.99);
            if (kg >= 0) this.trace(`off-guide ${p.name} went ${d.map((x) => x.toFixed(2)).join(",")}; along ${g.map((x) => x.toFixed(2)).join(",")} held by ` + near(p, kg).filter((q) => remaining.has(q) && hits(p, kg, q).count > 0).map((q) => `${q.name.slice(0, 14)} n${hits(p, kg, q).count}/${need(p, q)}`).join(" "));
          }
        remaining.delete(p);
      };
      let heldBy = null;
      const held = () => {
        if (!heldBy) {
          heldBy = /* @__PURE__ */ new Map();
          for (const s of remaining) {
            if (!s.head) continue;
            const kt = dirs(s).findIndex((e) => dot(e, s.head) < -0.99);
            if (kt < 0) continue;
            for (const q of near(s, kt)) if (remaining.has(q) && blocks(s, kt, q)) heldBy.set(q, [...heldBy.get(q) ?? [], s]);
          }
        }
        return heldBy;
      };
      const tall = (b) => {
        const [u0, u1] = span(b, this.up);
        const [w0, w1] = span(b, basis(this.up)[0]);
        const [v0, v1] = span(b, basis(this.up)[1]);
        return u1 - u0 > 1.5 * Math.max(w1 - w0, v1 - v0);
      };
      const column = (p, a) => {
        const [u0, u1] = span(p.box, this.up);
        return tall(p.box) && u1 > span(a.box, this.up)[1] + 0.5 * (u1 - u0);
      };
      const footOf = (p, a) => tall(a.box) && !tall(p.box) && span(p.box, this.up)[0] < span(a.box, this.up)[0] - this.eps;
      const screwed = (p) => (held().get(p) ?? []).some((s) => remaining.has(s));
      const covered = (p, k) => {
        if (p.head) return false;
        const d = dirs(p)[k];
        const mid = boxCenter(p.box);
        for (const q of near(p, k)) {
          if (!remaining.has(q) || q.head || span(q.box, d)[0] < dot(mid, d)) continue;
          if (basis(d).every((u) => {
            const [q0, q1] = span(q.box, u);
            const m = dot(mid, u);
            return m > q0 && m < q1;
          })) return true;
        }
        return false;
      };
      const choose = (loose, strict = true, cover = true) => {
        let pick = null;
        for (const p of remaining) {
          if (p === anchor) continue;
          if (strict && screwed(p)) continue;
          dirs(p).forEach((d, k) => {
            if (p.head && dot(d, p.head) < -0.99) return;
            if (blockedBy(p, k, loose)) return;
            if (cover && covered(p, k)) return;
            let score = 0;
            const o = opposite(p, k);
            if (o >= 0 && blockedBy(p, o, loose)) score = 4;
            if (p.head && dot(d, p.head) > 0.99) score += 6;
            if (guided(p, d)) score += 6;
            if (!p.head && dot(d, this.up) > 0.99 && column(p, anchor)) score += 7;
            if (!p.head && dot(d, this.up) < -0.99 && footOf(p, anchor)) score += 7;
            score += Math.max(0, dot(d, this.up));
            if (Math.max(Math.abs(d[0]), Math.abs(d[1]), Math.abs(d[2])) > 0.999) score += 0.25;
            const better = !pick || score > pick.score + 1e-9 || Math.abs(score - pick.score) <= 1e-9 && boxVolume(p.box) < boxVolume(pick.p.box);
            if (better) pick = { p, k, score };
          });
        }
        return pick;
      };
      while (remaining.size > 1) {
        let pass = 0;
        const pick = [
          () => choose(false),
          () => choose(true),
          () => choose(false, false),
          () => choose(true, false),
          () => choose(false, true, false),
          () => choose(true, false, false)
        ].reduce((got, f) => got ?? (pass++, f()), null);
        if (pick) {
          const { p: p2, k: k2 } = pick;
          if (this.trace && pass > 1) this.trace(`pass ${pass} ${p2.name} ${dirs(p2)[k2].map((x) => x.toFixed(2)).join(",")}` + (pass > 2 ? " held by " + (held().get(p2) ?? []).filter((s) => remaining.has(s)).map((s) => s.name).join(", ") : ""));
          takeOff(p2, k2, false);
          continue;
        }
        let split = null;
        const rank = (p2) => (p2.node ? 0 : 1e9) + p2.partIds.length;
        for (const p2 of remaining) {
          if (p2.partIds.length > 1 && (!split || rank(p2) < rank(split))) split = p2;
        }
        if (split) {
          remaining.delete(split);
          cand = /* @__PURE__ */ new Map();
          heldBy = null;
          const kids = this.childPieces(split);
          for (const c of kids) remaining.add(c);
          if (split === anchor) {
            anchor = kids[0];
            for (const c of kids) if (boxVolume(c.box) > boxVolume(anchor.box)) anchor = c;
          }
          continue;
        }
        if (this.trace)
          for (const p2 of remaining)
            this.trace(`stuck ${p2.name}: ` + dirs(p2).map((d, k2) => `[${d.map((x) => x.toFixed(2)).join(",")}] ` + near(p2, k2).filter((q) => remaining.has(q) && blocks(p2, k2, q)).map((q) => `${q.name.slice(0, 14)}:${hits(p2, k2, q).count}`).join(" ")).join(" | "));
        let least = null;
        for (const keepLine of [true, false]) {
          for (const p2 of remaining) {
            if (p2 === anchor) continue;
            dirs(p2).forEach((d, k2) => {
              if (keepLine && guides.has(p2) && !guided(p2, d)) return;
              if (p2.head && dot(d, p2.head) < -0.99) return;
              let n = 0;
              const [, a1] = span(p2.box, d);
              for (const q of near(p2, k2)) if (remaining.has(q) && span(q.box, d)[0] < a1 + 0.25 * diag) n += hits(p2, k2, q).count;
              if (!least || n < least.n) least = { p: p2, k: k2, n };
            });
          }
          if (least) break;
        }
        const { p, k } = least;
        takeOff(p, k, true);
      }
      const moveOf = /* @__PURE__ */ new Map();
      const stepsOf = /* @__PURE__ */ new Map();
      const placed = [];
      for (const p of remaining) {
        const inner = this.inside(p, depth);
        moveOf.set(p, [0, 0, 0]);
        placed.push({ home: p.box, at: inner });
        growBox(out, inner);
        this.units.push({ name: p.name, partIds: p.partIds, dir: [0, 0, 0], travel: 0, order: removed.length, stuck: false, depth, seat: "" });
      }
      for (let i = removed.length - 1; i >= 0; i--) {
        const { p, stuck, on } = removed[i];
        let d = removed[i].d;
        if (stuck && !p.head) {
          const lands = (dd) => {
            const b0 = on && moveOf.get(on) || [0, 0, 0];
            const inr = shiftBox(this.inside(p, depth), b0);
            const [l0, l1] = span(inr, dd);
            const t = (on && shadowsOverlap(inr, shiftBox(on.box, b0), dd, 0) ? this.clearance(inr, on, dd) : 0) + Math.min(0.25 * diag, 0.08 * diag + 0.5 * (l1 - l0));
            const at = shiftBox(inr, scale(dd, t));
            if (placed.some((o) => !boxesOverlap(o.home, p.box, 0) && boxesOverlap(o.at, at, 0))) return true;
            return pieces.some((q) => q !== p && q !== on && !boxesOverlap(q.box, p.box, 0) && boxesOverlap(shiftBox(q.box, b0), at, 0));
          };
          if (lands(d) && !lands(neg(d))) {
            d = neg(d);
            removed[i].d = d;
          }
        }
        const base = on && moveOf.get(on) || [0, 0, 0];
        const inner = shiftBox(this.inside(p, depth), base);
        const [lo, hi] = span(inner, d);
        const need2 = on && shadowsOverlap(inner, shiftBox(on.box, base), d, 0) ? this.clearance(inner, on, d) : 0;
        const gap = Math.min(0.25 * diag, 0.08 * diag + 0.5 * (hi - lo));
        let travel = need2 + gap;
        const start = span(p.box, d)[0];
        for (let round = 0; round < 32; round++) {
          const at = shiftBox(inner, scale(d, travel));
          let push = 0;
          for (const o of placed) {
            const lands = !boxesOverlap(o.home, p.box, 0) && boxesOverlap(o.at, at, 0);
            const under = !p.head && dot(boxCenter(o.home), d) < start && shadowsOverlap(o.at, inner, d, 0) && span(o.at, d)[1] > span(at, d)[0];
            if (!lands && !under) continue;
            push = Math.max(push, span(o.at, d)[1] - span(at, d)[0] + 0.02 * diag);
          }
          if (push <= 0) break;
          travel += push;
        }
        const move = add(base, scale(d, travel));
        placed.push({ home: p.box, at: shiftBox(inner, scale(d, travel)) });
        moveOf.set(p, move);
        const seatSteps = on && stepsOf.get(on) || [];
        let steps;
        if (p.head && seatSteps.length > 0) {
          const [s0, s1] = span(p.box, d);
          const back = Math.min(travel * 0.5, need2 + 0.5 * (s1 - s0));
          steps = [scale(d, back), ...seatSteps, scale(d, travel - back)];
        } else steps = [...seatSteps, scale(d, travel)];
        stepsOf.set(p, steps);
        if (p.head && on) {
          const held2 = on.partIds.filter((id) => boxesOverlap(this.ray(id).box, p.box, this.eps));
          for (const id of p.partIds) this.holds.set(id, held2);
        }
        for (const id of p.partIds) {
          this.offsets.set(id, add(this.offsets.get(id) ?? [0, 0, 0], move));
          this.paths.set(id, [...steps, ...this.paths.get(id) ?? []]);
        }
        growBox(out, shiftBox(inner, scale(d, travel)));
        this.units.push({ name: p.name, partIds: p.partIds, dir: d, travel, order: i, stuck, depth, seat: on?.name ?? "" });
        this.trace?.(`place ${p.name} dir ${d.map((x) => x.toFixed(2)).join(",")} on ${on?.name ?? "-"} travel ${travel.toFixed(0)}${p.head ? " head " + p.head.map((x) => x.toFixed(2)).join(",") : ""}${stuck ? " STUCK" : ""}`);
      }
      for (const r of removed) {
        const p = r.p;
        if (p.head || !p.round || p.partIds.length !== 1 || Math.abs(dot(p.round, r.d)) < 0.99) continue;
        if (removed.some((o) => o.on === p)) continue;
        const mv = moveOf.get(p);
        const at = shiftBox(p.box, mv);
        const [e0, e1] = basis(r.d);
        const c = [(at.min[0] + at.max[0]) / 2, (at.min[1] + at.max[1]) / 2, (at.min[2] + at.max[2]) / 2];
        const [w0, w1] = span(p.box, e0);
        const [v0, v1] = span(p.box, e1);
        const hole = 0.25 * Math.min(w1 - w0, v1 - v0);
        const pc = [(p.box.min[0] + p.box.max[0]) / 2, (p.box.min[1] + p.box.max[1]) / 2, (p.box.min[2] + p.box.max[2]) / 2];
        let solid = false;
        for (let i = 0; i < p.samples.length && !solid; i += 3) {
          const q = [p.samples[i] - pc[0], p.samples[i + 1] - pc[1], p.samples[i + 2] - pc[2]];
          if (Math.hypot(dot(q, e0), dot(q, e1)) < hole) solid = true;
        }
        if (solid) continue;
        const inMiddle = pieces.filter((q) => {
          if (q === p) return false;
          const b = shiftBox(q.box, moveOf.get(q) ?? [0, 0, 0]);
          const [a0, a1] = span(b, e0);
          const [b0, b1] = span(b, e1);
          return a0 <= dot(c, e0) && dot(c, e0) <= a1 && b0 <= dot(c, e1) && dot(c, e1) <= b1;
        });
        if (inMiddle.length === 0) continue;
        const away = [0, 0, 0];
        for (const o of removed) if (o.p !== p) {
          const m = moveOf.get(o.p);
          away[0] -= m[0];
          away[1] -= m[1];
          away[2] -= m[2];
        }
        let best = null;
        for (const ax of [[1, 0, 0], [0, 1, 0], [0, 0, 1]]) {
          if (Math.abs(dot(ax, r.d)) > 0.1) continue;
          for (const s of [ax, neg(ax)]) {
            let t = 0;
            for (const q of inMiddle) t = Math.max(t, span(shiftBox(q.box, moveOf.get(q) ?? [0, 0, 0]), s)[1] - span(at, s)[0]);
            t += 0.04 * diag;
            const to = shiftBox(at, scale(s, t));
            const hitN = placed.filter((o) => !boxesOverlap(o.home, p.box, 0) && boxesOverlap(o.at, to, 0)).length;
            const score = -10 * hitN + dot(s, away) / (Math.hypot(away[0], away[1], away[2]) || 1) - t / diag;
            if (!best || score > best.score) best = { s, t, score };
          }
        }
        if (!best) continue;
        const step = scale(best.s, best.t);
        moveOf.set(p, add(mv, step));
        const id = p.partIds[0];
        this.offsets.set(id, add(this.offsets.get(id) ?? [0, 0, 0], step));
        this.paths.set(id, [...this.paths.get(id) ?? [], step]);
        growBox(out, shiftBox(at, step));
      }
      return out;
    }
    off(id) {
      return this.offsets.get(id) ?? [0, 0, 0];
    }
    /**
     * How far a piece whose outline is `box` must move along d to be past every
     * surface of `q` inside its shadow. Rays from a grid over the shadow find
     * q's far side there, so a bolt clears the flange it sits on (holes
     * included), not the bracket's whole box.
     */
    clearance(box, q, d) {
      const [lo, hi] = span(box, d);
      const [u, v] = basis(d);
      const [u0, u1] = span(box, u);
      const [v0, v1] = span(box, v);
      const back = lo - (hi - lo) - 10 * this.eps - 1;
      const targets = q.partIds.map((id) => ({ r: this.ray(id), o: this.off(id) }));
      const N = 9;
      let top = -Infinity;
      for (let i = 0; i < N; i++) {
        for (let j = 0; j < N; j++) {
          const a = u0 + (i + 0.5) / N * (u1 - u0);
          const b = v0 + (j + 0.5) / N * (v1 - v0);
          const ox = u[0] * a + v[0] * b + d[0] * back;
          const oy = u[1] * a + v[1] * b + d[1] * back;
          const oz = u[2] * a + v[2] * b + d[2] * back;
          for (const t of targets) {
            const h = t.r.first(ox - t.o[0], oy - t.o[1], oz - t.o[2], d, this.eps, true);
            if (h && back + h.t > top) top = back + h.t;
          }
        }
      }
      return Math.max(0, top - lo);
    }
    /** a sub-assembly opens up inside itself too; returns its exploded outline */
    inside(p, depth) {
      if (!p.node) return p.box;
      return this.level(this.childPieces(p), depth + 1);
    }
    childPieces(p) {
      if (p.node) return piecesOf(p.node, this);
      return p.partIds.map((id) => this.piece(this.parts.get(id).name, null, [id]));
    }
    name(id) {
      return this.parts.get(id)?.name ?? "";
    }
    result() {
      let still = null;
      let big = -1;
      for (const p of this.parts.values()) {
        if (this.hidden.has(p.id)) continue;
        const v = boxVolume(this.ray(p.id).box);
        if (v > big) {
          big = v;
          still = p.id;
        }
      }
      const S = still && this.paths.get(still) || [];
      const same = (a, b) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]) < 1e-6;
      const paths = /* @__PURE__ */ new Map();
      const offsets = /* @__PURE__ */ new Map();
      for (const p of this.parts.values()) {
        if (this.hidden.has(p.id)) continue;
        let st = [...this.paths.get(p.id) ?? []];
        if (S.length > 0) {
          let at = -1;
          for (let i = 0; i + S.length <= st.length && at < 0; i++) if (S.every((v, j) => same(v, st[i + j]))) at = i;
          st = at >= 0 ? [...st.slice(0, at), ...st.slice(at + S.length)] : [...S.map(neg), ...st];
        }
        const merged = [];
        for (const v of st) {
          const last = merged[merged.length - 1];
          const lv = last ? Math.hypot(last[0], last[1], last[2]) : 0, vv = Math.hypot(v[0], v[1], v[2]);
          if (vv < 1e-6) continue;
          if (last && lv > 1e-6 && Math.abs(dot(last, v)) > 0.999 * lv * vv) merged[merged.length - 1] = add(last, v);
          else merged.push(v);
        }
        const clean = merged.filter((v) => Math.hypot(v[0], v[1], v[2]) > 1e-6);
        paths.set(p.id, clean);
        offsets.set(p.id, clean.reduce((a, v) => add(a, v), [0, 0, 0]));
      }
      const holds = /* @__PURE__ */ new Map();
      for (const [s, held] of this.holds) if (!this.hidden.has(s)) holds.set(s, held.filter((id) => !this.hidden.has(id)));
      return { offsets, units: this.units, paths, holds };
    }
    visible(ids) {
      return ids.filter((id) => !this.hidden.has(id) && this.parts.has(id));
    }
  };
  function piecesOf(n, pl) {
    const out = [];
    for (const id of pl.visible(n.partIds)) out.push(pl.piece(pl.name(id), null, [id]));
    for (const c of n.children) {
      const ids = pl.visible(allIds(c));
      if (ids.length === 0) continue;
      let m = c;
      while (m.partIds.length === 0 && m.children.length === 1) m = m.children[0];
      const group = ids.length > 1 && (m.children.length > 0 || distinctNames(ids.map((id) => pl.name(id))));
      out.push(pl.piece(m.name || c.name || "Sub-assembly", group ? m : null, ids));
    }
    return out;
  }
  var GENERIC = /^(body|solid|part|mesh)\s*\d*$/i;
  function distinctNames(names) {
    const real = new Set(names.map((n) => n.trim().replace(/\s*[:(]\d+\)?$/, "")).filter((n) => n && !GENERIC.test(n)));
    return real.size > 1;
  }
  function allIds(n) {
    return [...n.partIds, ...n.children.flatMap(allIds)];
  }
  function principalAxes(pts) {
    const n = pts.length / 3;
    if (n < 4) return { axes: [], round: null };
    let mx = 0, my = 0, mz = 0;
    for (let i = 0; i < pts.length; i += 3) {
      mx += pts[i];
      my += pts[i + 1];
      mz += pts[i + 2];
    }
    mx /= n;
    my /= n;
    mz /= n;
    let cxx = 0, cyy = 0, czz = 0, cxy = 0, cxz = 0, cyz = 0;
    for (let i = 0; i < pts.length; i += 3) {
      const x = pts[i] - mx, y = pts[i + 1] - my, z = pts[i + 2] - mz;
      cxx += x * x;
      cyy += y * y;
      czz += z * z;
      cxy += x * y;
      cxz += x * z;
      cyz += y * z;
    }
    const { a, v } = eig3([
      [cxx, cxy, cxz],
      [cxy, cyy, cyz],
      [cxz, cyz, czz]
    ]);
    const out = [];
    const es = [];
    for (let k = 0; k < 3; k++) {
      const e = norm([v[0][k], v[1][k], v[2][k]]);
      es.push(e);
      if (Math.max(Math.abs(e[0]), Math.abs(e[1]), Math.abs(e[2])) < 0.995) out.push(e);
    }
    const ev = [a[0][0], a[1][1], a[2][2]];
    let round = null;
    for (let k = 0; k < 3 && !round; k++) {
      const i = (k + 1) % 3;
      const j = (k + 2) % 3;
      const lo = Math.min(ev[i], ev[j]);
      const hi = Math.max(ev[i], ev[j]);
      const odd = ev[k];
      if (hi > 0 && lo / hi > 0.85 && (odd < 0.7 * lo || odd > 1.4 * hi)) round = es[k];
    }
    return { axes: out, round };
  }
  function planExplode(model, opts = {}, hidden = /* @__PURE__ */ new Set()) {
    let tris = 0;
    for (const p of model.parts) tris += p.index.length / 3;
    if (tris > (opts.maxTriangles ?? 25e5)) return null;
    const pl = new Planner(model, norm(opts.up ?? [0, 0, 1]), opts.samples ?? 240, hidden, opts.trace);
    pl.level(piecesOf(model.root, pl), 0);
    return pl.result();
  }
  function eig3(m) {
    const a = m.map((r) => [...r]);
    const v = [
      [1, 0, 0],
      [0, 1, 0],
      [0, 0, 1]
    ];
    for (let sweep = 0; sweep < 20; sweep++) {
      for (const [p, q] of [
        [0, 1],
        [0, 2],
        [1, 2]
      ]) {
        const apq = a[p][q];
        if (Math.abs(apq) < 1e-12) continue;
        const th = (a[q][q] - a[p][p]) / (2 * apq);
        const t = Math.sign(th || 1) / (Math.abs(th) + Math.sqrt(th * th + 1));
        const cs = 1 / Math.sqrt(t * t + 1);
        const sn = t * cs;
        for (let k = 0; k < 3; k++) {
          const akp = a[k][p], akq = a[k][q];
          a[k][p] = cs * akp - sn * akq;
          a[k][q] = sn * akp + cs * akq;
        }
        for (let k = 0; k < 3; k++) {
          const apk = a[p][k], aqk = a[q][k];
          a[p][k] = cs * apk - sn * aqk;
          a[q][k] = sn * apk + cs * aqk;
        }
        for (let k = 0; k < 3; k++) {
          const vkp = v[k][p], vkq = v[k][q];
          v[k][p] = cs * vkp - sn * vkq;
          v[k][q] = sn * vkp + cs * vkq;
        }
      }
    }
    return { a, v };
  }
  function turnAxis(part) {
    if (part.faces.length === 0) return null;
    const pos = part.positions;
    const ix = part.index;
    const nt = Math.floor(ix.length / 3);
    let total = 0;
    const groups = [];
    for (const f of part.faces) {
      const m = [
        [0, 0, 0],
        [0, 0, 0],
        [0, 0, 0]
      ];
      let area = 0;
      for (let t = Math.max(0, f.first); t <= Math.min(nt - 1, f.last); t++) {
        const A = ix[t * 3] * 3, B = ix[t * 3 + 1] * 3, C = ix[t * 3 + 2] * 3;
        const c = cross([pos[B] - pos[A], pos[B + 1] - pos[A + 1], pos[B + 2] - pos[A + 2]], [pos[C] - pos[A], pos[C + 1] - pos[A + 1], pos[C + 2] - pos[A + 2]]);
        const l = Math.hypot(c[0], c[1], c[2]);
        if (l === 0) continue;
        area += l;
        for (let r = 0; r < 3; r++) for (let k2 = 0; k2 < 3; k2++) m[r][k2] += c[r] * c[k2] / l;
      }
      total += area;
      if (area === 0) continue;
      const { a, v } = eig3(m);
      const ev = [a[0][0], a[1][1], a[2][2]];
      const order = [0, 1, 2].sort((x, y) => ev[x] - ev[y]);
      const lo = ev[order[0]], mid = ev[order[1]];
      if (lo > 0.03 * area || mid < 0.2 * area) continue;
      const k = order[0];
      const axis = norm([v[0][k], v[1][k], v[2][k]]);
      const g = groups.find((e) => Math.abs(dot(e.axis, axis)) > 0.99);
      if (g) g.area += area;
      else groups.push({ axis, area });
    }
    let best = null;
    for (const g of groups) if (!best || g.area > best.area) best = g;
    return best && best.area >= 0.25 * total ? best.axis : null;
  }
  function headEnd(part, axis) {
    const pos = part.positions;
    const n = pos.length / 3;
    if (n < 8) return null;
    let cx = 0, cy = 0, cz = 0;
    for (let i = 0; i < n; i++) {
      cx += pos[i * 3];
      cy += pos[i * 3 + 1];
      cz += pos[i * 3 + 2];
    }
    cx /= n;
    cy /= n;
    cz /= n;
    let t0 = Infinity, t1 = -Infinity;
    const ts = new Float64Array(n);
    const rs = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      const x = pos[i * 3] - cx, y = pos[i * 3 + 1] - cy, z = pos[i * 3 + 2] - cz;
      const t = x * axis[0] + y * axis[1] + z * axis[2];
      ts[i] = t;
      rs[i] = Math.hypot(x - t * axis[0], y - t * axis[1], z - t * axis[2]);
      if (t < t0) t0 = t;
      if (t > t1) t1 = t;
    }
    const len = t1 - t0;
    if (len <= 0) return null;
    let rLo = 0, rHi = 0;
    for (let i = 0; i < n; i++) {
      if (ts[i] <= t0 + 0.2 * len) rLo = Math.max(rLo, rs[i]);
      if (ts[i] >= t1 - 0.2 * len) rHi = Math.max(rHi, rs[i]);
    }
    if (rHi > 1.3 * rLo) return axis;
    if (rLo > 1.3 * rHi) return neg(axis);
    return null;
  }

  // tools/explode_bundle/iap/data/explode-file.ts
  var EXPLODE_FILE_VERSION = 1;
  var STORED_UP = [0, 0, 1];
  function modelKey(model) {
    let h1 = 2166136261;
    let h2 = 16777619;
    const feed = (s) => {
      for (let i = 0; i < s.length; i++) {
        const c = s.charCodeAt(i);
        h1 = Math.imul(h1 ^ c, 16777619) >>> 0;
        h2 = Math.imul(h2 ^ c, 1540483477) >>> 0;
      }
    };
    for (const p of model.parts) feed(`${p.id}|${p.name}|${p.positions.length}|${p.index.length};`);
    return `${model.parts.length}-${h1.toString(16).padStart(8, "0")}${h2.toString(16).padStart(8, "0")}`;
  }
  function toStored(plan) {
    return plan ? { offsets: [...plan.offsets], paths: [...plan.paths], holds: [...plan.holds] } : null;
  }
  function buildExplodeFile(model) {
    const t0 = Date.now();
    const opts = { up: STORED_UP };
    const whole = toStored(planExplode(model, opts));
    const groups = autoGroups(model).map((g) => ({ id: g.id, partIds: g.partIds, plan: toStored(planExplode(subModel(model, g.partIds), opts)) }));
    return { version: EXPLODE_FILE_VERSION, model: modelKey(model), up: STORED_UP, whole, groups, seconds: Math.round((Date.now() - t0) / 100) / 10 };
  }

  // tools/explode_bundle/iap/data/explode-steps.ts
  function pathLength(steps) {
    return steps.reduce((a, s) => a + Math.hypot(s[0], s[1], s[2]), 0);
  }
  function pathBetween(steps, from, to) {
    const out = [];
    const at = [0, 0, 0];
    let d = 0;
    const push = (p) => {
      const l = out[out.length - 1];
      if (!l || Math.abs(l[0] - p[0]) + Math.abs(l[1] - p[1]) + Math.abs(l[2] - p[2]) > 1e-9) out.push([p[0], p[1], p[2]]);
    };
    for (const s of steps) {
      const l = Math.hypot(s[0], s[1], s[2]);
      if (l <= 0) continue;
      const point = (t) => [at[0] + s[0] * t / l, at[1] + s[1] * t / l, at[2] + s[2] * t / l];
      if (from < d + l && to > d) {
        push(point(Math.max(0, from - d)));
        push(point(Math.min(l, to - d)));
      }
      at[0] += s[0];
      at[1] += s[1];
      at[2] += s[2];
      d += l;
      if (d >= to) break;
    }
    return out;
  }
  function trailLines(parts, span2, mode, near, holds = /* @__PURE__ */ new Map()) {
    if (mode === "off") return [];
    const live = parts.filter((p) => p.f > 0 && p.steps.length > 0);
    const lineOf = (home, steps, f, from) => {
      const to = Math.min(pathLength(steps), Math.min(1, f) * span2);
      if (to <= from) return [];
      return pathBetween(steps, from, to).map((v) => [home[0] + v[0], home[1] + v[1], home[2] + v[2]]);
    };
    if (mode === "all") return live.map((p) => lineOf(p.home, p.steps, p.f, 0)).filter((l) => l.length > 1);
    const byId = new Map(live.map((p) => [p.id, p]));
    const along = (a, b) => {
      const la = Math.hypot(a[0], a[1], a[2]), lb = Math.hypot(b[0], b[1], b[2]);
      return la > 0 && lb > 0 && Math.abs(a[0] * b[0] + a[1] * b[1] + a[2] * b[2]) > 0.999 * la * lb;
    };
    const covered = /* @__PURE__ */ new Set();
    for (const [s, held] of holds) {
      const sp = byId.get(s);
      if (!sp) continue;
      for (const h of held) {
        const hp = byId.get(h);
        if (hp && h !== s && along(hp.steps[hp.steps.length - 1], sp.steps[0])) covered.add(h);
      }
    }
    const r = (x) => Math.round(x * 2) / 2;
    const keyOf = (st) => st.map((v) => `${r(v[0])},${r(v[1])},${r(v[2])}`).join(";");
    const keys = new Map(live.map((p) => [p.id, keyOf(p.steps)]));
    const lines = [];
    for (const p of live) {
      if (covered.has(p.id)) continue;
      let cut = 0;
      if (!holds.has(p.id)) {
        const full = keys.get(p.id);
        for (const q of live) {
          if (q === p || q.f !== p.f || q.steps.length >= p.steps.length) continue;
          if (full.startsWith(keys.get(q.id) + ";")) cut = Math.max(cut, pathLength(q.steps));
        }
      }
      const l = lineOf(p.home, p.steps, p.f, cut);
      let len = 0;
      for (let i = 1; i < l.length; i++) len += Math.hypot(l[i][0] - l[i - 1][0], l[i][1] - l[i - 1][1], l[i][2] - l[i - 1][2]);
      if (l.length > 1 && len >= near / 4) lines.push(l);
    }
    return onTopOnce(lines, near / 8);
  }
  function onTopOnce(lines, tol) {
    const out = [];
    const runs = /* @__PURE__ */ new Map();
    for (const l of lines) {
      for (let i = 1; i < l.length; i++) {
        const a = l[i - 1], b = l[i];
        const d = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
        const axis = [0, 1, 2].find((k) => Math.abs(d[k]) > 1e-9 && [0, 1, 2].every((j) => j === k || Math.abs(d[j]) <= 1e-9));
        if (axis === void 0) {
          out.push([a, b]);
          continue;
        }
        const key = `${axis}|` + [0, 1, 2].map((j) => j === axis ? "" : Math.round(a[j] / tol)).join(",");
        const list = runs.get(key) ?? [];
        list.push({ axis, at: a, lo: Math.min(a[axis], b[axis]), hi: Math.max(a[axis], b[axis]) });
        runs.set(key, list);
      }
    }
    for (const list of runs.values()) {
      list.sort((x, y) => x.lo - y.lo);
      const flush = (c) => {
        const p = [c.at[0], c.at[1], c.at[2]];
        const q = [c.at[0], c.at[1], c.at[2]];
        p[c.axis] = c.lo;
        q[c.axis] = c.hi;
        out.push([p, q]);
      };
      let cur = { ...list[0] };
      for (const s of list.slice(1)) {
        if (s.lo <= cur.hi + tol) cur.hi = Math.max(cur.hi, s.hi);
        else {
          flush(cur);
          cur = { ...s };
        }
      }
      flush(cur);
    }
    return out;
  }
  function pickedTrailLines(parts, span2, mode, near, pick, holds = /* @__PURE__ */ new Map()) {
    const shown = parts.filter((p) => pick.get(p.id) ?? mode !== "off");
    return trailLines(shown, span2, mode === "off" ? "all" : mode, near, holds);
  }
  function blockTrails(parts, blocks, pick) {
    const blockOf = /* @__PURE__ */ new Map();
    for (const b of blocks) for (const id of b.partIds) blockOf.set(id, b.id);
    const out = [];
    const outPick = new Map(pick);
    const acc = /* @__PURE__ */ new Map();
    for (const p of parts) {
      const b = blockOf.get(p.id);
      if (!b) {
        out.push(p);
        continue;
      }
      const a = acc.get(b);
      const pk = pick.get(p.id);
      if (!a) acc.set(b, { sum: [...p.home], n: 1, first: p, on: pk === true, allOff: pk === false });
      else {
        a.sum = [a.sum[0] + p.home[0], a.sum[1] + p.home[1], a.sum[2] + p.home[2]];
        a.n++;
        a.on || (a.on = pk === true);
        a.allOff && (a.allOff = pk === false);
      }
    }
    for (const [b, a] of acc) {
      out.push({ id: b, home: [a.sum[0] / a.n, a.sum[1] / a.n, a.sum[2] / a.n], steps: a.first.steps, f: a.first.f });
      if (a.on) outPick.set(b, true);
      else if (a.allOff) outPick.set(b, false);
    }
    return { parts: out, pick: outPick };
  }

  // tools/explode_bundle/lines.ts
  function centres(model) {
    const out = /* @__PURE__ */ new Map();
    for (const p of model.parts) {
      const lo = [Infinity, Infinity, Infinity];
      const hi = [-Infinity, -Infinity, -Infinity];
      const pos = p.positions;
      for (let i = 0; i < pos.length; i += 3)
        for (let k = 0; k < 3; k++) {
          if (pos[i + k] < lo[k]) lo[k] = pos[i + k];
          if (pos[i + k] > hi[k]) hi[k] = pos[i + k];
        }
      out.set(p.id, [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2]);
    }
    return out;
  }
  function modelSize(model) {
    const lo = [Infinity, Infinity, Infinity];
    const hi = [-Infinity, -Infinity, -Infinity];
    for (const p of model.parts) {
      const pos = p.positions;
      for (let i = 0; i < pos.length; i += 3)
        for (let k = 0; k < 3; k++) {
          if (pos[i + k] < lo[k]) lo[k] = pos[i + k];
          if (pos[i + k] > hi[k]) hi[k] = pos[i + k];
        }
    }
    return Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) || 1;
  }
  function linesOf(paths, shown, home, near, holds, blocks, picks = /* @__PURE__ */ new Map()) {
    let span2 = 0;
    for (const st of paths.values()) span2 = Math.max(span2, pathLength(st));
    const parts = [];
    for (const id of shown) {
      const steps = paths.get(id);
      const c = home.get(id);
      if (steps?.length && c) parts.push({ id, home: c, steps, f: 1 });
    }
    const b = blockTrails(parts, blocks, picks);
    return {
      simple: pickedTrailLines(b.parts, span2, "simple", near, b.pick, holds),
      all: pickedTrailLines(b.parts, span2, "all", near, b.pick, holds)
    };
  }

  // tools/explode_bundle/drawing.ts
  var solidOf = (id) => id.replace(/\.\d+$/, "");
  function inOnePiece(paths, blocks, model) {
    const out = new Map(paths);
    for (const b of blocks) {
      const mine = new Set(b.partIds);
      let steps = [];
      let size = 0;
      for (const p of model.parts) {
        const mm = mine.has(p.id) ? modelSize({ ...model, parts: [p] }) : 0;
        if (mm > size) [steps, size] = [paths.get(p.id) ?? [], mm];
      }
      for (const id of b.partIds) if (paths.has(id)) out.set(id, steps);
    }
    return out;
  }
  var toMap = (pairs) => new Map(pairs ?? []);
  function planDrawing(bytes, fileName, hardware = [], onePiece = []) {
    const t0 = Date.now();
    const model = readViewCopy(bytes, fileName);
    const file = buildExplodeFile(model);
    const home = centres(model);
    const near = modelSize(model) * 0.04;
    const hw = new Set(hardware);
    const subs = autoGroups(model);
    const allIds2 = model.parts.map((p) => p.id);
    const variants = [];
    const whole = (shown, moved = []) => {
      const held = new Set(moved.flatMap((g) => g.partIds));
      const free = shown.filter((id) => !held.has(id));
      return onePiece.map((g) => ({ id: g.id, solids: new Set(g.parts) })).map((g) => ({ id: g.id, partIds: free.filter((id) => g.solids.has(solidOf(id))) })).filter((g) => g.partIds.length >= 2 && g.partIds.length < shown.length);
    };
    const add2 = (id, label, plan, shown, groups, ones, partIds) => {
      if (!plan) return;
      const blocks = [...groups, ...ones];
      let paths = toMap(plan.paths);
      if (groups.length) paths = rigidPaths(paths, groups);
      if (ones.length) paths = inOnePiece(paths, ones, model);
      const keep = new Set(shown);
      const holds = (plan.holds ?? []).filter(([pid]) => keep.has(pid));
      variants.push({
        id,
        label,
        partIds,
        paths: [...paths].filter(([pid]) => keep.has(pid)),
        lines: linesOf(paths, shown, home, near, toMap(plan.holds), blocks),
        holds,
        blocks: blocks.map((g) => ({ id: g.id, partIds: [...g.partIds] }))
      });
    };
    const alone = whole(allIds2, subs);
    add2("all", "Exploded", file.whole, allIds2, subs, alone, null);
    if (subs.length || alone.length) add2("parts", "Exploded, every part", file.whole, allIds2, [], [], null);
    for (const g of file.groups) {
      const sub = subs.find((s) => s.id === g.id);
      if (!sub || !listedGroup(sub, (id) => hw.has(solidOf(id)), () => false)) continue;
      add2(`g:${g.id}`, `Exploded: ${sub.name}`, g.plan, g.partIds, [], whole(g.partIds), g.partIds);
    }
    return {
      version: EXPLODE_FILE_VERSION,
      model: modelKey(model),
      parts: model.parts.length,
      seconds: Math.round((Date.now() - t0) / 100) / 10,
      file,
      variants
    };
  }
  return __toCommonJS(drawing_exports);
})();
