// Lucian UX/UI Prompt #419 · MIT License (c) 2026 Seokwoooo · https://lucianlabs.dev/uxui-prompt/#419
import { Fragment, type CSSProperties } from "react";
import "./onboarding-hero.css";

export default function OnboardingHero({
  lines,
  description,
  eyebrow,
  heading = "h2",
  id,
  className = "",
}: {
  lines: string[];
  description: string;
  eyebrow?: string;
  heading?: "h2" | "h3";
  id?: string;
  className?: string;
}) {
  const Heading = heading;
  let wordIndex = 0;
  return (
    <header className={`u419-hero ${className}`}>
      {eyebrow && (
        <p className="u419-pill u419-rv" style={{ "--d": ".05s" } as CSSProperties}>
          <b>4 bước</b>
          <span>{eyebrow}</span>
        </p>
      )}
      <Heading id={id} aria-label={lines.join(" ")} key={lines.join(" ")}>
        {lines.map((line, lineIndex) => {
          const words = line.split(" ");
          return (
            <span className="u419-ln" aria-hidden="true" key={lineIndex}>
              {words.map((word, index) => (
                <Fragment key={index}>
                  <span className={`u419-w${lineIndex === lines.length - 1 && index === words.length - 1 ? " u419-gr" : ""}`}>
                    <span style={{ "--i": wordIndex++ } as CSSProperties}>{word}</span>
                  </span>
                  {index < words.length - 1 && " "}
                </Fragment>
              ))}
            </span>
          );
        })}
      </Heading>
      <p className="u419-sub u419-rv" style={{ "--d": ".55s" } as CSSProperties}>{description}</p>
    </header>
  );
}
