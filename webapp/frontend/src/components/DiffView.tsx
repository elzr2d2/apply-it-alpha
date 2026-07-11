import type { DiffViewProps } from "../contracts";
import { wordDiff } from "../wordDiff";

export function DiffView({ diff }: DiffViewProps) {
  const hasChanges = diff.ops.some((op) => op.op !== "equal");

  return (
    <div>
      <div className="diff-stat">
        <span style={{ color: "var(--pass-ink)" }}>+{diff.added}</span>
        <span style={{ color: "var(--fail-ink)" }}>-{diff.removed}</span>
        <span style={{ color: "var(--attention-ink)" }}>~{diff.rewritten}</span>
      </div>
      <div className="diff">
        {!hasChanges ? (
          <div className="muted">No changes.</div>
        ) : (
          diff.ops.map((op, opIdx) => {
            if (op.op === "equal") {
              return op.before.split("\n").map((line, i) => (
                <div key={`${opIdx}-${i}`} className="diff-line equal">
                  {line}
                </div>
              ));
            }
            if (op.op === "add") {
              return op.after.split("\n").map((line, i) => (
                <div key={`${opIdx}-${i}`} className="diff-line add">
                  + {line}
                </div>
              ));
            }
            if (op.op === "del") {
              return op.before.split("\n").map((line, i) => (
                <div key={`${opIdx}-${i}`} className="diff-line del">
                  - {line}
                </div>
              ));
            }
            // op === "rewrite": pair before-line i with after-line i and highlight the changed
            // words within each pair; lines with no counterpart on the other side keep the
            // existing full-line rendering.
            const beforeLines = op.before.split("\n");
            const afterLines = op.after.split("\n");
            const lineCount = Math.max(beforeLines.length, afterLines.length);
            const beforeRows = [];
            const afterRows = [];
            for (let i = 0; i < lineCount; i++) {
              const hasBefore = i < beforeLines.length;
              const hasAfter = i < afterLines.length;
              if (hasBefore && hasAfter) {
                const { before: beforeSegs, after: afterSegs } = wordDiff(beforeLines[i], afterLines[i]);
                beforeRows.push(
                  <div key={`${opIdx}-before-${i}`} className="diff-line rewrite-before">
                    -{" "}
                    {beforeSegs.map((seg, si) =>
                      seg.tag === "del" ? (
                        <span key={si} className="word-del">
                          {seg.text}
                        </span>
                      ) : (
                        seg.text
                      ),
                    )}
                  </div>,
                );
                afterRows.push(
                  <div key={`${opIdx}-after-${i}`} className="diff-line rewrite-after">
                    +{" "}
                    {afterSegs.map((seg, si) =>
                      seg.tag === "add" ? (
                        <span key={si} className="word-add">
                          {seg.text}
                        </span>
                      ) : (
                        seg.text
                      ),
                    )}
                  </div>,
                );
              } else if (hasBefore) {
                beforeRows.push(
                  <div key={`${opIdx}-before-${i}`} className="diff-line rewrite-before">
                    - {beforeLines[i]}
                  </div>,
                );
              } else if (hasAfter) {
                afterRows.push(
                  <div key={`${opIdx}-after-${i}`} className="diff-line rewrite-after">
                    + {afterLines[i]}
                  </div>,
                );
              }
            }
            return (
              <div key={opIdx}>
                {beforeRows}
                {afterRows}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
