import { describe, it, expect, afterEach } from "vitest";
import { parse } from "./router";

function setHash(hash: string): void {
  window.location.hash = hash;
}

describe("router parse()", () => {
  afterEach(() => {
    window.location.hash = "";
  });

  it("returns board for an empty hash", () => {
    setHash("");
    expect(parse()).toEqual({ name: "board" });
  });

  it("decodes and slices a job id from #/job/<id>", () => {
    setHash("#/job/abc%20x");
    expect(parse()).toEqual({ name: "job", id: "abc x" });
  });

  it("returns intake for #/intake", () => {
    setHash("#/intake");
    expect(parse()).toEqual({ name: "intake" });
  });

  it("returns profile for #/profile", () => {
    setHash("#/profile");
    expect(parse()).toEqual({ name: "profile" });
  });

  it("falls back to board for an unknown route", () => {
    setHash("#/something-unknown");
    expect(parse()).toEqual({ name: "board" });
  });
});
