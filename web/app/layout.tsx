import type { Metadata, Viewport } from "next";
import { Be_Vietnam_Pro, JetBrains_Mono } from "next/font/google";
import type { ReactNode } from "react";
import { ChatRoot } from "@/components/chat/ChatRoot";
import { Masthead } from "@/components/Masthead";
import { ServiceWorker } from "@/components/ServiceWorker";
import { SessionProvider } from "@/components/SessionProvider";
import { ThemeProvider } from "@/components/ThemeProvider";
import { fetchSession, fetchWeather } from "@/lib/server-api";
import "./globals.css";

const beVietnam = Be_Vietnam_Pro({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700", "800"],
  variable: "--font-be-vietnam",
  display: "swap",
});

const jetbrains = JetBrains_Mono({ subsets: ["latin"], weight: ["400", "700"], variable: "--font-jetbrains", display: "swap" });

export const metadata: Metadata = {
  title: { default: "Dev Vault", template: "%s · Dev Vault" },
  description: "Bản tin công nghệ và kho đồ chơi dev cá nhân",
  applicationName: "Dev Vault",
  appleWebApp: { capable: true, title: "Dev Vault", statusBarStyle: "default" },
  icons: { icon: "/icons/icon-192.png", apple: "/icons/apple-touch-icon.png" },
  robots: { index: false, follow: false },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#111214" },
  ],
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export const dynamic = "force-dynamic";

export default async function RootLayout({ children }: { children: ReactNode }) {
  const [weather, session] = await Promise.all([fetchWeather(), fetchSession()]);
  return (
    <html lang="vi" className={`${beVietnam.variable} ${jetbrains.variable}`} suppressHydrationWarning>
      <body>
        <div className="status-bar-fill" aria-hidden="true" />
        <ThemeProvider>
          <SessionProvider authenticated={session?.authenticated ?? false}>
            <div className="app-shell">
              <Masthead weather={weather} />
              <main className="container page">{children}</main>
            </div>
            <ChatRoot />
          </SessionProvider>
        </ThemeProvider>
        <ServiceWorker />
      </body>
    </html>
  );
}
