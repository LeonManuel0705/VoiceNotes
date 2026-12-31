export function overlaps(count, duration, segments) {
  const result = new Map();
  const step = duration / count;
  for (const segment of segments) {
    if (!result.has(segment.speaker_id)) result.set(segment.speaker_id, { total: 0, bars: new Float32Array(count) });
    const entry = result.get(segment.speaker_id);
    entry.total += segment.end - segment.start;
    const last = Math.min(count - 1, Math.floor(segment.end / step));
    for (let bar = Math.max(0, Math.floor(segment.start / step)); bar <= last; bar++) {
      entry.bars[bar] += Math.max(0, Math.min(segment.end, (bar + 1) * step) - Math.max(segment.start, bar * step));
    }
  }
  return result;
}

export function speakersPerBar(count, duration, segments) {
  const owners = new Array(count).fill(null);
  const ranked = [...overlaps(count, duration, segments)].sort((a, b) => a[1].total - b[1].total);
  const talked = ranked.reduce((sum, [, entry]) => sum + entry.total, 0);
  const spoken = owners.filter((_, bar) => ranked.some(([, entry]) => entry.bars[bar] > 0)).length;
  ranked.forEach(([id, entry], place) => {
    const main = place === ranked.length - 1;
    const quota = main ? count : Math.max(1, Math.round((entry.total / talked) * spoken));
    const best = [...entry.bars.keys()].filter((bar) => owners[bar] === null && entry.bars[bar] > 0).sort((a, b) => entry.bars[b] - entry.bars[a]);
    for (const bar of best.slice(0, quota)) owners[bar] = id;
  });
  for (const [id, entry] of ranked) {
    entry.bars.forEach((seconds, bar) => {
      if (seconds > 0 && owners[bar] === null) owners[bar] = id;
    });
  }
  return owners;
}
