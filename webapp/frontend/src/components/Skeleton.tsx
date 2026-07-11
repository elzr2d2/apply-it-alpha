// Lightweight loading placeholder. Renders one or more shimmering bars in place of content that
// hasn't arrived yet, so pages don't flash bare "Loading…" text.
interface SkeletonProps {
  lines?: number;
  height?: number;
}

export function Skeleton({ lines = 3, height = 14 }: SkeletonProps) {
  return (
    <div className="skeleton-block" aria-hidden="true">
      {Array.from({ length: lines }).map((_, i) => (
        <div
          key={i}
          className="skeleton"
          style={{ height, width: i === lines - 1 ? "60%" : "100%" }}
        />
      ))}
    </div>
  );
}
