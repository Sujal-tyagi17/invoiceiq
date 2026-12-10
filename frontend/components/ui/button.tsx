import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/40 disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        default: "bg-blue-600 text-white shadow-sm hover:bg-blue-700",
        outline: "border border-slate-200 bg-white text-slate-800 shadow-xs hover:bg-slate-50",
        ghost: "text-slate-700 hover:bg-slate-100",
        secondary: "bg-slate-100 text-slate-900 hover:bg-slate-200",
        success: "bg-emerald-600 text-white shadow-sm hover:bg-emerald-700",
        destructive: "bg-rose-600 text-white shadow-sm hover:bg-rose-700",
        link: "text-blue-600 underline-offset-4 hover:underline px-0",
      },
      size: { default: "h-9 px-4", sm: "h-8 px-3 text-xs", lg: "h-10 px-5", icon: "size-8" },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  /** Shows a spinner in place of the first icon and disables the button. */
  loading?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, loading = false, disabled, children, ...props }, ref) => {
    let content = children;
    if (loading) {
      const parts = React.Children.toArray(children);
      const iconIndex = parts.findIndex((c) => React.isValidElement(c) && typeof c.type !== "string");
      const spinner = <Loader2 key="spinner" className="animate-spin" aria-hidden />;
      content = iconIndex >= 0 ? parts.map((c, i) => (i === iconIndex ? spinner : c)) : [spinner, ...parts];
    }
    return (
      <button ref={ref} className={cn(buttonVariants({ variant, size }), className)} disabled={disabled || loading} aria-busy={loading || undefined} {...props}>
        {content}
      </button>
    );
  },
);
Button.displayName = "Button";
export { buttonVariants };
