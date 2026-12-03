import type { ReactNode } from "react";

export default function BoxFrame({
  index,
  title,
  subtitle,
  aside,
  action,
  children,
  className = "",
}: {
  index: number;
  title: string;
  subtitle: string;
  aside?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel flex flex-col p-3 ${className}`}>
      <div className="mb-2 flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 items-start gap-2">
          <span className="num mt-[1px] flex h-5 w-5 shrink-0 items-center justify-center rounded border border-desk-soft text-2xs text-desk-muted">
            {index}
          </span>
          <div className="min-w-0">
            <h2 className="text-[13px] font-semibold leading-tight tracking-wide text-desk-text">{title}</h2>
            <div className="text-2xs text-desk-dim">{subtitle}</div>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          {aside}
          {action}
        </div>
      </div>
      <div className="flex-1">{children}</div>
    </section>
  );
}
