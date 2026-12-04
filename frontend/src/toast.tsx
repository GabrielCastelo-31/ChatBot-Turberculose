import React from "react";
import { toast } from "react-toastify";
import { btnCompact } from "./ui";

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
      <p className="m-0 font-semibold text-foreground">{message}</p>
      {action && (
        <button
          type="button"
          className={`${btnCompact} self-start`}
          onClick={() => {
            toast.dismiss(ERROR_TOAST_ID);
            action.onClick();
          }}
        >
          {action.label}
        </button>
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
