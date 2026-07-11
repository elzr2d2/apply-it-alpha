import type { ReactNode } from "react";

/* Shared page header: one 24px title per page, optional muted subtitle, actions right-aligned.
   Pages use this instead of ad-hoc inline-styled <h2> blocks. */
export function PageHeader({ title, subtitle, children }: {
  title: ReactNode; subtitle?: ReactNode; children?: ReactNode;
}) {
  return (
    <div className="page-header">
      <div>
        <h2 className="page-title">{title}</h2>
        {subtitle != null && subtitle !== "" && <div className="page-sub">{subtitle}</div>}
      </div>
      {children && <div className="page-actions">{children}</div>}
    </div>
  );
}
