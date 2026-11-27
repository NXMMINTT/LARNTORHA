import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "น้องหลานโทรมา",
  robots: { index: false, follow: false },
};

export default function CallLayout({ children }: { children: React.ReactNode }) {
  return <div className="theme-public flex min-h-svh flex-col bg-[#FFF1EA]">{children}</div>;
}
