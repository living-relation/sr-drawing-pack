// The drawing's exploded views (ADR-123, ADR-108 Phase 3): sparkCAD's own explode planner, run on the engine's view
// copy of the model, and the smart explode lines the sparkCAD viewer draws, worked out for every exploded view the
// drawing offers. Only calls into sparkCAD's code (iap/): the planner, the groups and the lines are the viewer's,
// never a copy, so a drawing's exploded view and the viewer's show the same explode (one path per result).
//
// The engine (vieweng/explode_copy.py) writes the view copy with one glTF node per solid, in the engine's solid
// order, so part id `p<i>` is the engine's solid i. The engine moves the solids and draws the lines on the sheet.
import { type CadModel, type Vec3 } from './iap/data/cad-model';
import { readViewCopy } from './iap/data/view-copy';
import { EXPLODE_FILE_VERSION, type StoredPlan, buildExplodeFile, modelKey } from './iap/data/explode-file';
import { autoGroups, listedGroup, rigidPaths } from './iap/data/explode-groups';
import { type LineMode } from './iap/data/explode-steps';
import { type Block, centres, linesOf, modelSize } from './lines';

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
  /** each screw's held parts (the line rule that runs a screw's line through the holes it holds, ADR-111) */
  holds: [string, string[]][];
  /** subassemblies that move as one block in this view (one line each) */
  blocks: Block[];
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

/** A sub-assembly that is one row of the drawing's parts list: it moves in one piece, whatever sits beside it (ADR-317). */
export interface OnePiece {
  id: string;
  /** its solids' part ids (`p<i>`) */
  parts: readonly string[];
}

/** The solid a part id stands for: a split piece `p<i>.<k>` is part of solid `p<i>`. */
const solidOf = (id: string) => id.replace(/\.\d+$/, '');

/** Each block's parts all take the steps of its largest part, so its screws and small parts stay in it. */
function inOnePiece(paths: ReadonlyMap<string, Vec3[]>, blocks: readonly Block[], model: CadModel): Map<string, Vec3[]> {
  const out = new Map(paths);
  for (const b of blocks) {
    const mine = new Set(b.partIds);
    let steps: Vec3[] = [];
    let size = 0;
    for (const p of model.parts) {
      const mm = mine.has(p.id) ? modelSize({ ...model, parts: [p] }) : 0;
      if (mm > size) [steps, size] = [paths.get(p.id) ?? [], mm];
    }
    for (const id of b.partIds) if (paths.has(id)) out.set(id, steps);
  }
  return out;
}

const toMap = <T>(pairs: [string, T][] | undefined) => new Map<string, T>(pairs ?? []);

/**
 * Plan a view copy and work out every exploded view the drawing offers. `hardware` lists the part ids the engine
 * counts as hardware (screws, nuts...; a split piece `p<i>.<k>` counts as its solid `p<i>`), so a group of hardware only is not offered as its own view.
 * `onePiece`: the sub-assemblies the parts list has as one row. sparkCAD's groups need two sub-assemblies side by side; these
 * stay whole beside loose parts too, and inside another sub-assembly's own view.
 */
export function planDrawing(
  bytes: ArrayBuffer,
  fileName: string,
  hardware: readonly string[] = [],
  onePiece: readonly OnePiece[] = [],
): DrawingExplode {
  const t0 = Date.now();
  const model = readViewCopy(bytes, fileName);
  const file = buildExplodeFile(model);
  const home = centres(model);
  const near = modelSize(model) * 0.04; // the viewer's line tolerance (cad-scene.ts: size * 0.04)
  const hw = new Set(hardware);
  const subs = autoGroups(model);
  const allIds = model.parts.map((p) => p.id);
  const variants: DrawingVariant[] = [];
  /** the one-piece sub-assemblies inside `shown`, not the one that is all of it and none that a block of `moved` holds */
  const whole = (shown: readonly string[], moved: typeof subs = []): Block[] => {
    const held = new Set(moved.flatMap((g) => g.partIds));
    const free = shown.filter((id) => !held.has(id));
    return onePiece
      .map((g) => ({ id: g.id, solids: new Set(g.parts) }))
      .map((g) => ({ id: g.id, partIds: free.filter((id) => g.solids.has(solidOf(id))) }))
      .filter((g) => g.partIds.length >= 2 && g.partIds.length < shown.length);
  };
  const add = (id: string, label: string, plan: StoredPlan | null, shown: string[], groups: typeof subs, ones: Block[], partIds: string[] | null) => {
    if (!plan) return;
    const blocks: Block[] = [...groups, ...ones];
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
      blocks: blocks.map((g) => ({ id: g.id, partIds: [...g.partIds] })),
    });
  };
  const alone = whole(allIds, subs);
  add('all', 'Exploded', file.whole, allIds, subs, alone, null);
  if (subs.length || alone.length) add('parts', 'Exploded, every part', file.whole, allIds, [], [], null);
  for (const g of file.groups) {
    const sub = subs.find((s) => s.id === g.id);
    if (!sub || !listedGroup(sub, (id) => hw.has(solidOf(id)), () => false)) continue;
    add(`g:${g.id}`, `Exploded: ${sub.name}`, g.plan, g.partIds, [], whole(g.partIds), g.partIds);
  }
  return { version: EXPLODE_FILE_VERSION, model: modelKey(model), parts: model.parts.length,
           seconds: Math.round((Date.now() - t0) / 100) / 10, file, variants };
}
