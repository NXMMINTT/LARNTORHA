import Link from "next/link";
import { notFound } from "next/navigation";

import { getMe, isDemoMode } from "@/lib/api";

// Each pair was rendered with Eleven v4 Turbo (mp3_22050_32, the same as calls) from a synthetic
// sentence, once per ready-made voice: Fee (male, default) and Erin (female, 2 Dec). Keeping these
// small samples static lets testers compare the same audio without new API calls.
const samples = [
  {
    file: "warm",
    title: "ทักทาย",
    cue: "[warmly]",
    text: {
      male: "สวัสดีครับคุณยาย ผมน้องหลาน ผู้ช่วยเอไอครับ วันนี้เป็นอย่างไรบ้างครับ",
      female: "สวัสดีค่ะคุณยาย หนูน้องหลาน ผู้ช่วยเอไอค่ะ วันนี้เป็นอย่างไรบ้างคะ",
    },
  },
  {
    file: "empathy",
    title: "รับฟัง",
    cue: "[gently]",
    text: {
      male: "ขอบคุณที่เล่าให้ฟังนะครับ ถ้าคุณยายอยากคุยต่อ ผมอยู่ตรงนี้ครับ",
      female: "ขอบคุณที่เล่าให้ฟังนะคะ ถ้าคุณยายอยากคุยต่อ หนูอยู่ตรงนี้ค่ะ",
    },
  },
  {
    file: "cheerful",
    title: "ชวนคุย",
    cue: "[cheerfully]",
    text: {
      male: "ดีใจที่ได้ยินแบบนั้นครับ คุณยายชอบอะไรที่สุดในตลาดวันนี้ครับ",
      female: "ดีใจที่ได้ยินแบบนั้นค่ะ คุณยายชอบอะไรที่สุดในตลาดวันนี้คะ",
    },
  },
] as const;

const voices = [
  { gender: "male", title: "เสียงผู้ชาย (ฟี) — ค่าเริ่มต้น", suffix: "" },
  { gender: "female", title: "เสียงผู้หญิง (เอริน)", suffix: "-female" },
] as const;

export default async function VoicePreviewPage() {
  if (!isDemoMode()) notFound();
  await getMe();

  return (
    <main className="mx-auto min-h-svh w-full max-w-3xl px-4 py-8 sm:px-6">
      <Link href="/call" className="text-sm font-semibold text-[#713c20] underline">
        กลับไปทดสอบโทร
      </Link>
      <h1 className="mt-4 text-3xl font-bold text-[#35251f]">ลองฟังน้ำเสียงน้องหลาน</h1>
      <p className="mb-6 mt-3 max-w-xl text-[#5e4436]">
        ใช้เสียงเดียวกันและประโยคเดียวกัน แต่ละคู่มีเสียงเดิมกับเสียงใส่แท็ก ลองฟังบนลำโพงมือถือ
        ว่าแบบไหนเป็นธรรมชาติและได้ยินคำไทยชัดกว่า
      </p>
      {voices.map((voice) => (
      <div key={voice.gender} className="mb-8 space-y-4">
        <h2 className="text-xl font-bold text-[#35251f]">{voice.title}</h2>
        {samples.map(({ file, title, cue, text }) => (
          <section key={file} className="rounded-2xl border border-[#edc4ab] bg-white p-4 sm:p-5">
            <h3 className="font-bold text-[#35251f]">
              {title} <span className="font-mono text-sm text-[#713c20]">{cue}</span>
            </h3>
            <p className="mb-3 mt-2 text-sm text-[#5e4436]">{text[voice.gender]}</p>
            <div className="grid gap-3 sm:grid-cols-2">
              {(
                [
                  ["plain", "เสียงเดิม"],
                  ["tagged", "ใส่แท็ก"],
                ] as const
              ).map(([variant, label]) => (
                <div key={variant} className="rounded-xl bg-[#fff4eb] p-3">
                  <p className="mb-2 text-sm font-medium text-[#35251f]">{label}</p>
                  <audio
                    controls
                    preload="none"
                    aria-label={`${voice.title} ${title} ${label}`}
                    className="w-full"
                    src={`/voice-preview/${file}-${variant}${voice.suffix}.mp3`}
                  />
                </div>
              ))}
            </div>
          </section>
        ))}
      </div>
      ))}
      <p className="mt-5 text-sm text-[#5e4436]">
        หน้านี้ใช้ข้อความสมมติและไฟล์เสียงที่ทำไว้ล่วงหน้า ยังไม่ใส่แท็กอัตโนมัติในสายโทร
      </p>
    </main>
  );
}
