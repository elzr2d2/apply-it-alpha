import { describe, it, expect } from "vitest";
import { wordDiff } from "./wordDiff";

describe("wordDiff", () => {
  it("tags only the changed word as add/del, keeping surrounding words equal", () => {
    const { before, after } = wordDiff("the quick fox jumps", "the quick cat jumps");

    const beforeWords = before.filter((s) => s.text.trim() !== "");
    expect(beforeWords.map((s) => s.tag)).toEqual(["equal", "equal", "del", "equal"]);
    expect(beforeWords.map((s) => s.text)).toEqual(["the", "quick", "fox", "jumps"]);

    const afterWords = after.filter((s) => s.text.trim() !== "");
    expect(afterWords.map((s) => s.tag)).toEqual(["equal", "equal", "add", "equal"]);
    expect(afterWords.map((s) => s.text)).toEqual(["the", "quick", "cat", "jumps"]);
  });

  it("marks every token equal for identical strings", () => {
    const { before, after } = wordDiff("same text here", "same text here");
    expect(before.every((s) => s.tag === "equal")).toBe(true);
    expect(after.every((s) => s.tag === "equal")).toBe(true);
    expect(before.map((s) => s.text).join("")).toBe("same text here");
    expect(after.map((s) => s.text).join("")).toBe("same text here");
  });

  it("tags a full replacement as all del on the before side and all add on the after side", () => {
    const { before, after } = wordDiff("abc", "xyz");
    expect(before).toEqual([{ text: "abc", tag: "del" }]);
    expect(after).toEqual([{ text: "xyz", tag: "add" }]);
  });

  it("is robust to empty strings on either or both sides", () => {
    expect(wordDiff("", "")).toEqual({ before: [], after: [] });

    const onlyAfter = wordDiff("", "new text");
    expect(onlyAfter.before).toEqual([]);
    expect(onlyAfter.after.every((s) => s.tag === "add")).toBe(true);

    const onlyBefore = wordDiff("old text", "");
    expect(onlyBefore.after).toEqual([]);
    expect(onlyBefore.before.every((s) => s.tag === "del")).toBe(true);
  });
});
