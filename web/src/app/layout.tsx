import type { Metadata, Viewport } from "next";
import "@fontsource-variable/inter";
import "@fontsource-variable/jetbrains-mono";
import "@fontsource/ibm-plex-sans-arabic/400.css";
import "@fontsource/ibm-plex-sans-arabic/500.css";
import "@fontsource/ibm-plex-sans-arabic/600.css";
import "@fontsource/ibm-plex-sans-arabic/700.css";
import "./globals.css";
import { LangProvider } from "@/lib/i18n";
import { Header } from "@/components/Header";
import { Footer } from "@/components/Footer";
import { Analytics } from "@vercel/analytics/next";

const title = "ShieldLab — radiation shielding design & verification";
const description =
  "Check any wall of an X-ray, CT, nuclear medicine or radiotherapy room against NCRP and IAEA design goals. Free, bilingual (EN / العربية), runs in your browser.";

export const metadata: Metadata = {
  // Vercel exposes the production hostname at build time; link previews need an absolute URL.
  metadataBase: new URL(
    process.env.NEXT_PUBLIC_SITE_URL || "https://shieldlab-app.vercel.app",
  ),
  title,
  description,
  openGraph: { title, description, type: "website", siteName: "ShieldLab", images: [{ url: "/og.png", width: 1200, height: 630 }] },
  twitter: { card: "summary_large_image", title, description, images: ["/og.png"] },
  icons: { icon: "/favicon.svg" },
};

export const viewport: Viewport = { themeColor: "#0a1b2b" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" dir="ltr">
      <body className="min-h-screen flex flex-col">
        <LangProvider>
          <Header />
          <main className="flex-1">{children}</main>
          <Footer />
        </LangProvider>
        <Analytics />
      </body>
    </html>
  );
}
