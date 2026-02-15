import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type HealthResponse = {
  status: string;
  message: string;
};

async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_URL}/health`, {
    next: { revalidate: 10 },
  });
  if (!res.ok) {
    throw new Error(`API returned ${res.status}`);
  }
  return res.json();
}

export default async function Home() {
  let data: HealthResponse | null = null;
  let error: string | null = null;

  try {
    data = await fetchHealth();
  } catch (e) {
    error =
      e instanceof Error ? e.message : "Failed to reach the API. Is the backend running?";
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-zinc-50 p-6 font-sans dark:bg-zinc-950">
      <main className="w-full max-w-2xl space-y-8">
        <div className="text-center">
          <h1 className="text-3xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
            Personal Landing Page
          </h1>
          <p className="mt-2 text-zinc-600 dark:text-zinc-400">
            Frontend and API are wired up.
          </p>
        </div>
        <Separator />
        {error ? (
          <Card className="border-destructive/50 bg-destructive/5">
            <CardHeader>
              <CardTitle className="text-destructive">API unreachable</CardTitle>
              <CardDescription>{error}</CardDescription>
            </CardHeader>
            <CardContent>
              <p className="text-sm text-muted-foreground">
                Ensure the backend is running (e.g.{" "}
                <code className="rounded bg-zinc-200 px-1 dark:bg-zinc-800">
                  uvicorn app.main:app --port 8000
                </code>{" "}
                in the backend directory) and that{" "}
                <code className="rounded bg-zinc-200 px-1 dark:bg-zinc-800">
                  NEXT_PUBLIC_API_URL
                </code>{" "}
                points to it.
              </p>
            </CardContent>
          </Card>
        ) : data ? (
          <Card>
            <CardHeader>
              <CardTitle>API status</CardTitle>
              <CardDescription>Backend health check response</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              <p>
                <span className="font-medium">Status:</span>{" "}
                <span className="text-muted-foreground">{data.status}</span>
              </p>
              <p>
                <span className="font-medium">Message:</span>{" "}
                <span className="text-muted-foreground">{data.message}</span>
              </p>
            </CardContent>
          </Card>
        ) : null}
      </main>
    </div>
  );
}
