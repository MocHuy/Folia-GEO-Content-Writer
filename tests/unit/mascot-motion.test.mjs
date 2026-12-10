import { test } from 'node:test';
import assert from 'node:assert/strict';
import { registerMascot } from '../../src/features/articles/mascotMotion.ts';

// Virtual browser time makes proximity, stroking and cleanup deterministic.
function browser() {
  let clock = 100, serial = 0;
  const timers = new Map();
  const observed = new Set();
  const document = Object.assign(new EventTarget(), { hidden: false });
  const preference = Object.assign(new EventTarget(), { matches: false });
  const window = new EventTarget();
  const schedule = (callback, delay = 0) => { timers.set(++serial, { at: clock + delay, callback }); return serial; };
  window.setTimeout = schedule;
  window.clearTimeout = (id) => timers.delete(id);
  Object.assign(globalThis, { document, window,
    matchMedia: () => preference,
    requestAnimationFrame: (callback) => schedule(callback, 16),
    cancelAnimationFrame: (id) => timers.delete(id),
    IntersectionObserver: class {
      constructor(callback) { this.callback = callback; }
      observe(element) { observed.add(element); this.callback([{ target: element, isIntersecting: true }]); }
      unobserve(element) { observed.delete(element); }
      disconnect() { observed.clear(); }
    },
  });
  const originalNow = performance.now;
  performance.now = () => clock;
  function advance(ms) {
    const until = clock + ms;
    for (;;) {
      const next = [...timers].sort((a, b) => a[1].at - b[1].at)[0];
      if (!next || next[1].at > until) break;
      clock = next[1].at;
      timers.delete(next[0]);
      next[1].callback();
    }
    clock = until;
  }
  function element(status = 'done', y = 0) {
    const result = Object.assign(new EventTarget(), {
      dataset: { status }, isConnected: true,
      style: { setProperty() {}, removeProperty() {} },
      closest: () => null,
      getBoundingClientRect: () => ({ x: 0, y, width: 32, height: 32 }),
    });
    return result;
  }
  function move(x, y = 16) {
    document.dispatchEvent(Object.assign(new Event('pointermove'), { clientX: x, clientY: y, pointerType: 'mouse' }));
    advance(65);
  }
  return { document, preference, timers, observed, element, advance, move,
    restore: () => { performance.now = originalNow; } };
}

test('proximity, clicking and petting preserve the real workflow state', () => {
  const b = browser();
  const head = b.element('working');
  const cleanup = registerMascot(head, 'research');
  try {
    b.move(50);
    assert.equal(head.dataset.expression, 'surprised');
    head.dispatchEvent(new Event('click'));
    assert.equal(head.dataset.motion, 'tap');
    b.advance(1150);
    for (const x of [7, 25, 7, 25, 7, 25]) b.move(x);
    assert.equal(head.dataset.motion, 'pet');
    assert.equal(head.dataset.expression, 'giggle');
    assert.equal(head.dataset.status, 'working');
    b.move(500);
    b.advance(1200);
    assert.equal(head.dataset.motion, undefined);
    assert.equal(head.dataset.expression, undefined);
    assert.equal(head.dataset.status, 'working');
  } finally { cleanup(); b.restore(); }
  assert.equal(b.observed.size, 0);
  assert.equal(b.timers.size, 0);
});

test('waiting cast stays quiet and hidden/reduced motion cancels interactions', () => {
  const b = browser();
  const head = b.element('waiting');
  const cleanup = registerMascot(head, 'writer');
  try {
    b.advance(15000);
    assert.equal(head.dataset.motion, undefined);
    b.move(16);
    head.dispatchEvent(new Event('click'));
    assert.equal(head.dataset.motion, 'tap');
    b.document.hidden = true;
    b.document.dispatchEvent(new Event('visibilitychange'));
    assert.equal(head.dataset.motion, undefined);
    assert.equal(b.timers.size, 0);
    b.document.hidden = false;
    b.preference.matches = true;
    b.preference.dispatchEvent(new Event('change'));
    b.move(16);
    head.dispatchEvent(new Event('click'));
    assert.equal(head.dataset.expression, undefined);
    assert.equal(b.timers.size, 0);
    b.preference.matches = false;
    b.preference.dispatchEvent(new Event('change'));
    head.dispatchEvent(new Event('click'));
    assert.equal(head.dataset.motion, 'tap');
  } finally { cleanup(); b.restore(); }
  assert.equal(b.timers.size, 0);
});
