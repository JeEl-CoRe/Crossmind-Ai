"use client";

export function AdvisoryBanner() {
  return (
    <div
      role="banner"
      className="flex items-center justify-center gap-2 border-b border-on-surface bg-tertiary-container px-4 py-1.5 text-[12px] text-on-tertiary-container"
    >
      <span className="material-symbols-outlined text-[15px] text-secondary shrink-0" aria-hidden="true">
        gavel
      </span>
      <p className="font-body leading-snug">
        <strong className="font-semibold uppercase tracking-wide">Advisory Tool Only:</strong>{" "}
        Flagged inconsistencies highlight excerpts for human comparison and are{" "}
        <span className="underline decoration-secondary font-semibold">
          not proof of wrongdoing, deception, or intent
        </span>
        . 100% local · $0 API cost.
      </p>
    </div>
  );
}
