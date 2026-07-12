import type { ReactNode } from 'react';

const inlinePattern = /(\*\*([^*]+)\*\*|`([^`]+)`|\[([^\]]+)\]\(((?:[^()]|\([^)]*\))+?)\)|(https?:\/\/[^\s<]+))/g;

function renderInline(content: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  let cursor = 0;

  for (const match of content.matchAll(inlinePattern)) {
    const index = match.index;
    if (index > cursor) nodes.push(content.slice(cursor, index));

    if (match[2] !== undefined) {
      nodes.push(<strong key={index}>{match[2]}</strong>);
    } else if (match[3] !== undefined) {
      nodes.push(<code key={index}>{match[3]}</code>);
    } else if (/^https?:\/\//i.test(match[5])) {
      nodes.push(<a href={match[5]} key={index}>{match[4]}</a>);
    } else if (match[6] !== undefined) {
      nodes.push(<a href={match[6]} key={index}>{match[6]}</a>);
    } else {
      nodes.push(match[0]);
    }
    cursor = index + match[0].length;
  }

  if (cursor < content.length) nodes.push(content.slice(cursor));
  return nodes;
}

export function MessageMarkdown({ content }: { content: string }) {
  const lines = content.split(/\r?\n/);
  const blocks: ReactNode[] = [];
  let index = 0;

  while (index < lines.length) {
    if (lines[index].trim() === '') {
      index += 1;
      continue;
    }

    if (lines[index].startsWith('```')) {
      const language = lines[index].slice(3).trim();
      const code: string[] = [];
      index += 1;
      while (index < lines.length && !lines[index].startsWith('```')) {
        code.push(lines[index]);
        index += 1;
      }
      if (index < lines.length) index += 1;
      blocks.push(<pre key={blocks.length}><code className={language ? `language-${language}` : undefined}>{code.join('\n')}</code></pre>);
      continue;
    }

    if (/^-\s+/.test(lines[index])) {
      const items: string[] = [];
      while (index < lines.length && /^-\s+/.test(lines[index])) {
        items.push(lines[index].replace(/^-\s+/, ''));
        index += 1;
      }
      blocks.push(<ul key={blocks.length}>{items.map((item, itemIndex) => <li key={itemIndex}>{renderInline(item)}</li>)}</ul>);
      continue;
    }

    const paragraph: string[] = [];
    while (index < lines.length && lines[index].trim() !== '' && !lines[index].startsWith('```') && !/^-\s+/.test(lines[index])) {
      paragraph.push(lines[index]);
      index += 1;
    }
    blocks.push(<p key={blocks.length}>{renderInline(paragraph.join(' '))}</p>);
  }

  return <>{blocks}</>;
}
