// Frame of the family pages (/family, /family/daily): the site header on phones, the family
// menu (FamilyNav) once signed in, the page and the footer. Without a menu it is the plain site
// frame (sign-in via LIFF).
import { cookies } from "next/headers";
import type { ReactNode } from "react";

import { SiteFooter, SiteHeader } from "@/components/SiteChrome";
import { LangToggle } from "@/components/i18n/LangToggle";

import { FamilyNav } from "./FamilyNav";

export async function FamilyShell({
  nav,
  elderId,
  children,
}: {
  nav: boolean;
  elderId?: string;
  children: ReactNode;
}) {
  const lang = (await cookies()).get("lang")?.value === "en" ? "en" : "th";
  return (
    <>
      <div className={nav ? "lg:hidden" : undefined}>
        <SiteHeader />
      </div>
      {nav && <FamilyNav elderId={elderId} langToggle={<LangToggle lang={lang} inline />} />}
      <div className={`flex flex-1 flex-col ${nav ? "lg:ml-64" : ""}`}>
        {children}
        <SiteFooter />
      </div>
    </>
  );
}
