import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

import { ConfirmDeleteModal } from "../components/ui/Feedback";

describe("delete confirmation", () => {
  it("names the record and requires an explicit permanent-delete action", () => {
    const onConfirm = vi.fn();
    const onClose = vi.fn();

    render(<ConfirmDeleteModal recordName="Pharmacie El Amal" onClose={onClose} onConfirm={onConfirm} />);

    expect(screen.getByText("Pharmacie El Amal")).toBeTruthy();
    expect(screen.getByText(/This permanently removes this record.*cannot be undone/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Delete permanently" }));
    expect(onConfirm).toHaveBeenCalledOnce();
  });
});
