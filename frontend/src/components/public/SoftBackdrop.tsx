import { Heart } from "lucide-react";
import type { CSSProperties } from "react";

/** Plump four-point sparkle, same shape as the home page; twinkles (off with reduced motion). */
function Sparkle({ className, delay = 0 }: { className: string; delay?: number }) {
  const style: CSSProperties = { animationDelay: `${delay}ms` };
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      fill="currentColor"
      style={style}
      className={`absolute animate-sparkle ${className}`}
    >
      <path
        d="M12 1.5Q14.4 9.6 22.5 12Q14.4 14.4 12 22.5Q9.6 14.4 1.5 12Q9.6 9.6 12 1.5Z"
        stroke="currentColor"
        strokeWidth={1.5}
        strokeLinejoin="round"
      />
    </svg>
  );
}

/**
 * Backdrop behind the big split card of /register and /login: white with a fading dot grid,
 * soft pastel glow, twinkling sparkles and floating hearts (wide screens only; on phones the
 * card fills the screen). Put it inside a `relative isolate` parent.
 */
export function SoftBackdrop() {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 -z-10 max-md:hidden">
      <span className="bg-dots absolute inset-0 opacity-80 [mask-image:radial-gradient(ellipse_at_center,transparent_35%,black_80%)]" />
      <span className="absolute -left-32 -top-32 size-[520px] rounded-full bg-[#ffd9cc] opacity-60 blur-3xl" />
      <span className="absolute -bottom-40 -right-32 size-[560px] rounded-full bg-[#ffd0d6] opacity-60 blur-3xl" />

      <Sparkle className="left-[4%] top-[12%] size-8 text-brand-600" />
      <Sparkle className="left-[7%] top-[21%] size-3 text-brand-600" delay={600} />
      <Sparkle className="bottom-[14%] left-[3%] size-5 text-[#f6b8b0]" delay={1200} />
      <Sparkle className="right-[4%] top-[9%] size-6 text-[#f6b8b0]" delay={300} />
      <Sparkle className="bottom-[10%] right-[5%] size-8 text-brand-600" delay={900} />
      <Sparkle className="bottom-[20%] right-[3%] size-3 text-brand-600" delay={1500} />
      <Heart className="absolute left-[5%] top-[48%] size-6 -rotate-12 animate-bob fill-brand-600/80 text-brand-600/80" />
      <Heart className="absolute right-[4%] top-[42%] size-5 rotate-12 animate-bob fill-[#f6b8b0] text-[#f6b8b0] [animation-delay:1.4s]" />
    </div>
  );
}
