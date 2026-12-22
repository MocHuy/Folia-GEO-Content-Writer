import { useLayoutEffect, useRef, useState, type CSSProperties } from "react";

export interface SlidingIndicatorState {
  visible: boolean;
  animated: boolean;
  style: CSSProperties;
}

export function useSlidingIndicator<T extends HTMLElement>(
  selector: string,
  deps: readonly unknown[],
) {
  const containerRef = useRef<T | null>(null);
  const hasMeasuredRef = useRef(false);
  const [state, setState] = useState<SlidingIndicatorState>({
    visible: false,
    animated: false,
    style: {},
  });

  useLayoutEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const measure = () => {
      const target = container.querySelector<HTMLElement>(selector);
      if (!target || target.offsetWidth === 0 || target.offsetHeight === 0) {
        setState((prev) => (prev.visible ? { ...prev, visible: false } : prev));
        return;
      }
      const cRect = container.getBoundingClientRect();
      const tRect = target.getBoundingClientRect();
      const x = tRect.left - cRect.left - container.clientLeft + container.scrollLeft;
      const y = tRect.top - cRect.top - container.clientTop + container.scrollTop;
      const shouldAnimate = hasMeasuredRef.current;
      hasMeasuredRef.current = true;
      setState({
        visible: true,
        animated: shouldAnimate,
        style: {
          transform: `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0)`,
          width: `${tRect.width.toFixed(1)}px`,
          height: `${tRect.height.toFixed(1)}px`,
        },
      });
    };

    measure();
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(measure) : null;
    ro?.observe(container);
    const active = container.querySelector<HTMLElement>(selector);
    if (active) ro?.observe(active);
    container.querySelectorAll<HTMLElement>("[data-sliding-watch]").forEach((el) => ro?.observe(el));
    window.addEventListener("resize", measure);
    return () => {
      ro?.disconnect();
      window.removeEventListener("resize", measure);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selector, ...deps]);

  return { containerRef, ...state };
}
