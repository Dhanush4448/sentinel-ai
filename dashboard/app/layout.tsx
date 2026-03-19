import "./globals.css";
import type { Metadata } from "next";
import { Shield } from "lucide-react";

export const metadata: Metadata = {
  title: "Sentinel-AI Dashboard",
  description: "Enterprise remediation observability dashboard"
};

export default function RootLayout({
  children
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <body>
        <div className="mx-auto min-h-screen max-w-7xl px-6 py-8">
          <header className="mb-8 flex items-center justify-between rounded-xl border bg-surface px-5 py-4">
            <div className="flex items-center gap-2">
              <Shield className="h-5 w-5 text-primary" />
              <h1 className="text-lg font-semibold">Sentinel-AI Security Console</h1>
            </div>
            <p className="text-xs text-muted">Autonomous Remediation Feed</p>
          </header>
          {children}
        </div>
      </body>
    </html>
  );
}
