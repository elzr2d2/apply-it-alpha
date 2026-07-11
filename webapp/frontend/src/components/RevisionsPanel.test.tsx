import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { RevisionsPanel } from "./RevisionsPanel";
import type { Revision } from "../types";

vi.mock("../api", () => ({
  api: {
    applyRevision: vi.fn(),
  },
}));

import { api } from "../api";

function makeRevision(overrides: Partial<Revision> = {}): Revision {
  return {
    id: 1,
    job_id: "job-1",
    kind: "cv",
    rev_no: 2,
    content_md: "# CV",
    created_at: null,
    origin: "chat",
    truth_audit: "PASS",
    applied: false,
    ...overrides,
  };
}

describe("RevisionsPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders a proposed PASS revision with an Apply button", () => {
    render(
      <RevisionsPanel jobId="job-1" revisions={[makeRevision()]} onApplied={vi.fn()} />,
    );
    expect(screen.getByText("Rev #2")).toBeInTheDocument();
    expect(screen.getByText("chat")).toBeInTheDocument();
    expect(screen.getByText("PASS")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Apply" })).toBeInTheDocument();
  });

  it("clicking Apply calls api.applyRevision with jobId and rev.id, then fires onApplied", async () => {
    (api.applyRevision as ReturnType<typeof vi.fn>).mockResolvedValue({
      applied: true, rev_no: 2, truth_audit: "PASS",
    });
    const onApplied = vi.fn();
    const user = userEvent.setup();
    render(
      <RevisionsPanel jobId="job-1" revisions={[makeRevision({ id: 42 })]} onApplied={onApplied} />,
    );
    await user.click(screen.getByRole("button", { name: "Apply" }));
    expect(api.applyRevision).toHaveBeenCalledTimes(1);
    expect(api.applyRevision).toHaveBeenCalledWith("job-1", 42);
    expect(onApplied).toHaveBeenCalledTimes(1);
  });

  it("shows the verdict for a FAIL revision but renders no Apply button", () => {
    render(
      <RevisionsPanel
        jobId="job-1"
        revisions={[makeRevision({ truth_audit: "FAIL" })]}
        onApplied={vi.fn()}
      />,
    );
    expect(screen.getByText("FAIL")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Apply" })).toBeNull();
  });

  it("shows an applied revision as applied, with no Apply button", () => {
    render(
      <RevisionsPanel
        jobId="job-1"
        revisions={[makeRevision({ applied: true })]}
        onApplied={vi.fn()}
      />,
    );
    expect(screen.getByText("applied")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Apply" })).toBeNull();
  });

  it("renders the api error message inline with role=alert when apply fails", async () => {
    (api.applyRevision as ReturnType<typeof vi.fn>).mockRejectedValue(
      new Error("409: revision failed truth audit"),
    );
    const user = userEvent.setup();
    render(
      <RevisionsPanel jobId="job-1" revisions={[makeRevision()]} onApplied={vi.fn()} />,
    );
    await user.click(screen.getByRole("button", { name: "Apply" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("409: revision failed truth audit");
  });
});
