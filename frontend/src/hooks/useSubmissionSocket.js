import { useEffect, useState } from "react";

import { WS_URL } from "../api/client";

export function useSubmissionSocket(submissionId) {
  const [event, setEvent] = useState(null);

  useEffect(() => {
    if (!submissionId) return undefined;
    const socket = new WebSocket(`${WS_URL}/ws/submissions/${submissionId}`);
    socket.onmessage = (message) => setEvent(JSON.parse(message.data));
    return () => socket.close();
  }, [submissionId]);

  return event;
}
