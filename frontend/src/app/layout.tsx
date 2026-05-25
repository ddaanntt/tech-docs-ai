import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Tech-Docs-AI - 技术文档智能问答",
  description: "基于 MiMo 大模型的技术文档智能问答系统",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN">
      <body className="bg-gray-50 text-gray-900 antialiased">
        <main className="min-h-screen">{children}</main>
      </body>
    </html>
  );
}
