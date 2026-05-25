export function Spinner({
  label,
  className,
  variant = "light",
}: {
  label?: string;
  className?: string;
  /** light: for white cards; dark: for dark headers/bars */
  variant?: "light" | "dark";
}) {
  const isDark = variant === "dark";
  return (
    <div
      className={[
        "inline-flex items-center gap-2 text-sm",
        isDark ? "text-white/80" : "text-zinc-600",
        className ?? "",
      ].join(" ")}
    >
      <div
        className={[
          "h-4 w-4 animate-spin rounded-full border-2",
          isDark ? "border-white/30 border-t-white" : "border-zinc-300 border-t-zinc-900",
        ].join(" ")}
      />
      {label ? <span>{label}</span> : null}
    </div>
  );
}

