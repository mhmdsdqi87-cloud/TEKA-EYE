import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { Toaster } from "sonner";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "TEKA EYE — The Eye of Teka",
  description:
    "Offline-first local network computer management. Dashboard, system monitor, process manager, file manager and secure device pairing — no internet required.",
  keywords: [
    "TEKA EYE",
    "remote desktop",
    "local network",
    "offline first",
    "system monitor",
    "device pairing",
  ],
  authors: [{ name: "TEKA" }],
  icons: {
    icon: "/logo.svg",
  },
  manifest: "/manifest.webmanifest",
};

export const viewport: Viewport = {
  themeColor: "#080808",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body
        className={`${geistSans.variable} ${geistMono.variable} antialiased bg-background text-foreground`}
      >
        {children}
        <Toaster
          theme="dark"
          position="bottom-right"
          toastOptions={{
            style: {
              background: "#131313",
              border: "1px solid #2a2a2a",
              color: "#f3f3f3",
            },
          }}
        />
      </body>
    </html>
  );
}
