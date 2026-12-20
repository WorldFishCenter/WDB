"use client";

import { Header } from "@/components/Header";
import { Sidebar } from "@/components/chat/Sidebar";
import c from "@/components/chat/chat.module.scss";

/** The one conversation window: the side list stays while the person moves between conversations. */
export default function ChatLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <Header />
      <div className={c.window}>
        <Sidebar />
        <main className={c.main}>{children}</main>
      </div>
    </>
  );
}
