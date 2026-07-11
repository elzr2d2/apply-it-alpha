import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { ConfirmModal } from "./ConfirmModal";

function Harness({ onConfirm }: { onConfirm: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button type="button" onClick={() => setOpen(true)}>
        Open modal
      </button>
      <ConfirmModal
        open={open}
        title="Overwrite master CV?"
        confirmLabel="Overwrite"
        cancelLabel="Cancel"
        onConfirm={() => {
          onConfirm();
          setOpen(false);
        }}
        onCancel={() => setOpen(false)}
      />
    </div>
  );
}

describe("ConfirmModal", () => {
  it("renders nothing when closed", () => {
    render(<ConfirmModal open={false} title="x" onConfirm={vi.fn()} onCancel={vi.fn()} />);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("renders its title and both actions when open", () => {
    render(
      <ConfirmModal
        open
        title="Mark as submitted?"
        confirmLabel="Yes, mark it"
        cancelLabel="Never mind"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />,
    );
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(within(dialog).getByText("Mark as submitted?")).toBeInTheDocument();
    expect(dialog).toHaveAccessibleName("Mark as submitted?");
    expect(screen.getByRole("button", { name: "Yes, mark it" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Never mind" })).toBeInTheDocument();
  });

  it("invokes neither callback merely by being open", () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(<ConfirmModal open title="x" onConfirm={onConfirm} onCancel={onCancel} />);
    expect(onConfirm).not.toHaveBeenCalled();
    expect(onCancel).not.toHaveBeenCalled();
  });

  it("cancel button calls onCancel and never onConfirm", async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(<ConfirmModal open title="x" onConfirm={onConfirm} onCancel={onCancel} />);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("Escape key calls onCancel and never onConfirm", async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(<ConfirmModal open title="x" onConfirm={onConfirm} onCancel={onCancel} />);
    await user.keyboard("{Escape}");
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("clicking the scrim (outside the panel) calls onCancel", async () => {
    const user = userEvent.setup();
    const onCancel = vi.fn();
    const { container } = render(
      <ConfirmModal open title="x" onConfirm={vi.fn()} onCancel={onCancel} />,
    );
    const scrim = container.querySelector(".modal-scrim") as HTMLElement;
    await user.click(scrim);
    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it("clicking inside the panel does not call onCancel", async () => {
    const user = userEvent.setup();
    const onCancel = vi.fn();
    render(<ConfirmModal open title="Heading" onConfirm={vi.fn()} onCancel={onCancel} />);
    await user.click(screen.getByText("Heading"));
    expect(onCancel).not.toHaveBeenCalled();
  });

  it("confirm button calls onConfirm exactly once", async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn();
    render(
      <ConfirmModal open title="x" confirmLabel="Do it" onConfirm={onConfirm} onCancel={vi.fn()} />,
    );
    await user.click(screen.getByRole("button", { name: "Do it" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it("traps focus inside the panel and returns focus to the trigger on close", async () => {
    const user = userEvent.setup();
    render(<Harness onConfirm={vi.fn()} />);
    const trigger = screen.getByRole("button", { name: "Open modal" });
    await user.click(trigger);

    const dialog = screen.getByRole("dialog");
    expect(dialog.contains(document.activeElement)).toBe(true);

    // Escape cancels, closes the modal, and focus should return to the trigger.
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it("sets aria-describedby to the body element's id when a body is given", () => {
    render(
      <ConfirmModal
        open
        title="x"
        body="Some explanatory text."
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />,
    );
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveAttribute("aria-describedby", "confirm-modal-body");
    expect(document.getElementById("confirm-modal-body")).toHaveTextContent("Some explanatory text.");
  });

  it("omits aria-describedby when no body is given", () => {
    render(<ConfirmModal open title="x" onConfirm={vi.fn()} onCancel={vi.fn()} />);
    const dialog = screen.getByRole("dialog");
    expect(dialog).not.toHaveAttribute("aria-describedby");
  });

  it("locks body scroll while open and restores it on close", async () => {
    const user = userEvent.setup();
    render(<Harness onConfirm={vi.fn()} />);
    expect(document.body.style.overflow).toBe("");

    await user.click(screen.getByRole("button", { name: "Open modal" }));
    expect(document.body.style.overflow).toBe("hidden");

    await user.keyboard("{Escape}");
    expect(document.body.style.overflow).toBe("");
  });
});
