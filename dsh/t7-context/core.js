// T7 DSH adapter spike core: 最小无宿主的 archive / search / pressure。
// 这里只覆盖 DSH 会话里“工具结果”这一种观察；不移植 historian。
export const DEFAULT_POLICY = Object.freeze({
  executeThreshold: 65,
  forceThreshold: 85,
  assumedWindow: 128_000,
  protectRatio: 0.05,
  protectFloor: 8_000,
  protectCeiling: 64_000,
  protectedCount: 8,
});

const TERM_RE = /[A-Za-z_][A-Za-z0-9_]*|\d+|[\u4e00-\u9fff]+/g;

export function estimateTokens(text) {
  return Math.max(1, Math.ceil(String(text ?? '').length / 4));
}

export function searchTerms(query) {
  const out = [];
  for (const match of String(query ?? '').matchAll(TERM_RE)) {
    const term = match[0].toLowerCase();
    if (!out.includes(term)) out.push(term);
  }
  return out;
}

function validWindow(value) {
  return typeof value === 'number' && Number.isFinite(value) && value > 0
    ? Math.trunc(value) : null;
}

export function pressureBand(tokens, contextWindow, policy = DEFAULT_POLICY) {
  const known = validWindow(contextWindow);
  const window = known ?? policy.assumedWindow;
  if (tokens === null || tokens === undefined || !(Number(tokens) > 0)) {
    return { tokens: 0, window, percent: 0, band: 'defer',
      reason: 'no-usage', knownWindow: known !== null };
  }
  const percent = Number(tokens) / window * 100;
  if (percent >= policy.forceThreshold) {
    return { tokens: Number(tokens), window, percent: Math.round(percent * 10) / 10,
      band: 'force', reason: 'force-threshold', knownWindow: known !== null };
  }
  if (percent >= policy.executeThreshold) {
    return { tokens: Number(tokens), window, percent: Math.round(percent * 10) / 10,
      band: 'execute', reason: 'execute-threshold', knownWindow: known !== null };
  }
  return { tokens: Number(tokens), window, percent: Math.round(percent * 10) / 10,
    band: 'defer', reason: 'below-threshold', knownWindow: known !== null };
}

export function protectionTokens(contextWindow, policy = DEFAULT_POLICY) {
  const window = validWindow(contextWindow);
  if (window === null) return null;
  const raw = Math.round(window * policy.protectRatio);
  return Math.max(policy.protectFloor, Math.min(policy.protectCeiling, raw));
}

function lower(text) {
  return text.toLowerCase();
}

function occurrences(text, term) {
  let count = 0;
  let at = 0;
  while ((at = text.indexOf(term, at)) !== -1) {
    count += 1;
    at += term.length;
  }
  return count;
}

function snippet(text, terms, width = 120) {
  const low = lower(text);
  const positions = terms.map(term => low.indexOf(term)).filter(pos => pos >= 0);
  if (positions.length === 0) return text.slice(0, width).replace(/\s+/g, ' ').trim();
  const start = Math.max(0, Math.min(...positions) - 40);
  const end = Math.min(text.length, start + width + 40);
  const body = text.slice(start, end).replace(/\s+/g, ' ').trim();
  return `${start > 0 ? '…' : ''}${body}${end < text.length ? '…' : ''}`;
}

export function contentText(content) {
  if (!Array.isArray(content)) return '';
  return content
    .filter(block => block && block.type === 'text' && typeof block.text === 'string')
    .map(block => block.text)
    .join('\n');
}

export function isPlaceholder(text) {
  return /^\[T7 dropped §E\d+§\]$/.test(String(text ?? '').trim());
}

export class Archive {
  constructor() {
    this.entries = [];
    this.bySeq = new Map();
    this.byId = new Map();
  }

  ingest(seq, text, kind = 'tool-result') {
    if (!text || isPlaceholder(text) || this.bySeq.has(seq)) return null;
    const id = this.entries.length + 1;
    const entry = {
      id, seq, kind, text,
      pointer: `§E${id}§`,
      tokens: estimateTokens(text),
    };
    this.entries.push(entry);
    this.bySeq.set(seq, entry);
    this.byId.set(id, entry);
    return entry;
  }

  search(query, { limit = 8, budgetTokens = 2000 } = {}) {
    const terms = searchTerms(query);
    if (terms.length === 0) throw new Error('search query 至少要有可检索词');
    const matches = [];
    for (const entry of this.entries) {
      const hay = lower(`${entry.kind}\n${entry.text}`);
      const counts = terms.map(term => occurrences(hay, term));
      if (counts.some(count => count === 0)) continue;
      matches.push({
        entry,
        score: counts.reduce((a, b) => a + b, 0),
        snippet: snippet(entry.text, terms),
      });
    }
    matches.sort((a, b) => b.score - a.score
      || a.entry.pointer.localeCompare(b.entry.pointer));
    const hits = [];
    const omitted = [];
    let used = 0;
    for (const match of matches.slice(0, Math.max(0, limit))) {
      const cost = estimateTokens(
        `${match.entry.pointer} ${match.entry.kind} ${match.snippet}`);
      if (used + cost <= Math.max(0, budgetTokens)) {
        hits.push({
          pointer: match.entry.pointer,
          kind: match.entry.kind,
          score: match.score,
          snippet: match.snippet,
        });
        used += cost;
      } else {
        omitted.push(match.entry.pointer);
      }
    }
    return { query, hits, omitted, total: matches.length };
  }

  expand(tag) {
    const entry = this.lookup(tag)
    if (!entry) throw new Error(`T7 指针不存在：${tag}`)
    return entry.text
  }

  lookup(tag) {
    const text = String(tag ?? '').trim();
    const match = text.match(/^§?E(\d+)§?$/i) ?? text.match(/^(\d+)$/);
    if (!match) return undefined;
    return this.byId.get(Number(match[1]));
  }

  stats() {
    return {
      entries: this.entries.length,
      tokens: this.entries.reduce((sum, entry) => sum + entry.tokens, 0),
    };
  }
}
