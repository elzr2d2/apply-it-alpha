import { describe, it, expect, vi } from "vitest";
import { render } from "@testing-library/react";
import { ChatDock } from "./ChatDock";

vi.mock("../api", () => ({
  api: { adjust: vi.fn() },
}));

describe("ChatDock", () => {
  it("marks the chat log as a polite live region so screen readers announce new replies", () => {
    const { container } = render(<ChatDock jobId="job-1" />);
    expect(container.querySelector(".chatlog")).toHaveAttribute("aria-live", "polite");
  });
});
