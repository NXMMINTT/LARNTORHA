// Shown by loading.tsx while a server page fetches data. Pulse only when motion is allowed.
const bar = "rounded-xl bg-brand-100/60 motion-safe:animate-pulse";

export function PageSkeleton({ cards = 4 }: { cards?: number }) {
  return (
    <div role="status" aria-live="polite" className="mx-auto w-full max-w-5xl space-y-5 p-4">
      <span className="sr-only">กำลังโหลด…</span>
      <div className={`${bar} h-9 w-2/3 max-w-sm`} />
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {Array.from({ length: cards }, (_, i) => (
          <div key={i} className={`${bar} h-24`} />
        ))}
      </div>
      <div className={`${bar} h-64`} />
    </div>
  );
}
