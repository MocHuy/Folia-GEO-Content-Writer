import { useEffect, useId, useState, type RefObject } from "react";
import { ListTree } from "lucide-react";
import type { Section } from "../../types";

type TocEntry = { section: Section; index: number };
type TocGroup = TocEntry & { children: TocEntry[] };

export default function ArticleToc({
  sections,
  documentRef,
  onOutline,
  onNavigate,
}: {
  sections: Section[];
  documentRef: RefObject<HTMLDivElement | null>;
  onOutline?: () => void;
  onNavigate?: () => void;
}) {
  const titleId = useId();
  const [currentSection, setCurrentSection] = useState<number | null>(null);

  useEffect(() => {
    const root = documentRef.current;
    if (!root) return;
    const headings = Array.from(root.querySelectorAll<HTMLElement>(".prose section > :is(h2, h3)[data-location]"));
    if (!headings.length) return;
    let frame = 0;

    function measure() {
      const readingLine = parseFloat(getComputedStyle(headings[0]).scrollMarginTop) + 2;
      const viewport = document.scrollingElement;
      const atBottom = viewport && viewport.scrollTop > 0 &&
        viewport.scrollHeight - viewport.clientHeight - viewport.scrollTop <= 2;
      let current = null;
      let focused = null;
      headings.forEach((heading, index) => {
        const { top, bottom } = heading.getBoundingClientRect();
        if (top <= readingLine) current = index;
        // Short final sections may not reach the reading line at the end of the page.
        if (atBottom && bottom > readingLine && top < window.innerHeight) {
          current = index;
          if (heading === document.activeElement) focused = index;
        }
      });
      setCurrentSection(focused ?? current);
    }

    function schedule() {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(measure);
    }

    const observer = new ResizeObserver(schedule);
    observer.observe(root);
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    schedule();
    return () => {
      observer.disconnect();
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
      cancelAnimationFrame(frame);
    };
  }, [documentRef, sections]);

  const groups: TocGroup[] = [];
  sections.forEach((section, index) => {
    const parent = groups.at(-1);
    if (section.level === 3 && parent) parent.children.push({ section, index });
    else groups.push({ section, index, children: [] });
  });

  function goToSection(index: number) {
    const target = documentRef.current?.querySelector<HTMLElement>(`[data-location="content.${index}.heading"]`);
    if (!target) return;
    onNavigate?.();
    target.tabIndex = -1;
    target.focus({ preventScroll: true });
    target.scrollIntoView({
      behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth",
      block: "start",
    });
  }

  function renderItem({ section, index }: TocEntry, number?: number) {
    return (
      <button
        type="button"
        className="article-rail-toc-item"
        title={section.heading || `Mục ${index + 1}`}
        aria-current={currentSection === index ? "location" : undefined}
        onClick={() => goToSection(index)}
      >
        {number !== undefined && (
          <span className="article-rail-toc-number" aria-hidden="true">
            {String(number).padStart(2, "0")}
          </span>
        )}
        <span>{section.heading || `Mục ${index + 1}`}</span>
      </button>
    );
  }

  return (
    <nav className="article-rail-toc" aria-labelledby={titleId}>
      <div className="article-rail-toc-head">
        <h2 id={titleId}>Mục lục bài viết</h2>
        {onOutline && (
          <button type="button" className="article-rail-toc-outline" aria-haspopup="dialog" onClick={onOutline}>
            <ListTree size={13} aria-hidden="true" /> Dàn ý
          </button>
        )}
      </div>
      <ol className="article-rail-toc-list" role="list">
        {groups.map((group, index) => (
          <li key={group.section.id ?? group.index}>
            {renderItem(group, index + 1)}
            {group.children.length > 0 && (
              <ul className="article-rail-toc-sublist" role="list">
                {group.children.map((entry) => (
                  <li key={entry.section.id ?? entry.index}>{renderItem(entry)}</li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}
