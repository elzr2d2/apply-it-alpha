// Shared prop contracts + board constants. Components and pages both import from here so the
// fanned-out files agree on interfaces without threading types through props by hand.
import type { ReactNode } from "react";
import type { BoardJob, Claim, DiffResult, ReviewPayload, Revision, ArtifactKind } from "./types";

export const BOARD_COLUMNS = [
  "Found", "To Review", "Tailoring", "Ready to Submit", "Applied",
  "Follow-up", "Interview", "Offer", "Rejected", "Skipped",
] as const;
export type BoardColumn = (typeof BOARD_COLUMNS)[number];

// A drop onto a column issues the closest canonical status change (ADR-0006 §5).
export const COLUMN_STATUS: Record<string, string> = {
  Found: "found", "To Review": "found", Tailoring: "to_apply",
  "Ready to Submit": "to_apply", Applied: "applied", "Follow-up": "waiting",
  Interview: "interview", Offer: "offer", Rejected: "rejected", Skipped: "skipped",
};

// Columns that are sub-states resolved from doc-readiness, not free drag targets.
export const DERIVED_COLUMNS = new Set(["To Review", "Ready to Submit"]);

export interface KanbanBoardProps {
  jobs: BoardJob[];
  onOpen: (id: string) => void;
  onMove: (id: string, column: string) => void;
  onRun?: (id: string) => void;
  /** Job id with an optimistic move awaiting server confirmation (drives the Card's syncing cue). */
  syncingId?: string | null;
}
export interface CardProps {
  job: BoardJob;
  onOpen: (id: string) => void;
  onMove?: (id: string, column: string) => void;
  onRun?: (id: string) => void;
  /** True while this card's column move is optimistic and the server call hasn't resolved yet. */
  syncing?: boolean;
}
export interface DiffViewProps {
  diff: DiffResult;
}
export interface EvidencePanelProps {
  claims: Claim[];
}
export interface ChatDockProps {
  jobId: string;
  kind?: ArtifactKind;
  onRevision?: () => void;
}
export interface FinalActionsProps {
  job: ReviewPayload;
  onChanged: () => void;
}
export interface RevisionsPanelProps {
  jobId: string;
  revisions: Revision[];
  /** Called after a successful apply so the parent can re-read the review/diff/revisions state. */
  onApplied: () => void;
}
export interface BoardPageProps {
  onOpen: (id: string) => void;
}
export interface ReviewPageProps {
  jobId: string;
  onBack: () => void;
}
export interface IntakePageProps {
  onOpen: (id: string) => void;
}
export interface ConfirmModalProps {
  open: boolean;
  title: string;
  body?: ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  /** Style the confirm button as btn-danger instead of btn-primary. */
  danger?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}
