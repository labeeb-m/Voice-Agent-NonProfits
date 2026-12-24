"use client";

import { useEffect, useState } from "react";

const BACKEND_URL =
  process.env.NEXT_PUBLIC_BACKEND_URL || "http://localhost:8000";

type Need = {
  type?: string;
  description?: string;
  urgency?: string;
};

type Nonprofit = {
  id: string;
  name: string;
  contact_name: string | null;
  phone: string;
  location: string | null;
  operational_status: boolean | null;
  needs: Need[];
  storage_capacity: string | null;
  receiving_hours: string | null;
  last_verified_at: string | null;
  last_attempted_at: string | null;
};

function daysAgo(value: string | null): string {
  if (!value) return "Never";
  const days = Math.floor(
    (Date.now() - new Date(value).getTime()) / 86_400_000
  );
  if (days <= 0) return "Today";
  return days === 1 ? "1 day ago" : `${days} days ago`;
}

export default function DashboardPage() {
  const [nonprofits, setNonprofits] = useState<Nonprofit[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [staleOnly, setStaleOnly] = useState(false);
  const [staleLoading, setStaleLoading] = useState(false);

  const load = async (path: string) => {
    setError(null);
    try {
      const res = await fetch(`${BACKEND_URL}${path}`);
      if (!res.ok) throw new Error(`Request failed (${res.status})`);
      const data: Nonprofit[] = await res.json();
      setNonprofits(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load data");
    }
  };

  useEffect(() => {
    let mounted = true;

    const run = async () => {
      try {
        const res = await fetch(`${BACKEND_URL}/api/nonprofits`);
        if (!res.ok) throw new Error(`Request failed (${res.status})`);
        const data: Nonprofit[] = await res.json();
        if (mounted) setNonprofits(data);
      } catch (err) {
        if (mounted) {
          setError(err instanceof Error ? err.message : "Could not load data");
        }
      } finally {
        if (mounted) setLoading(false);
      }
    };

    run();
    return () => {
      mounted = false;
    };
  }, []);

  const showStale = async () => {
    setStaleLoading(true);
    await load("/api/nonprofits/stale");
    setStaleOnly(true);
    setStaleLoading(false);
  };

  const showAll = async () => {
    setStaleLoading(true);
    await load("/api/nonprofits");
    setStaleOnly(false);
    setStaleLoading(false);
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="max-w-7xl mx-auto px-6 py-5 flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold tracking-tight">
              Nonprofit Verification Agent
            </h1>
            <p className="text-sm text-slate-500">
              Stored profiles, most stale first
            </p>
          </div>
          <div className="flex items-center gap-4">
            <span className="text-sm text-slate-500">
              {nonprofits.length} non-profits
            </span>
            <button
              type="button"
              onClick={staleOnly ? showAll : showStale}
              disabled={staleLoading || loading}
              className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
            >
              {staleOnly ? "Show all" : "Find stale non-profits"}
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-6 py-8">
        {loading && <p className="text-slate-500">Loading non-profits...</p>}

        {staleOnly && (
          <p className="mb-4 text-sm text-slate-500">
            Showing non-profits that need verification now (not checked in 90+
            days and not called in the last 24 hours).
          </p>
        )}

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 text-red-700 px-4 py-3 text-sm">
            Could not load non-profits: {error}. Check that the backend runs on{" "}
            {BACKEND_URL}.
          </div>
        )}

        {!loading && !error && nonprofits.length === 0 && (
          <p className="text-slate-500">No non-profits found.</p>
        )}

        {!loading && !error && nonprofits.length > 0 && (
          <div className="space-y-4">
            {nonprofits.map((np) => (
              <article
                key={np.id}
                className="rounded-xl border border-slate-200 bg-white p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-semibold">{np.name}</h2>
                    <p className="text-sm text-slate-500">
                      {np.contact_name || "No contact name"} · {np.phone}
                    </p>
                  </div>
                  <div className="text-right text-sm">
                    <p className="font-medium text-slate-700">
                      Verified: {daysAgo(np.last_verified_at)}
                    </p>
                    <p className="text-slate-500">
                      Last attempt: {daysAgo(np.last_attempted_at)}
                    </p>
                  </div>
                </div>

                <dl className="mt-4 grid gap-3 text-sm md:grid-cols-2">
                  <div>
                    <dt className="font-medium text-slate-500">Location</dt>
                    <dd>{np.location || "-"}</dd>
                  </div>
                  <div>
                    <dt className="font-medium text-slate-500">
                      Operational status
                    </dt>
                    <dd>
                      {np.operational_status === null
                        ? "Unknown"
                        : np.operational_status
                          ? "Operational"
                          : "Not operational"}
                    </dd>
                  </div>
                  <div>
                    <dt className="font-medium text-slate-500">
                      Receiving hours
                    </dt>
                    <dd>{np.receiving_hours || "-"}</dd>
                  </div>
                  <div>
                    <dt className="font-medium text-slate-500">
                      Storage capacity
                    </dt>
                    <dd>{np.storage_capacity || "-"}</dd>
                  </div>
                  <div className="md:col-span-2">
                    <dt className="font-medium text-slate-500">Needs</dt>
                    <dd>
                      {np.needs.length === 0 ? (
                        "-"
                      ) : (
                        <ul className="list-disc pl-5 space-y-1">
                          {np.needs.map((need, index) => (
                            <li key={index}>
                              {need.description || need.type || "Need"}
                              {need.urgency ? ` (${need.urgency})` : ""}
                            </li>
                          ))}
                        </ul>
                      )}
                    </dd>
                  </div>
                </dl>
              </article>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
