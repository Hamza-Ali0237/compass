import type { Metadata, Viewport } from "next";
import "./globals.css";
import { clashDisplay, jetbrainsMono, switzer } from "./fonts";
import { cn } from "@/lib/cn";

export const metadata: Metadata = {
  title: "Compass · Grounded document Q&A",
  description:
    "Ask questions of your documents and get answers grounded in the source, with citations. A struoware demo.",
};

export const viewport: Viewport = {
  themeColor: "#0c1023",
  colorScheme: "dark",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={cn(clashDisplay.variable, switzer.variable, jetbrainsMono.variable)}
    >
      <body className="flex min-h-dvh flex-col bg-bg font-sans text-text antialiased">
        {children}
      </body>
    </html>
  );
}
