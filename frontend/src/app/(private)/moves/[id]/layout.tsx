import { MoveFlowFrame } from "@/features/navigation/move-flow-frame";
import { MoveFlowProvider } from "@/features/navigation/move-flow-provider";

/** Persiste entre los pasos de la mudanza: los datos del flujo se cargan en un solo punto (spec 12, CL8) y el marco pinta stepper y botones. */
export default async function MoveLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return (
    <MoveFlowProvider moveId={id}>
      <MoveFlowFrame>{children}</MoveFlowFrame>
    </MoveFlowProvider>
  );
}
