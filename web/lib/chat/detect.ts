export type SendMode = "ingest" | "chat";

type Draft = { text: string; images: number; hasArticle: boolean };

export const LONG_TEXT = 500;
const URL_LIKE =
  /(?:^|[^\w@./-])(?:https?:\/\/[^\s<>"'`]+|(?:[a-z0-9-]+\.)+(?:com|org|net|io|dev|ai|app|co|sh|me|vn|so|gg|be|tech|blog|info|xyz|cloud|run|watch|tv)\/[^\s<>"'`]+)/i;

const isLong = (text: string) => text.trim().length >= LONG_TEXT;

export const canSwitch = ({ text, images }: Draft): boolean => images > 0 || URL_LIKE.test(text) || isLong(text);

export function defaultMode({ text, images, hasArticle }: Draft): SendMode {
  if (images > 0 || URL_LIKE.test(text)) return "ingest";
  return isLong(text) && !hasArticle ? "ingest" : "chat";
}
