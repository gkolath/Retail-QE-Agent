import { useSyncExternalStore } from "react";

const listeners = new Set<() => void>();
const notify = () => listeners.forEach((l) => l());
window.addEventListener("popstate", notify);

export function go(to: string) {
  history.pushState(null, "", to);
  window.scrollTo(0, 0);
  notify();
}

export const useRoute = () =>
  useSyncExternalStore((l) => (listeners.add(l), () => listeners.delete(l)), () => location.pathname + location.search);
