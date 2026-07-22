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
  it('keeps the stream, agent selector and composer in stable rows when the optional notice is absent', () => {
    expect(c2Styles).toMatch(/\.conversation-stream\s*\{[^}]*grid-row:\s*4;/s);
    expect(c2Styles).toMatch(/\.agent-selector-shell\s*\{[^}]*grid-row:\s*5;/s);
    expect(c2Styles).toMatch(/\.memory-mode-selector\s*\{[^}]*grid-row:\s*6;/s);
    expect(c2Styles).toMatch(/\.realtime-voice-launch,[\s\S]*?grid-row:\s*7;/s);
    expect(c2Styles).toMatch(/\.continuous-composer\s*\{[^}]*grid-row:\s*8;/s);
  });
});

describe('message width contract', () => {
  it('wraps long unbroken source URLs inside the reading column', () => {
    expect(c2Styles).toMatch(/\.message-content\s*\{[^}]*overflow-wrap:\s*anywhere;/s);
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
