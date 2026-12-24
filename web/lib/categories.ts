const LABELS: Record<string, string> = {
  security: "Bảo mật",
  ai: "AI",
  dev: "Dev",
  vietnam: "Việt Nam",
  tools: "Đồ chơi Dev",
  guide: "Hướng dẫn",
  video: "Video",
  release: "Release",
  discussion: "Thảo luận",
};

export const categoryLabel = (category: string): string => LABELS[category] ?? "Tin";

export const fallbackCover = (category: string): string =>
  `/covers/${category in LABELS ? category : "default"}.svg`;

export const FEEDBACK_REASONS = [
  ["pr_ad", "PR / quảng cáo"],
  ["off_topic", "Lệch chủ đề"],
  ["already_known", "Đã biết rồi"],
  ["too_thin", "Quá sơ sài"],
] as const;
