import { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  BarChart3,
  Database,
  Loader2,
  MessageSquareText,
  Play,
  Send,
  Sparkles,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

const SAMPLE_QUESTIONS = [
  "How many international students were in the Economics programme by year for the last 5 years?",
  "Show domestic and international enrolments by year.",
  "Show enrolments by faculty.",
  "Which programmes had the most students?",
  "Show Computer Science enrolments by year.",
  "Show enrolments by student category.",
];

const ASK_QUERY = `
  query Ask($question: String!) {
    ask(question: $question) {
      question
      sql
      columns
      rowsJson
      note
      chart {
        type
        x
        y
        series
      }
    }
  }
`;

const METADATA_QUERY = `
  query Metadata {
    metadata {
      rows
      totalEnrolled
      yearMin
      yearMax
      faculties
      programmes
      studentCategories
      studentOrigins
    }
  }
`;

async function graphqlRequest(query, variables = {}) {
  const response = await fetch(`${API_BASE}/graphql`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, variables }),
  });

  const payload = await response.json();
  if (!response.ok || payload.errors) {
    const message = payload.errors?.[0]?.message || `Request failed with ${response.status}`;
    throw new Error(message);
  }
  return payload.data;
}

function formatNumber(value) {
  if (value === null || value === undefined || value === "") return "-";
  if (typeof value === "number") return new Intl.NumberFormat().format(value);
  return value;
}

function buildChartData(rows, chart) {
  if (!chart?.x || !chart?.y || !rows.length) {
    return { data: [], seriesKeys: [] };
  }

  if (!chart.series) {
    return { data: rows, seriesKeys: [chart.y] };
  }

  const grouped = new Map();
  const seriesKeys = new Set();

  rows.forEach((row) => {
    const xValue = row[chart.x];
    const seriesValue = row[chart.series];
    seriesKeys.add(seriesValue);
    if (!grouped.has(xValue)) grouped.set(xValue, { [chart.x]: xValue });
    grouped.get(xValue)[seriesValue] = row[chart.y];
  });

  return {
    data: Array.from(grouped.values()),
    seriesKeys: Array.from(seriesKeys),
  };
}

function App() {
  const [question, setQuestion] = useState(SAMPLE_QUESTIONS[0]);
  const [result, setResult] = useState(null);
  const [metadata, setMetadata] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    graphqlRequest(METADATA_QUERY)
      .then((data) => setMetadata(data.metadata))
      .catch((err) => setError(err.message));
  }, []);

  async function ask(nextQuestion = question) {
    const trimmed = nextQuestion.trim();
    if (!trimmed) return;

    setQuestion(trimmed);
    setLoading(true);
    setError("");

    try {
      const data = await graphqlRequest(ASK_QUERY, { question: trimmed });
      const answer = data.ask;
      setResult({
        ...answer,
        rows: JSON.parse(answer.rowsJson),
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const chartState = useMemo(() => buildChartData(result?.rows || [], result?.chart), [result]);
  const hasRows = Boolean(result?.rows?.length);

  return (
    <main className="app-shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">AUT AI Acceleration Centre</p>
          <h1>AUT Chat</h1>
        </div>
        <div className="status-pill">
          <Sparkles size={16} />
          GraphQL LLM
        </div>
      </header>

      <section className="metrics-strip" aria-label="Dataset summary">
        <Metric icon={<Database size={18} />} label="Rows" value={metadata?.rows} />
        <Metric icon={<BarChart3 size={18} />} label="Enrolments" value={metadata?.totalEnrolled} />
        <Metric label="Years" value={metadata ? `${metadata.yearMin}-${metadata.yearMax}` : undefined} />
        <Metric label="Faculties" value={metadata?.faculties?.length} />
      </section>

      <section className="workspace">
        <aside className="query-panel">
          <div className="panel-title">
            <MessageSquareText size={18} />
            Ask the data
          </div>

          <form
            onSubmit={(event) => {
              event.preventDefault();
              ask();
            }}
          >
            <textarea
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              rows={5}
              placeholder="Ask about enrolments, programmes, faculties, student origins, or trends."
            />
            <button className="primary-button" type="submit" disabled={loading}>
              {loading ? <Loader2 className="spin" size={17} /> : <Send size={17} />}
              Run query
            </button>
          </form>

          <div className="samples">
            {SAMPLE_QUESTIONS.map((sample) => (
              <button
                key={sample}
                type="button"
                className="sample-button"
                onClick={() => ask(sample)}
                disabled={loading}
              >
                <Play size={14} />
                <span>{sample}</span>
              </button>
            ))}
          </div>
        </aside>

        <section className="results-panel">
          {error && (
            <div className="error-banner">
              <AlertCircle size={18} />
              {error}
            </div>
          )}

          {!result && !error && (
            <div className="empty-state">
              <BarChart3 size={34} />
              <span>Choose a sample or ask a question.</span>
            </div>
          )}

          {result && (
            <>
              <div className="result-header">
                <div>
                  <p className="eyebrow">Generated answer</p>
                  <h2>{result.question}</h2>
                </div>
                <span>{result.rows.length} rows</span>
              </div>

              {result.note && <div className="note-banner">{result.note}</div>}

              <div className="chart-frame">
                {hasRows ? (
                  <ResponsiveContainer width="100%" height={320}>
                    {result.chart?.type === "line" ? (
                      <LineChart data={chartState.data}>
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis dataKey={result.chart.x} />
                        <YAxis />
                        <Tooltip formatter={formatNumber} />
                        <Legend />
                        {chartState.seriesKeys.map((key) => (
                          <Line key={key} type="monotone" dataKey={key} strokeWidth={2.5} />
                        ))}
                      </LineChart>
                    ) : (
                      <BarChart data={chartState.data}>
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis dataKey={result.chart?.x} />
                        <YAxis />
                        <Tooltip formatter={formatNumber} />
                        <Legend />
                        {chartState.seriesKeys.map((key) => (
                          <Bar key={key} dataKey={key} radius={[4, 4, 0, 0]} />
                        ))}
                      </BarChart>
                    )}
                  </ResponsiveContainer>
                ) : (
                  <div className="empty-state compact">No rows returned.</div>
                )}
              </div>

              <details className="sql-box">
                <summary>Generated SQL</summary>
                <pre>{result.sql}</pre>
              </details>

              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      {result.columns.map((column) => (
                        <th key={column}>{column}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {result.rows.map((row, rowIndex) => (
                      <tr key={`${rowIndex}-${JSON.stringify(row)}`}>
                        {result.columns.map((column) => (
                          <td key={column}>{formatNumber(row[column])}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>
      </section>
    </main>
  );
}

function Metric({ icon, label, value }) {
  return (
    <div className="metric">
      <div className="metric-icon">{icon}</div>
      <span>{label}</span>
      <strong>{value === undefined || value === null ? "-" : formatNumber(value)}</strong>
    </div>
  );
}

export default App;
