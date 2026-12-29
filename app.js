import { compare } from "./score.js";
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
function show() {
  const {score, found, missing} = compare(...["job", "summary", "skills", "experience"].map(id => get(id).value));
  get("score").textContent = found.length || missing.length ? score + " / 100" : "Add a job description";
  chips("found",found);
  chips("missing",missing);
}
get("run").onclick = () => {
  show();
  if (innerWidth <= 720) get("score").scrollIntoView({block:"center"});
};
get("reset").onclick = () => {
  document.querySelectorAll("textarea").forEach(input => input.value = input.defaultValue);
  show();
};
document.querySelectorAll("textarea").forEach(input => input.onchange = show);
show();
