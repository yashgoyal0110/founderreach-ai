import Link from "next/link";
import { Compass, Lock } from "lucide-react";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/primitives";

export default function RegisterDisabledPage() {
  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-md text-center">
        <CardHeader className="items-center">
          <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[#C2572B] to-[#E3834A] text-white shadow-sm">
            <Compass className="h-5 w-5" />
          </div>
          <CardTitle className="text-lg">Kestrel is Invite-Only</CardTitle>
          <CardDescription>
            Public signup is currently disabled. Ask your administrator to add your account in the Super Admin Console.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-center justify-center gap-2 rounded-lg border border-border bg-muted/40 px-3 py-2.5 text-xs text-muted-foreground">
            <Lock className="h-3.5 w-3.5 text-primary" />
            <span>Already have credentials from an admin? Sign in below.</span>
          </div>
          <Link href="/login" className="block">
            <Button className="w-full">Go to Sign In</Button>
          </Link>
        </CardContent>
      </Card>
    </div>
  );
}
