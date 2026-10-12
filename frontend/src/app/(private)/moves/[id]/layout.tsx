import { MoveFlowFrame } from "@/features/navigation/move-flow-frame";

/**
 * Marco de los pasos de la mudanza (stepper, aviso y Anterior/Siguiente). Los datos del flujo se
 * cargan en un solo punto, el `MoveFlowProvider` de `AppShell`, que también lee el desplegable de la
 * cabecera (spec 12, R5.14, CL8).
 */
export default function MoveLayout({ children }: { children: React.ReactNode }) {
  return <MoveFlowFrame>{children}</MoveFlowFrame>;
}
