import { Fragment, type ReactNode } from 'react';

interface MarkdownTextProps {
  content?: string | null;
  className?: string;
}

const INLINE_TOKEN_PATTERN =
  '(`[^`]+`|\\*\\*[^*\\n]+?\\*\\*|__[^_\\n]+?__|\\*[^*\\n]+?\\*|(?<![a-zA-Z0-9])_[^_\\n]+?_(?![a-zA-Z0-9])|\\[[^\\]]+\\]\\(https?:\\/\\/[^)\\s]+\\))';

function renderInline(text: string, keyPrefix: string, depth = 0): ReactNode[] {
  if (depth > 4 || !text) return [text];
  const nodes: ReactNode[] = [];
  const tokenRe = new RegExp(INLINE_TOKEN_PATTERN, 'g');
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let idx = 0;

  while ((match = tokenRe.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }

    const token = match[0];
    const key = `${keyPrefix}-${idx++}`;

    if (token.startsWith('`') && token.endsWith('`')) {
      nodes.push(
        <code
          key={key}
          className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[0.9em] text-[#E5C985]"
        >
          {token.slice(1, -1)}
        </code>,
      );
    } else if (
      (token.startsWith('**') && token.endsWith('**')) ||
      (token.startsWith('__') && token.endsWith('__'))
    ) {
      nodes.push(
        <strong key={key} className="font-semibold text-[#F5F2EA]">
          {renderInline(token.slice(2, -2), `${key}-b`, depth + 1)}
        </strong>,
      );
    } else if (
      (token.startsWith('*') && token.endsWith('*')) ||
      (token.startsWith('_') && token.endsWith('_'))
    ) {
      nodes.push(
        <em key={key} className="italic text-[#F5F2EA]/95">
          {renderInline(token.slice(1, -1), `${key}-i`, depth + 1)}
        </em>,
      );
    } else if (token.startsWith('[')) {
      const linkMatch = /^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/.exec(token);
      if (linkMatch) {
        nodes.push(
          <a
            key={key}
            href={linkMatch[2]}
            target="_blank"
            rel="noopener noreferrer"
            className="text-[#E5C985] underline underline-offset-2 hover:text-[#F5E0A8]"
          >
            {linkMatch[1]}
          </a>,
        );
      } else {
        nodes.push(token);
      }
    } else {
      nodes.push(token);
    }

    lastIndex = match.index + token.length;
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }

  return nodes;
}

export function MarkdownText({ content, className = '' }: MarkdownTextProps) {
  if (!content) return null;

  const lines = content.replace(/\r\n/g, '\n').split('\n');
  const blocks: ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i++;
      continue;
    }

    // Fenced code block
    if (trimmed.startsWith('```')) {
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i]);
        i++;
      }
      if (i < lines.length) i++;
      blocks.push(
        <pre
          key={`code-${blocks.length}`}
          className="overflow-x-auto rounded-xl border border-white/10 bg-[#07080A] p-3 font-mono text-[11px] leading-relaxed text-[#E5C985]"
        >
          <code>{codeLines.join('\n')}</code>
        </pre>,
      );
      continue;
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      blocks.push(<hr key={`hr-${blocks.length}`} className="border-white/10 my-2" />);
      i++;
      continue;
    }

    // Heading (# through ####)
    const headingMatch = /^(#{1,4})\s+(.+)$/.exec(trimmed);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const text = headingMatch[2];
      const sizeClass =
        level === 1
          ? 'text-base font-semibold text-[#E5C985] mt-2'
          : level === 2
            ? 'text-sm font-semibold text-[#E5C985] mt-2'
            : 'text-xs font-semibold text-[#E5C985] mt-1.5';
      blocks.push(
        <p key={`h-${blocks.length}`} className={sizeClass}>
          {renderInline(text, `h-${blocks.length}`)}
        </p>,
      );
      i++;
      continue;
    }

    // Blockquote
    if (trimmed.startsWith('> ')) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith('> ')) {
        quoteLines.push(lines[i].trim().slice(2));
        i++;
      }
      blocks.push(
        <blockquote
          key={`bq-${blocks.length}`}
          className="border-l-2 border-[#C9A45C]/60 pl-3 text-[#A5A6AD] italic"
        >
          {quoteLines.map((ql, qi) => (
            <Fragment key={qi}>
              {qi > 0 && <br />}
              {renderInline(ql, `bq-${blocks.length}-${qi}`)}
            </Fragment>
          ))}
        </blockquote>,
      );
      continue;
    }

    // Unordered list (*, -, •)
    if (/^[-*•]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*•]\s+/, ''));
        i++;
      }
      blocks.push(
        <ul key={`ul-${blocks.length}`} className="list-disc pl-5 space-y-1">
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item, `ul-${blocks.length}-${idx}`)}</li>
          ))}
        </ul>,
      );
      continue;
    }

    // Ordered list (1. 2. ...)
    if (/^\d+[.)]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^\d+[.)]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+[.)]\s+/, ''));
        i++;
      }
      blocks.push(
        <ol key={`ol-${blocks.length}`} className="list-decimal pl-5 space-y-1">
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item, `ol-${blocks.length}-${idx}`)}</li>
          ))}
        </ol>,
      );
      continue;
    }

    // Paragraph (collect consecutive non-special lines)
    const paraLines: string[] = [];
    while (i < lines.length) {
      const cur = lines[i].trim();
      if (
        !cur ||
        cur.startsWith('```') ||
        /^(#{1,4})\s+/.test(cur) ||
        cur.startsWith('> ') ||
        /^[-*•]\s+/.test(cur) ||
        /^\d+[.)]\s+/.test(cur) ||
        /^(-{3,}|\*{3,}|_{3,})$/.test(cur)
      ) {
        break;
      }
      paraLines.push(lines[i]);
      i++;
    }
    blocks.push(
      <p key={`p-${blocks.length}`}>
        {paraLines.map((pl, pi) => (
          <Fragment key={pi}>
            {pi > 0 && <br />}
            {renderInline(pl, `p-${blocks.length}-${pi}`)}
          </Fragment>
        ))}
      </p>,
    );
  }

  return <div className={`space-y-2 leading-relaxed ${className}`}>{blocks}</div>;
}
