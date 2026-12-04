import React from "react";
import { RotateCcw } from "lucide-react";
import { toast } from "react-toastify";
import { Button } from "@/components/ui/button";

const ERROR_TOAST_ID = "app-error";

export function dismissErrorToast() {
  toast.dismiss(ERROR_TOAST_ID);
}

export function notifyError(
  message: string,
  action?: { label: string; onClick: () => void },
) {
  const content = (
    <div className="flex flex-col gap-2">
      <p className="m-0 text-sm font-medium text-foreground">{message}</p>
      {action && (
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="self-start"
          onClick={() => {
            toast.dismiss(ERROR_TOAST_ID);
            action.onClick();
          }}
        >
          <RotateCcw data-icon="inline-start" />
          {action.label}
        </Button>
      )}
    </div>
  );

  if (toast.isActive(ERROR_TOAST_ID)) {
    toast.update(ERROR_TOAST_ID, {
      render: content,
      type: "error",
      autoClose: action ? false : 8000,
    });
  } else {
    toast.error(content, {
      toastId: ERROR_TOAST_ID,
      autoClose: action ? false : 8000,
      role: "alert",
    });
  }
}
