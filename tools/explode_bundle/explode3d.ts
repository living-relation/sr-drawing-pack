// The drawing editor's 3D explode window (ADR-129, ADR-108 Phase 2): sparkCAD's own 3D viewer scene (cad-scene.ts,
// unchanged) showing the engine's view copy of the model with one exploded view's steps, where the engineer edits the
// explode: pick parts (click, Ctrl or Shift-click to add), drag one along a model axis to add one step, list and edit
// the steps, turn each part's explode line on or off, undo and redo. The page (static/editor.js) builds the window
// around it and sends the result to the engine (`set_explode_steps`), which keeps it on the view element.
//
// Part ids are the engine's solids (`p<i>` = solid i, `p<i>.<k>` a piece of it, vieweng/explode_copy.py): steps,
// picks and edits are kept per solid, and every piece of a solid moves with it.
import * as THREE from 'three';
import { type CadModel, type Vec3 } from './iap/data/cad-model';
import { readViewCopy } from './iap/data/view-copy';
import { type LineMode } from './iap/data/explode-steps';
import { CadScene } from './iap/presentation/cad-scene';
import { type Block, centres, linesOf, modelSize } from './lines';

type Paths = Map<number, Vec3[]>;

export interface EditorInput {
  copy: ArrayBuffer;
  fileName: string;
  /** solid index -> its steps at full explode (mm, model axes) */
  paths: Record<string, Vec3[]>;
  /** the planner's own steps per solid ("Back to planner steps"); may be empty */
  planned?: Record<string, Vec3[]>;
  /** solid indexes the view shows, null = all */
  shown: number[] | null;
  /** each screw's held parts, planner part ids */
  holds: [string, string[]][];
  /** subassemblies that move as one block, planner part ids */
  blocks: Block[];
  /** solid index -> the engineer's own line pick (true = always drawn, false = never) */
  picks?: Record<string, boolean>;
  /** solid index -> part name, for every solid whose steps the engineer made or changed */
  edited?: Record<string, string>;
  /** solid indexes the engineer hid (X4a): not drawn, no steps or lines shown for them */
  hidden?: number[];
  /** solid index -> its turns about its own centre before its steps (ADR-142) */
  turns?: Record<string, Turn>;
  lineMode?: LineMode;
}

/** A part's turns (ADR-142): [axis 0 X, 1 Y, 2 Z, degrees] about the model axis through `at` (the part's own centre,
 * assembled), in order, before its steps. The sheet's engine turns the B-rep the same way (vieweng.xq _turn_trsf). */
export interface Turn { at: Vec3; r: [number, number][] }

/** The window's viewing direction in model axes, for "Use this angle": toward = from the model to the eye. */
export interface ViewAngle { toward: Vec3; up: Vec3 }

export interface EditorState {
  selected: { solid: number; name: string }[];
  /** the steps of the first selected part */
  steps: Vec3[];
  /** while dragging: the axis (0 X, 1 Y, 2 Z, -1 not picked yet) and the distance so far (mm) */
  drag: { axis: number; mm: number } | null;
  /** while turning with the handle's ring: the axis and the angle so far (degrees) */
  turn: { axis: number; deg: number } | null;
  /** the first selected part's turns */
  turns: [number, number][];
  canUndo: boolean;
  canRedo: boolean;
  edited: number;
  hidden: number;
}

export interface EditorResult {
  paths: Record<string, Vec3[]>;
  picks: Record<string, boolean>;
  /** each picked part's name, so a pick stays on its part over a model change */
  pick_names: Record<string, string>;
  edited: Record<string, string>;
  /** hidden solids, and their names so a hidden part stays hidden over a model change */
  hidden: number[];
  hidden_names: Record<string, string>;
  turns: Record<string, Turn>;
  lines: Record<'simple' | 'all', Vec3[][]>;
}

const AXES: Vec3[] = [[1, 0, 0], [0, 1, 0], [0, 0, 1]];

/** Engine solid index of a planner part id: 'p12' -> 12, 'p12.1' -> 12. */
export function solidOf(id: string): number {
  const m = /^p(\d+)/.exec(id);
  return m ? Number(m[1]) : -1;
}

/** The model axis a step runs along (0 X, 1 Y, 2 Z), or -1 for a step along a screw's own (tilted) axis. */
export function stepAxis(v: readonly number[]): number {
  const n = v.filter((c) => Math.abs(c) > 1e-6).length;
  if (n !== 1) return -1;
  return v.findIndex((c) => Math.abs(c) > 1e-6);
}

/** One step along a single model axis (ADR-111): the largest component, the others dropped. */
export function axisStep(v: readonly number[]): Vec3 {
  let k = 0;
  for (let i = 1; i < 3; i++) if (Math.abs(v[i]!) > Math.abs(v[k]!)) k = i;
  const out: Vec3 = [0, 0, 0];
  out[k] = v[k]!;
  return out;
}

const copySteps = (p: Paths): Paths => new Map([...p].map(([k, st]) => [k, st.map((s) => [...s] as Vec3)]));
const toPaths = (r: Record<string, Vec3[]> | undefined): Paths =>
  new Map(Object.entries(r ?? {}).map(([k, st]) => [Number(k), (st ?? []).map((s) => [s[0], s[1], s[2]] as Vec3)]));

interface Model {
  model: CadModel;
  /** solid -> its part ids (pieces) */
  pieces: Map<number, string[]>;
  names: Map<number, string>;
  /** the view's own parts (its `shown`) */
  base: Set<string>;
  /** what is drawn now: the view's parts less the hidden ones */
  shown: Set<string>;
}

function readModel(copy: ArrayBuffer, fileName: string, shown: number[] | null): Model {
  const model = readViewCopy(copy, fileName);
  const pieces = new Map<number, string[]>();
  const names = new Map<number, string>();
  const keep = shown ? new Set(shown) : null;
  const vis = new Set<string>();
  for (const p of model.parts) {
    const s = solidOf(p.id);
    if (s < 0) continue;
    if (!pieces.has(s)) pieces.set(s, []);
    pieces.get(s)!.push(p.id);
    if (p.id === `p${s}` || !names.has(s)) names.set(s, (p.name || `Part ${s + 1}`).replace(/\s*:\d+$/, ''));
    if (!keep || keep.has(s)) vis.add(p.id);
  }
  return { model, pieces, names, base: vis, shown: new Set(vis) };
}

function hideIn(m: Model, hidden: Set<number>) {
  m.shown = new Set([...m.base].filter((id) => !hidden.has(solidOf(id))));
}

function partPaths(m: Model, paths: Paths, extra: { solids: Set<number>; step: Vec3 } | null): Map<string, Vec3[]> {
  const out = new Map<string, Vec3[]>();
  for (const [s, ids] of m.pieces) {
    let st = paths.get(s) ?? [];
    if (extra && extra.solids.has(s)) st = [...st, extra.step];
    if (!st.length) continue;
    for (const id of ids) if (m.shown.has(id)) out.set(id, st);
  }
  return out;
}

function partPicks(m: Model, picks: Map<number, boolean>): Map<string, boolean> {
  const out = new Map<string, boolean>();
  for (const [s, v] of picks) for (const id of m.pieces.get(s) ?? []) out.set(id, v);
  return out;
}

function linesFrom(m: Model, paths: Paths, holds: [string, string[]][], blocks: Block[], picks: Map<number, boolean>) {
  return linesOf(partPaths(m, paths, null), [...m.shown], centres(m.model), modelSize(m.model) * 0.04, new Map(holds),
                 blocks, partPicks(m, picks));
}

const round = (v: number) => Math.round(v * 10000) / 10000;
const outSteps = (p: Paths): Record<string, Vec3[]> => {
  const o: Record<string, Vec3[]> = {};
  for (const [s, st] of [...p].sort((a, b) => a[0] - b[0])) if (st.length) o[String(s)] = st.map((v) => v.map(round) as Vec3);
  return o;
};

/** The smart lines for steps the engineer edited, without the window (after a model change keeps hand edits). */
export function linesFor(copy: ArrayBuffer, fileName: string, paths: Record<string, Vec3[]>, shown: number[] | null,
                         holds: [string, string[]][], blocks: Block[], picks: Record<string, boolean> = {},
                         hidden: number[] = []) {
  const m = readModel(copy, fileName, shown);
  hideIn(m, new Set(hidden));
  const pk = new Map(Object.entries(picks).map(([k, v]) => [Number(k), !!v]));
  const l = linesFrom(m, toPaths(paths), holds, blocks, pk);
  const r = (lines: Vec3[][]) => lines.map((line) => line.map((p) => p.map(round) as Vec3));
  return { simple: r(l.simple), all: r(l.all) };
}

interface Snapshot { paths: Paths; picks: Map<number, boolean>; edited: Map<number, string>; hidden: Set<number>; turns: Map<number, Turn> }

const AXIS_COLORS = [0xd62828, 0x2a9d3a, 0x1f6feb];
type PartGroups = Map<string, { group: THREE.Group; center: THREE.Vector3 }>;

/** The rotation of a part's turns (in order, about model axes). */
export function turnQuat(r: readonly (readonly number[])[]): THREE.Quaternion {
  const q = new THREE.Quaternion();
  for (const [axis, deg] of r) {
    const step = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(...AXES[axis!]!), ((deg ?? 0) * Math.PI) / 180);
    q.premultiply(step);
  }
  return q;
}

/** Add one turn to a list: a turn about the same axis as the last one adds to it; a whole turn drops out. */
export function addTurnTo(r: [number, number][], axis: number, deg: number): [number, number][] {
  const out = r.map((t) => [...t] as [number, number]);
  const last = out[out.length - 1];
  if (last && last[0] === axis) last[1] = Math.round(((last[1] + deg) % 360) * 10000) / 10000;
  else out.push([axis, Math.round((deg % 360) * 10000) / 10000]);
  return out.filter((t) => Math.abs(t[1]) > 1e-6);
}

export class ExplodeEditor {
  readonly scene: CadScene;
  private m: Model;
  private paths: Paths;
  private planned: Paths;
  private picks: Map<number, boolean>;
  private edited: Map<number, string>;
  private hidden: Set<number>;
  private turns: Map<number, Turn>;
  private hiddenKey = '-';
  private handle = new THREE.Group();
  private handleParts: { mesh: THREE.Object3D; kind: 'move' | 'turn'; axis: number }[] = [];
  private spin: { solids: number[]; axis: number; centre: THREE.Vector3; a0: number; deg: number; sign: number } | null = null;
  private holds: [string, string[]][];
  private blocks: Block[];
  private blockOf = new Map<number, number[]>();
  private selected: number[] = [];
  private undoStack: Snapshot[] = [];
  private redoStack: Snapshot[] = [];
  private size: number;
  private live: { solids: Set<number>; anchor: THREE.Vector3; x: number; y: number; axis: number; s0: number; mm: number; snap: number } | null = null;
  private press: { x: number; y: number; empty: boolean } | null = null;
  private ray = new THREE.Raycaster();
  private off: (() => void)[] = [];

  constructor(readonly host: HTMLElement, input: EditorInput, private onChange: (s: EditorState) => void = () => {}) {
    this.m = readModel(input.copy, input.fileName, input.shown);
    this.paths = toPaths(input.paths);
    this.planned = toPaths(input.planned);
    this.picks = new Map(Object.entries(input.picks ?? {}).map(([k, v]) => [Number(k), !!v]));
    this.edited = new Map(Object.entries(input.edited ?? {}).map(([k, v]) => [Number(k), String(v)]));
    this.hidden = new Set((input.hidden ?? []).map(Number));
    this.turns = new Map(Object.entries(input.turns ?? {}).map(([k, v]) => [Number(k), { at: [...v.at] as Vec3, r: v.r.map((t) => [...t] as [number, number]) }]));
    hideIn(this.m, this.hidden);
    this.holds = input.holds ?? [];
    this.blocks = input.blocks ?? [];
    for (const b of this.blocks) {
      const solids = [...new Set(b.partIds.map(solidOf).filter((s) => s >= 0))];
      for (const s of solids) this.blockOf.set(s, solids);
    }
    this.size = modelSize(this.m.model);
    this.scene = new CadScene(host);
    this.scene.load(this.m.model);
    this.scene.setLineBlocks(this.blocks);
    this.scene.setLineMode(input.lineMode ?? 'simple');
    this.buildHandle();
    this.apply();
    this.scene.fit('iso');
    const down = (e: PointerEvent) => this.down(e);
    const move = (e: PointerEvent) => this.move(e);
    const up = (e: PointerEvent) => this.up(e);
    const key = (e: KeyboardEvent) => this.key(e);
    const dbl = (e: MouseEvent) => {
      const hit = this.scene.pick(e.clientX, e.clientY);
      if (hit) this.scene.focusParts(this.m.pieces.get(solidOf(hit.partId)) ?? []);
    };
    host.addEventListener('pointerdown', down, true);
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
    window.addEventListener('keydown', key);
    host.addEventListener('dblclick', dbl);
    this.off.push(() => host.removeEventListener('pointerdown', down, true), () => window.removeEventListener('pointermove', move),
                  () => window.removeEventListener('pointerup', up), () => window.removeEventListener('keydown', key),
                  () => host.removeEventListener('dblclick', dbl));
  }

  // ---- what the page lists ----
  parts(): { solid: number; name: string; shown: boolean; hidden: boolean; edited: boolean; pick: boolean | null; steps: number }[] {
    return [...this.m.pieces.keys()].sort((a, b) => a - b).map((s) => ({
      solid: s,
      name: this.m.names.get(s) ?? `Part ${s + 1}`,
      shown: (this.m.pieces.get(s) ?? []).some((id) => this.m.base.has(id)),
      hidden: this.hidden.has(s),
      edited: this.edited.has(s),
      pick: this.picks.has(s) ? this.picks.get(s)! : null,
      steps: (this.paths.get(s) ?? []).length,
    }));
  }

  state(): EditorState {
    const first = this.selected[0];
    return {
      selected: this.selected.map((s) => ({ solid: s, name: this.m.names.get(s) ?? `Part ${s + 1}` })),
      steps: first === undefined ? [] : (this.paths.get(first) ?? []).map((v) => [...v] as Vec3),
      drag: this.live && this.live.axis >= -1 ? { axis: this.live.axis, mm: this.live.mm } : null,
      turn: this.spin ? { axis: this.spin.axis, deg: this.spin.deg } : null,
      turns: first === undefined ? [] : (this.turns.get(first)?.r ?? []).map((t) => [...t] as [number, number]),
      canUndo: this.undoStack.length > 0,
      canRedo: this.redoStack.length > 0,
      edited: this.edited.size,
      hidden: this.hidden.size,
    };
  }

  // ---- selection ----
  /** mode: 'set' (only these), 'toggle' (add or take away), 'add' */
  select(solids: number[], mode: 'set' | 'toggle' | 'add' = 'set') {
    const shown = solids.filter((s) => (this.m.pieces.get(s) ?? []).some((id) => this.m.shown.has(id)));
    if (mode === 'set') this.selected = [...new Set(shown)];
    else {
      const cur = new Set(this.selected);
      const allIn = shown.every((s) => cur.has(s));
      for (const s of shown) {
        if (mode === 'toggle' && allIn) cur.delete(s);
        else cur.add(s);
      }
      this.selected = [...cur];
    }
    this.paint();
  }

  /** A click picks a part's whole subassembly when the view moves it as one block; Alt picks the part alone. */
  private unitOf(solid: number, alone: boolean): number[] {
    return !alone && this.blockOf.has(solid) ? this.blockOf.get(solid)! : [solid];
  }

  // ---- edits (each one undo step) ----
  private snap(): Snapshot {
    return { paths: copySteps(this.paths), picks: new Map(this.picks), edited: new Map(this.edited), hidden: new Set(this.hidden),
             turns: new Map([...this.turns].map(([k, t]) => [k, { at: [...t.at] as Vec3, r: t.r.map((x) => [...x] as [number, number]) }])) };
  }

  private remember() {
    this.undoStack.push(this.snap());
    if (this.undoStack.length > 200) this.undoStack.shift();
    this.redoStack = [];
  }

  private restore(from: Snapshot[], to: Snapshot[]) {
    const s = from.pop();
    if (!s) return;
    to.push(this.snap());
    this.paths = s.paths;
    this.picks = s.picks;
    this.edited = s.edited;
    this.hidden = s.hidden;
    this.turns = s.turns;
    hideIn(this.m, this.hidden);
    this.selected = this.selected.filter((x) => !this.hidden.has(x));
    this.apply();
  }

  undo() { this.restore(this.undoStack, this.redoStack); }
  redo() { this.restore(this.redoStack, this.undoStack); }

  private touched(solids: Iterable<number>) {
    for (const s of solids) this.edited.set(s, this.m.names.get(s) ?? '');
  }

  /** Add one step to each of these parts (mm along one model axis). */
  addStep(solids: number[], step: Vec3) {
    const st = axisStep(step);
    if (!solids.length || Math.hypot(...st) < 1e-6) return;
    this.remember();
    for (const s of solids) this.paths.set(s, [...(this.paths.get(s) ?? []), st]);
    this.touched(solids);
    this.apply();
  }

  /**
   * Change one step's length (mm, keeps its direction; a minus sign turns it round; 0 deletes it). A step along a
   * model axis reads as + or - along it; a screw's planned step runs along the screw's own axis (its length is
   * then always measured outward, as planned).
   */
  setStepLength(solid: number, i: number, mm: number) {
    const st = this.paths.get(solid);
    if (!st || !st[i] || !Number.isFinite(mm)) return;
    this.remember();
    const v = st[i]!;
    const len = Math.hypot(v[0], v[1], v[2]);
    const k = stepAxis(v);
    const next = st.map((w) => [...w] as Vec3);
    if (Math.abs(mm) < 1e-6 || len < 1e-9) next.splice(i, 1);
    else if (k >= 0) next[i] = AXES[k]!.map((c) => c * mm) as Vec3;
    else next[i] = v.map((c) => (c / len) * mm) as Vec3;
    this.paths.set(solid, next);
    this.touched([solid]);
    this.apply();
  }

  /** Change one step's axis (0 X, 1 Y, 2 Z), keeping its length (and its sign, for a step along a model axis). */
  setStepAxis(solid: number, i: number, axis: number) {
    const st = this.paths.get(solid);
    if (!st || !st[i] || !(axis >= 0 && axis <= 2)) return;
    const v = st[i]!;
    const k = stepAxis(v);
    if (k === axis) return;
    this.remember();
    const signed = k >= 0 ? v[k]! : Math.hypot(v[0], v[1], v[2]);
    const next = st.map((w) => [...w] as Vec3);
    next[i] = AXES[axis]!.map((c) => c * signed) as Vec3;
    this.paths.set(solid, next);
    this.touched([solid]);
    this.apply();
  }

  deleteStep(solid: number, i: number) {
    const st = this.paths.get(solid);
    if (!st || !st[i]) return;
    this.remember();
    this.paths.set(solid, st.filter((_v, j) => j !== i));
    this.touched([solid]);
    this.apply();
  }

  /** Move a step up or down the list (-1 earlier, +1 later). */
  moveStep(solid: number, i: number, by: number) {
    const st = this.paths.get(solid);
    const j = i + by;
    if (!st || !st[i] || j < 0 || j >= st.length) return;
    this.remember();
    const next = st.map((v) => [...v] as Vec3);
    [next[i], next[j]] = [next[j]!, next[i]!];
    this.paths.set(solid, next);
    this.touched([solid]);
    this.apply();
  }

  /** Turn each of these parts about its own centre by `deg` degrees about one model axis (ADR-142): one undo step. */
  addTurn(solids: number[], axis: number, deg: number) {
    if (!solids.length || !(axis >= 0 && axis <= 2) || !Number.isFinite(deg) || Math.abs(deg % 360) < 1e-6) return;
    this.remember();
    for (const s of solids) {
      const t = this.turns.get(s) ?? { at: this.centreOf(s), r: [] };
      const r = addTurnTo(t.r, axis, deg);
      if (r.length) this.turns.set(s, { at: t.at, r });
      else this.turns.delete(s);
    }
    this.touched(solids);
    this.apply();
  }

  /** Take every turn off these parts: one undo step. */
  clearTurns(solids: number[]) {
    const had = solids.filter((s) => this.turns.has(s));
    if (!had.length) return;
    this.remember();
    for (const s of had) this.turns.delete(s);
    this.touched(had);
    this.apply();
  }

  /** "Use this angle" (ADR-142): the direction the window looks from, in model axes, rounded. */
  viewAngle(): ViewAngle {
    const cam = this.scene.camera;
    cam.updateMatrixWorld();
    const look = cam.getWorldDirection(new THREE.Vector3());
    const up = new THREE.Vector3(0, 1, 0).applyQuaternion(cam.quaternion);
    const r4 = (v: THREE.Vector3) => v.toArray().map((c) => Math.round(c * 10000) / 10000 + 0) as Vec3;
    return { toward: r4(look.negate()), up: r4(up) };
  }

  /** These parts go back to the planner's own steps (and stop counting as hand-edited). */
  resetToPlanner(solids: number[]) {
    if (!solids.length) return;
    this.remember();
    for (const s of solids) {
      const p = this.planned.get(s);
      if (p?.length) this.paths.set(s, p.map((v) => [...v] as Vec3));
      else this.paths.delete(s);
      this.edited.delete(s);
    }
    this.apply();
  }

  /** The parts' own explode line: true = always drawn, false = never, null = as the line mode says. */
  setPick(solids: number[], value: boolean | null) {
    if (!solids.length) return;
    this.remember();
    for (const s of solids) {
      if (value === null) this.picks.delete(s);
      else this.picks.set(s, value);
    }
    this.apply();
  }

  /** Hide these parts (true) or show them again (false): one undo step. A hidden part is not drawn in the window
   * or on the sheet, and has no explode line. */
  setHidden(solids: number[], hide: boolean) {
    const change = solids.filter((s) => this.m.pieces.has(s) && this.hidden.has(s) !== hide);
    if (!change.length) return;
    this.remember();
    for (const s of change) {
      if (hide) this.hidden.add(s);
      else this.hidden.delete(s);
    }
    hideIn(this.m, this.hidden);
    if (hide) this.selected = this.selected.filter((s) => !this.hidden.has(s));
    this.apply();
  }

  /** Show every hidden part again. */
  showAll() {
    this.setHidden([...this.hidden], false);
  }

  setLineMode(mode: LineMode) {
    this.scene.setLineMode(mode);
  }

  fit() {
    this.scene.fit('iso');
  }

  result(): EditorResult {
    const picks: Record<string, boolean> = {};
    const pick_names: Record<string, string> = {};
    for (const [s, v] of [...this.picks].sort((a, b) => a[0] - b[0])) {
      picks[String(s)] = v;
      pick_names[String(s)] = this.m.names.get(s) ?? '';
    }
    const edited: Record<string, string> = {};
    for (const [s, v] of [...this.edited].sort((a, b) => a[0] - b[0])) edited[String(s)] = v;
    const hidden = [...this.hidden].sort((a, b) => a - b);
    const hidden_names: Record<string, string> = {};
    for (const s of hidden) hidden_names[String(s)] = this.m.names.get(s) ?? '';
    const l = linesFrom(this.m, this.paths, this.holds, this.blocks, this.picks);
    const r = (lines: Vec3[][]) => lines.map((line) => line.map((p) => p.map(round) as Vec3));
    const turns: Record<string, Turn> = {};
    for (const [s, t] of [...this.turns].sort((a, b) => a[0] - b[0])) {
      if (t.r.length) turns[String(s)] = { at: t.at.map(round) as Vec3, r: t.r.map(([a, d]) => [a, round(d)] as [number, number]) };
    }
    return { paths: outSteps(this.paths), picks, pick_names, edited, hidden, hidden_names, turns,
             lines: { simple: r(l.simple), all: r(l.all) } };
  }

  dispose() {
    for (const f of this.off) f();
    // renderer.dispose() keeps the WebGL context until garbage collection; a big model opened a few times in one
    // editor session then runs the page out of memory (AOI, 1,087 parts). Drop the context at once.
    const canvas = this.scene.domElement;
    this.scene.dispose();
    const gl = (canvas.getContext('webgl2') || canvas.getContext('webgl')) as WebGLRenderingContext | null;
    gl?.getExtension('WEBGL_lose_context')?.loseContext();
  }

  // ---- drawing ----
  private apply(extra: { solids: Set<number>; step: Vec3 } | null = null) {
    const key = [...this.hidden].sort((a, b) => a - b).join(',');
    if (key !== this.hiddenKey) {
      this.hiddenKey = key;
      this.scene.setHidden(new Set(this.m.model.parts.map((p) => p.id).filter((id) => !this.m.shown.has(id))));
    }
    this.scene.setExplodePlan({ offsets: new Map(), paths: partPaths(this.m, this.paths, extra), holds: new Map(this.holds) });
    this.scene.setLinePicks(partPicks(this.m, this.picks));
    this.scene.setExplode(1);
    this.placeTurns();
    this.paint();
  }

  // ---- turns and the move-and-rotate handle (ADR-142) ----
  /** cad-scene.ts is sparkCAD's file, copied unchanged: its part groups are read here, not through a new method. */
  private groups(): PartGroups {
    return (this.scene as unknown as { parts: PartGroups }).parts;
  }

  /** A part's own centre, assembled (model mm): the middle of its pieces' boxes. */
  private centreOf(s: number): Vec3 {
    const box = new THREE.Box3();
    const g = this.groups();
    for (const id of this.m.pieces.get(s) ?? []) {
      const o = g.get(id);
      if (!o) continue;
      const geo = (o.group.children[0] as THREE.Mesh).geometry;
      if (!geo.boundingBox) geo.computeBoundingBox();
      box.union(geo.boundingBox!);
    }
    const c = box.isEmpty() ? new THREE.Vector3() : box.getCenter(new THREE.Vector3());
    return c.toArray().map((v) => Math.round(v * 10000) / 10000) as Vec3;
  }

  /** Each turned part: rotation about its centre, on top of the position cad-scene gave it from its steps. */
  private placeTurns() {
    const g = this.groups();
    const sp = this.spin;
    for (const [s, ids] of this.m.pieces) {
      const t = this.turns.get(s);
      let r = t?.r ?? [];
      if (sp && sp.solids.includes(s)) r = addTurnTo(r, sp.axis, sp.deg);
      const q = turnQuat(r);
      const at = new THREE.Vector3(...(t?.at ?? (r.length ? this.centreOf(s) : [0, 0, 0])));
      const shift = at.clone().sub(at.clone().applyQuaternion(q));
      for (const id of ids) {
        const o = g.get(id);
        if (!o) continue;
        o.group.quaternion.copy(q);
        if (r.length) o.group.position.add(shift);
      }
    }
    this.placeHandle();
    this.scene.requestRender();
  }

  private buildHandle() {
    const on = (m: THREE.Material) => Object.assign(m, { depthTest: false, depthWrite: false, transparent: true });
    for (let k = 0; k < 3; k++) {
      const mat = on(new THREE.MeshBasicMaterial({ color: AXIS_COLORS[k] }));
      const dir = new THREE.Vector3(...AXES[k]!);
      const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 1, 8), mat);
      const tip = new THREE.Mesh(new THREE.ConeGeometry(0.08, 0.25, 12), mat);
      shaft.position.y = 0.5;
      tip.position.y = 1.1;
      const arrow = new THREE.Group();
      arrow.add(shaft, tip);
      arrow.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir);
      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.7, 0.03, 8, 48), on(new THREE.MeshBasicMaterial({ color: AXIS_COLORS[k], opacity: 0.85 })));
      ring.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), dir);
      // wider see-through grips around the thin arrow and ring, so they are easy to catch with the mouse
      const grip = on(new THREE.MeshBasicMaterial({ opacity: 0 }));
      const shaftGrip = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 1.25, 8), grip);
      shaftGrip.position.y = 0.62;
      arrow.add(shaftGrip);
      ring.add(new THREE.Mesh(new THREE.TorusGeometry(0.7, 0.09, 8, 48), grip));
      for (const o of [shaft, tip, ring]) o.renderOrder = 1000;
      this.handle.add(arrow, ring);
      this.handleParts.push({ mesh: arrow, kind: 'move', axis: k }, { mesh: ring, kind: 'turn', axis: k });
    }
    this.handle.visible = false;
    this.scene.scene.add(this.handle);
  }

  /** The handle sits on the selected parts' middle, as drawn now, sized to the model. */
  private placeHandle() {
    if (!this.selected.length) {
      this.handle.visible = false;
      return;
    }
    const box = new THREE.Box3();
    const g = this.groups();
    for (const s of this.selected) for (const id of this.m.pieces.get(s) ?? []) {
      const o = g.get(id);
      if (o) box.expandByObject(o.group);
    }
    if (box.isEmpty()) {
      this.handle.visible = false;
      return;
    }
    this.handle.position.copy(box.getCenter(new THREE.Vector3()));
    this.handle.scale.setScalar(this.size * 0.12);
    this.handle.visible = true;
  }

  /** The handle part under the pointer, if any. */
  private handleAt(x: number, y: number): { kind: 'move' | 'turn'; axis: number } | null {
    if (!this.handle.visible) return null;
    const r = this.host.getBoundingClientRect();
    this.ray.setFromCamera(new THREE.Vector2(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1), this.scene.camera);
    this.ray.params.Line = { threshold: 1 };
    this.handle.updateMatrixWorld(true);
    const hits = this.ray.intersectObject(this.handle, true);
    for (const h of hits) {
      const part = this.handleParts.find((p) => p.mesh === h.object || p.mesh.children.includes(h.object) ||
                                          (h.object.parent !== null && p.mesh.children.includes(h.object.parent)));
      if (part) return { kind: part.kind, axis: part.axis };
    }
    return null;
  }

  private screenAngle(x: number, y: number, centre: THREE.Vector3): number {
    const c = this.scene.toScreen(centre.toArray() as Vec3); // px from the canvas corner
    const r = this.scene.domElement.getBoundingClientRect();
    return Math.atan2(y - r.top - c.y, x - r.left - c.x);
  }

  private paint() {
    const ids = new Set<string>();
    for (const s of this.selected) for (const id of this.m.pieces.get(s) ?? []) ids.add(id);
    this.scene.setSelected(ids);
    this.placeHandle();
    this.scene.requestRender();
    this.onChange(this.state());
  }

  // ---- mouse: click picks, drag on a part adds one step along a model axis ----
  private down(e: PointerEvent) {
    if (e.button !== 0) return;
    const grip = this.handleAt(e.clientX, e.clientY);
    if (grip) {
      e.stopPropagation();
      e.preventDefault();
      const solids = [...this.selected];
      if (grip.kind === 'move') {
        // an arrow: drag along that one axis (the same step as dragging the part, ADR-111)
        this.live = { solids: new Set(solids), anchor: this.handle.position.clone(), x: e.clientX, y: e.clientY, axis: grip.axis, s0: 0, mm: 0, snap: 1 };
        this.setAxis(grip.axis);
      } else {
        const centre = this.handle.position.clone();
        // seen from the axis's own side, a turn to the left on screen is a plus turn (right-hand rule)
        const look = this.scene.camera.getWorldDirection(new THREE.Vector3());
        const sign = look.dot(new THREE.Vector3(...AXES[grip.axis]!)) > 0 ? 1 : -1;
        this.spin = { solids, axis: grip.axis, centre, a0: this.screenAngle(e.clientX, e.clientY, centre), deg: 0, sign };
      }
      return;
    }
    const hit = this.scene.pick(e.clientX, e.clientY);
    if (!hit) {
      this.press = { x: e.clientX, y: e.clientY, empty: true };
      return; // orbit
    }
    e.stopPropagation(); // the part is picked, not the view turned
    e.preventDefault();
    const unit = this.unitOf(solidOf(hit.partId), e.altKey);
    if (e.ctrlKey || e.metaKey || e.shiftKey) {
      this.select(unit, 'toggle');
      return;
    }
    if (!unit.every((s) => this.selected.includes(s))) this.select(unit, 'set');
    this.live = { solids: new Set(this.selected), anchor: hit.point.clone(), x: e.clientX, y: e.clientY, axis: -2, s0: 0, mm: 0, snap: 1 };
  }

  private along(axis: number, x: number, y: number): number {
    const L = this.live!;
    const r = this.host.getBoundingClientRect();
    this.ray.setFromCamera(new THREE.Vector2(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1), this.scene.camera);
    const d = new THREE.Vector3(...AXES[axis]!);
    const u = this.ray.ray.direction;
    const w0 = L.anchor.clone().sub(this.ray.ray.origin);
    const b = d.dot(u);
    const den = 1 - b * b;
    if (Math.abs(den) < 1e-6) return L.s0 + L.mm;
    return (b * u.dot(w0) - d.dot(w0)) / den;
  }

  private screenDir(axis: number): THREE.Vector2 {
    const L = this.live!;
    const a = this.scene.toScreen(L.anchor.toArray() as Vec3);
    const tip = L.anchor.clone().add(new THREE.Vector3(...AXES[axis]!).multiplyScalar(this.size * 0.1));
    const b = this.scene.toScreen(tip.toArray() as Vec3);
    return new THREE.Vector2(b.x - a.x, b.y - a.y);
  }

  private pickAxis(dx: number, dy: number): number {
    const m = new THREE.Vector2(dx, dy).normalize();
    let best = -1;
    let score = 0;
    for (let k = 0; k < 3; k++) {
      const v = this.screenDir(k);
      if (v.length() < 8) continue; // the axis points at the viewer: it cannot be dragged along here
      const sc = Math.abs(m.dot(v.normalize()));
      if (sc > score) {
        score = sc;
        best = k;
      }
    }
    return best;
  }

  private setAxis(axis: number) {
    const L = this.live!;
    L.axis = axis;
    L.s0 = this.along(axis, L.x, L.y);
    L.mm = 0;
  }

  private move(e: PointerEvent) {
    const sp = this.spin;
    if (sp) {
      let a = this.screenAngle(e.clientX, e.clientY, sp.centre) - sp.a0;
      a = Math.atan2(Math.sin(a), Math.cos(a));
      const snap = e.shiftKey ? 15 : 1;
      sp.deg = Math.round((sp.sign * a * 180) / Math.PI / snap) * snap;
      this.placeTurns();
      this.onChange(this.state());
      return;
    }
    const L = this.live;
    if (!L) return;
    const dx = e.clientX - L.x;
    const dy = e.clientY - L.y;
    if (L.axis === -2) {
      if (Math.hypot(dx, dy) < 6) return;
      const k = this.pickAxis(dx, dy);
      if (k < 0) return;
      this.setAxis(k);
    }
    L.snap = e.shiftKey ? 5 : 1;
    const raw = this.along(L.axis, e.clientX, e.clientY) - L.s0;
    L.mm = Math.round(raw / L.snap) * L.snap;
    const step = AXES[L.axis]!.map((c) => c * L.mm) as Vec3;
    this.apply({ solids: L.solids, step });
  }

  private up(e: PointerEvent) {
    const press = this.press;
    this.press = null;
    if (press && press.empty && Math.hypot(e.clientX - press.x, e.clientY - press.y) < 4 && !(e.ctrlKey || e.shiftKey || e.metaKey)) {
      this.select([], 'set');
    }
    const sp = this.spin;
    if (sp) {
      this.spin = null;
      if (Math.abs(sp.deg) > 1e-6) this.addTurn(sp.solids, sp.axis, sp.deg);
      else this.apply();
      return;
    }
    const L = this.live;
    if (!L) return;
    this.live = null;
    if (L.axis >= 0 && Math.abs(L.mm) > 1e-6) this.addStep([...L.solids], AXES[L.axis]!.map((c) => c * L.mm) as Vec3);
    else this.apply();
  }

  private key(e: KeyboardEvent) {
    const L = this.live;
    if (L && L.axis !== -2 && 'xyzXYZ'.includes(e.key) && e.key.length === 1) {
      this.setAxis('xyz'.indexOf(e.key.toLowerCase()));
      this.apply();
      e.preventDefault();
    } else if (L && e.key === 'Escape') {
      this.live = null;
      this.apply();
    } else if (this.spin && e.key === 'Escape') {
      this.spin = null;
      this.apply();
    }
  }
}

/** Open the window's 3D part in `host`. */
export function open(host: HTMLElement, input: EditorInput, onChange?: (s: EditorState) => void): ExplodeEditor {
  return new ExplodeEditor(host, input, onChange);
}
