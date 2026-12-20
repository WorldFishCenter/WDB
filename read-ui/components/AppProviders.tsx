"use client";

import { ChatProvider } from "./chat/ChatProvider";
import { AddQueueProvider } from "./items/AddQueueProvider";

/**
 * Root-level client state that outlives page navigation: in-flight conversations and add queues.
 */
export function AppProviders({ children }: { children: React.ReactNode }) {
  return (
    <ChatProvider>
      <AddQueueProvider>{children}</AddQueueProvider>
    </ChatProvider>
  );
}
