// Shared top of every อสม. console page (one page per nav item, user decision 2026-11-21).
import type { ReactNode } from "react";

export function PageHeader({
  title,
  sub,
  aside,
}: {
  title: string;
  sub?: ReactNode;
  aside?: ReactNode;
}) {
  return (
    <header className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="m-0 text-[26px] font-bold leading-snug text-ink sm:text-[30px]">{title}</h1>
        {sub && <p className="m-0 mt-1 text-[15px] text-ink-muted">{sub}</p>}
      </div>
      {aside}
    </header>
  );
}

export const pageWrap = "flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:px-10 lg:py-8 2xl:px-14";
