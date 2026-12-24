const TIME_ZONE = "Asia/Ho_Chi_Minh";

export function dateLine(now: Date): string {
  const weekday = new Intl.DateTimeFormat("vi-VN", { weekday: "long", timeZone: TIME_ZONE }).format(now);
  const day = new Intl.DateTimeFormat("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    timeZone: TIME_ZONE,
  }).format(now);
  return `${weekday.charAt(0).toUpperCase()}${weekday.slice(1)}, ${day}`;
}

const UNITS: ReadonlyArray<readonly [number, string]> = [
  [60, "phút"],
  [24, "giờ"],
  [7, "ngày"],
];

export function timeAgo(iso: string | null | undefined, now: Date = new Date()): string {
  if (!iso) return "";
  let value = Math.max(1, Math.round((now.getTime() - new Date(iso).getTime()) / 60000));
  for (const [size, label] of UNITS) {
    if (value < size) return `${value} ${label} trước`;
    value = Math.floor(value / size);
  }
  return new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "2-digit", timeZone: TIME_ZONE }).format(
    new Date(iso),
  );
}

const DAY_MS = 86_400_000;

export function dayLabel(isoDate: string, now: Date = new Date()): string {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: TIME_ZONE }).format(now);
  const daysAgo = Math.round((Date.parse(today) - Date.parse(isoDate)) / DAY_MS);
  if (daysAgo === 0) return "Hôm nay";
  if (daysAgo === 1) return "Hôm qua";
  const [year, month, day] = isoDate.split("-");
  return today.startsWith(`${year}-`) ? `${day}/${month}` : `${day}/${month}/${year}`;
}
