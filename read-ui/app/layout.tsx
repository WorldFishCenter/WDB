import type { Metadata } from "next";
import { ClerkProvider } from "@clerk/nextjs";
import { auth } from "@clerk/nextjs/server";
import { Public_Sans, Source_Serif_4 } from "next/font/google";
import "@/styles/globals.scss";

// The two voices of the annotated paper: Source Serif 4 reads (questions, answers, quotes),
// Public Sans works (shell, labels, data, controls). Both load as variable fonts so in-between
// weights (650) render as set. Exposed as the CSS vars the tokens reference.
const sans = Public_Sans({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

const serif = Source_Serif_4({
  style: ["normal", "italic"],
  subsets: ["latin"],
  variable: "--font-serif",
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
    <html lang="en" className={`${sans.variable} ${serif.variable}`}>
      <body>
        <ClerkProvider telemetry={false}>{children}</ClerkProvider>
      </body>
    </html>
  );
}
