import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import PipelineScene from "./PipelineScene";
import { DEMO_SCENE } from "./sceneModel";

vi.mock("./useScenePreferences", () => ({
  detectWebGL: () => false,
  useCompactViewport: () => false,
  useDocumentVisible: () => true,
  useReducedMotion: () => false,
}));

describe("PipelineScene 2D + 3D layout and externalized info cards", () => {
  it("renders 2D profile chart alongside 3D viewport and keeps controls outside canvas", () => {
    render(<PipelineScene data={DEMO_SCENE} mode="overview" />);

    expect(screen.getByText("2D Kot & Kesit Profili")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /2D boru hattı boy kesit kot profili/i })).toBeInTheDocument();
    expect(screen.getByText("Genel Hat Görünümü")).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Renk modu" })).toBeInTheDocument();

    // Switch to 2D only
    fireEvent.click(screen.getByRole("button", { name: "Sadece 2D" }));
    expect(screen.getByText("2D Kot & Kesit Profili")).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Kamera ve ölçek ön ayarları" })).toBeNull();

    // Switch back to 2D + 3D
    fireEvent.click(screen.getByRole("button", { name: "2D + 3D" }));
    expect(screen.getByRole("group", { name: "Kamera ve ölçek ön ayarları" })).toBeInTheDocument();
  });
});
