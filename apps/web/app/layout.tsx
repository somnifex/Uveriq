import type { Metadata } from "next";
import type { ReactNode } from "react";

import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "Uveriq",
    template: "%s | Uveriq",
  },
  description:
    "Agentic knowledge retrieval with hybrid search, GraphRAG, verifiable citations, and source traceability.",
  applicationName: "Uveriq",
};

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
