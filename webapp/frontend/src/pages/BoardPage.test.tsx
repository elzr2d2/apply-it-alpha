import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BoardPage } from "./BoardPage";
import type { BoardJob, RunEvent } from "../types";

vi.mock("../api", () => ({
  api: {
    listJobs: vi.fn(),
    setStatus: vi.fn(),
  },
  runStage: vi.fn(),
}));

import { api, runStage } from "../api";

describe("BoardPage loading / empty / error states", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.location.hash = "";
  });

  it("shows a role=alert error and re-invokes listJobs when Retry is clicked", async () => {
    const user = userEvent.setup();
    (api.listJobs as ReturnType<typeof vi.fn>).mockRejectedValue(new Error("boom"));

    render(<BoardPage onOpen={vi.fn()} />);

    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    expect(screen.getByRole("alert")).toHaveTextContent("boom");
    expect(api.listJobs).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(api.listJobs).toHaveBeenCalledTimes(2));
  });

  it("renders the empty-board CTA linking to Intake when there are no jobs", async () => {
    (api.listJobs as ReturnType<typeof vi.fn>).mockResolvedValue([]);

    render(<BoardPage onOpen={vi.fn()} />);

    await waitFor(() =>
      expect(screen.getByText(/No jobs yet — paste a JD in Intake/)).toBeInTheDocument());

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Go to Intake" }));
    expect(window.location.hash).toBe("#/intake");
  });
});

function makeJob(overrides: Partial<BoardJob> = {}): BoardJob {
  return {
    id: "job-1", company: "Acme", role: "Engineer", location: null, match_score: null,
    decision: null, status: "found", column: "Found", next_action: "", next_action_date: null,
    readiness: { analysis: false, cv: false, audit: false, letter: false, approved: false },
    truth_audit: null,
    ...overrides,
  };
}

describe("BoardPage Analyze affordance", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.location.hash = "";
  });

  it("clicking Analyze on a Found card streams run/analyze and reloads the board on a terminal event", async () => {
    (api.listJobs as ReturnType<typeof vi.fn>).mockResolvedValue([makeJob()]);
    let emit: ((e: RunEvent) => void) | null = null;
    (runStage as ReturnType<typeof vi.fn>).mockImplementation(
      (_id: string, _stage: string, onEvent: (e: RunEvent) => void) => {
        emit = onEvent;
        return vi.fn(); // stop()
      },
    );

    const user = userEvent.setup();
    render(<BoardPage onOpen={vi.fn()} />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Analyze" })).toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: "Analyze" }));
    expect(runStage).toHaveBeenCalledWith("job-1", "analyze", expect.any(Function));
    expect(api.listJobs).toHaveBeenCalledTimes(1); // only the initial load so far

    emit!({ step: 1, agent: "job-analyst", status: "running", message: "[mock] analyzing" });
    await waitFor(() => expect(screen.getByText(/\[mock\] analyzing/)).toBeInTheDocument());
    expect(api.listJobs).toHaveBeenCalledTimes(1); // a running event must not reload the board

    emit!({ step: 1, agent: "job-analyst", status: "done", message: "[mock] seeded" });
    await waitFor(() => expect(api.listJobs).toHaveBeenCalledTimes(2)); // terminal event reloads
  });
});

describe("BoardPage move-failure toast", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.location.hash = "";
  });

  it("announces a failed move as a polite status-region toast", async () => {
    (api.listJobs as ReturnType<typeof vi.fn>).mockResolvedValue([makeJob()]);
    (api.setStatus as ReturnType<typeof vi.fn>).mockRejectedValue(new Error("conflict: stale status"));

    const user = userEvent.setup();
    render(<BoardPage onOpen={vi.fn()} />);

    const moveSelect = await screen.findByRole("combobox", { name: /Move Engineer at Acme/ });
    await user.selectOptions(moveSelect, "Tailoring");

    const toast = await screen.findByText("conflict: stale status");
    expect(toast).toHaveClass("toast");
    expect(toast).toHaveAttribute("role", "status");
    expect(toast).toHaveAttribute("aria-live", "polite");
  });
});
