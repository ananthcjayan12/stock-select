export function seededValue(seed) {
  let value = seed >>> 0;
  value ^= value << 13;
  value ^= value >>> 17;
  value ^= value << 5;
  return ((value >>> 0) % 10000) / 10000;
}

export function jitter(seed, amount) {
  return (seededValue(seed) - 0.5) * amount;
}
