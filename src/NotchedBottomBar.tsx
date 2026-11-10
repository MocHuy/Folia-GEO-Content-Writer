// Lucian UX/UI Prompt #041 · MIT License (c) 2026 Seokwoooo · https://lucianlabs.dev/uxui-prompt/#041
import React, { useCallback, useEffect, useLayoutEffect, useRef } from "react";
import type { Page } from "./types";
import "./NotchedBottomBar.css";

export interface NotchedTabItem {
  id: Page;
  name: string;
  shortLabel?: string;
  icon: React.ComponentType<{ size?: number | string; strokeWidth?: number; className?: string }>;
  badge?: number | string;
  badgeLabel?: string;
}

export interface NotchedBottomBarProps {
  tabs: NotchedTabItem[];
  activeId: Page;
  onSelect: (id: Page) => void;
}

export default function NotchedBottomBar({
  tabs,
  activeId,
  onSelect,
}: NotchedBottomBarProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const xRef = useRef(34);
  const vRef = useRef(0);
  const targetRef = useRef(34);
  const rafRef = useRef<number | null>(null);
  const isFirstMount = useRef(true);

  const activeIndex = Math.max(
    0,
    tabs.findIndex((tab) => tab.id === activeId)
  );

  const getCenter = useCallback((btn: HTMLElement) => {
    const root = rootRef.current;
    if (!root) {
      const parent = btn.parentElement;
      return (parent ? parent.offsetLeft : btn.offsetLeft) + btn.offsetWidth / 2;
    }
    const btnRect = btn.getBoundingClientRect();
    const rootRect = root.getBoundingClientRect();
    return btnRect.left - rootRect.left + btnRect.width / 2;
  }, []);

  const animateTo = useCallback((target: number, immediate: boolean) => {
    targetRef.current = target;
    const mediaQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    const rm = mediaQuery.matches;

    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }

    if (immediate || rm) {
      xRef.current = target;
      vRef.current = 0;
      rootRef.current?.style.setProperty("--x", `${target.toFixed(2)}px`);
      return;
    }

    const step = () => {
      const a = (targetRef.current - xRef.current) * 0.16 - vRef.current * 0.42;
      vRef.current += a;
      xRef.current += vRef.current;
      rootRef.current?.style.setProperty("--x", `${xRef.current.toFixed(2)}px`);

      if (
        Math.abs(targetRef.current - xRef.current) > 0.3 ||
        Math.abs(vRef.current) > 0.3
      ) {
        rafRef.current = requestAnimationFrame(step);
      } else {
        xRef.current = targetRef.current;
        vRef.current = 0;
        rootRef.current?.style.setProperty("--x", `${targetRef.current.toFixed(2)}px`);
        rafRef.current = null;
      }
    };
    rafRef.current = requestAnimationFrame(step);
  }, []);

  useLayoutEffect(() => {
    const activeEl = tabRefs.current[activeIndex];
    if (!activeEl) return;
    const centerPos = getCenter(activeEl);

    if (isFirstMount.current) {
      isFirstMount.current = false;
      xRef.current = centerPos;
      targetRef.current = centerPos;
      rootRef.current?.style.setProperty("--x", `${centerPos.toFixed(2)}px`);
    } else {
      animateTo(centerPos, false);
    }
  }, [activeIndex, getCenter, animateTo]);

  // Clean resize & layout observer - never cancels tab transition raf
  useEffect(() => {
    const updatePosition = (immediate: boolean) => {
      const activeEl = tabRefs.current[activeIndex];
      if (!activeEl || activeEl.offsetWidth === 0) return;
      const centerPos = getCenter(activeEl);
      animateTo(centerPos, immediate);
    };

    const handleResize = () => updatePosition(true);
    window.addEventListener("resize", handleResize);

    let ro: ResizeObserver | null = null;
    if (rootRef.current && typeof ResizeObserver !== "undefined") {
      ro = new ResizeObserver(() => updatePosition(true));
      ro.observe(rootRef.current);
    }

    return () => {
      window.removeEventListener("resize", handleResize);
      ro?.disconnect();
    };
  }, [activeIndex, getCenter, animateTo]);

  // Component unmount cleanup
  useEffect(() => {
    return () => {
      if (rafRef.current) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
    };
  }, []);

  const handleKeyDown = (e: React.KeyboardEvent, index: number) => {
    let d = 0;
    if (e.key === "ArrowRight") d = 1;
    else if (e.key === "ArrowLeft") d = -1;
    else if (e.key === "Home") {
      e.preventDefault();
      onSelect(tabs[0].id);
      tabRefs.current[0]?.focus();
      return;
    } else if (e.key === "End") {
      e.preventDefault();
      const lastIndex = tabs.length - 1;
      onSelect(tabs[lastIndex].id);
      tabRefs.current[lastIndex]?.focus();
      return;
    }

    if (d !== 0) {
      e.preventDefault();
      const nextIndex = (index + d + tabs.length) % tabs.length;
      onSelect(tabs[nextIndex].id);
      tabRefs.current[nextIndex]?.focus();
    }
  };

  const trackSpecular = (event: React.PointerEvent<HTMLDivElement>) => {
    const root = rootRef.current;
    if (!root) return;
    const rect = root.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    root.style.setProperty(
      "--mx",
      `${(((event.clientX - rect.left) / rect.width) * 100).toFixed(2)}%`,
    );
    root.style.setProperty(
      "--my",
      `${(((event.clientY - rect.top) / rect.height) * 100).toFixed(2)}%`,
    );
  };

  return (
    <footer className="u041-dock" aria-label="Điều hướng chính">
      <div
        className="ux u041"
        ref={rootRef}
        onPointerMove={trackSpecular}
        style={{
          "--tab-count": tabs.length,
        } as React.CSSProperties}
      >
        <div className="u041-shelf" aria-hidden="true" />
        <span className="u041-shadow" aria-hidden="true" />
        <div className="u041-bar" aria-hidden="true" />
        <span className="u041-bub" aria-hidden="true" />
        <ul
          className="u041-tabs"
          role="tablist"
          aria-label="Điều hướng không gian làm việc"
        >
          {tabs.map((tab, i) => {
            const isSelected = i === activeIndex;
            const Icon = tab.icon;
            const label = tab.shortLabel || tab.name;

            return (
              <li role="none" key={tab.id}>
                <button
                  ref={(el) => {
                    tabRefs.current[i] = el;
                  }}
                  className="u041-tab"
                  type="button"
                  role="tab"
                  aria-selected={isSelected}
                  tabIndex={isSelected ? 0 : -1}
                  title={tab.name}
                  onClick={() => onSelect(tab.id)}
                  onKeyDown={(e) => handleKeyDown(e, i)}
                >
                  <span className="u041-ic" aria-hidden="true">
                    <Icon size={20} strokeWidth={isSelected ? 2.1 : 1.8} />
                  </span>
                  {tab.badge != null && tab.badge !== 0 && (
                    <em
                      className="u041-bd"
                      aria-label={tab.badgeLabel || `${tab.badge} mục`}
                    >
                      {tab.badge}
                    </em>
                  )}
                  <span className="u041-lab">{label}</span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </footer>
  );
}
