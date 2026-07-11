import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "./App";

vi.mock("./api", () => ({
  api: {
    health: vi.fn().mockResolvedValue({ status: "ok", data_root: "demo", live: false }),
    listJobs: vi.fn().mockResolvedValue([]),
    setStatus: vi.fn(),
  },
  runStage: vi.fn(),
}));

describe("App nav tabs — aria-current", () => {
  beforeEach(() => {
    window.location.hash = "";
  });

  it("marks only the active tab with aria-current=page; inactive tabs carry no aria-current", async () => {
    render(<App />);
    await waitFor(() => expect(screen.getByRole("link", { name: "Board" })).toHaveAttribute("aria-current", "page"));

    const board = screen.getByRole("link", { name: "Board" });
    const intake = screen.getByRole("link", { name: "Intake" });
    const profile = screen.getByRole("link", { name: "Profile" });
    expect(intake).not.toHaveAttribute("aria-current");
    expect(profile).not.toHaveAttribute("aria-current");

    const user = userEvent.setup();
    await user.click(intake);

    await waitFor(() => expect(intake).toHaveAttribute("aria-current", "page"));
    expect(board).not.toHaveAttribute("aria-current");
    expect(profile).not.toHaveAttribute("aria-current");
  });

  it("moves focus to the main content region on route change", async () => {
    render(<App />);
    await waitFor(() => expect(screen.getByRole("link", { name: "Board" })).toHaveAttribute("aria-current", "page"));

    const user = userEvent.setup();
    await user.click(screen.getByRole("link", { name: "Profile" }));

    await waitFor(() => expect(document.activeElement).toHaveClass("main"));
  });
});
