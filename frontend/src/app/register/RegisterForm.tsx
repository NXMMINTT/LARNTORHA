"use client";

// Signup form (CLAUDE.md §7.1). Step by step in a split card (user decision 2026-12-02, replaces the
// 2026-11-21 paper form): pink side with the steps and น้องหลาน, curved white side with one step at a
// time. All inputs stay in one <form> (hidden steps are only display:none), so the server action
// still gets every field and the values come back on error; the first step with an error opens.
// All §7.1 rules stay: every field, unticked consents, honeypot, values kept on error,
// aria-invalid/aria-describedby, "AI จะไม่แนะนำยาหรือขนาดยา".
import { ArrowLeft, ArrowRight, Check as CheckIcon, LogIn, Plus, X } from "lucide-react";
import {
  useActionState,
  useRef,
  useState,
  ViewTransition,
  type KeyboardEvent,
  type ReactNode,
} from "react";

import Link from "next/link";

import { Mascot } from "@/components/Brand";
import { FieldError, fieldAria } from "@/components/Field";
import { MAX_MEDICATIONS, PLANS, RELATIONS } from "@/lib/constants";
import { CALL_TIME_OPTIONS, formatThaiDate } from "@/lib/format";
import {
  EMPTY_REGISTER_VALUES,
  readRegisterForm,
  validateRegister,
  type RegisterErrors,
} from "@/lib/register-validation";
import type { RegisterResult } from "@/lib/types";

import { registerAction, type RegisterState } from "./actions";

const initial: RegisterState = {
  submission: 0,
  values: EMPTY_REGISTER_VALUES,
  errors: {},
  formError: null,
  result: null,
};

const input =
  "block h-12 w-full rounded-lg border border-[#ddd2ce] bg-white px-3.5 text-base text-ink placeholder:text-[#b3a5a1] transition focus:border-brand-600 focus:outline-none focus:ring-3 focus:ring-brand-600/15 aria-[invalid=true]:border-[#ba1a1a] aria-[invalid=true]:bg-[#fff6f5]";

const CONSENTS = [
  {
    name: "consent_record",
    required: true,
    title: "(1) บันทึกและประมวลผลบทสนทนา",
    body: "ให้ระบบบันทึกเสียงสนทนาและแปลงเป็นข้อความ เพื่อสรุปผลด้วย AI (Amazon Bedrock) ระบบเก็บเฉพาะผลสรุป ไม่เก็บข้อความบทสนทนาฉบับเต็ม",
  },
  {
    name: "consent_family",
    required: true,
    title: "(2) ส่งสรุปการโทรให้ลูกหลานทาง LINE",
    body: "ส่งสรุปสั้น ๆ และสถานะ (ปกติ / ควรติดตาม / เร่งด่วน) ของแต่ละสายไปที่ LINE ของผู้สมัคร",
  },
  {
    name: "consent_osm",
    required: false,
    title: "(3) แบ่งปันสรุปและระดับความเสี่ยงกับ อสม. ในพื้นที่",
    body: "ให้ อสม. เห็นข้อมูลบน Dashboard และได้รับแจ้งเมื่อควรติดตาม ถ้าไม่ยินยอม อสม. จะไม่เห็นข้อมูลของผู้สูงอายุท่านนี้",
  },
  {
    name: "consent_2q",
    required: false,
    title: "(4) คัดกรองภาวะอารมณ์ด้วยคำถาม 2 ข้อ (2Q)",
    body: "เป็นการคัดกรองเพื่อส่งต่อให้ อสม. ประเมินต่อ ไม่ใช่การวินิจฉัย ผลจะแจ้งเฉพาะ อสม. และไม่แสดงให้ลูกหลานเห็น",
  },
] as const;

const STEPS = ["ข้อมูลผู้สูงอายุ", "ยาที่ใช้ประจำ", "เวลาโทรและแพ็กเกจ", "ข้อมูลผู้สมัคร", "ความยินยอม"] as const;
const LAST = STEPS.length - 1;

/** Which step holds a field, so a server error can open that step. */
function stepOf(field: string): number {
  if (/^(elder_|referral_code)/.test(field)) return 0;
  if (/^med/.test(field)) return 1;
  if (field === "call_time" || field === "plan") return 2;
  if (/^(guardian_|relation)/.test(field)) return 3;
  return 4;
}

export function RegisterForm({ lineOaUrl }: { lineOaUrl: string | null }) {
  const [state, action, pending] = useActionState(registerAction, initial);
  const v = state.values;
  const formRef = useRef<HTMLFormElement>(null);
  // Errors found in the browser before "ถัดไป" ("" = checked and fine, hides a stale server error).
  const [checked, setChecked] = useState<RegisterErrors>({});
  const [stepError, setStepError] = useState(false);
  const e: RegisterErrors = { ...state.errors, ...checked };
  const [step, setStep] = useState(0);
  // which way the steps slide: forward comes in from the right, back from the left
  const [dir, setDir] = useState<1 | -1>(1);
  const go = (n: number) => {
    let to = Math.max(0, Math.min(LAST, n));
    if (to === step) return;
    if (to > step && formRef.current) {
      // Going forward: every step before the target must pass the same checks the server runs
      // (review 2026-12-05: an empty step 1 could be skipped). Values stay; nothing is sent.
      const { errors } = validateRegister(readRegisterForm(new FormData(formRef.current)));
      const next: RegisterErrors = {};
      // everything checked again: earlier errors (client or server) on these steps clear first
      for (const k of Object.keys({ ...state.errors, ...checked }))
        if (stepOf(k) < to) next[k] = "";
      let first = to;
      for (const [k, msg] of Object.entries(errors)) {
        if (stepOf(k) >= to || !msg) continue;
        next[k] = msg;
        first = Math.min(first, stepOf(k));
      }
      setChecked((c) => ({ ...c, ...next }));
      setStepError(first < to);
      if (first < to) {
        to = first;
        // focus the first field that needs fixing once the step is shown
        setTimeout(() => {
          formRef.current
            ?.querySelector<HTMLElement>(`section[data-step="${first + 1}"] [aria-invalid="true"]`)
            ?.focus();
        }, 0);
        if (to === step) return;
      }
    } else {
      setStepError(false);
    }
    setDir(to > step ? 1 : -1);
    setStep(to);
  };

  // After a submit that came back with errors, open the first step that has one
  // (adjusting state while rendering, once per submission; no effect needed).
  const [seen, setSeen] = useState(state.submission);
  if (seen !== state.submission) {
    setSeen(state.submission);
    setChecked({});
    setStepError(false);
    const fields = Object.keys(state.errors);
    if (fields.length) {
      setDir(-1);
      setStep(Math.min(...fields.map(stepOf)));
    }
  }

  // Enter in a field moves on instead of submitting half a form.
  const onKeyDown = (ev: KeyboardEvent<HTMLFormElement>) => {
    const t = ev.target as HTMLElement;
    if (ev.key === "Enter" && step < LAST && t.tagName === "INPUT") {
      ev.preventDefault();
      go(step + 1);
    }
  };

  if (state.result) return <Success result={state.result} lineOaUrl={lineOaUrl} />;

  return (
    <form
      ref={formRef}
      action={action}
      noValidate
      onKeyDown={onKeyDown}
      className="flex flex-1 flex-col leading-relaxed"
    >
      {/* Honeypot — hidden from people and assistive tech */}
      <div aria-hidden className="absolute -left-[9999px] h-px w-px overflow-hidden">
        <label htmlFor="website">เว็บไซต์</label>
        <input id="website" name="website" type="text" tabIndex={-1} autoComplete="off" />
      </div>

      <ViewTransition name="auth-card" share="auth-morph" default="none">
        <div className="mx-auto grid w-full max-w-[1180px] flex-1 overflow-hidden bg-white md:my-auto md:flex-none md:grid-cols-[400px_1fr] md:rounded-[32px] md:shadow-[0_40px_90px_-30px_rgba(120,30,30,.45)] md:ring-1 md:ring-[#f3e4e0]">
          {/* left: what this is and where you are; slides over from the right of /login */}
          <ViewTransition name="auth-panel" share="auth-morph" default="none">
            <div className="relative flex flex-col bg-gradient-to-br from-[#fff1ea] via-[#ffe6df] to-[#ffd9d3] px-6 pb-14 pt-8 md:pb-10 md:pl-12 md:pr-16 md:pt-10">
              <div className="md:my-auto">
                <p className="m-0 text-[14px] font-semibold text-brand-600">สมัครบริการหลานโทรหา</p>
                <h1 className="m-0 mt-2 text-[26px] font-extrabold leading-snug text-[#3b2420] md:text-[28px]">
                  ให้ผู้ใหญ่ที่บ้าน
                  <br />
                  <span className="text-brand-600">มีคนถามไถ่ทุกวัน</span>
                </h1>
                <p className="m-0 mt-2 text-[15px] text-[#7a5a52]">
                  5 ขั้น ใช้เวลาประมาณ 5 นาที ถ้ามีรหัส อสม. ในพื้นที่ เตรียมไว้ด้วย
                </p>

                <ol className="m-0 mt-5 hidden list-none flex-col gap-0.5 p-0 md:flex">
                  {STEPS.map((label, i) => {
                    const done = i < step;
                    const on = i === step;
                    return (
                      <li key={label}>
                        <button
                          type="button"
                          onClick={() => go(i)}
                          aria-current={on ? "step" : undefined}
                          className={`flex min-h-11 w-full items-center gap-3 rounded-xl px-2 text-left text-[15px] transition-colors ${on ? "bg-white/80 font-bold text-[#3b2420] shadow-sm" : "text-[#7a5a52] hover:bg-white/50"}`}
                        >
                          <span
                            className={`flex size-7 shrink-0 items-center justify-center rounded-full text-[13px] font-bold ${on ? "bg-brand-600 text-white" : done ? "bg-white text-brand-600" : "bg-white/60 text-[#a08a84]"}`}
                          >
                            {done ? <CheckIcon aria-hidden className="size-4" /> : i + 1}
                          </span>
                          {label}
                        </button>
                      </li>
                    );
                  })}
                </ol>

                <Mascot
                  pose="hug"
                  className="mx-auto mt-3 hidden h-24 w-auto drop-shadow-[0_12px_16px_rgba(120,30,30,.18)] md:block"
                />
              </div>
              {/* the way back to sign in, like the pink panel on /login */}
              <div className="mt-4 hidden flex-wrap items-center justify-between gap-x-3 gap-y-2 rounded-2xl bg-white/60 px-4 py-2.5 md:flex">
                <span className="text-[14px] text-[#7a5a52]">เป็น อสม. อยู่แล้ว?</span>
                <Link
                  href="/login"
                  className="inline-flex min-h-11 items-center gap-1.5 whitespace-nowrap rounded-full border-2 border-brand-600 bg-white px-4 text-[14px] font-bold text-brand-600 transition hover:bg-brand-600 hover:text-white"
                >
                  <LogIn aria-hidden className="size-4" /> เข้าสู่ระบบ
                </Link>
              </div>
              <Disclaimer className="mt-3 hidden md:block" />
            </div>
          </ViewTransition>

          {/* right: one step at a time, curved edge over the pink side */}
          <div className="relative z-10 -mt-8 flex flex-col rounded-t-[32px] bg-white px-6 pb-8 pt-5 sm:px-10 md:-ml-12 md:mt-0 md:rounded-l-[56px] md:rounded-tr-none md:px-16 md:py-10">
            <div className="mx-auto flex w-full max-w-[600px] flex-col md:my-auto">
              <div className="flex items-center justify-between gap-3">
                <p className="m-0 text-[14px] font-semibold text-brand-600">
                  ขั้นที่ {step + 1} จาก {STEPS.length}
                </p>
                <p className="m-0 text-[13px] text-ink-muted">
                  <span className="text-brand-600">*</span> จำเป็นต้องกรอก
                </p>
              </div>
              <div aria-hidden className="mt-2 h-1.5 overflow-hidden rounded-full bg-[#f3ebe8]">
                <span
                  className="block h-full rounded-full bg-brand-600 transition-[width] duration-300"
                  style={{ width: `${((step + 1) / STEPS.length) * 100}%` }}
                />
              </div>

              {state.formError && (
                <p
                  role="alert"
                  className="m-0 mt-5 rounded-lg border-l-4 border-[#ba1a1a] bg-[#fff6f5] px-4 py-3 font-semibold text-[#93000a]"
                >
                  {state.formError}
                </p>
              )}

              {stepError && (
                <p
                  role="alert"
                  className="m-0 mt-5 rounded-lg border-l-4 border-[#ba1a1a] bg-[#fff6f5] px-4 py-3 font-semibold text-[#93000a]"
                >
                  กรุณากรอกข้อมูลที่จำเป็นให้ครบก่อนไปขั้นถัดไป
                </p>
              )}

              <div className="mt-6">
                <Row
                  id="elder"
                  step={1}
                  active={step === 0}
                  dir={dir}
                  title="ข้อมูลผู้สูงอายุ"
                  note="น้องหลานจะเรียกชื่อนี้ตอนทักทาย และเข้าใจคำถิ่นที่พบบ่อย ถ้าฟังไม่ชัดจะถามซ้ำ"
                >
                  <div className="grid grid-cols-1 gap-5 sm:grid-cols-[1fr_140px]">
                    <F
                      id="elder_name"
                      label="ชื่อที่ให้น้องหลานเรียก"
                      hint="เช่น ยายมาลี, คุณตาสมชาย"
                      error={e.elder_name}
                    >
                      <input
                        {...fieldAria("elder_name", e.elder_name, true)}
                        name="elder_name"
                        defaultValue={v.elder_name}
                        className={input}
                      />
                    </F>
                    <F id="elder_age" label="อายุ" error={e.elder_age}>
                      <input
                        {...fieldAria("elder_age", e.elder_age)}
                        name="elder_age"
                        type="number"
                        inputMode="numeric"
                        min={60}
                        max={120}
                        defaultValue={v.elder_age}
                        className={input}
                      />
                    </F>
                  </div>
                  <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
                    <F
                      id="elder_phone"
                      label="เบอร์ที่จะให้โทรหา"
                      hint="เบอร์มือถือของผู้สูงอายุ"
                      error={e.elder_phone}
                    >
                      <input
                        {...fieldAria("elder_phone", e.elder_phone, true)}
                        name="elder_phone"
                        type="tel"
                        inputMode="tel"
                        defaultValue={v.elder_phone}
                        placeholder="089-123-4567"
                        className={input}
                      />
                    </F>
                    <F
                      id="referral_code"
                      label="รหัส อสม."
                      optional
                      hint="ถ้ามี อสม. ประจำ ใส่รหัสที่ได้จาก อสม. · ไม่มีก็สมัครได้ สรุปจะส่งถึงลูกหลานอย่างเดียว"
                      error={e.referral_code}
                    >
                      <input
                        {...fieldAria("referral_code", e.referral_code, true)}
                        name="referral_code"
                        defaultValue={v.referral_code}
                        placeholder="OSM-XXXX"
                        autoCapitalize="characters"
                        className={`${input} font-mono uppercase tracking-wider`}
                      />
                    </F>
                  </div>
                </Row>

                <Row
                  id="meds"
                  step={2}
                  active={step === 1}
                  dir={dir}
                  title="ยาที่ใช้ประจำ"
                  note="น้องหลานจะถามว่ากินยาแล้วหรือยังเท่านั้น AI จะไม่แนะนำยาหรือขนาดยา"
                >
                  <MedRows key={state.submission} initial={v.meds} errors={e} />
                </Row>

                <Row
                  id="schedule"
                  step={3}
                  active={step === 2}
                  dir={dir}
                  title="เวลาโทรและแพ็กเกจบริการ"
                  note="โทรตามเวลาที่เลือก ความถี่ขึ้นกับแพ็กเกจ"
                >
                  <div className="sm:max-w-[220px]">
                    <F id="call_time" label="เวลาโทร" error={e.call_time}>
                      <select
                        {...fieldAria("call_time", e.call_time)}
                        name="call_time"
                        defaultValue={v.call_time}
                        className={input}
                      >
                        {CALL_TIME_OPTIONS.map((t) => (
                          <option key={t} value={t}>
                            {t} น.
                          </option>
                        ))}
                      </select>
                    </F>
                  </div>
                  <fieldset
                    aria-describedby={e.plan ? "plan-error" : undefined}
                    className="m-0 border-0 p-0"
                  >
                    <legend className="pb-2 text-[15px] font-semibold text-ink">แพ็กเกจ</legend>
                    <div className="grid gap-3 sm:grid-cols-3">
                      {PLANS.map((p) => (
                        <label
                          key={p.id}
                          className="relative flex cursor-pointer flex-col gap-1 rounded-lg border border-[#ddd2ce] bg-white p-4 transition hover:border-brand-600/40 has-checked:border-brand-600 has-checked:bg-brand-50 has-checked:ring-2 has-checked:ring-brand-600/20"
                        >
                          <span className="flex items-center justify-between gap-2">
                            <span className="font-bold text-ink">{p.name}</span>
                            <input
                              type="radio"
                              name="plan"
                              value={p.id}
                              defaultChecked={v.plan === p.id}
                              className="size-5 shrink-0 accent-brand-600"
                            />
                          </span>
                          <span className="text-[18px] font-bold tabular-nums text-ink">
                            {p.price}
                          </span>
                          <span className="text-[14px] text-ink-muted">{p.detail}</span>
                        </label>
                      ))}
                    </div>
                    <FieldError id="plan" error={e.plan} />
                  </fieldset>
                </Row>

                <Row
                  id="guardian"
                  step={4}
                  active={step === 3}
                  dir={dir}
                  title="ข้อมูลผู้สมัคร"
                  note="สรุปหลังวางสายจะส่งเข้า LINE ของคุณ ถ้าเร่งด่วน น้องหลานจะแนะนำให้โทร 1669 แล้วแจ้งคุณและ อสม. (ระบบไม่ได้เรียกรถพยาบาลเอง)"
                >
                  <F id="guardian_name" label="ชื่อของคุณ" error={e.guardian_name}>
                    <input
                      {...fieldAria("guardian_name", e.guardian_name)}
                      name="guardian_name"
                      defaultValue={v.guardian_name}
                      autoComplete="name"
                      className={input}
                    />
                  </F>
                  <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
                    <F id="guardian_phone" label="เบอร์โทรของคุณ" error={e.guardian_phone}>
                      <input
                        {...fieldAria("guardian_phone", e.guardian_phone)}
                        name="guardian_phone"
                        type="tel"
                        inputMode="tel"
                        defaultValue={v.guardian_phone}
                        placeholder="081-234-5678"
                        autoComplete="tel"
                        className={input}
                      />
                    </F>
                    <F id="relation" label="เป็นอะไรกับผู้สูงอายุ" error={e.relation}>
                      <select
                        {...fieldAria("relation", e.relation)}
                        name="relation"
                        defaultValue={v.relation}
                        className={input}
                      >
                        <option value="">— เลือก —</option>
                        {RELATIONS.map((r) => (
                          <option key={r} value={r}>
                            {r}
                          </option>
                        ))}
                      </select>
                    </F>
                  </div>
                </Row>

                <Row
                  id="consent"
                  step={5}
                  active={step === 4}
                  dir={dir}
                  title="การให้ความยินยอม (PDPA)"
                  note="ตาม PDPA ขอแยกเป็นรายข้อ สายแรกน้องหลานจะขอให้ผู้สูงอายุยืนยันด้วยเสียงอีกครั้ง"
                >
                  <div className="divide-y divide-[#ece3df]">
                    {CONSENTS.map((c) => (
                      <Consent
                        key={c.name}
                        name={c.name}
                        defaultChecked={v[c.name]}
                        error={e[c.name]}
                        title={c.title}
                        body={c.body}
                        badge={c.required ? "จำเป็นต่อการให้บริการ" : "ไม่บังคับ"}
                        required={c.required}
                      />
                    ))}
                    <Consent
                      name="osm_explained"
                      defaultChecked={v.osm_explained}
                      error={e.osm_explained}
                      title="อสม. ได้อธิบายบริการให้ผู้สูงอายุฟังตัวต่อตัวแล้ว"
                      badge="จำเป็นถ้าใส่รหัส อสม."
                      required
                    />
                  </div>
                </Row>
              </div>

              {/* back / next; the last step submits. Separate keys: React must not turn the clicked
              "ถัดไป" button into the submit button mid-click (that submitted the form early). */}
              <div className="mt-8 flex items-center justify-between gap-3 border-t border-[#f3ebe8] pt-6">
                {step > 0 ? (
                  <button
                    type="button"
                    onClick={() => go(step - 1)}
                    className="inline-flex min-h-12 items-center gap-1.5 rounded-full px-4 font-semibold text-ink-muted transition hover:bg-[#faf6f4] hover:text-ink"
                  >
                    <ArrowLeft aria-hidden className="size-4" /> ย้อนกลับ
                  </button>
                ) : (
                  <span />
                )}
                {step < LAST ? (
                  <button
                    key="next"
                    type="button"
                    onClick={() => go(step + 1)}
                    className="inline-flex min-h-12 items-center gap-1.5 rounded-full bg-brand-600 px-7 text-[17px] font-bold text-white transition hover:bg-brand-900"
                  >
                    ถัดไป <ArrowRight aria-hidden className="size-4" />
                  </button>
                ) : (
                  <button
                    key="submit"
                    type="submit"
                    disabled={pending}
                    className="inline-flex min-h-12 items-center justify-center rounded-full bg-brand-600 px-8 text-[17px] font-bold text-white shadow-[0_10px_24px_rgba(215,25,32,.25)] transition hover:bg-brand-900 disabled:opacity-60"
                  >
                    {pending ? "กำลังสมัคร…" : "สมัครบริการ"}
                  </button>
                )}
              </div>
              {step === LAST && (
                <p className="m-0 mt-3 text-right text-[14px] text-ink-muted">
                  สมัครแล้วจะได้รหัสสำหรับเชื่อม LINE ทันที
                </p>
              )}
            </div>
            <Disclaimer className="mt-8 md:hidden" />
          </div>
        </div>
      </ViewTransition>
    </form>
  );
}

// ------------------------------------------------------------------ pieces

/** One step: title + note, then its fields. Hidden (not removed) when it is not the current step. */
function Row({
  id,
  step,
  active,
  dir,
  title,
  note,
  children,
}: {
  id: string;
  step: number;
  active: boolean;
  dir: 1 | -1;
  title: string;
  note: string;
  children: ReactNode;
}) {
  return (
    <section
      aria-labelledby={`${id}-title`}
      className={active ? (dir > 0 ? "animate-slide-next" : "animate-slide-back") : "hidden"}
      data-step={step}
    >
      <h2 id={`${id}-title`} className="m-0 text-[28px] font-extrabold leading-snug text-[#3b2420]">
        {title}
      </h2>
      <p className="m-0 mt-1 text-[15px] text-ink-muted">{note}</p>
      <div className="mt-6 space-y-5">{children}</div>
    </section>
  );
}

function F({
  id,
  label,
  hint,
  error,
  optional = false,
  children,
}: {
  id: string;
  label: string;
  hint?: string;
  optional?: boolean;
  error?: string;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-[15px] font-semibold text-ink">
        {label}{" "}
        {optional ? (
          <span className="text-[14px] font-normal text-ink-muted">(ถ้ามี)</span>
        ) : (
          <span className="text-brand-600">*</span>
        )}
      </label>
      {children}
      {hint && (
        <p id={`${id}-hint`} className="m-0 text-[14px] text-ink-muted">
          {hint}
        </p>
      )}
      <FieldError id={id} error={error} />
    </div>
  );
}

function Consent({
  name,
  defaultChecked,
  error,
  title,
  body,
  badge,
  required,
}: {
  name: string;
  defaultChecked: boolean;
  error?: string;
  title: string;
  body?: string;
  badge: string;
  required: boolean;
}) {
  const descId = body ? `${name}-desc` : null;
  const errId = error ? `${name}-error` : null;
  return (
    <div className="py-4 first:pt-0 last:pb-0">
      <label htmlFor={name} className="flex cursor-pointer items-start gap-3">
        <input
          id={name}
          name={name}
          type="checkbox"
          defaultChecked={defaultChecked}
          aria-invalid={error ? true : undefined}
          aria-describedby={[descId, errId].filter(Boolean).join(" ") || undefined}
          className="mt-1 size-5 shrink-0 accent-brand-600"
        />
        <span>
          <span className={`font-semibold ${error ? "text-[#93000a]" : "text-ink"}`}>{title}</span>{" "}
          <span
            className={`ml-1 inline-flex rounded-full px-2 py-0.5 align-middle text-[12px] font-semibold ${required ? "bg-brand-50 text-brand-600" : "bg-slate-100 text-ink-muted"}`}
          >
            {badge}
          </span>
          {body && (
            <span id={descId ?? undefined} className="mt-0.5 block text-[15px] text-ink-muted">
              {body}
            </span>
          )}
        </span>
      </label>
      <div className="pl-8">
        <FieldError id={name} error={error} />
      </div>
    </div>
  );
}

function MedRows({
  initial,
  errors,
}: {
  initial: { name: string; times: string }[];
  errors: RegisterErrors;
}) {
  // Row keys only; values stay uncontrolled and come back via defaultValue after each submit.
  const [rows, setRows] = useState(() =>
    initial.map((m, i) => ({ key: `r${i}`, ...m, errIndex: i as number | null })),
  );
  const [next, setNext] = useState(initial.length);

  return (
    <div className="space-y-4">
      {rows.map((row, i) => {
        const err = row.errIndex !== null ? errors[`med_${row.errIndex}`] : undefined;
        const nameId = `med_name_${row.key}`;
        const timeId = `med_times_${row.key}`;
        return (
          <div key={row.key} className="space-y-1.5">
            <div className="flex items-end gap-2">
              <div className="grid flex-1 grid-cols-1 gap-3 sm:grid-cols-[1fr_180px]">
                <div className="space-y-1.5">
                  <label htmlFor={nameId} className="block text-[15px] font-semibold text-ink">
                    ชื่อยา {rows.length > 1 ? i + 1 : ""}
                  </label>
                  <input
                    id={nameId}
                    name="med_name"
                    defaultValue={row.name}
                    maxLength={60}
                    placeholder="เช่น ยาความดัน"
                    aria-invalid={err ? true : undefined}
                    aria-describedby={err ? `${nameId}-error` : undefined}
                    className={input}
                  />
                </div>
                <div className="space-y-1.5">
                  <label htmlFor={timeId} className="block text-[15px] font-semibold text-ink">
                    เวลากิน
                  </label>
                  <input
                    id={timeId}
                    name="med_times"
                    defaultValue={row.times}
                    placeholder="8.00, 18.00"
                    inputMode="decimal"
                    aria-invalid={err ? true : undefined}
                    aria-describedby={err ? `${nameId}-error` : undefined}
                    className={input}
                  />
                </div>
              </div>
              <button
                type="button"
                onClick={() => setRows((r) => r.filter((x) => x.key !== row.key))}
                aria-label={`ลบยาแถวที่ ${i + 1}`}
                className="flex size-12 shrink-0 items-center justify-center rounded-lg text-ink-muted transition hover:bg-[#fff6f5] hover:text-[#ba1a1a]"
              >
                <X aria-hidden className="size-5" />
              </button>
            </div>
            <FieldError id={nameId} error={err} />
          </div>
        );
      })}
      <FieldError id="meds" error={errors.meds} />
      <p className="m-0 text-[14px] text-ink-muted">ถ้ากินหลายเวลา คั่นด้วยจุลภาค เช่น 8.00, 18.00</p>
      {rows.length < MAX_MEDICATIONS && (
        <button
          type="button"
          onClick={() => {
            setRows((r) => [...r, { key: `r${next}`, name: "", times: "", errIndex: null }]);
            setNext((n) => n + 1);
          }}
          className="-ml-2 inline-flex min-h-11 items-center gap-1.5 rounded-lg px-2 text-[15px] font-semibold text-brand-600 transition hover:bg-brand-50"
        >
          <Plus aria-hidden className="size-5" /> เพิ่มยาอีกรายการ
        </button>
      )}
    </div>
  );
}

function Success({ result, lineOaUrl }: { result: RegisterResult; lineOaUrl: string | null }) {
  return (
    <div className="mx-auto my-10 w-[calc(100%-2rem)] max-w-xl rounded-xl border border-[#ece3df] bg-white p-6 sm:p-10">
      <Mascot pose="happy" className="h-28 w-auto" />
      <h1 className="m-0 mt-4 text-[28px] font-bold leading-snug text-ink">
        สมัครให้ {result.elder_name} เรียบร้อยแล้ว
      </h1>
      <p className="m-0 mt-2 text-ink-muted">เหลืออีกขั้นเดียว เชื่อม LINE เพื่อรับสรุปหลังวางสาย</p>
      <div className="mt-6 rounded-lg bg-[#fff6f2] px-5 py-5">
        <p className="m-0 text-[15px] text-ink-muted">รหัสเชื่อม LINE</p>
        <p
          data-testid="link-code"
          className="m-0 mt-1 font-mono text-4xl font-bold tracking-[0.12em] text-brand-900 sm:text-5xl"
        >
          {result.link_code}
        </p>
        <p className="m-0 mt-1 text-[15px] text-ink-muted">
          ใช้ได้ครั้งเดียว ภายใน {formatThaiDate(result.expires_at)}
        </p>
      </div>
      <ol className="m-0 mt-6 space-y-2 p-0">
        {[
          "เพิ่มเพื่อน LINE OA หลานโทรหา",
          `พิมพ์รหัส ${result.link_code} ในแชต`,
          "หลังเชื่อมแล้ว คุณจะได้รับสรุปทุกครั้งที่ระบบโทรหา",
        ].map((t) => (
          <li key={t} className="flex list-none gap-2">
            <CheckIcon aria-hidden className="mt-1 size-4 shrink-0 text-console-green" /> {t}
          </li>
        ))}
      </ol>
      {lineOaUrl && (
        <a
          href={lineOaUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-6 inline-flex min-h-[52px] items-center justify-center rounded-lg bg-[#06c755] px-8 text-[17px] font-bold text-white hover:bg-[#05b34c]"
        >
          เพิ่มเพื่อน LINE
        </a>
      )}
      <p className="m-0 mt-6 border-t border-[#ece3df] pt-4 text-[15px] text-ink-muted">
        สายแรก น้องหลานจะขอให้ผู้สูงอายุยืนยันความยินยอมด้วยเสียงก่อนเริ่มพูดคุย
      </p>
    </div>
  );
}

/** §7.5 line; this page has no site footer, so it sits at the foot of the panels. */
function Disclaimer({ className = "" }: { className?: string }) {
  return (
    <p className={`m-0 text-[13px] leading-relaxed text-[#7a5a52] ${className}`}>
      ไม่ใช่สายด่วน ไม่ใช่ระบบเฝ้าระวัง 24 ชั่วโมง และไม่ใช่การวินิจฉัยโรค · เหตุฉุกเฉินโทร{" "}
      <a href="tel:1669" className="font-bold text-brand-600">
        1669
      </a>{" "}
      ·{" "}
      <Link href="/privacy" className="underline underline-offset-2 hover:text-brand-600">
        นโยบายความเป็นส่วนตัว (ร่าง)
      </Link>
    </p>
  );
}
