"use client";

import { useMemo, useSyncExternalStore } from "react";
import {
  addLinkBatch,
  clearDoneAddEntries,
  deriveAddQueue,
  dismissLastCreated,
  getAddSnapshot,
  pickAddFiles,
  removeAddEntry,
  sendAddBatch,
  setAddKind,
  setAddLinks,
  setAddShare,
  setAddText,
  submitAddText,
  submitCurrentAdd,
  subscribeAdd,
  type AddChoice,
  type AddEntry,
} from "@/lib/addStore";
import {
  activeChatCount,
  getHeaderStatusSnapshot,
  subscribeHeaderStatus,
  type HeaderStatusState,
} from "@/lib/appRuntime";
import {
  activeChatTarget,
  dismissReady,
  editConversationFields,
  getChatSnapshot,
  loadConversation,
  NEW,
  removeConversation,
  sendMessage,
  setChatDrawer,
  setConversationTurn,
  stopMessage,
  subscribeChat,
  type Pending,
  type ReadyNotice,
} from "@/lib/chatStore";
import { getTasksSnapshot, subscribeTasks, type BackgroundTask } from "@/lib/tasksStore";

export { NEW, type AddChoice, type AddEntry, type BackgroundTask, type Pending, type ReadyNotice };

export function useChat() {
  const snap = useSyncExternalStore(subscribeChat, getChatSnapshot, getChatSnapshot);
  const activeCount = useMemo(() => activeChatCount(snap), [snap]);
  const activeTarget = useMemo(() => activeChatTarget(snap.pending), [snap.pending]);
  return useMemo(
    () => ({
      list: snap.list,
      listError: snap.listError,
      cache: snap.cache,
      pending: snap.pending,
      restored: snap.restored,
      ready: snap.ready,
      activeCount,
      activeTarget,
      announce: snap.announce,
      drawer: snap.drawer,
      setDrawer: setChatDrawer,
      dismissReady,
      load: loadConversation,
      send: sendMessage,
      stop: stopMessage,
      remove: removeConversation,
      edit: editConversationFields,
      setTurn: setConversationTurn,
    }),
    [snap, activeCount, activeTarget],
  );
}

export function useAddQueue() {
  const snap = useSyncExternalStore(subscribeAdd, getAddSnapshot, getAddSnapshot);
  const derived = useMemo(() => deriveAddQueue(snap), [snap]);
  return useMemo(
    () => ({
      kind: snap.kind,
      setKind: setAddKind,
      links: snap.links,
      setLinks: setAddLinks,
      text: snap.text,
      setText: setAddText,
      entries: snap.entries,
      leftOut: snap.leftOut,
      share: snap.share,
      setShare: setAddShare,
      running: derived.running,
      submitting: snap.submitting,
      submitError: snap.submitError,
      activeCount: derived.activeCount,
      waiting: derived.waiting,
      room: derived.room,
      ready: derived.ready,
      submitLabel: derived.submitLabel,
      completedAt: snap.completedAt,
      lastCreated: snap.lastCreated,
      dismissLastCreated,
      pick: pickAddFiles,
      send: sendAddBatch,
      addLinks: addLinkBatch,
      addText: submitAddText,
      submitCurrent: submitCurrentAdd,
      removeEntry: removeAddEntry,
      clearDone: clearDoneAddEntries,
    }),
    [snap, derived],
  );
}

export function useHeaderStatus(): HeaderStatusState {
  return useSyncExternalStore(subscribeHeaderStatus, getHeaderStatusSnapshot, getHeaderStatusSnapshot);
}

export function useTasks(): Record<string, BackgroundTask> {
  return useSyncExternalStore(subscribeTasks, getTasksSnapshot, getTasksSnapshot);
}
