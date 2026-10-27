import type { Metadata } from "next";
import { QueryProvider } from "@/lib/QueryProvider";
import { AuthProvider } from "@/context/AuthProvider";

export const metadata: Metadata = {
  title: "Enterprise Knowledge Agent",
  description: "Enterprise knowledge intelligence agent",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body style={bodyStyles}>
        <QueryProvider>
          <AuthProvider>{children}</AuthProvider>
        </QueryProvider>
      </body>
    </html>
  );
}

const bodyStyles = {
  margin: 0,
  fontFamily:
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif",
  backgroundColor: "#f5f7fa",
  color: "#1f2933",
} as const;