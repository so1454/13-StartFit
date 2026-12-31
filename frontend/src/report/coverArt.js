// Signature leaf motif derived directly from StartFit logo's `i` dot in f3.svg:
// d="M0 17C-2 5 4 0 19 0C20 13 14 18 0 17Z"
const BASE_W = 794;
const BASE_H = 500;
const LEAF_CX = 9.5;
const LEAF_CY = 8.75;

const fmt = (n) => Number(n.toFixed(2));

function transformPoint(x, y, { cx, cy, scale = 1, rotate = 0, flipX = false }) {
  let dx = x - LEAF_CX;
  const dy = y - LEAF_CY;
  if (flipX) dx = -dx;
  const sx = dx * scale;
  const sy = dy * scale;
  const rad = (rotate * Math.PI) / 180;
  const cos = Math.cos(rad);
  const sin = Math.sin(rad);
  return [cx + sx * cos - sy * sin, cy + sx * sin + sy * cos];
}

/**
 * Generates an inline SVG path string for the StartFit signature leaf
 * with affine transforms baked directly into the Bezier control points
 * (no <defs>/<use>/transform attributes for full pdfmake + Chromium parity).
 */
export function leafPath(opts) {
  const p = (x, y) => {
    const [tx, ty] = transformPoint(x, y, opts);
    return `${fmt(tx)} ${fmt(ty)}`;
  };
  return (
    `M${p(0, 17)}` +
    `C${p(-2, 5)} ${p(4, 0)} ${p(19, 0)}` +
    `C${p(20, 13)} ${p(14, 18)} ${p(0, 17)}Z`
  );
}

/**
 * Builds the cover illustration SVG in the report's 5-color pastel palette,
 * featuring the StartFit logo `i` signature leaf motif.
 */
export function buildCoverLeafArtSvg(viewW = BASE_W, viewH = BASE_H, className = "") {
  const k = Math.min(viewW / BASE_W, viewH / BASE_H);
  const ox = (viewW - BASE_W * k) / 2;
  const oy = (viewH - BASE_H * k) / 2;
  const px = (x) => ox + x * k;
  const py = (y) => oy + y * k;
  const sv = (v) => v * k;

  const leaf = ({ cx, cy, scale, rotate = 0, flipX = false, attrs }) =>
    `<path d="${leafPath({
      cx: px(cx),
      cy: py(cy),
      scale: sv(scale),
      rotate,
      flipX,
    })}" ${attrs}/>`;

  const circle = ({ cx, cy, r, attrs }) =>
    `<circle cx="${fmt(px(cx))}" cy="${fmt(py(cy))}" r="${fmt(sv(r))}" ${attrs}/>`;

  const clsAttr = className ? ` class="${className}"` : "";

  const shapes = [
    // Background architectural guide arcs
    circle({
      cx: 486,
      cy: 272,
      r: 212,
      attrs: `fill="none" stroke="#9AA2AE" stroke-width="${fmt(sv(1.4))}"`,
    }),
    circle({
      cx: 572,
      cy: 496,
      r: 196,
      attrs: `fill="none" stroke="#D8DDE5" stroke-width="${fmt(sv(3.5))}"`,
    }),
    // Secondary hero: pastel blue leaf (mirrored upper-left) + inner thin line echo
    leaf({
      cx: 248,
      cy: 278,
      scale: 11.4,
      flipX: true,
      rotate: -10,
      attrs: `fill="#EBF1FC" fill-opacity="0.72" stroke="#BCD3F7" stroke-width="${fmt(sv(8.8))}" stroke-linejoin="round"`,
    }),
    leaf({
      cx: 248,
      cy: 278,
      scale: 8.9,
      flipX: true,
      rotate: -10,
      attrs: `fill="none" stroke="#BCD3F7" stroke-width="${fmt(sv(2.1))}" stroke-opacity="0.78" stroke-linejoin="round"`,
    }),
    // Main hero: pastel green signature leaf (matching logo `i` orientation)
    leaf({
      cx: 422,
      cy: 192,
      scale: 12.6,
      flipX: false,
      rotate: -4,
      attrs: `fill="#C8F6B8" fill-opacity="0.92"`,
    }),
    // Offset wireframe echo of main hero leaf
    leaf({
      cx: 446,
      cy: 214,
      scale: 12.0,
      flipX: false,
      rotate: -4,
      attrs: `fill="none" stroke="#9AA2AE" stroke-width="${fmt(sv(1.4))}" stroke-opacity="0.72" stroke-linejoin="round"`,
    }),
    // Lower-left anchor: crisp white leaf with pastel blue outline
    leaf({
      cx: 320,
      cy: 382,
      scale: 5.5,
      flipX: false,
      rotate: 16,
      attrs: `fill="#FFFFFF" fill-opacity="0.96" stroke="#BCD3F7" stroke-width="${fmt(sv(7.2))}" stroke-linejoin="round"`,
    }),
    // Upper-right accent: coral signature leaf perched on the guide orbit
    leaf({
      cx: 622,
      cy: 114,
      scale: 4.8,
      flipX: false,
      rotate: 8,
      attrs: `fill="#FF9270"`,
    }),
    // Top sprout accent: small floating pastel green leaf clear of hero tip
    leaf({
      cx: 562,
      cy: 36,
      scale: 1.9,
      flipX: false,
      rotate: -10,
      attrs: `fill="#C8F6B8" fill-opacity="0.88"`,
    }),
    // Lower-right accent: small floating pastel blue leaf with breathing room
    leaf({
      cx: 642,
      cy: 312,
      scale: 2.0,
      flipX: true,
      rotate: 18,
      attrs: `fill="#BCD3F7" fill-opacity="0.85"`,
    }),
  ];

  return `<svg${clsAttr} xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${viewW} ${viewH}">${shapes.join("")}</svg>`;
}
