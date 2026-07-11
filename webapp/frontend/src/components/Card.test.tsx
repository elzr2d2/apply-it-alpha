import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Card } from "./Card";
import type { BoardJob } from "../types";

function makeJob(overrides: Partial<BoardJob> = {}): BoardJob {
  return {
    id: "job-1",
    company: "Acme",
    role: "Engineer",
    location: null,
    match_score: null,
    decision: null,
    status: "found",
    column: "Found",
    next_action: "",
    next_action_date: null,
    readiness: { analysis: false, cv: false, audit: false, letter: false, approved: false },
    truth_audit: null,
    ...overrides,
  };
}

describe("Card", () => {
  it("renders a pass badge when truth_audit is PASS", () => {
    render(<Card job={makeJob({ truth_audit: "PASS" })} onOpen={vi.fn()} />);
    const badge = screen.getByText("PASS");
    expect(badge).toHaveClass("badge", "pass");
  });

  it("renders a fail badge when truth_audit is FAIL", () => {
    render(<Card job={makeJob({ truth_audit: "FAIL" })} onOpen={vi.fn()} />);
    const badge = screen.getByText("FAIL");
    expect(badge).toHaveClass("badge", "fail");
  });

  it("renders no badge at all when truth_audit is null", () => {
    const { container } = render(<Card job={makeJob({ truth_audit: null })} onOpen={vi.fn()} />);
    expect(container.querySelector(".badge")).toBeNull();
  });

  it("renders an em-dash score when match_score is null", () => {
    render(<Card job={makeJob({ match_score: null })} onOpen={vi.fn()} />);
    expect(screen.getByText("—")).toBeInTheDocument();
  });

  it("toggles each readiness chip's on/off class per flag", () => {
    render(
      <Card
        job={makeJob({
          readiness: { analysis: true, cv: false, audit: true, letter: false, approved: true },
        })}
        onOpen={vi.fn()}
      />,
    );
    expect(screen.getByTitle("Analysis")).toHaveClass("chip", "on");
    expect(screen.getByTitle("Tailored CV")).toHaveClass("chip", "off");
    expect(screen.getByTitle("Truth audit PASS")).toHaveClass("chip", "on");
    expect(screen.getByTitle("Cover letter")).toHaveClass("chip", "off");
    expect(screen.getByTitle("Approved for submit")).toHaveClass("chip", "on");
  });

  it("shows full-word readiness pill labels, not two-letter codes", () => {
    const { container } = render(<Card job={makeJob()} onOpen={vi.fn()} />);
    const labels = Array.from(container.querySelectorAll(".chips .chip")).map((c) => c.textContent);
    expect(labels).toEqual(["Analysis", "CV", "Audit", "Letter", "Approved"]);
  });

  it("shows a syncing chip and applies the syncing card class while a move is in flight", () => {
    const { container, rerender } = render(<Card job={makeJob()} onOpen={vi.fn()} />);
    expect(screen.queryByText("Syncing…")).toBeNull();
    expect(container.querySelector(".card")).not.toHaveClass("syncing");

    rerender(<Card job={makeJob()} onOpen={vi.fn()} syncing />);
    expect(screen.getByText("Syncing…")).toBeInTheDocument();
    expect(container.querySelector(".card")).toHaveClass("syncing");
  });

  it("renders no keyboard move control when onMove is not supplied", () => {
    const { container } = render(<Card job={makeJob()} onOpen={vi.fn()} />);
    expect(container.querySelector(".card-move")).toBeNull();
  });

  it("moves via the keyboard-accessible select without opening the card", async () => {
    const onOpen = vi.fn();
    const onMove = vi.fn();
    render(<Card job={makeJob({ column: "Found" })} onOpen={onOpen} onMove={onMove} />);
    const select = screen.getByRole("combobox", { name: /move engineer at acme/i });
    await userEvent.selectOptions(select, "Applied");
    expect(onMove).toHaveBeenCalledWith("job-1", "Applied");
    expect(onOpen).not.toHaveBeenCalled(); // interacting with the control must not open the card
  });

  it("disables the current column and derived columns as move targets", () => {
    render(<Card job={makeJob({ column: "Found" })} onOpen={vi.fn()} onMove={vi.fn()} />);
    expect(screen.getByRole("option", { name: "Found" })).toBeDisabled();       // current column
    expect(screen.getByRole("option", { name: /To Review \(auto\)/ })).toBeDisabled(); // derived
    expect(screen.getByRole("option", { name: "Applied" })).toBeEnabled();
  });

  describe("Analyze affordance", () => {
    it("shows Analyze on a Found card with no analysis yet, when onRun is supplied", () => {
      render(<Card job={makeJob({ column: "Found" })} onOpen={vi.fn()} onRun={vi.fn()} />);
      expect(screen.getByRole("button", { name: "Analyze" })).toBeInTheDocument();
    });

    it("calls onRun with the job id and does not open the card", async () => {
      const onOpen = vi.fn();
      const onRun = vi.fn();
      const user = userEvent.setup();
      render(<Card job={makeJob({ id: "job-9", column: "Found" })} onOpen={onOpen} onRun={onRun} />);
      await user.click(screen.getByRole("button", { name: "Analyze" }));
      expect(onRun).toHaveBeenCalledWith("job-9");
      expect(onOpen).not.toHaveBeenCalled();
    });

    it("hides Analyze once analysis already exists, even on a Found card", () => {
      render(
        <Card
          job={makeJob({
            column: "Found",
            readiness: { analysis: true, cv: false, audit: false, letter: false, approved: false },
          })}
          onOpen={vi.fn()}
          onRun={vi.fn()}
        />,
      );
      expect(screen.queryByRole("button", { name: "Analyze" })).toBeNull();
    });

    it("hides Analyze outside the Found column", () => {
      render(<Card job={makeJob({ column: "To Review" })} onOpen={vi.fn()} onRun={vi.fn()} />);
      expect(screen.queryByRole("button", { name: "Analyze" })).toBeNull();
    });

    it("hides Analyze when onRun is not supplied", () => {
      render(<Card job={makeJob({ column: "Found" })} onOpen={vi.fn()} />);
      expect(screen.queryByRole("button", { name: "Analyze" })).toBeNull();
    });
  });
});
