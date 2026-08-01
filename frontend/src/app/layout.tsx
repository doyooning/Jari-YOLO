import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "자리YOLO",
  description: "YOLO 분석 영상 기반 카페 테이블 이용 상태 서비스",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="ko">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
