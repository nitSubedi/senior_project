declare module '3dmol' {
  export function createViewer(
    element: HTMLElement,
    config?: { backgroundColor?: string; antialias?: boolean }
  ): GLViewer

  export interface GLViewer {
    addModel(data: string, format: string): GLModel
    setStyle(sel: AtomSelectionSpec, style: AtomStyleSpec): void
    addStyle(sel: AtomSelectionSpec, style: AtomStyleSpec): void
    addSphere(spec: SphereSpec): void
    zoomTo(sel?: AtomSelectionSpec, animationDuration?: number): void
    zoom(factor: number, animationDuration?: number): void
    render(): void
    clear(): void
    removeAllModels(): void
    resize(): void
  }

  export interface GLModel {
    setStyle(sel: AtomSelectionSpec, style: AtomStyleSpec): void
    addStyle(sel: AtomSelectionSpec, style: AtomStyleSpec): void
  }

  export interface AtomSelectionSpec {
    resi?: number | number[]
    atom?: string
    chain?: string
    elem?: string
  }

  export interface AtomStyleSpec {
    cartoon?: {
      color?: string
      opacity?: number
      style?: string
    }
    stick?: {
      radius?: number
      color?: string
    }
    sphere?: {
      radius?: number
      color?: string
      opacity?: number
    }
  }

  export interface SphereSpec {
    center: { x: number; y: number; z: number }
    radius: number
    color: string
    opacity?: number
  }
}
