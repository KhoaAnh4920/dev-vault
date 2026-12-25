export const confirmNoteLoss = (): boolean => window.confirm("Bỏ khỏi Kho sẽ xoá luôn ghi chú của bài này. Tiếp tục?");

export const notePreview = (note: string): string =>
  note
    .replace(/```\w*/g, " ")
    .replace(/^\s*(?:#{1,6}|[-*]|-{3,})\s+/gm, "")
    .replace(/\*\*|`/g, "")
    .replace(/\s+/g, " ")
    .trim();
