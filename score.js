const technical = ["python", "machine learning", "deep learning", "pytorch", "tensorflow", "langchain", "langgraph", "nlp", "data science", "ml", "ai", "scikit", "pandas", "numpy", "sql", "docker", "git", "api", "rag", "llm", "transformers", "opencv", "flask", "fastapi", "streamlit", "mlflow"];

// Mirror backend/app/services/ats_service.py.
export function compare(job, summary, skills, evidence) {
  const text = job.toLowerCase();
  const keywords = new Set(technical.filter(word => text.includes(word)));
  for (const match of text.matchAll(/\b[a-z][a-z0-9+#.]{2,}\b/g)) keywords.add(match[0]);
  const sections = [summary, skills, evidence].map(s => s.toLowerCase());
  const found = [], missing = [];
  let total = 0;
  for (const term of [...keywords].sort()) {
    const weight = sections.reduce((n,part,j) => n + (part.includes(term) ? [3,3,1][j] : 0),0);
    total += weight;
    (weight ? found : missing).push(term);
  }
  const score = keywords.size ? Math.min(95, Number((100 * (total / (7 * keywords.size))).toFixed(1))) : 0;
  return {score, found, missing};
}
