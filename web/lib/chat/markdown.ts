export type Block =
  | { kind: "code"; text: string }
  | { kind: "heading"; text: string }
  | { kind: "list"; ordered: boolean; items: string[] }
  | { kind: "paragraph"; text: string }
  | { kind: "rule" };

const FENCE = /^\s*```/;
const HEADING = /^#{1,6}\s+(.*)$/;
const RULE = /^\s*(?:-{3,}|\*{3,})\s*$/;
const BULLET = /^\s*(?:[-*•]|(\d+)[.)])\s+(.*)$/;

function addLine(blocks: Block[], line: string): Block[] {
  const last = blocks.at(-1);
  if (!line.trim()) return [...blocks, { kind: "paragraph", text: "" }];
  if (RULE.test(line)) return [...blocks, { kind: "rule" }];
  const heading = HEADING.exec(line);
  if (heading) return [...blocks, { kind: "heading", text: heading[1] ?? "" }];
  const bullet = BULLET.exec(line);
  if (bullet) return addBullet(blocks, bullet[2] ?? "", bullet[1] !== undefined);
  if (last?.kind === "list" && /^\s+/.test(line)) return extendItem(blocks, last, line.trim());
  if (last?.kind === "paragraph" && last.text) {
    return [...blocks.slice(0, -1), { kind: "paragraph", text: `${last.text}\n${line}` }];
  }
  return [...blocks, { kind: "paragraph", text: line }];
}

function addBullet(blocks: Block[], text: string, ordered: boolean): Block[] {
  const solid = blocks.at(-1)?.kind === "paragraph" && !(blocks.at(-1) as { text: string }).text ? blocks.slice(0, -1) : blocks;
  const last = solid.at(-1);
  if (last?.kind === "list" && last.ordered === ordered) {
    return [...solid.slice(0, -1), { ...last, items: [...last.items, text] }];
  }
  return [...solid, { kind: "list", ordered, items: [text] }];
}

function extendItem(blocks: Block[], list: Extract<Block, { kind: "list" }>, text: string): Block[] {
  const items = [...list.items.slice(0, -1), `${list.items.at(-1) ?? ""} ${text}`];
  return [...blocks.slice(0, -1), { ...list, items }];
}

export function parseMarkdown(source: string): Block[] {
  let blocks: Block[] = [];
  let code: string[] | null = null;
  for (const line of source.split("\n")) {
    if (FENCE.test(line)) {
      if (code) blocks = [...blocks, { kind: "code", text: code.join("\n") }];
      code = code ? null : [];
    } else if (code) code.push(line);
    else blocks = addLine(blocks, line);
  }
  if (code?.length) blocks = [...blocks, { kind: "code", text: code.join("\n") }];
  return blocks.filter((block) => block.kind !== "paragraph" || block.text);
}
