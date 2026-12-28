import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import type * as React from "react";

import { cn } from "@/lib/utils";

const variants = cva(
  "inline-flex items-center justify-center gap-2 rounded-sm text-sm font-semibold transition disabled:pointer-events-none disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-deep",
  {
    variants: {
      variant: {
        primary: "bg-brand-deep text-white hover:bg-brand-deep/90",
        outline: "border border-hairline bg-white text-ink hover:bg-clinical-paper",
        ghost: "text-data-neutral hover:bg-clinical-paper",
      },
      size: { default: "min-h-10 px-4", sm: "min-h-9 px-3" },
    },
    defaultVariants: { variant: "primary", size: "default" },
  },
);

export function Button({
  className, variant, size, asChild = false, ...props
}: React.ComponentProps<"button"> & VariantProps<typeof variants> & { asChild?: boolean }) {
  const Component = asChild ? Slot : "button";
  return <Component className={cn(variants({ variant, size }), className)} {...props} />;
}
