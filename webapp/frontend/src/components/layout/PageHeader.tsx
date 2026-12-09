import type { ReactNode } from "react";
import { cn } from "../../lib/utils";

export function PageHeader({
  kicker,
  title,
  description,
  actions,
  meta,
  className,
}: {
  kicker?: string;
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
  meta?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-wrap items-end justify-between gap-3.5 border-b border-[var(--border)] pb-3.5", className)}>
      <div className="min-w-0">
        {kicker ? (
          <p className="text-xs font-extrabold uppercase tracking-[0.14em] text-[var(--primary)]">
            {kicker}
          </p>
        ) : null}
        <h1 className="mt-0.5 text-[26px] font-black leading-[1.12] tracking-[-0.025em] text-[var(--text)] text-balance sm:text-[32px]">
          {title}
        </h1>
        {description ? (
          <p className="mt-1 max-w-[68ch] text-[13.5px] leading-relaxed text-[var(--text-muted)]">{description}</p>
        ) : null}
        {meta ? <div className="mt-2.5 flex flex-wrap items-center gap-2">{meta}</div> : null}
      </div>
      {actions ? (
        <div className="ml-auto flex flex-wrap items-center justify-end gap-2.5">{actions}</div>
      ) : null}
    </div>
  );
}
