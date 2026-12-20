import type { Metadata } from "next";
import { ClerkProvider } from "@clerk/nextjs";
import { auth } from "@clerk/nextjs/server";
import { Inter } from "next/font/google";
import "@/styles/globals.scss";
import { AppProviders } from "@/components/AppProviders";
import { THEME_SCRIPT } from "@/lib/theme";

// One voice, Inter, for reading and working alike; variable, so in-between weights (650) render as
// set, with its italic for quotes. Exposed as the CSS var the tokens reference.
const sans = Inter({
  style: ["normal", "italic"],
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

const description =
  "Ask WorldFish's shared knowledge base a question. Answers come only from WorldFish's own documents, datasets and knowledge graph, and every part shows its source.";

// The icons and the link-preview image are the files beside this one (favicon.ico, icon.svg,
// apple-icon.png, opengraph-image.png), drawn from the artwork in brand/ (DESIGN.md, Brand).
export const metadata: Metadata = {
  metadataBase: new URL("https://wdb.worldfish.digital"),
  title: "WorldFish Digital Brain",
  description,
  openGraph: { title: "WorldFish Digital Brain", description, siteName: "WorldFish Digital Brain" },
};

// Every page needs a signed-in user; signed-out visitors go to Clerk's hosted sign-in page.
// The API routes and the Python services check the session again on every request.
export default async function RootLayout({ children }: { children: React.ReactNode }) {
  await auth.protect();
  return (
    // The head script sets data-theme before first paint; React keeps the DOM's value.
    <html lang="en" className={sans.variable} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>
        <ClerkProvider telemetry={false}>
          <AppProviders>{children}</AppProviders>
        </ClerkProvider>
      </body>
    </html>
  );
}
