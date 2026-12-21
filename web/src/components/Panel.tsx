import { useEffect, useRef, type ReactNode } from "react";

/** A side panel. The native dialog handles Escape, focus and the backdrop. */
export function Panel({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) { if (d.showModal) d.showModal(); else d.setAttribute("open", ""); }
  }, []);
  return (
    <dialog ref={ref} className="panel" aria-label={title} onClose={onClose}
      onClick={(e) => { if (e.target === ref.current) onClose(); }}>
      <div className="panelbody">
        <header><h2>{title}</h2><button className="quiet small" onClick={onClose}>Close</button></header>
        {children}
      </div>
    </dialog>
  );
}
