import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ReviewPage } from "./ReviewPage";
import type { RunEvent } from "../types";

vi.mock("../api", () => ({
  api: {
    review: vi.fn(),
    diff: vi.fn().mockResolvedValue({
      job_id: "job-1", kind: "cv", from_rev: null, to_rev: null, ops: [], added: 0, removed: 0, rewritten: 0,
    }),
    revisions: vi.fn().mockResolvedValue([]),
  },
  runStage: vi.fn(),
}));

import { api, runStage } from "../api";

describe("ReviewPage loading / error states", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (api.diff as ReturnType<typeof vi.fn>).mockResolvedValue({
      job_id: "job-1", kind: "cv", from_rev: null, to_rev: null, ops: [], added: 0, removed: 0, rewritten: 0,
    });
    (api.revisions as ReturnType<typeof vi.fn>).mockResolvedValue([]);
  });

  it("shows a role=alert error and re-invokes api.review when Retry is clicked", async () => {
    const user = userEvent.setup();
    (api.review as ReturnType<typeof vi.fn>).mockRejectedValue(new Error("not found"));

    render(<ReviewPage jobId="job-1" onBack={vi.fn()} />);

    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    expect(screen.getByRole("alert")).toHaveTextContent("not found");
    expect(api.review).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(api.review).toHaveBeenCalledTimes(2));
  });
});

function makeReview() {
  return {
    id: "job-1", company: "Acme", role: "Engineer", location: null, status: "to_apply",
    match_score: 80, company_score: null, cv_score_before: null, cv_score_after: null,
    positioning_mode: null, positioning_why: null, truth_audit: "PASS",
    job_summary: "", company_summary: "", matches: [], lacking: [], claims: [],
    artifacts: {},
  };
}

describe("ReviewPage Run pipeline", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (api.review as ReturnType<typeof vi.fn>).mockResolvedValue(makeReview());
    (api.diff as ReturnType<typeof vi.fn>).mockResolvedValue({
      job_id: "job-1", kind: "cv", from_rev: null, to_rev: null, ops: [], added: 0, removed: 0, rewritten: 0,
    });
    (api.revisions as ReturnType<typeof vi.fn>).mockResolvedValue([]);
  });

  it("streams events into the RunConsole and refreshes the review on a terminal event", async () => {
    let emit: ((e: RunEvent) => void) | null = null;
    (runStage as ReturnType<typeof vi.fn>).mockImplementation(
      (_id: string, _stage: string, onEvent: (e: RunEvent) => void) => {
        emit = onEvent;
        return vi.fn(); // stop()
      },
    );

    const user = userEvent.setup();
    render(<ReviewPage jobId="job-1" onBack={vi.fn()} />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Run pipeline" })).toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: "Run pipeline" }));
    expect(runStage).toHaveBeenCalledWith("job-1", "full", expect.any(Function));
    expect(api.review).toHaveBeenCalledTimes(1); // only the initial load so far

    emit!({ step: 1, agent: "job-analyst", status: "running", message: "[mock] analyzing" });
    await waitFor(() => expect(screen.getByText(/\[mock\] analyzing/)).toBeInTheDocument());
    expect(api.review).toHaveBeenCalledTimes(1); // a running event must not trigger a refresh

    emit!({ step: 1, agent: "job-analyst", status: "done", message: "[mock] done" });
    await waitFor(() => expect(api.review).toHaveBeenCalledTimes(2)); // terminal event refreshes
  });
});
