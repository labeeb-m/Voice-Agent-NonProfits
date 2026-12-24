"use client";

import { useCallback, useEffect, useRef, useState } from "react";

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

type QueueItem = Nonprofit & {
  cooling_down: boolean;
  available_at: string | null;
  in_queue: boolean;
};

type CallRecord = {
  id: string;
  nonprofit_id: string;
  status: string;
  outcome: string | null;
};

type TranscriptLine = {
  role: "agent" | "contact";
  text: string;
};

function hoursFromNow(value: string | null): string {
  if (!value) return "soon";
  const hours = Math.max(
    1,
    Math.ceil((new Date(value).getTime() - Date.now()) / 3_600_000)
  );
  return hours === 1 ? "in 1 hour" : `in ${hours} hours`;
}

function daysAgo(value: string | null): string {
  if (!value) return "Never";
  const days = Math.floor(
    (Date.now() - new Date(value).getTime()) / 86_400_000
  );
  if (days <= 0) return "Today";
  return days === 1 ? "1 day ago" : `${days} days ago`;
}

function buildSimulatedTranscript(np: Nonprofit): TranscriptLine[] {
  const contact = np.contact_name || "the team";
  const needs =
    np.needs.length > 0
      ? np.needs
          .map((n) => n.description || n.type || "support")
          .join(", ")
      : "no current needs";

  return [
    { role: "agent", text: `Hello, am I speaking with ${contact}?` },
    { role: "contact", text: `Yes, this is ${contact}.` },
    {
      role: "agent",
      text: `I'm calling to check that the details we have for ${np.name} are still correct.`,
    },
    {
      role: "agent",
      text: `Are you still located at ${np.location || "the current address"}?`,
    },
    { role: "contact", text: "Yes, that's right." },
    {
      role: "agent",
      text: `Do you still receive donations during ${np.receiving_hours || "your usual hours"}?`,
    },
    { role: "contact", text: "Yes, those hours are still correct." },
    {
      role: "agent",
      text: `Are your current needs still: ${needs}?`,
    },
    { role: "contact", text: "Yes, those are still our needs." },
    {
      role: "agent",
      text: "Thank you. That is all I needed. Have a good day.",
    },
  ];
}

export default function DashboardPage() {
  const [allNonprofits, setAllNonprofits] = useState<Nonprofit[]>([]);
  const [staleResults, setStaleResults] = useState<QueueItem[]>([]);
  const [showStale, setShowStale] = useState(false);
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [recent, setRecent] = useState<Nonprofit[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [staleLoading, setStaleLoading] = useState(false);
  const [addingId, setAddingId] = useState<string | null>(null);

  const [callTarget, setCallTarget] = useState<Nonprofit | null>(null);
  const [callRecord, setCallRecord] = useState<CallRecord | null>(null);
  const [transcript, setTranscript] = useState<TranscriptLine[]>([]);
  const [shownLines, setShownLines] = useState(0);
  const [startingCall, setStartingCall] = useState(false);
  const [endingCall, setEndingCall] = useState(false);
  const transcriptEndRef = useRef<HTMLDivElement | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [allRes, queueRes, recentRes] = await Promise.all([
        fetch(`${BACKEND_URL}/api/nonprofits`),
        fetch(`${BACKEND_URL}/api/queue`),
        fetch(`${BACKEND_URL}/api/nonprofits/recent`),
      ]);
      if (!allRes.ok) throw new Error(`Request failed (${allRes.status})`);
      if (!queueRes.ok) throw new Error(`Request failed (${queueRes.status})`);
      if (!recentRes.ok) throw new Error(`Request failed (${recentRes.status})`);
      setAllNonprofits(await allRes.json());
      setQueue(await queueRes.json());
      setRecent(await recentRes.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load data");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadStale = useCallback(async () => {
    const res = await fetch(`${BACKEND_URL}/api/nonprofits/stale`);
    if (!res.ok) throw new Error(`Request failed (${res.status})`);
    setStaleResults(await res.json());
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const findStale = async () => {
    setStaleLoading(true);
    setError(null);
    try {
      await loadStale();
      setShowStale(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not find stale data");
    } finally {
      setStaleLoading(false);
    }
  };

  const showAll = async () => {
    setStaleLoading(true);
    setError(null);
    try {
      await load();
      setShowStale(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load data");
    } finally {
      setStaleLoading(false);
    }
  };

  const addToQueue = async (np: Nonprofit) => {
    setAddingId(np.id);
    setError(null);
    try {
      const res = await fetch(`${BACKEND_URL}/api/queue`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ nonprofit_id: np.id }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Request failed (${res.status})`);
      }
      await Promise.all([loadStale(), load()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add to queue");
    } finally {
      setAddingId(null);
    }
  };

  useEffect(() => {
    if (shownLines >= transcript.length) return;
    const timer = setTimeout(() => setShownLines((n) => n + 1), 1200);
    return () => clearTimeout(timer);
  }, [shownLines, transcript.length]);

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [shownLines]);

  const startCall = async (np: Nonprofit) => {
    setStartingCall(true);
    setError(null);
    try {
      const res = await fetch(`${BACKEND_URL}/api/calls`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ nonprofit_id: np.id }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Request failed (${res.status})`);
      }
      const call: CallRecord = await res.json();
      setCallTarget(np);
      setCallRecord(call);
      setTranscript(buildSimulatedTranscript(np));
      setShownLines(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start call");
    } finally {
      setStartingCall(false);
    }
  };

  const endCall = async () => {
    if (!callRecord) return;
    setEndingCall(true);
    setError(null);
    try {
      const res = await fetch(
        `${BACKEND_URL}/api/calls/${callRecord.id}/end`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            outcome: "completed",
            transcript: transcript.slice(0, shownLines),
          }),
        }
      );
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Request failed (${res.status})`);
      }
      setCallTarget(null);
      setCallRecord(null);
      setTranscript([]);
      setShownLines(0);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not end call");
    } finally {
      setEndingCall(false);
    }
  };

  const profileRows = showStale ? staleResults : allNonprofits;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="max-w-6xl mx-auto px-6 py-5 flex items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold tracking-tight">
              Nonprofit Verification Agent
            </h1>
            <p className="text-sm text-slate-500">
              Call stale profiles and keep their data fresh
            </p>
          </div>
          <button
            type="button"
            onClick={showStale ? showAll : findStale}
            disabled={staleLoading || loading}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
          >
            {staleLoading
              ? "Checking..."
              : showStale
                ? "Show all non-profits"
                : "Find stale non-profits"}
          </button>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-6 py-8 space-y-10">
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 text-red-700 px-4 py-3 text-sm">
            {error}. Check that the backend runs on {BACKEND_URL}.
          </div>
        )}

        {loading && <p className="text-slate-500">Loading non-profits...</p>}

        {!loading && (
          <>
            <section>
              <h2 className="text-lg font-semibold">
                {showStale ? "Stale Non-Profits" : "All Non-Profits"}
              </h2>
              <p className="mb-4 text-sm text-slate-500">
                {showStale
                  ? "Profiles the algorithm flagged as stale (not verified in 90 days or more). Add them to the queue to call them."
                  : "Every stored profile, most stale first."}
              </p>
              <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-100 text-slate-600">
                    <tr>
                      <th className="px-5 py-3 font-medium">Nonprofit</th>
                      <th className="px-5 py-3 font-medium">Contact</th>
                      <th className="px-5 py-3 font-medium">Last verified</th>
                      {showStale && (
                        <th className="px-5 py-3 font-medium text-right">
                          Action
                        </th>
                      )}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {profileRows.length === 0 && (
                      <tr>
                        <td
                          colSpan={showStale ? 4 : 3}
                          className="px-5 py-6 text-slate-500"
                        >
                          {showStale
                            ? "No stale non-profits found."
                            : "No non-profits found."}
                        </td>
                      </tr>
                    )}
                    {profileRows.map((np) => (
                      <tr key={np.id}>
                        <td className="px-5 py-4">
                          <p className="font-medium">{np.name}</p>
                          <p className="text-xs text-slate-500">
                            {np.phone}
                          </p>
                        </td>
                        <td className="px-5 py-4 text-slate-600">
                          {np.contact_name || "-"}
                        </td>
                        <td className="px-5 py-4 text-slate-600">
                          {daysAgo(np.last_verified_at)}
                        </td>
                        {showStale && (
                          <td className="px-5 py-4 text-right">
                            <button
                              type="button"
                              onClick={() => addToQueue(np)}
                              disabled={
                                (np as QueueItem).in_queue ||
                                addingId === np.id
                              }
                              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-100 disabled:opacity-50"
                            >
                              {(np as QueueItem).in_queue
                                ? "In queue"
                                : addingId === np.id
                                  ? "Adding..."
                                  : "Add to verification queue"}
                            </button>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section>
              <h2 className="text-lg font-semibold">Verification Queue</h2>
              <p className="mb-4 text-sm text-slate-500">
                Profiles you added for a verification call.
              </p>
              <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-100 text-slate-600">
                    <tr>
                      <th className="px-5 py-3 font-medium">Nonprofit</th>
                      <th className="px-5 py-3 font-medium">Last verified</th>
                      <th className="px-5 py-3 font-medium text-right">
                        Action
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {queue.length === 0 && (
                      <tr>
                        <td colSpan={3} className="px-5 py-6 text-slate-500">
                          The queue is empty. Run the algorithm and add stale
                          non-profits to it.
                        </td>
                      </tr>
                    )}
                    {queue.map((np) => (
                      <tr key={np.id}>
                        <td className="px-5 py-4">
                          <p className="font-medium">{np.name}</p>
                          <p className="text-xs text-slate-500">
                            {np.contact_name || "No contact name"} · {np.phone}
                          </p>
                          {np.cooling_down && (
                            <p className="mt-1 inline-block rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">
                              Cooling down · last attempt{" "}
                              {daysAgo(np.last_attempted_at)}, available{" "}
                              {hoursFromNow(np.available_at)}
                            </p>
                          )}
                        </td>
                        <td className="px-5 py-4 text-slate-600">
                          {daysAgo(np.last_verified_at)}
                        </td>
                        <td className="px-5 py-4 text-right">
                          <button
                            type="button"
                            onClick={() => startCall(np)}
                            disabled={
                              startingCall ||
                              callRecord !== null ||
                              np.cooling_down
                            }
                            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
                          >
                            {np.cooling_down ? "Cooling down" : "Start call"}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section>
              <h2 className="text-lg font-semibold">Recently Verified</h2>
              <p className="mb-4 text-sm text-slate-500">
                Profiles verified within the last 90 days, newest first.
              </p>
              <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-100 text-slate-600">
                    <tr>
                      <th className="px-5 py-3 font-medium">Nonprofit</th>
                      <th className="px-5 py-3 font-medium">Contact</th>
                      <th className="px-5 py-3 font-medium">Last verified</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {recent.length === 0 && (
                      <tr>
                        <td colSpan={3} className="px-5 py-6 text-slate-500">
                          No recently verified non-profits.
                        </td>
                      </tr>
                    )}
                    {recent.map((np) => (
                      <tr key={np.id}>
                        <td className="px-5 py-4 font-medium">{np.name}</td>
                        <td className="px-5 py-4 text-slate-600">
                          {np.contact_name || "-"}
                        </td>
                        <td className="px-5 py-4 text-slate-600">
                          {daysAgo(np.last_verified_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}
      </main>

      {callTarget && callRecord && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="flex max-h-[85vh] w-full max-w-xl flex-col rounded-2xl bg-white shadow-xl">
            <div className="border-b border-slate-200 px-6 py-4">
              <h3 className="text-base font-semibold">
                Simulated call: {callTarget.name}
              </h3>
              <p className="text-xs text-slate-500">
                No real phone number is dialed. Dialing{" "}
                {callTarget.phone} (simulation).
              </p>
            </div>

            <div className="flex-1 space-y-3 overflow-y-auto px-6 py-4">
              {transcript.slice(0, shownLines).map((line, index) => (
                <div
                  key={index}
                  className={
                    line.role === "agent"
                      ? "ml-auto max-w-[85%] rounded-xl bg-slate-900 px-4 py-2 text-sm text-white"
                      : "mr-auto max-w-[85%] rounded-xl bg-slate-100 px-4 py-2 text-sm text-slate-800"
                  }
                >
                  <p className="mb-0.5 text-[10px] uppercase tracking-wide opacity-60">
                    {line.role === "agent"
                      ? "Agent"
                      : callTarget.contact_name || "Contact"}
                  </p>
                  {line.text}
                </div>
              ))}
              <div ref={transcriptEndRef} />
            </div>

            <div className="flex items-center justify-between border-t border-slate-200 px-6 py-4">
              <p className="text-xs text-slate-500">
                {shownLines < transcript.length
                  ? "Conversation in progress..."
                  : "Conversation finished."}
              </p>
              <button
                type="button"
                onClick={endCall}
                disabled={endingCall || shownLines === 0}
                className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-500 disabled:opacity-50"
              >
                {endingCall ? "Ending..." : "End call"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
