import { useEffect, useState } from "react";

import { api, WS_URL } from "../api/client";

const IN_PROGRESS = new Set(["PENDING", "QUEUED", "RUNNING"]);

/**
 * Live status of one submission. Uses the WebSocket for push updates and
 * falls back to polling the REST API if the socket closes before a verdict.
 */
export function useSubmissionSocket(submissionId) {
  const [event, setEvent] = useState(null);

  useEffect(() => {
    setEvent(null);
    if (!submissionId) return undefined;
    let finished = false;
    let pollTimer = null;
    let cancelled = false;

    const update = (payload) => {
      if (cancelled || !payload?.status) return;
      setEvent((previous) => ({ ...(previous || {}), ...payload }));
      if (!IN_PROGRESS.has(payload.status)) finished = true;
    };

    const poll = async () => {
      if (cancelled || finished) return;
      try {
        const { data } = await api.get(`/submissions/${submissionId}`);
        update({ ...data, type: IN_PROGRESS.has(data.status) ? "status" : "verdict" });
      } catch {
        // keep polling; a transient error should not end the wait
      }
      if (!finished && !cancelled) pollTimer = setTimeout(poll, 2000);
    };

    const socket = new WebSocket(`${WS_URL}/ws/submissions/${submissionId}`);
    socket.onmessage = (message) => update(JSON.parse(message.data));
    socket.onclose = () => {
      if (!finished) poll();
    };

    return () => {
      cancelled = true;
      clearTimeout(pollTimer);
      socket.close();
    };
  }, [submissionId]);

  return event;
}
