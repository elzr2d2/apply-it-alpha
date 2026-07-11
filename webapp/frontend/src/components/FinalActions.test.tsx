import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { FinalActions } from "./FinalActions";
import type { ReviewPayload } from "../types";

vi.mock("../api", () => ({
  api: {
    markSubmitted: vi.fn().mockResolvedValue({ status: "applied" }),
    openUrl: vi.fn().mockResolvedValue({ url: "" }),
    saveLater: vi.fn().mockResolvedValue({ status: "waiting" }),
    cancel: vi.fn().mockResolvedValue({ status: "skipped" }),
    render: vi.fn().mockResolvedValue({ docx: "x.docx", pdf: "x.pdf" }),
  },
}));

import { api } from "../api";

function makeJob(overrides: Partial<ReviewPayload> = {}): ReviewPayload {
  return {
    id: "job-1",
    company: "Acme",
    role: "Engineer",
    location: null,
    status: "to_apply",
    match_score: null,
    company_score: null,
    cv_score_before: null,
    cv_score_after: null,
    positioning_mode: null,
    positioning_why: null,
    truth_audit: null,
    job_summary: "",
    company_summary: "",
    matches: [],
    lacking: [],
    claims: [],
    artifacts: {},
    ...overrides,
  };
}

describe("FinalActions mark-submitted gate", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("does not call api.markSubmitted merely from clicking the button — it opens a confirm modal", async () => {
    const user = userEvent.setup();
    render(<FinalActions job={makeJob()} onChanged={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Mark as submitted" }));
    expect(api.markSubmitted).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("does not call api.markSubmitted when the modal is cancelled", async () => {
    const user = userEvent.setup();
    render(<FinalActions job={makeJob()} onChanged={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Mark as submitted" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancel" }));
    expect(api.markSubmitted).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("does not call api.markSubmitted when Escape closes the modal", async () => {
    const user = userEvent.setup();
    render(<FinalActions job={makeJob()} onChanged={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Mark as submitted" }));
    await user.keyboard("{Escape}");
    expect(api.markSubmitted).not.toHaveBeenCalled();
  });

  it("calls api.markSubmitted exactly once after the modal is confirmed", async () => {
    const onChanged = vi.fn();
    const user = userEvent.setup();
    render(<FinalActions job={makeJob()} onChanged={onChanged} />);
    await user.click(screen.getByRole("button", { name: "Mark as submitted" }));
    await user.click(screen.getByRole("button", { name: "Yes, mark as submitted" }));
    expect(api.markSubmitted).toHaveBeenCalledTimes(1);
    expect(api.markSubmitted).toHaveBeenCalledWith("job-1");
    expect(onChanged).toHaveBeenCalled();
  });
});

describe("FinalActions cancel gate", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("does not call api.cancel merely from clicking the Cancel button — it opens a confirm modal", async () => {
    const user = userEvent.setup();
    render(<FinalActions job={makeJob()} onChanged={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(api.cancel).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("Cancel this application?")).toBeInTheDocument();
  });

  it("does not call api.cancel when the modal is dismissed", async () => {
    const user = userEvent.setup();
    render(<FinalActions job={makeJob()} onChanged={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await user.keyboard("{Escape}");
    expect(api.cancel).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("calls api.cancel exactly once after the modal is confirmed", async () => {
    const onChanged = vi.fn();
    const user = userEvent.setup();
    render(<FinalActions job={makeJob()} onChanged={onChanged} />);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await user.click(screen.getByRole("button", { name: "Yes, cancel" }));
    expect(api.cancel).toHaveBeenCalledTimes(1);
    expect(api.cancel).toHaveBeenCalledWith("job-1");
    expect(onChanged).toHaveBeenCalled();
  });
});

describe("FinalActions toast", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("announces the save-for-later result as a polite status-region toast", async () => {
    const user = userEvent.setup();
    (api.saveLater as ReturnType<typeof vi.fn>).mockResolvedValue({ status: "waiting" });
    render(<FinalActions job={makeJob()} onChanged={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "Save for later" }));

    const toast = await screen.findByText("Saved for later (waiting)");
    expect(toast).toHaveClass("toast");
    expect(toast).toHaveAttribute("role", "status");
    expect(toast).toHaveAttribute("aria-live", "polite");
  });
});
