// Reusable in-app confirm dialog. Replaces the native browser confirm() call sites so gated
// actions (mark submitted, master-CV overwrite) get an accessible, testable, keyboard-trapped
// modal instead — with IDENTICAL gating semantics: the caller's onConfirm only fires when the
// human presses the confirm button.
import { useEffect, useRef } from "react";
import type { ConfirmModalProps } from "../contracts";

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function ConfirmModal({
  open,
  title,
  body,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  danger = false,
  onConfirm,
  onCancel,
}: ConfirmModalProps) {
  const panelRef = useRef<HTMLDivElement | null>(null);
  const cancelRef = useRef<HTMLButtonElement | null>(null);
  const previouslyFocused = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!open) return;
    previouslyFocused.current = document.activeElement as HTMLElement | null;
    // Lock body scroll while the modal is open — the scrim covers the viewport, so the page
    // behind it shouldn't scroll underneath.
    document.body.style.overflow = "hidden";
    // Default focus lands on Cancel, not Confirm: this dialog only ever gates actions that
    // touch human-attested status or the protected master CV, so an accidental stray Enter
    // keypress must never confirm.
    cancelRef.current?.focus();

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onCancel();
        return;
      }
      if (e.key === "Tab") {
        const panel = panelRef.current;
        if (!panel) return;
        const focusable = Array.from(panel.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR));
        if (focusable.length === 0) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = "";
      previouslyFocused.current?.focus();
    };
  }, [open, onCancel]);

  if (!open) return null;

  return (
    <div
      className="modal-scrim"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onCancel();
      }}
    >
      <div
        className="modal-panel"
        role="dialog"
        aria-modal="true"
        aria-labelledby="confirm-modal-title"
        aria-describedby={body ? "confirm-modal-body" : undefined}
        ref={panelRef}
      >
        <h2 id="confirm-modal-title" className="modal-title">{title}</h2>
        {body && <div id="confirm-modal-body" className="modal-body">{body}</div>}
        <div className="row-actions modal-actions">
          <button type="button" className="btn" onClick={onCancel} ref={cancelRef}>
            {cancelLabel}
          </button>
          <button type="button" className={danger ? "btn btn-danger" : "btn btn-primary"} onClick={onConfirm}>
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
