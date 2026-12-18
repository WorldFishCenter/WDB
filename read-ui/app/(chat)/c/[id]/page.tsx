import { Thread } from "@/components/chat/Thread";

/** One of the person's conversations; the server shows it to its owner only. */
export default async function ConversationPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <Thread id={id} />;
}
