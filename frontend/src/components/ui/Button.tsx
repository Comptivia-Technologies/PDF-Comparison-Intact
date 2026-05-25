import * as React from "react";

export function Button({
  className,
  disabled,
  variant = "primary",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary";
}) {
  const variantClassName =
    variant === "secondary"
      ? "bg-white text-zinc-900 hover:bg-zinc-50 ring-zinc-200"
      : "bg-zinc-900 text-white hover:bg-zinc-800 active:bg-zinc-900 ring-zinc-900/10";

  return (
    <button
      disabled={disabled}
      className={[
        "inline-flex items-center justify-center rounded-lg px-4 py-2.5 text-sm font-semibold",
        "shadow-sm ring-1 outline-none focus-visible:ring-2 focus-visible:ring-zinc-400/40",
        variantClassName,
        "disabled:opacity-50 disabled:cursor-not-allowed",
        "transition-colors",
        className ?? "",
      ].join(" ")}
      {...props}
    />
  );
}

