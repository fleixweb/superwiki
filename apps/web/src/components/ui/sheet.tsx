import * as DialogPrimitive from "@radix-ui/react-dialog";
import type { ComponentProps } from "react";
import { cn } from "../../lib/utils";
import { X } from "lucide-react";
export const Sheet = DialogPrimitive.Root;
export const SheetTrigger = DialogPrimitive.Trigger;
export const SheetClose = DialogPrimitive.Close;
export function SheetContent({
  className,
  children,
  side = "right",
  ...props
}: ComponentProps<typeof DialogPrimitive.Content> & {
  side?: "left" | "right";
}) {
  return (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Overlay className="dialog-overlay" />
      <DialogPrimitive.Content
        {...props}
        className={cn(
          "fixed inset-y-0 z-50 flex w-[min(960px,100vw)] flex-col border-[var(--sw-line)] bg-white text-[var(--sw-text)]",
          side === "right" ? "right-0 border-l" : "left-0 border-r",
          className,
        )}
      >
        {children}
        <DialogPrimitive.Close className="dialog-close" aria-label="关闭">
          <X size={16} />
        </DialogPrimitive.Close>
      </DialogPrimitive.Content>
    </DialogPrimitive.Portal>
  );
}
