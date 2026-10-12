import { ProfileProvider } from "@/features/account/profile-context";
import { RequireAuth } from "@/features/auth/require-auth";

export default function PrivateLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequireAuth>
      <ProfileProvider>{children}</ProfileProvider>
    </RequireAuth>
  );
}
