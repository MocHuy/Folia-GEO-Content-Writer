// Conservative U8 check for literal siblings. Responsive overrides, components,
// conditionals and the final cascade need geometry checks in Playwright.
import { parseAst } from 'vite';

const names = (s) => s.match(/[\w-]+/g) ?? [];
const positive = (s = '') => /(?:\d*\.[0-9]*[1-9]|[1-9]\d*)(?:px|r?em|%|vh|vw)|var\(|clamp\(/.test(s) && !s.startsWith('-');
function edge(d, side, props = ['margin', 'padding']) {
  for (const prop of props) {
    const shorthand = (d[prop] ?? '').split(/\s+/);
    const block = (d[prop + '-block'] ?? '').split(/\s+/);
    const start = side === 'start';
    const value = d[prop + '-block-' + side] ?? d[prop + (start ? '-top' : '-bottom')]
      ?? (start ? block[0] : block[1] || block[0]);
    if (positive(value || (start ? shorthand[0] : shorthand[2] ?? shorthand[0]))) return true;
  }
  return false;
}

// Index only selectors with potential vertical separation. Ignore uncertain
// selectors rather than failing CI on a guess about their specificity.
export function spacingRules(css) {
  const rules = [];
  for (const [, selectors, body] of css.replace(/\/\*[\s\S]*?\*\//g, '').matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    const d = Object.fromEntries([...body.matchAll(/(?:^|;)\s*([\w-]+)\s*:\s*([^;]+)/g)].map(m => [m[1], m[2].trim()]));
    const gap = positive((d['row-gap'] ?? d.gap ?? '').split(/\s+/)[0]);
    const start = edge(d, 'start'), end = edge(d, 'end'), marginStart = edge(d, 'start', ['margin']);
    if (!gap && !start && !end) continue;
    for (const group of selectors.trim().split(/,(?![^()]*\))/)) {
      const selector = group.trim();
      const parts = selector.replace(/:(?:is|where)\(([^()]*)\)/g, (_, v) => `:${v.replace(/\s/g, '')}:`).split(/\s*([>+~])\s*|\s+/).filter(Boolean);
      const target = parts.pop();
      const previous = parts.at(-1) === '+' ? parts.at(-2) : null;
      if (target) rules.push({ selector, target, previous, gap, start, end, marginStart });
    }
  }
  return rules;
}

function tokenMatches(selector, node) {
  if ([...selector.matchAll(/:not\(\.([\w-]+)\)/g)].some(m => node.classes.includes(m[1]))) return false;
  selector = selector.replace(/:not\([^()]*\)/g, '');
  const classes = [...selector.matchAll(/\.([\w-]+)/g)].map(m => m[1]);
  if (classes.length) return classes.some(c => node.classes.includes(c));
  return selector === '*' || names(selector).includes(node.tag);
}
function describe(n) {
  const op = n.openingElement;
  const attr = op.attributes.find(a => a.name?.name === 'className');
  const dynamic = op.attributes.some(a => a.type === 'JSXSpreadAttribute' || a.name?.name === 'style') || (attr && attr.value?.type !== 'Literal');
  return { tag: op.name.name, classes: names(attr?.value?.value ?? ''), dynamic };
}

export function tightSiblings(source, rules) {
  const issues = [];
  function visit(n, ancestors) {
    if (!n || typeof n !== 'object') return;
    if (Array.isArray(n)) { for (const child of n) visit(child, ancestors); return; }
    if (n.type === 'JSXElement') {
      const parent = describe(n);
      const children = n.children.filter(c => c.type !== 'JSXText' || c.value.trim());
      for (let i = 1; i < children.length; i++) {
        const [left, right] = children.slice(i - 1, i + 1);
        if (left.type !== 'JSXElement' || right.type !== 'JSXElement') continue;
        const a = describe(left), b = describe(right);
        if (!/^(p|h[1-3])$/.test(a.tag) || !/^(p|button)$/.test(b.tag)) continue;
        if ([a,b,parent].some(x => x.dynamic || x.classes.includes('sr-only')) || !/^[a-z]/.test(parent.tag)) continue;
        const scoped = (r, el, context) => tokenMatches(r.target, el) && (r.selector === r.target ||
          context.some(x => x.classes.some(c => r.selector.includes('.' + c) && new RegExp('\\.' + c + '(?![\\w-])').test(r.selector))));
        const ctx = [...ancestors, parent];
        if (rules.some(r => (r.gap && scoped(r, parent, ancestors)) || (r.end && scoped(r, a, ctx)) ||
          ((b.tag === 'button' ? r.marginStart : r.start) && (!r.previous || tokenMatches(r.previous, a)) && scoped(r, b, ctx)))) continue;
        const line = source.slice(0, right.start).split('\n').length;
        if (!source.split('\n')[line - 1].includes('ui-lint-ignore')) issues.push({ line, text: `${parent.tag}.${parent.classes.join('.')} > ${a.tag} + ${b.tag}` });
      }
      ancestors = [...ancestors, parent];
    }
    for (const child of Object.values(n)) visit(child, ancestors);
  }
  visit(parseAst(source, { lang: 'tsx' }), []);
  return issues;
}
