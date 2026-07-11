import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { IntakePage } from "./IntakePage";

vi.mock("../api", () => ({
  api: {
    intakeParse: vi.fn(),
    intakeSuggest: vi.fn(),
    createJob: vi.fn(),
    discover: vi.fn(),
  },
}));

import { api } from "../api";

describe("IntakePage field labels", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("associates the Company and Role inputs with their visible labels", () => {
    render(<IntakePage onOpen={vi.fn()} />);
    expect(screen.getByLabelText(/^Company/)).toBeInTheDocument();
    expect(screen.getByLabelText(/^Role/)).toBeInTheDocument();
  });
});

describe("IntakePage scoped inline errors", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("shows the create-job error under the Add-a-job panel (not the parse panel) and auto-dismisses after 4s", async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    (api.createJob as ReturnType<typeof vi.fn>).mockRejectedValue(new Error("company already tracked"));

    render(<IntakePage onOpen={vi.fn()} />);

    await user.type(screen.getByLabelText(/^Company/), "Acme");
    await user.type(screen.getByLabelText(/^Role/), "Engineer");
    await user.click(screen.getByRole("button", { name: "Create job" }));

    // exactly one inline alert, scoped to the create-job panel
    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("company already tracked");
    expect(alert).toHaveClass("error-line");
    expect(alert.closest(".panel")).toHaveTextContent("Add a job from a pasted JD");

    // the toast is a polite live region carrying the same message
    const toast = screen.getByText("company already tracked", { selector: ".toast" });
    expect(toast).toHaveAttribute("role", "status");
    expect(toast).toHaveAttribute("aria-live", "polite");

    // auto-dismiss after 4s
    await vi.advanceTimersByTimeAsync(4000);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByText("company already tracked")).toBeNull();
  });

  it("scopes a parse error to the parse panel, not the create-job panel", async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    (api.intakeParse as ReturnType<typeof vi.fn>).mockRejectedValue(new Error("bad filter text"));

    render(<IntakePage onOpen={vi.fn()} />);

    await user.type(screen.getByLabelText("Describe the role you want"), "remote python");
    await user.click(screen.getByRole("button", { name: "Parse" }));

    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument(), { timeout: 8000 });
    const alert = screen.getByRole("alert");
    expect(alert.closest(".panel")).toHaveTextContent("What are you looking for?");
    expect(alert.closest(".panel")).not.toHaveTextContent("Add a job from a pasted JD");
  });
});
