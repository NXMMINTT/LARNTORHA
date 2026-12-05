import type { Metadata } from "next";

import { Notice } from "@/components/Notice";
import { SiteFooter, SiteHeader } from "@/components/SiteChrome";

export const metadata: Metadata = { title: "นโยบายความเป็นส่วนตัว (ร่าง)" };

export default function PrivacyPage() {
  return (
    <div className="theme-public flex flex-1 flex-col">
      <SiteHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 space-y-6 px-4 py-10 leading-relaxed">
        <h1 className="text-3xl font-bold text-brand-900">นโยบายความเป็นส่วนตัว</h1>
        <Notice variant="warn" title="ร่าง — อยู่ระหว่างการตรวจโดยที่ปรึกษา PDPA">
          เนื้อหานี้ยังไม่ใช่ฉบับสมบูรณ์และอาจเปลี่ยนแปลง
        </Notice>

        <section className="space-y-2">
          <h2 className="text-xl font-semibold">ข้อมูลที่เก็บ</h2>
          <ul className="list-disc space-y-1 pl-6">
            <li>ข้อมูลผู้สมัคร (ลูกหลาน): ชื่อ เบอร์โทร ความสัมพันธ์ และบัญชี LINE ที่เชื่อมไว้</li>
            <li>ข้อมูลผู้สูงอายุ: ชื่อเรียก อายุ เบอร์โทร เวลาโทร และตารางยา</li>
            <li>ผลสรุปของแต่ละสาย เช่น สรุปเรื่องที่คุย ระดับความเสี่ยง และการกินยา</li>
            <li>
              ข้อความบทสนทนาฉบับเต็ม <strong>เก็บทุกสาย นาน 30 วันแล้วลบอัตโนมัติ</strong>{" "}
              เฉพาะเมื่อยินยอมข้อ (1) เพื่อให้ อสม. ที่ดูแลอ่านย้อนหลังประกอบการติดตาม
              ทุกครั้งที่เปิดอ่านจะถูกบันทึก ลูกหลานไม่เห็นบทสนทนาฉบับเต็ม
            </li>
            <li>
              ความจำข้ามวัน (เรื่องที่เคยคุย เช่น ปลูกผัก เลี้ยงสัตว์){" "}
              <strong>เก็บไม่เกิน 30 วัน</strong> เพื่อให้น้องหลานถามต่อจากเรื่องเดิมได้
              เฉพาะเมื่อยินยอมข้อ (1)
            </li>
          </ul>
        </section>

        <section className="space-y-2">
          <h2 className="text-xl font-semibold">ความยินยอม 4 ข้อ (แยกกัน)</h2>
          <ol className="list-decimal space-y-1 pl-6">
            <li>บันทึกและประมวลผลบทสนทนา (จำเป็นต่อการให้บริการ)</li>
            <li>ส่งสรุปการโทรให้ลูกหลานทาง LINE (จำเป็นต่อการให้บริการ)</li>
            <li>แบ่งปันสรุปและระดับความเสี่ยงกับ อสม. ในพื้นที่ (ไม่บังคับ)</li>
            <li>คัดกรองภาวะอารมณ์ด้วยคำถาม 2 ข้อ (ไม่บังคับ) ผลจะแจ้งเฉพาะ อสม. ไม่แสดงให้ลูกหลานเห็น</li>
          </ol>
          <p>ผู้สูงอายุจะได้รับการขอให้ยืนยันความยินยอมด้วยเสียงในสายแรก และบอกให้หยุดได้ทุกเมื่อ</p>
        </section>

        <section className="space-y-2">
          <h2 className="text-xl font-semibold">บริการที่รับข้อมูลระหว่างให้บริการ</h2>
          <ul className="list-disc space-y-1 pl-6">
            <li>
              <strong>Amazon Transcribe</strong> — แปลงเสียงพูดของผู้สูงอายุระหว่างสายเป็นข้อความ
              เพื่อให้ AI เข้าใจและตอบสนอง (AWS, สิงคโปร์)
            </li>
            <li>
              <strong>Amazon Bedrock</strong> — ประมวลผลบทสนทนาและสร้างสรุปสาย
              โดยไม่ส่งเบอร์โทร ชื่อลูกหลาน หรือข้อมูล อสม. ไปด้วย (AWS, สิงคโปร์)
            </li>
            <li>
              <strong>Amazon Bedrock AgentCore Memory</strong> — เก็บความจำข้ามวัน ไม่เกิน 30 วัน
              เฉพาะเมื่อยินยอมข้อ (1) (AWS, สิงคโปร์)
            </li>
            <li>
              <strong>ElevenLabs</strong> — แปลงข้อความของน้องหลานเป็นเสียงพูดระหว่างสาย
              ข้อความที่ส่งไปคือคำพูดของ AI เท่านั้น ไม่มีเสียงหรือข้อมูลส่วนตัวของผู้สูงอายุ
              (บริษัทเอกชน, สหรัฐอเมริกา)
            </li>
            <li>
              <strong>การส่งต่อ รพ.สต.</strong> — เมื่อมีการ์ดแดงและไม่มีผู้กดรับทราบภายใน 5 นาที
              ระบบจะแสดงในหน้า Dashboard ของ อสม. เพื่อส่งต่อตามขั้นตอนของพื้นที่
            </li>
          </ul>
        </section>

        <section className="space-y-2">
          <h2 className="text-xl font-semibold">ข้อจำกัดของบริการ</h2>
          <p>
            บริการนี้ไม่ใช่สายด่วน ไม่ใช่ระบบเฝ้าระวัง 24 ชั่วโมง และไม่ใช่การวินิจฉัยโรค
            หากเกิดเหตุฉุกเฉินโปรดโทร 1669
          </p>
        </section>
      </main>
      <SiteFooter />
    </div>
  );
}
