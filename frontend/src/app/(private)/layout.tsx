import { AccountChip } from "@/features/account/account-chip";
import { ProfileProvider } from "@/features/account/profile-context";
import { RequireAuth } from "@/features/auth/require-auth";

export default function PrivateLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequireAuth>
      <ProfileProvider>
        <AccountChip />
        {children}
      </ProfileProvider>
    </RequireAuth>
  );
}
