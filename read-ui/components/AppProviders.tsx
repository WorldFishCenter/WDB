"use client";

import { ChatProvider } from "./chat/ChatProvider";
import { HeaderStatusProvider } from "./HeaderStatusProvider";
import { AddQueueProvider } from "./items/AddQueueProvider";

/**
 * Root-level client state that outlives page navigation: conversations, add queues, health, and admin counts.
 */
export function AppProviders({ children }: { children: React.ReactNode }) {
  return (
    <HeaderStatusProvider>
      <ChatProvider>
        <AddQueueProvider>{children}</AddQueueProvider>
      </ChatProvider>
    </HeaderStatusProvider>
  );
}
