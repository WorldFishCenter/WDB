"use client";

import { useEffect, useState } from "react";
import { Header, type Health } from "@/components/Header";
import { ChatProvider } from "@/components/chat/ChatProvider";
import { Sidebar } from "@/components/chat/Sidebar";
import c from "@/components/chat/chat.module.scss";

/** The one conversation window: the side list stays while the person moves between conversations. */
export default function ChatLayout({ children }: { children: React.ReactNode }) {
  const [health, setHealth] = useState<Health | null>(null);

  useEffect(() => {
    fetch("/api/health")
      .then((r) => r.json())
      .then(setHealth)
      .catch(() => setHealth({ ok: false, target: "unknown" }));
  }, []);

  return (
    <ChatProvider>
      <Header health={health} />
      <div className={c.window}>
        <Sidebar />
        <main className={c.main}>{children}</main>
      </div>
    </ChatProvider>
  );
}
