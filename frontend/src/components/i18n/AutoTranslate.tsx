"use client";
// English for the whole site (§00.3 phase 4), from src/i18n/en.json (built once with Amazon
// Translate by scripts/i18n_build.py, project terms fixed, then hand-checkable). When the
// "lang=en" cookie is set, text nodes and placeholder/aria-label/title/alt are swapped in place,
// also for content that appears later (MutationObserver).
// Safety: a text is replaced only when it translates completely (exact entry, or every Thai part
// covered by known pieces). Anything else, e.g. what the AI said or a summary, stays Thai rather
// than half-translated. Elements with data-no-translate are left alone.
import { useEffect } from "react";

const THAI = /[฀-๿]/;
const ATTRS = ["placeholder", "aria-label", "title", "alt"] as const;

type Dict = Record<string, string>;

// Thai dates carry the Buddhist-era year (2569); English readers get the Gregorian one (2026).
export const toGregorian = (v: string) =>
  v.replace(/\b25(\d\d)\b/g, (_, yy: string) => String(2500 + Number(yy) - 543));

export function translate(text: string, dict: Dict, pieces: [string, string][]): string | null {
  const t = text.replace(/\s+/g, " ").trim();
  if (!t || !THAI.test(t)) return null;
  const exact = dict[t];
  if (exact !== undefined) return text.replace(t, toGregorian(exact));
  let out = t;
  for (const [th, en] of pieces) {
    if (out.includes(th)) out = out.split(th).join(en);
    if (!THAI.test(out)) break;
  }
  if (THAI.test(out)) return null;
  // English readers get the Gregorian year (the Thai dates are formatted in the Buddhist era)
  out = toGregorian(out);
  return text.replace(t, out.replace(/\s+/g, " ").trim());
}

export function piecesOf(dict: Dict): [string, string][] {
  return Object.entries(dict)
    .filter(([th]) => th.length >= 2)
    .sort((a, b) => b[0].length - a[0].length);
}

export function AutoTranslate() {
  useEffect(() => {
    let stop = false;
    let observer: MutationObserver | null = null;
    void import("@/i18n/en.json").then((mod) => {
      if (stop) return;
      const dict = (mod.default ?? mod) as Dict;
      const pieces = piecesOf(dict);
      const skip = (el: Element | null) =>
        !!el?.closest("script,style,textarea,[data-no-translate],[contenteditable]");

      const run = (root: Node) => {
        const walker = document.createTreeWalker(
          root,
          NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT,
        );
        for (let n: Node | null = walker.currentNode; n; n = walker.nextNode()) {
          if (n.nodeType === Node.TEXT_NODE) {
            const el = n.parentElement;
            if (skip(el)) continue;
            const v = translate(n.nodeValue ?? "", dict, pieces);
            if (v !== null && v !== n.nodeValue) n.nodeValue = v;
          } else if (n instanceof Element && !skip(n)) {
            for (const a of ATTRS) {
              const cur = n.getAttribute(a);
              if (!cur) continue;
              const v = translate(cur, dict, pieces);
              if (v !== null && v !== cur) n.setAttribute(a, v);
            }
          }
        }
      };

      run(document.body);
      document.title = translate(document.title, dict, pieces) ?? document.title;
      let queued = false;
      const pending = new Set<Node>();
      observer = new MutationObserver((records) => {
        for (const r of records) {
          if (r.type === "characterData") pending.add(r.target);
          r.addedNodes.forEach((n) => pending.add(n));
          if (r.type === "attributes") pending.add(r.target);
        }
        if (queued) return;
        queued = true;
        requestAnimationFrame(() => {
          queued = false;
          const nodes = [...pending];
          pending.clear();
          observer?.disconnect();
          nodes.forEach((n) => n.isConnected && run(n));
          observer?.observe(document.body, OPTIONS);
        });
      });
      observer.observe(document.body, OPTIONS);
    });
    return () => {
      stop = true;
      observer?.disconnect();
    };
  }, []);
  return null;
}

const OPTIONS: MutationObserverInit = {
  subtree: true,
  childList: true,
  characterData: true,
  attributes: true,
  attributeFilter: [...ATTRS],
};
