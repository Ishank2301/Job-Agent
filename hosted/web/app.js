async function post(path, values) {
  const res = await fetch('/api/' + path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(values)});
  if (!res.ok) {
    const detail = (await res.json().catch(() => ({}))).detail;
    throw new Error(typeof detail === 'string' ? detail : 'Service unavailable. Please retry.');
  }
  return res.json();
}
const get = id => document.getElementById(id);
function chips(id, items) {
  const list = get(id);
  list.replaceChildren();
  for (const word of items) {
    const span = document.createElement("span");
    span.textContent = word;
    list.append(span);
  }
  if (!items.length) list.textContent = "None";
}
get("run").onclick = async () => {
  const values = Object.fromEntries(["job","summary","skills","experience"].map(id => [id, get(id).value]));
  if (!values.job.trim()) {get('score').textContent='Add a job description'; return;}
  get("run").disabled = get("reset").disabled = true;
  get("score").textContent = "Scoring…";
  try {
    const result = await post("score", values);
    get("score").textContent = result.score + " / 100";
    chips("found",result.found);
    chips("missing",result.missing);
  } catch { get("score").textContent = "Could not score. Try again."; chips("found", []); chips("missing", []); }
  finally { get("run").disabled = get("reset").disabled = false; }
};
get("reset").onclick = () => {
  document.querySelectorAll("textarea").forEach(input => input.value = "");
  ["found","missing","score"].forEach(id=>get(id).replaceChildren());
};
