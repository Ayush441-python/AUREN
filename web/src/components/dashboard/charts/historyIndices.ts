export function historyIndices(length: number, drawdowns?: number[]): number[] {
  const step = Math.max(1, Math.floor(length / 100));
  if (step === 1) return Array.from({ length }, (_, i) => i);

  const indices = new Set([0, length - 1]);
  let worst = 0;
  let lastHigh = 0;
  let peak = 0;
  let trough = 0;
  for (let i = 0; i < length; i++) {
    if (i % step === 0) indices.add(i);
    const value = drawdowns?.[i];
    if (value == null || !Number.isFinite(value)) continue;
    if (value === 0) lastHigh = i;
    if (value < worst) {
      peak = lastHigh;
      trough = i;
      worst = value;
    }
  }

  // Preserve the high-water mark and the shape of a one-session dip.
  if (worst < 0) {
    indices.add(peak);
    indices.add(Math.max(0, trough - 1));
    indices.add(trough);
    indices.add(Math.min(length - 1, trough + 1));
  }
  return [...indices].sort((a, b) => a - b);
}
