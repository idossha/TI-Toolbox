// The lines in the spectrum of two equal currents' sum, cos(2π f t) + cos(2π (f + d) t), and of that
// sum after half-wave rectification, max(0, sum): [Hz, amplitude], one current alone being 1. They are
// exact. The rectified sum is half the sum and half its size, 2 |cos(π d t)| |cos(2π (f + d/2) t)|; of
// that size, the part below the currents is (4 / π) |cos(π d t)|, whose Fourier series has the terms
// below at d, 2 d, 3 d. Left out: its constant part and what lies at twice the currents' frequency
// and above.
export function lines(f, d, harmonics = 4) {
  if (!d) return { sum: [[f, 2]], rectified: [[f, 1]] };
  const low = Array.from({ length: harmonics }, (_, k) => [(k + 1) * d, 8 / Math.PI ** 2 / (4 * (k + 1) ** 2 - 1)]);
  return { sum: [[f, 1], [f + d, 1]], rectified: [...low, [f, 0.5], [f + d, 0.5]] };
}
