import type { Metadata } from "next";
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

export const metadata: Metadata = {
  title: "WorldFish Digital Brain",
  description:
    "Ask WorldFish's shared knowledge base a question. Answers come only from WorldFish's own documents, datasets and knowledge graph, and every part shows its source.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${serif.variable}`}>
      <body>{children}</body>
    </html>
  );
}
