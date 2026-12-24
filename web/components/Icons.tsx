type IconProps = { size?: number };

const base = (size: number) => ({
  width: size,
  height: size,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.9,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
});

const THUMB = "M7 10v11H4a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1h3zm0 0 4-8a2.5 2.5 0 0 1 2.5 2.5V8h5.6a2 2 0 0 1 2 2.3l-1.4 9A2 2 0 0 1 17.7 21H7";

export const ThumbUp = ({ size = 16 }: IconProps) => (
  <svg {...base(size)}>
    <path d={THUMB} />
  </svg>
);

export const ThumbDown = ({ size = 16 }: IconProps) => (
  <svg {...base(size)} style={{ transform: "rotate(180deg)" }}>
    <path d={THUMB} />
  </svg>
);

export const Bookmark = ({ size = 16 }: IconProps) => (
  <svg {...base(size)}>
    <path d="M6 3h12v18l-6-4-6 4z" />
  </svg>
);

export const Search = ({ size = 18 }: IconProps) => (
  <svg {...base(size)}>
    <circle cx="11" cy="11" r="7" />
    <path d="m20 20-3.5-3.5" />
  </svg>
);

export const Sun = ({ size = 18 }: IconProps) => (
  <svg {...base(size)}>
    <circle cx="12" cy="12" r="4" />
    <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
  </svg>
);

export const Moon = ({ size = 18 }: IconProps) => (
  <svg {...base(size)}>
    <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
  </svg>
);

export const Cloud = ({ size = 18 }: IconProps) => (
  <svg {...base(size)}>
    <path d="M7 19h10a4 4 0 0 0 .4-8 6 6 0 0 0-11.5 1.7A3.2 3.2 0 0 0 7 19z" />
  </svg>
);

export const Rain = ({ size = 18 }: IconProps) => (
  <svg {...base(size)}>
    <path d="M7 15h10a4 4 0 0 0 .4-8 6 6 0 0 0-11.5 1.7A3.2 3.2 0 0 0 7 15zM9 18l-1 3M13 18l-1 3M17 18l-1 3" />
  </svg>
);

export const BrandMark = ({ size = 20 }: IconProps) => (
  <svg {...base(size)} strokeWidth={2.4}>
    <path d="M3 7h18v4H3zM5 11v8h14v-8M10 15h4" />
  </svg>
);

export const User = ({ size = 18 }: IconProps) => (
  <svg {...base(size)}>
    <circle cx="12" cy="8" r="4" />
    <path d="M4 21a8 8 0 0 1 16 0" />
  </svg>
);
