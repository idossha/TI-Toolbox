// Generated from desktop/src/renderer/pages/_shared/scene/model.ts; do not edit.
function slotCount(pairs) {
  return pairs.length * 2;
}
function slotAt(pairs, slot) {
  return pairs[Math.floor(slot / 2)]?.[slot % 2] ?? "";
}
function withSlot(pairs, slot, value) {
  const row = Math.floor(slot / 2);
  const col = slot % 2;
  return pairs.map((pair, i) => i === row ? col === 0 ? [value, pair[1]] : [pair[0], value] : pair);
}
function slotOf(pairs, name) {
  for (let i = 0; i < slotCount(pairs); i += 1) if (slotAt(pairs, i) === name) return i;
  return -1;
}
function advanceSlot(pairs, from) {
  const n = slotCount(pairs);
  if (n === 0) return 0;
  for (let step = 1; step <= n; step += 1) {
    const slot = (from + step) % n;
    if (slotAt(pairs, slot) === "") return slot;
  }
  return (from + 1) % n;
}
function applyElectrodePick(pairs, cursor, name) {
  if (slotCount(pairs) === 0) return { pairs, cursor: 0 };
  const existing = slotOf(pairs, name);
  if (existing >= 0) return { pairs: withSlot(pairs, existing, ""), cursor: existing };
  const slot = cursor % slotCount(pairs);
  const next = withSlot(pairs, slot, name);
  return { pairs: next, cursor: advanceSlot(next, slot) };
}
function electrodeSlotName(slot) {
  return `E${Math.floor(slot / 2) + 1}${slot % 2 === 0 ? "+" : "-"}`;
}
export {
  applyElectrodePick,
  electrodeSlotName,
  withSlot
};
