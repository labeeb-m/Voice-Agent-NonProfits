"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { encodeWav } from "@/lib/voice";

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

type FieldStatus = "unconfirmed" | "confirmed" | "unknown";

type AgentState = {
  checklist: Record<string, boolean>;
  field_status: Record<string, FieldStatus>;
  collected_data: Record<string, unknown>;
  complete: boolean;
};

type CallRecord = {
  id: string;
  nonprofit_id: string;
  status: string;
  outcome: string | null;
  transcript: TranscriptLine[];
  agent_state: AgentState | null;
};

type MessageResponse = {
  reply: string;
  state: AgentState;
  complete: boolean;
  transcript: TranscriptLine[];
  call_ended: boolean;
  outcome: string | null;
};

type TranscriptLine = {
  role: "agent" | "contact";
  text: string;
};

type Persona =
  | "cooperative"
  | "vague"
  | "rambling"
  | "hostile"
  | "changed_circumstances";

type SimulationCheck = {
  name: string;
  passed: boolean;
  detail: string;
};

type SimulationReport = {
  call_id: string;
  nonprofit_id: string;
  nonprofit_name: string;
  persona: Persona;
  status: string;
  outcome: string | null;
  successful: boolean;
  passed: boolean;
  checks: SimulationCheck[];
  transcript: TranscriptLine[];
  agent_state: AgentState;
  verification_result: Record<string, unknown> | null;
  expected_facts: Record<string, unknown>;
  ended_by_agent: boolean;
};

const CHECKLIST_LABELS: Record<string, string> = {
  contact_verified: "Contact verified",
  operational_status: "Operational status",
  location: "Location",
  needs: "Needs",
  storage_capacity: "Storage capacity",
  receiving_hours: "Receiving hours",
};

const PERSONAS: { value: Persona; label: string; description: string }[] = [
  {
    value: "cooperative",
    label: "Cooperative",
    description: "Answers everything clearly.",
  },
  {
    value: "vague",
    label: "Vague",
    description: "Gives incomplete answers and needs follow-up questions.",
  },
  {
    value: "rambling",
    label: "Rambling",
    description: "Goes off-topic often.",
  },
  {
    value: "hostile",
    label: "Hostile",
    description: "Does not want to answer questions.",
  },
  {
    value: "changed_circumstances",
    label: "Changed circumstances",
    description: "Reports information different from the existing profile.",
  },
];

function personaLabel(value: string): string {
  return PERSONAS.find((item) => item.value === value)?.label || value;
}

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
  const [agentState, setAgentState] = useState<AgentState | null>(null);
  const [contactMessage, setContactMessage] = useState("");
  const [startingCall, setStartingCall] = useState(false);
  const [sendingMessage, setSendingMessage] = useState(false);
  const [endingCall, setEndingCall] = useState(false);
  const [persona, setPersona] = useState<Persona>("cooperative");
  const [simulatingId, setSimulatingId] = useState<string | null>(null);
  const [simulationReport, setSimulationReport] =
    useState<SimulationReport | null>(null);
  const transcriptEndRef = useRef<HTMLDivElement | null>(null);

  const [voiceOn, setVoiceOn] = useState(false);
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);
  const speechTokenRef = useRef(0);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const discardRecordingRef = useRef(false);

  useEffect(() => {
    return () => {
      speechTokenRef.current += 1;
      audioRef.current?.pause();
      audioRef.current = null;
      if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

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
    transcriptEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [transcript.length, sendingMessage]);

  const stopSpeaking = () => {
    speechTokenRef.current += 1;
    const audio = audioRef.current;
    if (audio) {
      audio.onended = null;
      audio.onerror = null;
      audio.pause();
      audioRef.current = null;
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
    setSpeaking(false);
  };

  const speakReply = async (text: string) => {
    stopSpeaking();
    const token = speechTokenRef.current;
    setSpeaking(true);
    try {
      const res = await fetch(`${BACKEND_URL}/api/voice/speak`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Request failed (${res.status})`);
      }
      const blob = await res.blob();
      if (token !== speechTokenRef.current) return;
      const url = URL.createObjectURL(blob);
      audioUrlRef.current = url;
      const audio = new Audio(url);
      audioRef.current = audio;
      audio.onended = () => {
        if (token === speechTokenRef.current) stopSpeaking();
      };
      audio.onerror = () => {
        if (token === speechTokenRef.current) {
          stopSpeaking();
          setError("Could not play the agent audio.");
        }
      };
      await audio.play();
    } catch (err) {
      if (token === speechTokenRef.current) {
        stopSpeaking();
        setError(
          err instanceof Error ? err.message : "Could not play the agent reply."
        );
      }
    }
  };

  const runSimulation = async (np: Nonprofit) => {
    setSimulatingId(np.id);
    setError(null);
    try {
      const res = await fetch(`${BACKEND_URL}/api/simulations/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ nonprofit_id: np.id, persona }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Request failed (${res.status})`);
      }
      const report: SimulationReport = await res.json();
      setSimulationReport(report);
      await load();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not run the simulation"
      );
    } finally {
      setSimulatingId(null);
    }
  };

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
      setTranscript(call.transcript || []);
      setAgentState(call.agent_state);
      setContactMessage("");
      if (voiceOn && call.transcript?.length) {
        const opening = call.transcript[call.transcript.length - 1];
        if (opening.role === "agent") void speakReply(opening.text);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start call");
    } finally {
      setStartingCall(false);
    }
  };

  const submitContactText = async (rawText: string) => {
    const text = rawText.trim();
    if (!callRecord || !text || sendingMessage) return;
    setSendingMessage(true);
    setError(null);
    try {
      const res = await fetch(
        `${BACKEND_URL}/api/calls/${callRecord.id}/messages`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: text }),
        }
      );
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Request failed (${res.status})`);
      }
      const data: MessageResponse = await res.json();
      setTranscript(data.transcript);
      setAgentState(data.state);
      setCallRecord((current) =>
        current
          ? {
              ...current,
              transcript: data.transcript,
              status: data.call_ended ? "ended" : current.status,
              outcome: data.call_ended ? data.outcome : current.outcome,
            }
          : current
      );
      setContactMessage("");
      if (voiceOn && data.reply) void speakReply(data.reply);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send message");
    } finally {
      setSendingMessage(false);
    }
  };

  const sendMessage = async (event: React.FormEvent) => {
    event.preventDefault();
    await submitContactText(contactMessage);
  };

  const cancelRecording = () => {
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      discardRecordingRef.current = true;
      recorderRef.current.stop();
    }
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  };

  const handleVoiceRecording = async (blob: Blob) => {
    setTranscribing(true);
    setError(null);
    try {
      const wav = await encodeWav(blob);
      const form = new FormData();
      form.append("file", wav, "speech.wav");
      const res = await fetch(`${BACKEND_URL}/api/voice/transcribe`, {
        method: "POST",
        body: form,
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Request failed (${res.status})`);
      }
      const data: { text: string } = await res.json();
      const text = (data.text || "").trim();
      if (!text) {
        setError("No speech was detected. Try again.");
        return;
      }
      setContactMessage(text);
      await submitContactText(text);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not transcribe the audio."
      );
    } finally {
      setTranscribing(false);
    }
  };

  const toggleRecording = async () => {
    if (recording) {
      recorderRef.current?.stop();
      return;
    }
    if (!voiceOn || !callRecord || sendingMessage || transcribing) return;
    stopSpeaking();
    setError(null);
    try {
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
        throw new Error("Voice input is not supported in this browser.");
      }
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const options: MediaRecorderOptions = MediaRecorder.isTypeSupported(
        "audio/webm"
      )
        ? { mimeType: "audio/webm" }
        : {};
      const recorder = new MediaRecorder(stream, options);
      chunksRef.current = [];
      discardRecordingRef.current = false;
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onstop = () => {
        setRecording(false);
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        recorderRef.current = null;
        const blob = new Blob(chunksRef.current, {
          type: recorder.mimeType || "audio/webm",
        });
        chunksRef.current = [];
        if (discardRecordingRef.current) {
          discardRecordingRef.current = false;
          return;
        }
        if (blob.size > 0) void handleVoiceRecording(blob);
      };
      recorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch (err) {
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
      const name = err instanceof DOMException ? err.name : "";
      setError(
        name === "NotAllowedError" || name === "SecurityError"
          ? "Microphone access was blocked. Allow the microphone in the browser and try again."
          : err instanceof Error
            ? err.message
            : "Could not use the microphone."
      );
    }
  };

  const toggleVoice = () => {
    if (voiceOn) {
      stopSpeaking();
      cancelRecording();
    }
    setVoiceOn(!voiceOn);
  };

  const endCall = async () => {
    if (!callRecord) return;
    cancelRecording();
    stopSpeaking();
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
            transcript,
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
      setAgentState(null);
      setContactMessage("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not end call");
    } finally {
      setEndingCall(false);
    }
  };

  const closeEndedCall = async () => {
    cancelRecording();
    stopSpeaking();
    setCallTarget(null);
    setCallRecord(null);
    setTranscript([]);
    setAgentState(null);
    setContactMessage("");
    await load();
  };

  const callEnded = callRecord !== null && callRecord.status !== "in_progress";
  const callSuccessful = callRecord?.outcome === "completed";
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
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-slate-500">
                  Profiles you added for a verification call. Run a simulated
                  call to test the agent with a second AI representative.
                </p>
                <label className="flex items-center gap-2 text-sm text-slate-600">
                  Simulated persona
                  <select
                    value={persona}
                    onChange={(event) =>
                      setPersona(event.target.value as Persona)
                    }
                    disabled={simulatingId !== null}
                    className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-800 disabled:opacity-50"
                  >
                    {PERSONAS.map((item) => (
                      <option
                        key={item.value}
                        value={item.value}
                        title={item.description}
                      >
                        {item.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <p className="mb-4 text-xs text-slate-500">
                {PERSONAS.find((item) => item.value === persona)?.description}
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
                        <td className="px-5 py-4">
                          <div className="flex justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => startCall(np)}
                              disabled={
                                startingCall ||
                                simulatingId !== null ||
                                callRecord !== null ||
                                np.cooling_down
                              }
                              className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
                            >
                              {np.cooling_down ? "Cooling down" : "Start call"}
                            </button>
                            <button
                              type="button"
                              onClick={() => void runSimulation(np)}
                              disabled={
                                simulatingId !== null ||
                                startingCall ||
                                callRecord !== null
                              }
                              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-100 disabled:opacity-50"
                              title={`Run an automated call with the ${personaLabel(persona)} persona`}
                            >
                              {simulatingId === np.id
                                ? "Simulating..."
                                : "Simulate"}
                            </button>
                          </div>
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
          <div className="flex max-h-[88vh] w-full max-w-2xl flex-col rounded-2xl bg-white shadow-xl">
            <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-6 py-4">
              <div>
                <h3 className="text-base font-semibold">
                  Agent call: {callTarget.name}
                </h3>
                <p className="text-xs text-slate-500">
                  Text or voice conversation with the AI agent. No real phone
                  number is dialed.
                </p>
              </div>
              {!callEnded && (
                <button
                  type="button"
                  onClick={toggleVoice}
                  disabled={recording || transcribing}
                  aria-pressed={voiceOn}
                  className={`shrink-0 rounded-lg border px-3 py-1.5 text-xs font-medium disabled:opacity-50 ${
                    voiceOn
                      ? "border-slate-900 bg-slate-900 text-white hover:bg-slate-700"
                      : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  {voiceOn ? "Voice: on" : "Voice: off"}
                </button>
              )}
            </div>

            {agentState && (
              <div className="border-b border-slate-200 bg-slate-50 px-6 py-3">
                <p className="mb-2 text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                  Verification checklist
                </p>
                <div className="flex flex-wrap gap-2">
                  {Object.entries(CHECKLIST_LABELS).map(([field, label]) => {
                    const status =
                      agentState.field_status[field] || "unconfirmed";
                    const color =
                      status === "confirmed"
                        ? "bg-green-100 text-green-800"
                        : status === "unknown"
                          ? "bg-slate-200 text-slate-700"
                          : "bg-amber-100 text-amber-800";
                    return (
                      <span
                        key={field}
                        className={`rounded px-2 py-0.5 text-xs font-medium ${color}`}
                        title={
                          status === "confirmed"
                            ? "Confirmed"
                            : status === "unknown"
                              ? "Unknown"
                              : "Not answered yet"
                        }
                      >
                        {label}: {status}
                      </span>
                    );
                  })}
                </div>
              </div>
            )}

            <div className="flex-1 space-y-3 overflow-y-auto px-6 py-4">
              {transcript.map((line, index) => (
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
              {sendingMessage && (
                <p className="mr-auto text-xs text-slate-400">
                  Agent is thinking...
                </p>
              )}
              {recording && (
                <p className="mr-auto text-xs text-amber-700">
                  Listening... Click "Stop &amp; send" when you finish.
                </p>
              )}
              {transcribing && (
                <p className="mr-auto text-xs text-slate-400">
                  Transcribing...
                </p>
              )}
              {speaking && (
                <p className="ml-auto text-xs text-slate-400">
                  Agent is speaking...
                </p>
              )}
              <div ref={transcriptEndRef} />
            </div>

            {callEnded ? (
              <div
                className={`flex items-center justify-between gap-3 border-t px-6 py-3 ${
                  callSuccessful
                    ? "border-emerald-200 bg-emerald-50"
                    : "border-amber-200 bg-amber-50"
                }`}
              >
                <p
                  className={`text-xs font-medium ${
                    callSuccessful ? "text-emerald-800" : "text-amber-800"
                  }`}
                >
                  Call ended
                  {callRecord.outcome ? ` · outcome: ${callRecord.outcome}` : ""}
                  .{" "}
                  {callSuccessful
                    ? "The verification completed."
                    : "This was not a successful verification."}{" "}
                  The transcript and verification result are saved.
                </p>
                <button
                  type="button"
                  onClick={closeEndedCall}
                  className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700"
                >
                  Close
                </button>
              </div>
            ) : (
              <>
                {agentState?.complete && (
                  <p className="border-t border-green-200 bg-green-50 px-6 py-2 text-xs font-medium text-green-800">
                    All fields are resolved. The agent can end the call.
                  </p>
                )}

                <form
                  onSubmit={sendMessage}
                  className="flex items-center gap-2 border-t border-slate-200 px-6 py-4"
                >
                  <input
                    type="text"
                    value={contactMessage}
                    onChange={(event) => setContactMessage(event.target.value)}
                    placeholder="Type the contact's reply..."
                    disabled={sendingMessage || endingCall || recording}
                    className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-slate-500 disabled:opacity-50"
                  />
                  {voiceOn && (
                    <button
                      type="button"
                      onClick={() => void toggleRecording()}
                      disabled={sendingMessage || endingCall || transcribing}
                      className={`rounded-lg px-4 py-2 text-sm font-medium text-white disabled:opacity-50 ${
                        recording
                          ? "bg-amber-600 hover:bg-amber-500"
                          : "bg-slate-700 hover:bg-slate-600"
                      }`}
                    >
                      {recording ? "Stop & send" : "Speak"}
                    </button>
                  )}
                  <button
                    type="submit"
                    disabled={
                      sendingMessage ||
                      endingCall ||
                      recording ||
                      !contactMessage.trim()
                    }
                    className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
                  >
                    {sendingMessage ? "Sending..." : "Send"}
                  </button>
                  <button
                    type="button"
                    onClick={endCall}
                    disabled={
                      endingCall || sendingMessage || transcript.length === 0
                    }
                    className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-500 disabled:opacity-50"
                  >
                    {endingCall ? "Ending..." : "End call"}
                  </button>
                </form>
              </>
            )}
          </div>
        </div>
      )}

      {simulationReport && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="flex max-h-[88vh] w-full max-w-2xl flex-col rounded-2xl bg-white shadow-xl">
            <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-6 py-4">
              <div>
                <h3 className="text-base font-semibold">
                  Simulated call: {simulationReport.nonprofit_name}
                </h3>
                <p className="text-xs text-slate-500">
                  Persona: {personaLabel(simulationReport.persona)} · outcome:{" "}
                  {simulationReport.outcome || "none"} ·{" "}
                  {simulationReport.successful
                    ? "successful verification"
                    : "not a successful verification"}
                </p>
              </div>
              <span
                className={`shrink-0 rounded px-2 py-1 text-xs font-medium ${
                  simulationReport.passed
                    ? "bg-green-100 text-green-800"
                    : "bg-red-100 text-red-800"
                }`}
              >
                {simulationReport.passed
                  ? "All checks passed"
                  : "Some checks failed"}
              </span>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto px-6 py-4">
              <div>
                <p className="mb-2 text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                  Checks
                </p>
                <ul className="space-y-1">
                  {simulationReport.checks.map((check) => (
                    <li key={check.name} className="flex gap-2 text-sm">
                      <span
                        className={`shrink-0 font-semibold ${
                          check.passed ? "text-green-700" : "text-red-700"
                        }`}
                      >
                        {check.passed ? "PASS" : "FAIL"}
                      </span>
                      <span className="text-slate-700">
                        <span className="font-medium">{check.name}:</span>{" "}
                        {check.detail}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>

              <div>
                <p className="mb-2 text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                  Saved field status
                </p>
                <div className="flex flex-wrap gap-2">
                  {Object.entries(CHECKLIST_LABELS).map(([field, label]) => {
                    const status =
                      simulationReport.agent_state.field_status[field] ||
                      "unconfirmed";
                    const color =
                      status === "confirmed"
                        ? "bg-green-100 text-green-800"
                        : status === "unknown"
                          ? "bg-slate-200 text-slate-700"
                          : "bg-amber-100 text-amber-800";
                    return (
                      <span
                        key={field}
                        className={`rounded px-2 py-0.5 text-xs font-medium ${color}`}
                      >
                        {label}: {status}
                      </span>
                    );
                  })}
                </div>
              </div>

              <div>
                <p className="mb-2 text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                  Conversation
                </p>
                <div className="space-y-2">
                  {simulationReport.transcript.map((line, index) => (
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
                          : `Simulated rep (${personaLabel(simulationReport.persona)})`}
                      </p>
                      {line.text}
                    </div>
                  ))}
                </div>
              </div>
            </div>

            <div className="flex justify-end border-t border-slate-200 px-6 py-3">
              <button
                type="button"
                onClick={() => setSimulationReport(null)}
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
