import { Slot } from "@radix-ui/react-slot";
import { cva } from "class-variance-authority";
import { cn } from "../../utils/cn.js";

const buttonVariants = cva(
  "inline-flex min-h-11 items-center justify-center gap-2 whitespace-nowrap rounded-md px-5 py-2.5 text-sm font-semibold tracking-normal transition duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300 disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        primary:
          "border border-cyan-300/40 bg-cyan-300 text-slate-950 shadow-[0_0_36px_rgba(34,211,238,0.35)] hover:bg-white hover:shadow-[0_0_48px_rgba(255,255,255,0.28)]",
        secondary:
          "border border-white/14 bg-white/8 text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.18)] backdrop-blur-xl hover:border-white/28 hover:bg-white/14",
        ghost: "text-slate-300 hover:bg-white/8 hover:text-white",
      },
      size: {
        default: "h-11",
        lg: "h-12 rounded-md px-6 text-base",
        icon: "h-11 w-11 px-0",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "default",
    },
  }
);

export function Button({ asChild = false, className, size, variant, ...props }) {
  const Comp = asChild ? Slot : "button";
  return <Comp className={cn(buttonVariants({ variant, size }), className)} {...props} />;
}

export { buttonVariants };
