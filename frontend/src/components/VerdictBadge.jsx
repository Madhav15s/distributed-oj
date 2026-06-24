const tone = {
  ACCEPTED: "bg-emerald-100 text-emerald-800",
  WRONG_ANSWER: "bg-rose-100 text-rose-800",
  TLE: "bg-amber-100 text-amber-800",
  MLE: "bg-amber-100 text-amber-800",
  RE: "bg-rose-100 text-rose-800",
  CE: "bg-orange-100 text-orange-800",
  SYSTEM_ERROR: "bg-zinc-200 text-zinc-800",
  RUNNING: "bg-sky-100 text-sky-800",
  QUEUED: "bg-zinc-100 text-zinc-700",
  PENDING: "bg-zinc-100 text-zinc-700",
};

export default function VerdictBadge({ value }) {
  const label = value || "PENDING";
  return <span className={`badge ${tone[label] || tone.PENDING}`}>{label.replace("_", " ")}</span>;
}
