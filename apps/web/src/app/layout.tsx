import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Trợ lý tài liệu AI | Nền tảng phát triển",
  description: "Bảng kiểm tra nền tảng stage 1. Chưa triển khai hỏi đáp tài liệu."
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="vi"><body>{children}</body></html>;
}
