// Smart explode lines at full explode, as the sparkCAD viewer draws them (cad-scene.ts drawTrails): shared by the
// planner script (drawing.ts, a drawing's exploded views) and the 3D explode window (explode3d.ts, ADR-128), so both
// give the same lines for the same steps. Only calls sparkCAD's own code (iap/data).
import { type CadModel, type Vec3 } from './iap/data/cad-model';
import { type TrailPart, blockTrails, pathLength, pickedTrailLines } from './iap/data/explode-steps';

export type Block = { id: string; partIds: readonly string[] };

/** Each part's centre: the middle of its box, as the viewer draws its line from (cad-scene.ts `center`). */
export function centres(model: CadModel): Map<string, Vec3> {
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

/** The model's box diagonal (mm). */
export function modelSize(model: CadModel): number {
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

/**
 * The viewer's lines for one view at full explode: Simple and All. `picks` are the engineer's own per-part line picks
 * (true = always drawn, false = never), over the mode (ADR-111).
 */
export function linesOf(
  paths: ReadonlyMap<string, Vec3[]>,
  shown: readonly string[],
  home: ReadonlyMap<string, Vec3>,
  near: number,
  holds: ReadonlyMap<string, string[]>,
  blocks: readonly Block[],
  picks: ReadonlyMap<string, boolean> = new Map(),
): Record<'simple' | 'all', Vec3[][]> {
  let span = 0;
  for (const st of paths.values()) span = Math.max(span, pathLength(st));
  const parts: TrailPart[] = [];
  for (const id of shown) {
    const steps = paths.get(id);
    const c = home.get(id);
    if (steps?.length && c) parts.push({ id, home: c, steps, f: 1 });
  }
  const b = blockTrails(parts, blocks, picks);
  return {
    simple: pickedTrailLines(b.parts, span, 'simple', near, b.pick, holds),
    all: pickedTrailLines(b.parts, span, 'all', near, b.pick, holds),
  };
}
