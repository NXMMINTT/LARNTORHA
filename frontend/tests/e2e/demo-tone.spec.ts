import { expect, test } from "@playwright/test";

test("/demo plays the tone-enabled AI greeting but keeps the emergency reply plain", async ({
  page,
}) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator.mediaDevices, "getUserMedia", {
      value: async () => {
        throw new DOMException("local fixture", "NotAllowedError");
      },
    });
    Object.defineProperty(window, "webkitSpeechRecognition", { value: undefined });
    Object.defineProperty(window, "SpeechRecognition", { value: undefined });
    const play = HTMLMediaElement.prototype.play;
    HTMLMediaElement.prototype.play = function () {
      this.addEventListener(
        "playing",
        () => {
          document.documentElement.dataset.played = "yes";
        },
        { once: true },
      );
      return play.call(this);
    };
  });
  const requests: { path: string; text: string; opening?: boolean; voice_grant?: string }[] = [];
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (request.method() === "POST" && path.endsWith("/tts")) {
      requests.push({ ...request.postDataJSON(), path });
    }
  });
  await page.goto("/login");
  await page.locator('[name="phone"]').fill("081-234-5678");
  await page.locator('[name="password"]').fill("demo-password");
  await page.getByRole("button", { name: /^เข้าสู่ระบบ$/ }).click();
  await page.waitForURL("**/dashboard");
  await page.goto("/demo");
  await page.getByRole("radio", { name: "พูดเองด้วยเสียง" }).click();
  await page.getByRole("button", { name: "เริ่มสาย", exact: true }).click();
  await page.getByRole("button", { name: "รับสาย", exact: true }).click();
  await expect(page.locator("html")).toHaveAttribute("data-played", "yes");
  expect(requests[0]).toMatchObject({
    path: "/demo/tts",
    opening: true,
    text: expect.stringContaining("ผู้ช่วย AI"),
  });
  expect(requests[0].text).not.toContain("[");
  const input = page.locator("#demo-line");
  await expect(input).toBeEnabled();
  const redSpeech = page.waitForResponse(
    (response) =>
      response.url().endsWith("/call/tts") &&
      response.request().postDataJSON()?.text?.includes("1669"),
  );
  await input.fill("วันนี้ผมเจ็บหน้าอกมากครับ");
  await page.getByRole("button", { name: "ส่ง", exact: true }).click();
  expect((await redSpeech).ok()).toBe(true);
  const urgent = requests.filter((request) => request.text.includes("1669"));
  expect(urgent).toHaveLength(1);
  expect(urgent[0].path).toBe("/call/tts");
  expect(urgent[0].voice_grant).toBeUndefined();
});
