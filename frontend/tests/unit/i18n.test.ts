import { describe, expect, it } from "vitest";

import { piecesOf, translate } from "@/components/i18n/AutoTranslate";

const dict = { รับสาย: "Answer", โทรหา: "Call", ยายสมศรี: "Grandma Somsri", ยา: "Medicine" };
const pieces = piecesOf(dict);

describe("translate", () => {
  it("uses the exact entry and keeps surrounding spaces", () => {
    expect(translate("  รับสาย ", dict, pieces)).toBe("  Answer ");
  });
  it("puts known pieces together when they cover all the Thai", () => {
    expect(translate("โทรหา ยายสมศรี", dict, pieces)).toBe("Call Grandma Somsri");
  });
  it("leaves a sentence alone unless it translates completely (AI text stays Thai)", () => {
    expect(translate("วันนี้ยายกินยาแล้วครับ", dict, pieces)).toBeNull();
  });
  it("shows the Gregorian year in English (2569 becomes 2026)", () => {
    expect(translate("รับสาย 5 2569", dict, pieces)).toBe("Answer 5 2026");
    expect(translate("รับสาย 12569", dict, pieces)).toBe("Answer 12569");
  });
  it("ignores text without Thai", () => {
    expect(translate("LarnTorHa 1669", dict, pieces)).toBeNull();
  });
});
