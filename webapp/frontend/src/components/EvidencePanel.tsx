import type { EvidencePanelProps } from "../contracts";

export function EvidencePanel({ claims }: EvidencePanelProps) {
  const total = claims.length;
  const supported = claims.filter((c) => c.verdict === "supported").length;

  return (
    <div className="panel">
      <h2>Evidence · truth audit</h2>
      {total === 0 ? (
        <div className="muted">No claims extracted for this job.</div>
      ) : (
        <>
          <div className="muted">
            {supported}/{total} claims backed by the master CV
          </div>
          {claims.map((claim, i) => {
            const isSupported = claim.verdict === "supported";
            return (
              <div
                key={i}
                className={`claim ${isSupported ? "supported" : "unsupported"}`}
              >
                <div>{claim.claim_text}</div>
                <div className="src">{claim.master_cv_lines}</div>
                <span className={`badge ${isSupported ? "pass" : "fail"}`}>
                  {claim.verdict}
                </span>
              </div>
            );
          })}
        </>
      )}
    </div>
  );
}
