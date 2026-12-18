"use client";

import { Header } from "@/components/Header";
import { ChatProvider } from "@/components/chat/ChatProvider";
import { Sidebar } from "@/components/chat/Sidebar";
import c from "@/components/chat/chat.module.scss";

/** The one conversation window: the side list stays while the person moves between conversations. */
export default function ChatLayout({ children }: { children: React.ReactNode }) {
  return (
    <ChatProvider>
      <Header />
      <div className={c.window}>
        <Sidebar />
        <main className={c.main}>{children}</main>
      </div>
    </ChatProvider>
  );
}
