import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ProfilePage } from "./ProfilePage";

vi.mock("../api", () => ({
  api: {
    profile: vi.fn().mockResolvedValue({ content: "" }),
    stageMaster: vi.fn().mockResolvedValue({
      ok: true,
      headings: ["# Experience"],
      diff: {
        job_id: "master",
        kind: "cv",
        from_rev: null,
        to_rev: null,
        ops: [],
        added: 0,
        removed: 0,
        rewritten: 0,
      },
    }),
    commitMaster: vi.fn().mockResolvedValue({ ok: true }),
  },
}));

import { api } from "../api";

describe("ProfilePage master-CV commit gate", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (api.profile as ReturnType<typeof vi.fn>).mockResolvedValue({ content: "" });
  });

  async function stageDraft(user: ReturnType<typeof userEvent.setup>) {
    render(<ProfilePage />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Stage" })).toBeEnabled());
    const textarea = screen.getByPlaceholderText("Paste the replacement CV content here…");
    await user.type(textarea, "# New CV content");
    await user.click(screen.getByRole("button", { name: "Stage" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Commit" })).toBeEnabled());
  }

  it("does not call api.commitMaster merely from clicking Commit — it opens a confirm modal", async () => {
    const user = userEvent.setup();
    await stageDraft(user);
    await user.click(screen.getByRole("button", { name: "Commit" }));
    expect(api.commitMaster).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("does not call api.commitMaster when the modal is cancelled", async () => {
    const user = userEvent.setup();
    await stageDraft(user);
    await user.click(screen.getByRole("button", { name: "Commit" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(api.commitMaster).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("calls api.commitMaster(true) exactly once after the modal is confirmed", async () => {
    const user = userEvent.setup();
    await stageDraft(user);
    await user.click(screen.getByRole("button", { name: "Commit" }));
    await user.click(screen.getByRole("button", { name: "Yes, overwrite" }));
    await waitFor(() => expect(api.commitMaster).toHaveBeenCalledTimes(1));
    expect(api.commitMaster).toHaveBeenCalledWith(true);
  });

  it("shows the post-commit confirmation as a polite status-region toast", async () => {
    const user = userEvent.setup();
    await stageDraft(user);
    await user.click(screen.getByRole("button", { name: "Commit" }));
    await user.click(screen.getByRole("button", { name: "Yes, overwrite" }));

    const toast = await screen.findByText("Master CV updated");
    expect(toast).toHaveClass("toast");
    expect(toast).toHaveAttribute("role", "status");
    expect(toast).toHaveAttribute("aria-live", "polite");
  });
});

describe("ProfilePage draft field label", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (api.profile as ReturnType<typeof vi.fn>).mockResolvedValue({ content: "" });
  });

  it("associates the draft textarea with its visible label", async () => {
    render(<ProfilePage />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Stage" })).toBeEnabled());
    expect(screen.getByLabelText("Draft content")).toBeInTheDocument();
  });
});

describe("ProfilePage loading / error states", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows a role=alert error and re-invokes the load on Retry", async () => {
    const user = userEvent.setup();
    (api.profile as ReturnType<typeof vi.fn>).mockRejectedValue(new Error("offline"));

    render(<ProfilePage />);

    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    expect(screen.getByRole("alert")).toHaveTextContent("offline");
    expect(api.profile).toHaveBeenCalledTimes(3); // preferences, voice, cv-master

    (api.profile as ReturnType<typeof vi.fn>).mockResolvedValue({ content: "" });
    await user.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
    expect(api.profile).toHaveBeenCalledTimes(6);
  });
});
