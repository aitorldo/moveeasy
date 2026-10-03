import { RequireAuth } from "@/features/auth/require-auth";

export default function PrivateLayout({ children }: { children: React.ReactNode }) {
  return <RequireAuth>{children}</RequireAuth>;
}
