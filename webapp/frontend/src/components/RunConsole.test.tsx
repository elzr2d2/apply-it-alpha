import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { RunConsole } from "./RunConsole";
import type { RunEvent } from "../types";

describe("RunConsole", () => {
  it("renders one line per streamed event, verbatim message text", () => {
    const events: RunEvent[] = [
      { step: 1, agent: "job-analyst", status: "done", message: "[mock] job-analyst would run" },
      { step: 2, agent: "cv-tailor", status: "running", message: "drafting cv" },
    ];
    render(<RunConsole events={events} running />);
    const log = screen.getByRole("log");
    expect(log).toHaveAttribute("aria-live", "polite");
    expect(screen.getByText(/\[mock\] job-analyst would run/)).toBeInTheDocument();
    expect(screen.getByText(/drafting cv/)).toBeInTheDocument();
  });

  it("marks a failed status distinctly from done/running", () => {
    const events: RunEvent[] = [
      { step: 1, agent: "cv-tailor", status: "failed", message: "cv generation failed: boom" },
    ];
    const { container } = render(<RunConsole events={events} />);
    const line = container.querySelector(".run-line");
    expect(line).toHaveClass("run-failed");
    expect(line).toHaveTextContent("✗");
    expect(line).not.toHaveTextContent("✓");
  });

  it("shows a not-run-yet placeholder when there are no events and it isn't running", () => {
    render(<RunConsole events={[]} />);
    expect(screen.getByText("not run yet")).toBeInTheDocument();
  });
});
