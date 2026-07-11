import { useState } from "react";
import {
  DndContext, DragEndEvent, DragOverEvent, DragStartEvent,
  PointerSensor, useSensor, useSensors, useDraggable, useDroppable,
} from "@dnd-kit/core";
import type { BoardJob } from "../types";
import { BOARD_COLUMNS, DERIVED_COLUMNS, type KanbanBoardProps } from "../contracts";
import { Card } from "./Card";

function DraggableCard(
  { job, onOpen, onMove, onRun, syncing }: {
    job: BoardJob; onOpen: (id: string) => void; onMove: (id: string, column: string) => void;
    onRun?: (id: string) => void; syncing: boolean;
  },
) {
  // Only `listeners` (pointer drag) go on the wrapper — NOT `attributes`. dnd-kit's `attributes`
  // add role="button"/tabIndex=0 to this wrapper, which would nest a second focusable node inside
  // Card's own role="button" (screen readers announce "button, button"; Tab dead-stops). The
  // keyboard path to move a card is Card's "Move to…" select, not keyboard-drag.
  const { listeners, setNodeRef, isDragging } = useDraggable({ id: job.id });
  return (
    <div
      ref={setNodeRef}
      {...listeners}
      className={isDragging ? "dragging" : undefined}
      style={{ touchAction: "none" }}
    >
      <Card job={job} onOpen={onOpen} onMove={onMove} onRun={onRun} syncing={syncing} />
    </div>
  );
}

function Column({
  name, jobs, activeOver, onOpen, onMove, onRun, syncingId,
}: {
  name: string; jobs: BoardJob[]; activeOver: string | null;
  onOpen: (id: string) => void; onMove: (id: string, column: string) => void;
  onRun?: (id: string) => void; syncingId?: string | null;
}) {
  const { setNodeRef } = useDroppable({ id: name });
  const derived = DERIVED_COLUMNS.has(name);
  return (
    <div ref={setNodeRef} className={`col ${activeOver === name && !derived ? "drag-over" : ""}`}>
      <div className="col-head">
        {name}
        <span className="n">{jobs.length}</span>
      </div>
      {jobs.map((j) => (
        <DraggableCard
          key={j.id} job={j} onOpen={onOpen} onMove={onMove} onRun={onRun}
          syncing={j.id === syncingId}
        />
      ))}
    </div>
  );
}

export function KanbanBoard({ jobs, onOpen, onMove, onRun, syncingId }: KanbanBoardProps) {
  const [over, setOver] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  // distance constraint so a plain click still opens the card (drag only past 6px)
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }));

  const byColumn = (col: string) => jobs.filter((j) => j.column === col);

  return (
    <DndContext
      sensors={sensors}
      onDragStart={(_e: DragStartEvent) => setDragging(true)}
      onDragOver={(e: DragOverEvent) => setOver(e.over ? String(e.over.id) : null)}
      onDragEnd={(e: DragEndEvent) => {
        setDragging(false);
        setOver(null);
        if (!e.over) return;
        const col = String(e.over.id);
        const job = jobs.find((j) => j.id === String(e.active.id));
        if (!job || DERIVED_COLUMNS.has(col) || job.column === col) return;
        onMove(job.id, col);
      }}
    >
      <div className="board" aria-label="Job pipeline board">
        {BOARD_COLUMNS.map((c) => (
          <Column
            key={c} name={c} jobs={byColumn(c)} activeOver={dragging ? over : null}
            onOpen={onOpen} onMove={onMove} onRun={onRun} syncingId={syncingId}
          />
        ))}
      </div>
    </DndContext>
  );
}
