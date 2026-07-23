// @vitest-environment node

// @ts-expect-error This test runs in Vitest's Node environment; the app intentionally has no Node types dependency.
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const c2Styles = readFileSync('src/index.css', 'utf8');

describe('C2 status color contract', () => {
  it('uses no status emphasis color beyond the approved green', () => {
    expect(c2Styles).not.toMatch(/#8a5d32|#984f43/i);
    expect(c2Styles).toContain('color: var(--muted)');
  });
});

describe('continuous composer layout contract', () => {
  it('keeps the stream, grouped controls and composer in stable rows when the optional notice is absent', () => {
    expect(c2Styles).toMatch(/\.conversation-stream\s*\{[^}]*grid-row:\s*4;/s);
    expect(c2Styles).toMatch(/\.chat-composer-shell\s*\{[^}]*grid-row:\s*5\s*\/\s*7;/s);
    expect(c2Styles).toMatch(/\.chat-control-dock\s*\{[^}]*width:\s*100%;/s);
    expect(c2Styles).toMatch(/\.continuous-composer\s*\{[^}]*width:\s*100%;/s);
  });
});

describe('message width contract', () => {
  it('separates the wide interaction workspace from the comfortable answer line length', () => {
    expect(c2Styles).toMatch(/--chat-reading:\s*820px;/);
    expect(c2Styles).toMatch(/--chat-workspace:\s*1240px;/);
    expect(c2Styles).toMatch(/\.chat-message\s*\{[^}]*width:\s*min\(var\(--chat-workspace\),\s*100%\);/s);
    expect(c2Styles).toMatch(/\.message-content\s*\{[^}]*max-width:\s*var\(--chat-reading\);/s);
    expect(c2Styles).toMatch(/\.chat-message\.assistant\s*>\s*:not\(\.message-author\)\s*\{[^}]*max-width:\s*var\(--chat-reading\);/s);
  });

  it('wraps long unbroken source URLs inside the reading column', () => {
    expect(c2Styles).toMatch(/\.message-content\s*\{[^}]*overflow-wrap:\s*anywhere;/s);
  });

  it('collapses the control dock before it crowds medium and narrow screens', () => {
    expect(c2Styles).toMatch(/@media\s*\(max-width:\s*900px\)[\s\S]*?\.chat-control-dock\s*\{[^}]*grid-template-columns:\s*1fr;/s);
    expect(c2Styles).toMatch(/@media\s*\(max-width:\s*560px\)[\s\S]*?\.agent-selector-shell\s*\{[^}]*grid-template-columns:\s*1fr;/s);
    expect(c2Styles).toMatch(/\.topbar-nav-item\s*\{[^}]*white-space:\s*nowrap;/s);
  });
});

describe('Agent workbench layout contract', () => {
  it('locks the desktop sidebar and content widths', () => {
    expect(c2Styles).toMatch(/\.agent-workspace\s*\{[^}]*grid-template-columns:\s*190px\s+minmax\(0,\s*1fr\);/s);
    expect(c2Styles).toMatch(/\.agent-main\s*\{[^}]*width:\s*min\(100%,\s*1040px\);/s);
  });

  it('collapses the workbench and detail content at 760px', () => {
    expect(c2Styles).toMatch(/@media\s*\(max-width:\s*760px\)[\s\S]*\.sophie-topbar nav\s*\{[^}]*display:\s*flex;[^}]*overflow-x:\s*auto;/s);
    expect(c2Styles).toMatch(/@media\s*\(max-width:\s*760px\)[\s\S]*\.agent-workspace\s*\{[^}]*grid-template-columns:\s*1fr;/s);
    expect(c2Styles).toMatch(/@media\s*\(max-width:\s*760px\)[\s\S]*\.agent-sidebar\s*\{[^}]*overflow-x:\s*auto;/s);
    expect(c2Styles).toMatch(/@media\s*\(max-width:\s*760px\)[\s\S]*\.agent-sidebar nav\s*\{[^}]*display:\s*flex;/s);
    expect(c2Styles).toMatch(/@media\s*\(max-width:\s*760px\)[\s\S]*\.agent-detail-grid\s*\{[^}]*grid-template-columns:\s*1fr;/s);
    expect(c2Styles).toMatch(/@media\s*\(max-width:\s*760px\)[\s\S]*\.agent-readonly-config div\s*\{[^}]*grid-template-columns:\s*1fr;/s);
  });

  it('uses only the approved green for positive status emphasis', () => {
    const approved = new Set(['#fbfbf9', '#fff', '#181817', '#787873', '#e8e7e2', '#51a57e', '#aaa9a3', '#18181708', '#d8d7d2', '#1818170a']);
    const colors = c2Styles.match(/#[a-f0-9]{3,8}/gi)?.map((color: string) => color.toLowerCase()) ?? [];
    expect(colors.filter((color: string) => !approved.has(color))).toEqual([]);
  });
});

describe('Sophie Studio page action contract', () => {
  it('reserves a normal-flow toolbar instead of absolutely covering page actions', () => {
    expect(c2Styles).toMatch(/\.sophie-studio-toolbar\s*\{[^}]*display:\s*flex;[^}]*justify-content:\s*flex-end;/s);
    expect(c2Styles).toMatch(/\.sophie-studio-workspace>\.agent-page\s*\{[^}]*padding-top:\s*20px(?:;|})/s);
    expect(c2Styles).not.toMatch(/\.sophie-studio-entry\s*\{[^}]*position:\s*absolute;/s);
    expect(c2Styles).not.toMatch(/\.registry-collection-heading,[^{]*\{[^}]*padding-right:/s);
  });

  it('keeps the narrow-screen panel above content and inside device safe areas', () => {
    expect(c2Styles).toMatch(/@media\(max-width:900px\)[\s\S]*\.sophie-studio-panel\s*\{[^}]*position:\s*fixed;[^}]*z-index:\s*20;[^}]*safe-area-inset-top/s);
    expect(c2Styles).toMatch(/@media\(max-width:900px\)[\s\S]*\.sophie-studio-panel\s*\{[^}]*height:\s*calc\(100dvh\s*-\s*64px\s*-\s*env\(safe-area-inset-top/s);
    expect(c2Styles).toMatch(/\.sophie-studio-panel form\s*\{[^}]*safe-area-inset-bottom/s);
    expect(c2Styles).toMatch(/\.sophie-studio-entry button:focus-visible,[\s\S]*outline:\s*2px solid var\(--ink\)/s);
  });
});
