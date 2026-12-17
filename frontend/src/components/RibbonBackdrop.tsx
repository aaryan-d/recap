// Decorative full-screen backdrop: layered magenta "3D" forms over the page
// canvas, matched to the reference look — thick diagonal gradient ribbons
// (bright pink #ff4fa8 -> deep magenta #d81b7c) with fine comb-like
// corrugated teeth along the edges, corduroy stripe texture, darker maroon
// shadowed undersides, and nested "staircase" terraced magenta blocks that
// darken toward the center. Pure inline SVG + CSS: no images, no external
// fonts, no third-party branding. The backdrop is aria-hidden and
// pointer-events:none, so clicks pass through to the scene page (the
// click-to-advance target).

import { useId } from "react";

interface RibbonBackdropProps {
  /** 0–8: chooses the composition (crossing ribbons vs. staircase stacks). */
  variant?: number;
}

/** Zigzag ("corrugated ridge") path along a straight edge. */
function ridgePath(
  x0: number,
  y0: number,
  x1: number,
  y1: number,
  teeth: number,
  amp: number,
): string {
  const dx = (x1 - x0) / teeth;
  const dy = (y1 - y0) / teeth;
  const len = Math.hypot(dx, dy) || 1;
  const px = (-dy / len) * amp;
  const py = (dx / len) * amp;
  let d = `M ${x0.toFixed(1)} ${y0.toFixed(1)}`;
  for (let i = 1; i <= teeth; i += 1) {
    const x = x0 + dx * i;
    const y = y0 + dy * i;
    const s = i % 2 === 0 ? 0 : 1;
    d += ` L ${(x + px * s).toFixed(1)} ${(y + py * s).toFixed(1)}`;
  }
  return d;
}

const RIBBON_FACE = "M-60 360 L1460 40 L1460 260 L-60 580 Z";

function RibbonSvg({ id, className }: { id: string; className: string }) {
  return (
    <svg className={className} viewBox="0 0 1400 700" focusable="false">
      <defs>
        <linearGradient id={`${id}f`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#ff8fc8" />
          <stop offset="0.45" stopColor="#ff4fa8" />
          <stop offset="1" stopColor="#d81b7c" />
        </linearGradient>
        <linearGradient id={`${id}u`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#8a0e4e" />
          <stop offset="1" stopColor="#4a0629" />
        </linearGradient>
        {/* Fine corduroy ridges across the ribbon face */}
        <pattern
          id={`${id}r`}
          width="6"
          height="6"
          patternUnits="userSpaceOnUse"
          patternTransform="rotate(-11.9)"
        >
          <rect width="2.5" height="6" fill="rgba(74, 6, 41, 0.28)" />
        </pattern>
      </defs>
      {/* Shadowed maroon underside */}
      <path d="M-60 580 L1460 260 L1460 356 L-60 676 Z" fill={`url(#${id}u)`} />
      {/* Bright gradient face */}
      <path d={RIBBON_FACE} fill={`url(#${id}f)`} />
      {/* Corrugation stripes across the face */}
      <path d={RIBBON_FACE} fill={`url(#${id}r)`} />
      {/* Bright ridge highlight along the top edge */}
      <path
        d="M-60 360 L1460 40"
        fill="none"
        stroke="#ff9ecf"
        strokeWidth="6"
        opacity="0.9"
      />
      {/* Fine black comb teeth biting into the top edge */}
      <path
        d={ridgePath(-60, 351, 1460, 31, 140, 10)}
        fill="none"
        stroke="#0b0b12"
        strokeWidth="3"
        strokeLinejoin="round"
        opacity="0.85"
      />
    </svg>
  );
}

// Nested terraced "staircase" blocks: widest tier at the outer edge,
// stepping inward and darkening toward the center (reference slide 2).
const STAIR_TIERS = [
  { w: 1200, color: "#ff6fb5" },
  { w: 980, color: "#ff4fa8" },
  { w: 760, color: "#e73a92" },
  { w: 540, color: "#d81b7c" },
  { w: 320, color: "#a30d57" },
];
const TIER_H = 60;
const STAIR_VIEW_H = STAIR_TIERS.length * TIER_H;

function StaircaseSvg({ id, className }: { id: string; className: string }) {
  return (
    <svg
      className={className}
      viewBox={`0 0 1200 ${STAIR_VIEW_H}`}
      focusable="false"
    >
      <defs>
        {/* Fine horizontal ridge corrugation on each tier */}
        <pattern id={`${id}s`} width="6" height="6" patternUnits="userSpaceOnUse">
          <rect width="6" height="2.5" fill="rgba(74, 6, 41, 0.3)" />
        </pattern>
      </defs>
      {STAIR_TIERS.map((tier, i) => {
        const y = STAIR_VIEW_H - (i + 1) * TIER_H;
        const x = (1200 - tier.w) / 2;
        const teeth = Math.max(8, Math.round(tier.w / 50));
        return (
          <g key={tier.w}>
            <rect x={x} y={y} width={tier.w} height={TIER_H} fill={tier.color} />
            <rect
              x={x}
              y={y}
              width={tier.w}
              height={TIER_H}
              fill={`url(#${id}s)`}
            />
            <rect
              x={x}
              y={y}
              width={tier.w}
              height="6"
              fill="#ff9ecf"
              opacity="0.85"
            />
            <path
              d={ridgePath(x, y - 2, x + tier.w, y - 2, teeth, 8)}
              fill="none"
              stroke="#0b0b12"
              strokeWidth="3"
              strokeLinejoin="round"
              opacity="0.8"
            />
          </g>
        );
      })}
    </svg>
  );
}

export function RibbonBackdrop({ variant = 0 }: RibbonBackdropProps) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  return (
    <div className={`backdrop backdrop--v${variant % 9}`} aria-hidden="true">
      <RibbonSvg
        id={`${uid}r`}
        className="backdrop-shape backdrop-shape--ribbon"
      />
      <RibbonSvg
        id={`${uid}r2`}
        className="backdrop-shape backdrop-shape--ribbon2"
      />
      <StaircaseSvg
        id={`${uid}sa`}
        className="backdrop-shape backdrop-shape--stairs-top"
      />
      <StaircaseSvg
        id={`${uid}sb`}
        className="backdrop-shape backdrop-shape--stairs-bottom"
      />
    </div>
  );
}