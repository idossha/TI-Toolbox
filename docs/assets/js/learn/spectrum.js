// The lines in the spectrum of two currents' sum, a cos(2π f t) + b cos(2π (f + d) t), and of that sum
// after half-wave rectification, max(0, sum): [Hz, amplitude]; a and b may have either sign. The
// rectified sum is half the sum and half its size, E(t) |cos(…)|, where the envelope E is
// |a + b exp(2πi d t)|; of that size, the part below the currents is E / π, whose Fourier series has the
// terms below at d, 2 d, 3 d. For a = b = 1 they are 8 / π² / (4 k² − 1). Left out: its constant part
// and what lies at twice the currents' frequency and above.
const POINTS = 2048; // of one beat

export function lines(f, d, a = 1, b = 1, harmonics = 4) {
  if (!d) return { sum: [[f, Math.abs(a + b)]], rectified: [[f, Math.abs(a + b) / 2]] }; // one frequency, in phase
  const low = Array.from({ length: harmonics }, (_, k) => {
    let sum = 0;
    for (let i = 0; i < POINTS; i++) {
      const t = (2 * Math.PI * i) / POINTS;
      sum += Math.hypot(a + b * Math.cos(t), b * Math.sin(t)) * Math.cos((k + 1) * t);
    }
    return [(k + 1) * d, Math.abs((2 * sum) / POINTS) / Math.PI];
  });
  return { sum: [[f, Math.abs(a)], [f + d, Math.abs(b)]], rectified: [...low, [f, Math.abs(a) / 2], [f + d, Math.abs(b) / 2]] };
}
