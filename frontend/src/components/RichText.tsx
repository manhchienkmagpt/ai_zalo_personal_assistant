"use client";

import React from "react";

function renderInline(text: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  const pattern = /(\*\*[^*\n]+?\*\*|`[^`\n]+?`|\*[^*\n]+?\*)/g;
  let last = 0;
  let match: RegExpExecArray | null;
  let key = 0;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > last) {
      nodes.push(text.slice(last, match.index));
    }
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      nodes.push(<strong key={key++}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith("`") && token.endsWith("`")) {
      nodes.push(<code key={key++}>{token.slice(1, -1)}</code>);
    } else if (token.startsWith("*") && token.endsWith("*")) {
      nodes.push(<em key={key++}>{token.slice(1, -1)}</em>);
    } else {
      nodes.push(token);
    }
    last = pattern.lastIndex;
  }

  if (last < text.length) {
    nodes.push(text.slice(last));
  }
  return nodes;
}

type ListItem = {
  indent: number;
  ordered: boolean;
  marker?: string;
  text: string;
};

export function RichText({
  text,
  className = "",
  streaming = false,
}: {
  text: string;
  className?: string;
  streaming?: boolean;
}) {
  const lines = (text || "").replace(/\r\n?/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let key = 0;

  const isBullet = (line: string) => /^(\s*)([-*+•])\s+(.+)$/.exec(line);
  const isOrdered = (line: string) => /^(\s*)(\d+)[.)]\s+(.+)$/.exec(line);
  const isHeading = (line: string) => /^(#{1,3})\s+(.+)$/.exec(line.trim());

  while (i < lines.length) {
    const raw = lines[i];
    if (!raw.trim()) {
      i += 1;
      continue;
    }

    const heading = isHeading(raw);
    if (heading) {
      const level = heading[1].length;
      const content = renderInline(heading[2].trim());
      blocks.push(
        level === 1 ? (
          <h3 key={key++} className="za-md-h">
            {content}
          </h3>
        ) : (
          <h4 key={key++} className="za-md-h">
            {content}
          </h4>
        ),
      );
      i += 1;
      continue;
    }

    const firstBullet = isBullet(raw);
    const firstOrdered = isOrdered(raw);
    if (firstBullet || firstOrdered) {
      const items: ListItem[] = [];
      while (i < lines.length) {
        const cur = lines[i];
        if (!cur.trim()) {
          // Allow single blank line between numbered section items
          const next = lines[i + 1];
          if (next && (isBullet(next) || isOrdered(next))) {
            i += 1;
            continue;
          }
          break;
        }
        const b = isBullet(cur);
        const o = isOrdered(cur);
        if (b) {
          items.push({
            indent: b[1].length,
            ordered: false,
            text: b[3].trim(),
          });
          i += 1;
        } else if (o) {
          items.push({
            indent: o[1].length,
            ordered: true,
            marker: o[2],
            text: o[3].trim(),
          });
          i += 1;
        } else if (/^\s{2,}\S/.test(cur) && items.length) {
          items[items.length - 1].text += " " + cur.trim();
          i += 1;
        } else {
          break;
        }
      }

      blocks.push(
        <ul key={key++} className="za-md-list">
          {items.map((item, idx) => {
            const sub = !item.ordered && (item.indent >= 2 || items.some((x) => x.ordered));
            const deep = !item.ordered && item.indent >= 2;
            return (
              <li
                key={idx}
                className={
                  item.ordered
                    ? "za-md-num"
                    : deep
                      ? "za-md-sub2"
                      : sub
                        ? "za-md-sub1"
                        : "za-md-bul"
                }
              >
                {item.ordered && (
                  <span className="za-md-idx">{item.marker}.</span>
                )}
                <span>{renderInline(item.text)}</span>
              </li>
            );
          })}
        </ul>,
      );
      continue;
    }

    const para: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !isHeading(lines[i]) &&
      !isBullet(lines[i]) &&
      !isOrdered(lines[i])
    ) {
      para.push(lines[i].trim());
      i += 1;
    }
    blocks.push(
      <p key={key++} className="za-md-p">
        {para.map((line, idx) => (
          <React.Fragment key={idx}>
            {idx > 0 && <br />}
            {renderInline(line)}
          </React.Fragment>
        ))}
      </p>,
    );
  }

  return (
    <div
      className={`za-md ${streaming ? "za-md-streaming" : ""} ${className}`.trim()}
    >
      {blocks}
      {streaming && <span className="za-cursor" aria-hidden="true" />}
    </div>
  );
}
