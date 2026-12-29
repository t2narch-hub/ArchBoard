import {
  DEFAULT_FONT_FAMILY,
  TYPEWRITER_FONT_FAMILY,
  TextStyleRun,
  normalizeTextRuns,
} from '../core/geometry';

export interface BaseTextStyle {
  bold: boolean;
  underline: boolean;
  typewriter: boolean;
  baseWeight?: number;
}

/**
 * Populate a contentEditable element with flat styled <span> nodes representing `text` + `runs`.
 * Only called on editor mount or explicit style toggle (never during regular typing -> 100% IME-safe).
 */
export function renderTextRunsToElement(
  el: HTMLElement,
  text: string,
  rawRuns: unknown,
  base: BaseTextStyle,
): void {
  const runs = normalizeTextRuns(rawRuns, text.length, base.bold, base.underline, base.typewriter);
  el.innerHTML = '';
  if (!text) return;

  const baseW = base.baseWeight ?? 400;
  const bounds = new Set<number>([0, text.length]);
  for (const r of runs) {
    bounds.add(r.start);
    bounds.add(r.end);
  }
  const pts = Array.from(bounds).sort((a, b) => a - b);

  const frag = document.createDocumentFragment();
  for (let i = 0; i < pts.length - 1; i++) {
    const a = pts[i];
    const b = pts[i + 1];
    if (b <= a) continue;
    const seg = text.slice(a, b);
    let effB = base.bold;
    let effU = base.underline;
    let effT = base.typewriter;
    for (const r of runs) {
      if (r.start <= a && b <= r.end) {
        if (r.bold !== undefined) effB = r.bold;
        if (r.underline !== undefined) effU = r.underline;
        if (r.typewriter !== undefined) effT = r.typewriter;
        break;
      }
    }

    if (effB === base.bold && effU === base.underline && effT === base.typewriter) {
      frag.appendChild(document.createTextNode(seg));
    } else {
      const span = document.createElement('span');
      if (effB !== base.bold) {
        span.dataset.bold = effB ? '1' : '0';
        span.style.fontWeight = effB ? '700' : String(baseW);
      }
      if (effU !== base.underline) {
        span.dataset.ul = effU ? '1' : '0';
        span.style.textDecoration = effU ? 'underline' : 'none';
      }
      if (effT !== base.typewriter) {
        span.dataset.tw = effT ? '1' : '0';
        span.style.fontFamily = effT ? TYPEWRITER_FONT_FAMILY : DEFAULT_FONT_FAMILY;
      }
      span.textContent = seg;
      frag.appendChild(span);
    }
  }
  el.appendChild(frag);
}

interface WalkState {
  bold: boolean;
  underline: boolean;
  typewriter: boolean;
}

function readNodeStyle(node: HTMLElement, inherited: WalkState): WalkState {
  const next: WalkState = { ...inherited };
  const tag = node.tagName;
  if (tag === 'B' || tag === 'STRONG') next.bold = true;
  if (tag === 'U') next.underline = true;

  if (node.dataset.bold === '1') next.bold = true;
  else if (node.dataset.bold === '0') next.bold = false;
  else if (node.style.fontWeight) {
    const fw = node.style.fontWeight;
    if (fw === 'bold' || Number(fw) >= 600) next.bold = true;
    else if (fw === 'normal' || (Number(fw) > 0 && Number(fw) < 600)) next.bold = false;
  }

  if (node.dataset.ul === '1') next.underline = true;
  else if (node.dataset.ul === '0') next.underline = false;
  else if (node.style.textDecoration) {
    if (node.style.textDecoration.includes('underline')) next.underline = true;
    else if (node.style.textDecoration.includes('none')) next.underline = false;
  }

  if (node.dataset.tw === '1') next.typewriter = true;
  else if (node.dataset.tw === '0') next.typewriter = false;
  else if (node.style.fontFamily) {
    const ff = node.style.fontFamily.toLowerCase();
    if (ff.includes('american typewriter') || ff.includes('aleo') || ff.includes('courier')) {
      next.typewriter = true;
    }
  }
  return next;
}

const BLOCK_TAGS = new Set(['DIV', 'P', 'LI']);

/**
 * Extract plain text and canonical `TextStyleRun[]` from a contentEditable element.
 */
export function extractTextAndRunsFromElement(
  el: HTMLElement,
  base: BaseTextStyle,
): { text: string; runs: TextStyleRun[] } {
  let outText = '';
  const rawRuns: TextStyleRun[] = [];

  const appendChars = (str: string, st: WalkState) => {
    if (!str) return;
    const start = outText.length;
    outText += str;
    const end = outText.length;
    if (st.bold !== base.bold || st.underline !== base.underline || st.typewriter !== base.typewriter) {
      const r: TextStyleRun = { start, end };
      if (st.bold !== base.bold) r.bold = st.bold;
      if (st.underline !== base.underline) r.underline = st.underline;
      if (st.typewriter !== base.typewriter) r.typewriter = st.typewriter;
      rawRuns.push(r);
    }
  };

  const walk = (node: Node, st: WalkState, isRoot: boolean) => {
    if (node.nodeType === Node.TEXT_NODE) {
      appendChars(node.nodeValue ?? '', st);
      return;
    }
    if (node.nodeType !== Node.ELEMENT_NODE) return;
    const elem = node as HTMLElement;
    const nextSt = isRoot ? st : readNodeStyle(elem, st);

    if (elem.tagName === 'BR') {
      // Ignore single placeholder <br> inside an otherwise empty block div
      const parent = elem.parentElement;
      if (
        parent &&
        parent !== el &&
        BLOCK_TAGS.has(parent.tagName) &&
        parent.childNodes.length === 1
      ) {
        return;
      }
      appendChars('\n', nextSt);
      return;
    }

    const isBlock = !isRoot && BLOCK_TAGS.has(elem.tagName);
    if (isBlock && outText.length > 0 && !outText.endsWith('\n')) {
      appendChars('\n', nextSt);
    }

    const children = Array.from(elem.childNodes);
    for (let i = 0; i < children.length; i++) {
      walk(children[i], nextSt, false);
    }
  };

  walk(el, { bold: base.bold, underline: base.underline, typewriter: base.typewriter }, true);
  // Strip single trailing ghost newline if contentEditable ended with trailing <br>
  const runs = normalizeTextRuns(rawRuns, outText.length, base.bold, base.underline, base.typewriter);
  return { text: outText, runs };
}

/**
 * Compute exact plain-text character offset of a DOM (container, offset) position inside `el`.
 */
function domPointToCharOffset(el: HTMLElement, targetNode: Node, targetOffset: number): number {
  let count = 0;
  let found = false;

  const walk = (node: Node, isRoot: boolean): void => {
    if (found) return;

    if (node === targetNode) {
      if (node.nodeType === Node.TEXT_NODE) {
        count += Math.min(targetOffset, (node.nodeValue ?? '').length);
        found = true;
        return;
      }
      // Element target: count children up to targetOffset
      const kids = Array.from(node.childNodes);
      for (let i = 0; i < Math.min(targetOffset, kids.length); i++) {
        walk(kids[i], false);
      }
      found = true;
      return;
    }

    if (node.nodeType === Node.TEXT_NODE) {
      count += (node.nodeValue ?? '').length;
      return;
    }
    if (node.nodeType !== Node.ELEMENT_NODE) return;
    const elem = node as HTMLElement;

    if (elem.tagName === 'BR') {
      const parent = elem.parentElement;
      if (
        parent &&
        parent !== el &&
        BLOCK_TAGS.has(parent.tagName) &&
        parent.childNodes.length === 1
      ) {
        return;
      }
      count += 1;
      return;
    }

    const isBlock = !isRoot && BLOCK_TAGS.has(elem.tagName);
    if (isBlock && count > 0) {
      count += 1;
    }

    const kids = Array.from(elem.childNodes);
    for (let i = 0; i < kids.length; i++) {
      walk(kids[i], false);
      if (found) return;
    }
  };

  walk(el, true);
  return count;
}

export function getSelectionCharRange(el: HTMLElement): { start: number; end: number } | null {
  const sel = window.getSelection();
  if (!sel || sel.rangeCount === 0) return null;
  const range = sel.getRangeAt(0);
  if (!el.contains(range.startContainer) || !el.contains(range.endContainer)) return null;
  const a = domPointToCharOffset(el, range.startContainer, range.startOffset);
  const b = domPointToCharOffset(el, range.endContainer, range.endOffset);
  return { start: Math.min(a, b), end: Math.max(a, b) };
}

function charOffsetToDomPoint(el: HTMLElement, targetChar: number): { node: Node; offset: number } {
  let remaining = Math.max(0, targetChar);
  let lastText: Text | null = null;

  const walk = (node: Node): { node: Node; offset: number } | null => {
    if (node.nodeType === Node.TEXT_NODE) {
      const t = node as Text;
      lastText = t;
      const len = (t.nodeValue ?? '').length;
      if (remaining <= len) {
        return { node: t, offset: remaining };
      }
      remaining -= len;
      return null;
    }
    if (node.nodeType === Node.ELEMENT_NODE) {
      const elem = node as HTMLElement;
      if (elem.tagName === 'BR') {
        if (remaining <= 1) {
          const parent = elem.parentNode ?? el;
          const idx = Array.from(parent.childNodes).indexOf(elem);
          return { node: parent, offset: idx + remaining };
        }
        remaining -= 1;
        return null;
      }
      const kids = Array.from(elem.childNodes);
      for (const k of kids) {
        const hit = walk(k);
        if (hit) return hit;
      }
    }
    return null;
  };

  const hit = walk(el);
  if (hit) return hit;
  if (lastText) return { node: lastText, offset: ((lastText as Text).nodeValue ?? '').length };
  return { node: el, offset: el.childNodes.length };
}

export function setSelectionCharRange(el: HTMLElement, start: number, end: number): void {
  const sel = window.getSelection();
  if (!sel) return;
  const p1 = charOffsetToDomPoint(el, start);
  const p2 = charOffsetToDomPoint(el, end);
  const range = document.createRange();
  try {
    range.setStart(p1.node, p1.offset);
    range.setEnd(p2.node, p2.offset);
    sel.removeAllRanges();
    sel.addRange(range);
  } catch {
    // ignore invalid DOM range edge cases
  }
}

export function selectAllInElement(el: HTMLElement): void {
  const sel = window.getSelection();
  if (!sel) return;
  const range = document.createRange();
  range.selectNodeContents(el);
  sel.removeAllRanges();
  sel.addRange(range);
}
