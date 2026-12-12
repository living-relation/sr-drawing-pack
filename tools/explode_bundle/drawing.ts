// The drawing's exploded views (ADR-123, ADR-108 Phase 3): sparkCAD's own explode planner, run on the engine's view
// copy of the model, and the smart explode lines the sparkCAD viewer draws, worked out for every exploded view the
// drawing offers. Only calls into sparkCAD's code (iap/): the planner, the groups and the lines are the viewer's,
// never a copy, so a drawing's exploded view and the viewer's show the same explode (one path per result).
//
// The engine (vieweng/explode_copy.py) writes the view copy with one glTF node per solid, in the engine's solid
// order, so part id `p<i>` is the engine's solid i. The engine moves the solids and draws the lines on the sheet.
import { type CadModel, type Vec3 } from './iap/cad-model';
import { readViewCopy } from './iap/view-copy';
import { EXPLODE_FILE_VERSION, type StoredPlan, buildExplodeFile, modelKey } from './iap/explode-file';
import { autoGroups, listedGroup, rigidPaths } from './iap/explode-groups';
import { type LineMode, type TrailPart, blockTrails, pathLength, pickedTrailLines } from './iap/explode-steps';

export { EXPLODE_FILE_VERSION };

/** One exploded view the drawing can place. */
export interface DrawingVariant {
  /** 'all' (subassemblies move as blocks), 'parts' (every part its own way) or 'g:<group id>' */
  id: string;
  label: string;
  /** the parts it shows; null = every part */
  partIds: string[] | null;
  /** each shown part's steps at full explode (mm, model axes) */
  paths: [string, Vec3[]][];
  /** smart explode lines at full explode, per line mode, as 3D polylines (mm, model axes) */
  lines: Record<Exclude<LineMode, 'off'>, Vec3[][]>;
}

export interface DrawingExplode {
  /** sparkCAD's explode file version: a drawing planned by another version is planned again */
  version: number;
  /** modelKey() of the view copy it was planned from */
  model: string;
  parts: number;
  seconds: number;
  /** the whole explode file, as the server would store it beside the model */
  file: ReturnType<typeof buildExplodeFile>;
  variants: DrawingVariant[];
}

/** A part's centre: the middle of its box, as the viewer draws its line from (cad-scene.ts `center`). */
function centres(model: CadModel): Map<string, Vec3> {
  const out = new Map<string, Vec3>();
  for (const p of model.parts) {
    const lo = [Infinity, Infinity, Infinity];
    const hi = [-Infinity, -Infinity, -Infinity];
    const pos = p.positions;
    for (let i = 0; i < pos.length; i += 3)
      for (let k = 0; k < 3; k++) {
        if (pos[i + k]! < lo[k]!) lo[k] = pos[i + k]!;
        if (pos[i + k]! > hi[k]!) hi[k] = pos[i + k]!;
      }
    out.set(p.id, [(lo[0]! + hi[0]!) / 2, (lo[1]! + hi[1]!) / 2, (lo[2]! + hi[2]!) / 2]);
  }
  return out;
}

function modelSize(model: CadModel): number {
  const lo = [Infinity, Infinity, Infinity];
  const hi = [-Infinity, -Infinity, -Infinity];
  for (const p of model.parts) {
    const pos = p.positions;
    for (let i = 0; i < pos.length; i += 3)
      for (let k = 0; k < 3; k++) {
        if (pos[i + k]! < lo[k]!) lo[k] = pos[i + k]!;
        if (pos[i + k]! > hi[k]!) hi[k] = pos[i + k]!;
      }
  }
  return Math.hypot(hi[0]! - lo[0]!, hi[1]! - lo[1]!, hi[2]! - lo[2]!) || 1;
}

const toMap = <T>(pairs: [string, T][] | undefined) => new Map<string, T>(pairs ?? []);

/** The viewer's lines for one view (cad-scene.ts drawTrails at full explode, no picks). */
function linesOf(
  paths: ReadonlyMap<string, Vec3[]>,
  shown: readonly string[],
  home: ReadonlyMap<string, Vec3>,
  near: number,
  holds: ReadonlyMap<string, string[]>,
  blocks: readonly { id: string; partIds: readonly string[] }[],
): Record<'simple' | 'all', Vec3[][]> {
  let span = 0;
  for (const st of paths.values()) span = Math.max(span, pathLength(st));
  const parts: TrailPart[] = [];
  for (const id of shown) {
    const steps = paths.get(id);
    const c = home.get(id);
    if (steps?.length && c) parts.push({ id, home: c, steps, f: 1 });
  }
  const b = blockTrails(parts, blocks, new Map());
  return {
    simple: pickedTrailLines(b.parts, span, 'simple', near, b.pick, holds),
    all: pickedTrailLines(b.parts, span, 'all', near, b.pick, holds),
  };
}

/**
 * Plan a view copy and work out every exploded view the drawing offers. `hardware` lists the part ids the engine
 * counts as hardware (screws, nuts...; a split piece `p<i>.<k>` counts as its solid `p<i>`), so a group of hardware only is not offered as its own view.
 */
export function planDrawing(bytes: ArrayBuffer, fileName: string, hardware: readonly string[] = []): DrawingExplode {
  const t0 = Date.now();
  const model = readViewCopy(bytes, fileName);
  const file = buildExplodeFile(model);
  const home = centres(model);
  const near = modelSize(model) * 0.04; // the viewer's line tolerance (cad-scene.ts: size * 0.04)
  const hw = new Set(hardware);
  const subs = autoGroups(model);
  const allIds = model.parts.map((p) => p.id);
  const variants: DrawingVariant[] = [];
  const add = (id: string, label: string, plan: StoredPlan | null, shown: string[], blocks: typeof subs, partIds: string[] | null) => {
    if (!plan) return;
    let paths = toMap(plan.paths);
    if (blocks.length) paths = rigidPaths(paths, blocks);
    const keep = new Set(shown);
    variants.push({
      id,
      label,
      partIds,
      paths: [...paths].filter(([pid]) => keep.has(pid)),
      lines: linesOf(paths, shown, home, near, toMap(plan.holds), blocks),
    });
  };
  add('all', 'Exploded', file.whole, allIds, subs, null);
  if (subs.length) add('parts', 'Exploded, every part', file.whole, allIds, [], null);
  for (const g of file.groups) {
    const sub = subs.find((s) => s.id === g.id);
    if (!sub || !listedGroup(sub, (id) => hw.has(id.replace(/\.\d+$/, '')), () => false)) continue;
    add(`g:${g.id}`, `Exploded: ${sub.name}`, g.plan, g.partIds, [], g.partIds);
  }
  return { version: EXPLODE_FILE_VERSION, model: modelKey(model), parts: model.parts.length,
           seconds: Math.round((Date.now() - t0) / 100) / 10, file, variants };
}
