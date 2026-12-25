import { Fragment } from "react";
import { type Block, parseMarkdown } from "@/lib/chat/markdown";
import { CopyButton } from "./CopyButton";

const INLINE = /(`[^`\n]+`|\*\*[^*\n]+\*\*)/;

function Inline({ text }: { text: string }) {
  return text.split(INLINE).map((part, index) => {
    if (index % 2 === 0) return <Fragment key={index}>{part}</Fragment>;
    return part.startsWith("`") ? <code key={index}>{part.slice(1, -1)}</code> : <strong key={index}>{part.slice(2, -2)}</strong>;
  });
}

const tone = (heading: string) => (/^nhược điểm/i.test(heading) ? "bad" : /^ưu điểm/i.test(heading) ? "good" : undefined);

function BlockView({ block }: { block: Block }) {
  if (block.kind === "rule") return <hr />;
  if (block.kind === "heading") {
    return (
      <h4 data-tone={tone(block.text)}>
        <Inline text={block.text} />
      </h4>
    );
  }
  if (block.kind === "code") {
    return (
      <div className="code-block">
        <pre>{block.text}</pre>
        <CopyButton text={block.text} label="Sao chép lệnh" />
      </div>
    );
  }
  if (block.kind === "paragraph") {
    return (
      <p>
        <Inline text={block.text} />
      </p>
    );
  }
  const List = block.ordered ? "ol" : "ul";
  return (
    <List>
      {block.items.map((item, index) => (
        <li key={index}>
          <Inline text={item} />
        </li>
      ))}
    </List>
  );
}

export function RichText({ text }: { text: string }) {
  return (
    <div className="rich">
      {parseMarkdown(text).map((block, index) => (
        <BlockView key={index} block={block} />
      ))}
    </div>
  );
}
