"use client";

import Image from "next/image";

interface SaathiBrandMarkProps {
  /** Surface context behind the brand lockup so Hindi accent and subtitle stay high-contrast. */
  surface?: "dark" | "violet" | "light";
  /** Optional suffix after "Saathi साथी", e.g. "Voice Companion" on the Elder screen. */
  titleSuffix?: string;
  /** Bilingual or descriptive subtitle under the brand title. */
  subtitle?: string;
  /** Compact variant for mobile bars vs standard header/sidebar lockup. */
  size?: "sm" | "md";
  /** Render the brand line as an <h1> when used as the primary page heading. */
  asHeading?: boolean;
  /** Render only "Saathi" in English without the Devanagari suffix. */
  englishOnly?: boolean;
}

/** Warm Option 3C Saathi · साथी brand badge paired with bilingual typography. */
export function SaathiBrandMark({
  surface = "dark",
  titleSuffix,
  subtitle = "प्यार और देखभाल · Family Care",
  size = "md",
  asHeading = false,
  englishOnly = false,
}: SaathiBrandMarkProps) {
  const isSm = size === "sm";
  const imgSizeClass = isSm ? "h-9 w-9" : "h-11 w-11";

  const titleColor =
    surface === "light" ? "text-[#473DE0]" : "text-white";
  const hindiColor =
    surface === "light" ? "text-[#C2410C]" : "text-[#FDE68A]";
  const subtitleColor =
    surface === "light"
      ? "text-stone-600"
      : surface === "violet"
        ? "text-indigo-100"
        : "text-neutral-400";

  const titleContent = (
    <>
      <span>Saathi</span>
      {!englishOnly && (
        <>
          {" "}
          <span className={`font-normal ${hindiColor}`}>साथी</span>
        </>
      )}
      {titleSuffix ? (
        <span className="font-normal"> {titleSuffix}</span>
      ) : null}
    </>
  );

  return (
    <div className="flex min-w-0 max-w-full items-center gap-3">
      <Image
        src="/saathi-logo-mark.png"
        alt="Saathi · साथी"
        width={44}
        height={44}
        priority
        className={`${imgSizeClass} shrink-0 rounded-2xl object-contain drop-shadow-xs`}
      />
      <div className="min-w-0">
        {asHeading ? (
          <h1
            className={`truncate font-serif font-medium tracking-tight ${titleColor} ${
              isSm ? "text-lg" : "text-xl sm:text-2xl"
            }`}
          >
            {titleContent}
          </h1>
        ) : (
          <p
            className={`truncate font-serif font-medium tracking-tight ${titleColor} ${
              isSm ? "text-base" : "text-xl"
            }`}
          >
            {titleContent}
          </p>
        )}
        {subtitle ? (
          <p className={`truncate text-[11px] font-medium ${subtitleColor}`}>
            {subtitle}
          </p>
        ) : null}
      </div>
    </div>
  );
}
