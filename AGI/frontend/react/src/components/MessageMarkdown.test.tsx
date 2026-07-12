import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { MessageMarkdown } from './MessageMarkdown';

describe('MessageMarkdown', () => {
  it('renders supported block and inline Markdown semantically', () => {
    render(<MessageMarkdown content={'这是 **重点** 和 `代码`\n\n- 第一项\n- 第二项\n\n[来源](https://example.com)\n\n```ts\nconst safe = true;\n```'} />);

    expect(screen.getByText('重点').tagName).toBe('STRONG');
    expect(screen.getByText('代码').tagName).toBe('CODE');
    expect(screen.getByText('第一项').closest('li')).not.toBeNull();
    expect(screen.getByRole('link', { name: '来源' })).toHaveAttribute('href', 'https://example.com');
    expect(screen.getByText('const safe = true;').closest('pre')).not.toBeNull();
  });

  it('keeps unsafe links and raw HTML as inert visible text', () => {
    const { container } = render(<MessageMarkdown content={'[危险](javascript:alert(1))\n\n<script>alert("xss")</script>'} />);

    expect(screen.queryByRole('link', { name: '危险' })).not.toBeInTheDocument();
    expect(screen.getByText('[危险](javascript:alert(1))')).toBeInTheDocument();
    expect(screen.getByText('<script>alert("xss")</script>')).toBeInTheDocument();
    expect(container.querySelector('script')).toBeNull();
  });

  it('turns a bare http URL into a clickable source link', () => {
    const url = 'https://news.google.com/rss/articles/a-very-long-source-identifier?oc=5';
    render(<MessageMarkdown content={`来源：${url}`} />);

    expect(screen.getByRole('link', { name: url })).toHaveAttribute('href', url);
  });
});
