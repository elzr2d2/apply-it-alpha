import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { DiffView } from "./DiffView";
import type { DiffResult } from "../types";

function makeDiff(overrides: Partial<DiffResult> = {}): DiffResult {
  return {
    job_id: "job-1",
    kind: "cv",
    from_rev: null,
    to_rev: null,
    ops: [],
    added: 0,
    removed: 0,
    rewritten: 0,
    ...overrides,
  };
}

describe("DiffView", () => {
  it("renders the empty state when every op is 'equal'", () => {
    const { container } = render(
      <DiffView
        diff={makeDiff({
          ops: [
            { op: "equal", before: "same line", after: "same line" },
            { op: "equal", before: "another", after: "another" },
          ],
        })}
      />,
    );
    expect(screen.getByText("No changes.")).toBeInTheDocument();
    expect(container.querySelectorAll(".diff-line").length).toBe(0);
  });

  it("renders add/del/rewrite ops with their line classes and +/- prefixes", () => {
    const { container } = render(
      <DiffView
        diff={makeDiff({
          ops: [
            { op: "add", before: "", after: "added line" },
            { op: "del", before: "removed line", after: "" },
            { op: "rewrite", before: "old text", after: "new text" },
          ],
          added: 1,
          removed: 1,
          rewritten: 1,
        })}
      />,
    );

    const add = screen.getByText("+ added line");
    expect(add).toHaveClass("diff-line", "add");

    const del = screen.getByText("- removed line");
    expect(del).toHaveClass("diff-line", "del");

    // Rewrite lines now carry word-level highlight spans, so their full text is split across
    // elements; query by class and assert on the recursive textContent instead of getByText.
    const rewriteBefore = container.querySelector(".diff-line.rewrite-before");
    expect(rewriteBefore).toHaveClass("diff-line", "rewrite-before");
    expect(rewriteBefore).toHaveTextContent("- old text");

    const rewriteAfter = container.querySelector(".diff-line.rewrite-after");
    expect(rewriteAfter).toHaveClass("diff-line", "rewrite-after");
    expect(rewriteAfter).toHaveTextContent("+ new text");
  });

  it("splits a multi-line before/after into one .diff-line row per line", () => {
    const { container } = render(
      <DiffView
        diff={makeDiff({
          ops: [{ op: "add", before: "", after: "line1\nline2\nline3" }],
          added: 3,
        })}
      />,
    );
    expect(container.querySelectorAll(".diff-line.add").length).toBe(3);
  });

  it("highlights only the changed word inside a single-line rewrite", () => {
    const { container } = render(
      <DiffView
        diff={makeDiff({
          ops: [{ op: "rewrite", before: "the quick fox jumps", after: "the quick cat jumps" }],
          rewritten: 1,
        })}
      />,
    );

    const wordDel = container.querySelector(".word-del");
    const wordAdd = container.querySelector(".word-add");
    expect(wordDel).toHaveTextContent("fox");
    expect(wordAdd).toHaveTextContent("cat");

    const rewriteBefore = container.querySelector(".diff-line.rewrite-before");
    const rewriteAfter = container.querySelector(".diff-line.rewrite-after");
    expect(rewriteBefore).toHaveTextContent("- the quick fox jumps");
    expect(rewriteAfter).toHaveTextContent("+ the quick cat jumps");

    // Unchanged words are plain text, not wrapped in a highlight span.
    expect(rewriteBefore?.querySelector("span")).toBe(wordDel);
    expect(rewriteAfter?.querySelector("span")).toBe(wordAdd);
  });

  it("renders the added/removed/rewritten stat counts", () => {
    render(<DiffView diff={makeDiff({ ops: [{ op: "equal", before: "x", after: "x" }], added: 4, removed: 2, rewritten: 5 })} />);
    expect(screen.getByText("+4")).toBeInTheDocument();
    expect(screen.getByText("-2")).toBeInTheDocument();
    expect(screen.getByText("~5")).toBeInTheDocument();
  });
});
