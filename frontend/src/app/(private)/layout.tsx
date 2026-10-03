import { ProfileProvider } from "@/features/account/profile-context";
import { RequireAuth } from "@/features/auth/require-auth";
import { PlanProvider } from "@/features/plan/plan-context";

export default function PrivateLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequireAuth>
      <ProfileProvider>
        <PlanProvider>{children}</PlanProvider>
      </ProfileProvider>
    </RequireAuth>
  );
}
