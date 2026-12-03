// Picture for an elder (user asked for pictures, 2026-12-03). The system keeps no photos of real
// people (PDPA), so this is the team's character art: 8 คุณยาย and 8 คุณตา faces (face set the user
// sent 2026-12-03). The kinship word in the name picks the set ("ยาย…" / "ตา…"); the name picks the
// face, so the same person always gets the same face and different people look different. The
// circle behind is tinted by status so the colour cue stays.
import Image, { type StaticImageData } from "next/image";

import ta1 from "@/assets/faces/elders/ta-1.png";
import ta2 from "@/assets/faces/elders/ta-2.png";
import ta3 from "@/assets/faces/elders/ta-3.png";
import ta4 from "@/assets/faces/elders/ta-4.png";
import ta5 from "@/assets/faces/elders/ta-5.png";
import ta6 from "@/assets/faces/elders/ta-6.png";
import ta7 from "@/assets/faces/elders/ta-7.png";
import ta8 from "@/assets/faces/elders/ta-8.png";
import yai1 from "@/assets/faces/elders/yai-1.png";
import yai2 from "@/assets/faces/elders/yai-2.png";
import yai3 from "@/assets/faces/elders/yai-3.png";
import yai4 from "@/assets/faces/elders/yai-4.png";
import yai5 from "@/assets/faces/elders/yai-5.png";
import yai6 from "@/assets/faces/elders/yai-6.png";
import yai7 from "@/assets/faces/elders/yai-7.png";
import yai8 from "@/assets/faces/elders/yai-8.png";
import type { ElderStatus } from "@/lib/types";

import { STATUS_LOOK } from "./elderLook";

const FACES: Record<"yai" | "ta", StaticImageData[]> = {
  yai: [yai1, yai2, yai3, yai4, yai5, yai6, yai7, yai8],
  ta: [ta1, ta2, ta3, ta4, ta5, ta6, ta7, ta8],
};

/** "ตาทองดี" → คุณตา; everyone else (ยาย…, unknown) → คุณยาย. */
export function elderKind(name: string): "yai" | "ta" {
  return /^(ตา|ลุง|พ่อ|ปู่|นาย)/.test(name) ? "ta" : "yai";
}

/** Same name → same face (simple string hash). */
function faceFor(name: string): StaticImageData {
  const set = FACES[elderKind(name)];
  let h = 0;
  for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return set[h % set.length];
}

export function ElderAvatar({
  name,
  status,
  className = "size-10",
  ring = "",
}: {
  name: string;
  status: ElderStatus;
  /** Size classes, e.g. "size-10". */
  className?: string;
  /** Extra classes such as a white ring on dark backgrounds. */
  ring?: string;
}) {
  const bg = STATUS_LOOK[status].avatar.split(" ")[0];
  return (
    <span
      aria-hidden
      className={`relative block shrink-0 overflow-hidden rounded-full ${bg} ${className} ${ring}`}
    >
      <Image
        src={faceFor(name)}
        alt=""
        fill
        sizes="96px"
        className="object-contain object-bottom"
      />
    </span>
  );
}
