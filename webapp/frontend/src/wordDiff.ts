// Pure, client-side word-level diff helper. Used only to add intra-line highlighting inside a
// "rewrite" DiffOp's before/after lines. Does not touch the DiffOp/DiffResult wire types — the
// backend delegates word-level detail to the client by design.

export type WordDiffTag = "equal" | "add" | "del";

export interface WordSegment {
  text: string;
  tag: WordDiffTag;
}

export interface WordDiffResult {
  /** Segments to render for the "before" line: only "equal" and "del" tags appear. */
  before: WordSegment[];
  /** Segments to render for the "after" line: only "equal" and "add" tags appear. */
  after: WordSegment[];
}

/** Splits a line into whitespace and non-whitespace tokens, preserving exact whitespace so the
 * tokens can be re-joined into the original text. */
function tokenize(line: string): string[] {
  return line.match(/\s+|\S+/g) ?? [];
}

interface Opcode {
  tag: WordDiffTag;
  text: string;
}

/** Longest-common-subsequence based opcode pass over two token arrays, in the spirit of Python's
 * difflib.SequenceMatcher: tokens present in both sequences (in order) are "equal"; tokens only in
 * `a` are "del"; tokens only in `b` are "add". */
function diffOpcodes(a: string[], b: string[]): Opcode[] {
  const n = a.length;
  const m = b.length;
  const dp: number[][] = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0));

  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }

  const result: Opcode[] = [];
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      result.push({ tag: "equal", text: a[i] });
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      result.push({ tag: "del", text: a[i] });
      i++;
    } else {
      result.push({ tag: "add", text: b[j] });
      j++;
    }
  }
  while (i < n) {
    result.push({ tag: "del", text: a[i] });
    i++;
  }
  while (j < m) {
    result.push({ tag: "add", text: b[j] });
    j++;
  }
  return result;
}

/** Computes word-level diff segments between one "before" line and one "after" line so a caller
 * can highlight the changed words within an otherwise-unchanged line. Robust to empty strings and
 * to lines that share no tokens at all (falls back to a full del/add pair). */
export function wordDiff(before: string, after: string): WordDiffResult {
  const opcodes = diffOpcodes(tokenize(before), tokenize(after));

  const beforeSegs: WordSegment[] = [];
  const afterSegs: WordSegment[] = [];
  for (const op of opcodes) {
    if (op.tag === "equal") {
      beforeSegs.push(op);
      afterSegs.push(op);
    } else if (op.tag === "del") {
      beforeSegs.push(op);
    } else {
      afterSegs.push(op);
    }
  }
  return { before: beforeSegs, after: afterSegs };
}
