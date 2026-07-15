import { useEffect, useMemo, useState } from "react";

import {
  analyzePost,
  checkHealth,
  getDashboardSummary,
  recommendHashtags
} from "./api.js";

const SAMPLE_POST = "AI tools are absolutely fire #AI #ChatGPT";

const DEFAULT_FORM = {
  raw_text: SAMPLE_POST,
  platform: "twitter",
  language: "en",
  country: "india",
  author_followers: 5000,
  latitude: 28.6139,
  longitude: 77.209
};

const PAGE_COPY = {
  dashboard: {
    title: "Social intelligence command center",
    copy: "Understand what is happening, why it is happening, and what action to take next."
  },
  analyze: {
    title: "Analyze campaign post",
    copy: "Predict sentiment, expected likes, expected shares, and recommended hashtags before posting."
  },
  hashtags: {
    title: "Hashtag workspace",
    copy: "Explore platform-specific hashtag recommendations powered by Apriori association rules."
  },
  login: {
    title: "Welcome back",
    copy: "Demo login keeps the dashboard flow polished while backend auth can be added later."
  },
  register: {
    title: "Create workspace account",
    copy: "Register a local demo account for presenting the product experience."
  }
};

function App() {
  const [activePage, setActivePage] = useState("dashboard");
  const [apiStatus, setApiStatus] = useState("checking");
  const [user, setUser] = useState(() => loadStoredUser());

  const [analysisForm, setAnalysisForm] = useState(DEFAULT_FORM);
  const [analysisResult, setAnalysisResult] = useState(null);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisError, setAnalysisError] = useState("");

  const [hashtagForm, setHashtagForm] = useState({
    platform: "linkedin",
    current_hashtags: "ai, chatgpt",
    limit: 10
  });
  const [hashtagResult, setHashtagResult] = useState(null);
  const [hashtagLoading, setHashtagLoading] = useState(false);
  const [hashtagError, setHashtagError] = useState("");

  const [dashboardData, setDashboardData] = useState(null);
  const [dashboardLoading, setDashboardLoading] = useState(false);
  const [dashboardError, setDashboardError] = useState("");

  useEffect(() => {
    checkHealth()
      .then(() => setApiStatus("online"))
      .catch(() => setApiStatus("offline"));
  }, []);

  useEffect(() => {
    if (activePage !== "dashboard") {
      return;
    }

    loadDashboard();

    const intervalId = window.setInterval(() => {
      loadDashboard();
    }, 10000);

    return () => window.clearInterval(intervalId);
  }, [activePage]);

  const pageCopy = PAGE_COPY[activePage];

  const parsedHashtags = useMemo(
    () =>
      hashtagForm.current_hashtags
        .split(",")
        .map((value) => value.trim().replace(/^#/, ""))
        .filter(Boolean),
    [hashtagForm.current_hashtags]
  );

  function updateAnalysisField(field, value) {
    setAnalysisForm((current) => ({
      ...current,
      [field]: value
    }));
  }

  async function loadDashboard() {
    setDashboardLoading(true);
    setDashboardError("");

    try {
      const result = await getDashboardSummary();
      setDashboardData(result);
    } catch (error) {
      setDashboardError(error.message);
    } finally {
      setDashboardLoading(false);
    }
  }

  async function handleAnalyze(event) {
    event.preventDefault();
    setAnalysisLoading(true);
    setAnalysisError("");

    try {
      const payload = normalizeAnalysisPayload(analysisForm);
      const result = await analyzePost(payload);
      setAnalysisResult(result);
    } catch (error) {
      setAnalysisError(error.message);
    } finally {
      setAnalysisLoading(false);
    }
  }

  async function handleRecommend(event) {
    event.preventDefault();
    setHashtagLoading(true);
    setHashtagError("");

    try {
      const result = await recommendHashtags({
        platform: hashtagForm.platform,
        current_hashtags: parsedHashtags,
        limit: Number(hashtagForm.limit) || 10
      });
      setHashtagResult(result);
    } catch (error) {
      setHashtagError(error.message);
    } finally {
      setHashtagLoading(false);
    }
  }

  function handleLogout() {
    localStorage.removeItem("social-dashboard-user");
    setUser(null);
    setActivePage("login");
  }

  return (
    <main className="app-shell">
      <section className="hero">
        <div>
          <p className="eyebrow">Social Media Intelligence</p>
          <h1>{pageCopy.title}</h1>
          <p className="hero-copy">{pageCopy.copy}</p>
        </div>

        <div className="hero-actions">
          <div className={`status-pill status-${apiStatus}`}>
            <span className="status-dot" />
            API {apiStatus}
          </div>
          {user ? (
            <button className="user-pill" onClick={handleLogout} type="button">
              {user.name || user.email} · logout
            </button>
          ) : (
            <button
              className="user-pill"
              onClick={() => setActivePage("login")}
              type="button"
            >
              sign in
            </button>
          )}
        </div>
      </section>

      <nav className="tabs" aria-label="Dashboard sections">
        <TabButton
          active={activePage === "dashboard"}
          onClick={() => setActivePage("dashboard")}
        >
          Dashboard
        </TabButton>
        <TabButton
          active={activePage === "analyze"}
          onClick={() => setActivePage("analyze")}
        >
          Analyze Post
        </TabButton>
        <TabButton
          active={activePage === "hashtags"}
          onClick={() => setActivePage("hashtags")}
        >
          Hashtags
        </TabButton>
        <TabButton
          active={activePage === "login"}
          onClick={() => setActivePage("login")}
        >
          Login
        </TabButton>
        <TabButton
          active={activePage === "register"}
          onClick={() => setActivePage("register")}
        >
          Register
        </TabButton>
      </nav>

      {activePage === "dashboard" && (
        <DashboardPage
          data={dashboardData}
          loading={dashboardLoading}
          error={dashboardError}
          onRefresh={loadDashboard}
        />
      )}

      {activePage === "analyze" && (
        <AnalyzePage
          form={analysisForm}
          result={analysisResult}
          loading={analysisLoading}
          error={analysisError}
          onChange={updateAnalysisField}
          onSubmit={handleAnalyze}
          onLoadSample={() => setAnalysisForm(DEFAULT_FORM)}
        />
      )}

      {activePage === "hashtags" && (
        <HashtagPage
          form={hashtagForm}
          parsedHashtags={parsedHashtags}
          result={hashtagResult}
          loading={hashtagLoading}
          error={hashtagError}
          setForm={setHashtagForm}
          onSubmit={handleRecommend}
        />
      )}

      {activePage === "login" && (
        <AuthPage
          mode="login"
          onModeChange={setActivePage}
          onAuth={(nextUser) => {
            saveStoredUser(nextUser);
            setUser(nextUser);
            setActivePage("dashboard");
          }}
        />
      )}

      {activePage === "register" && (
        <AuthPage
          mode="register"
          onModeChange={setActivePage}
          onAuth={(nextUser) => {
            saveStoredUser(nextUser);
            setUser(nextUser);
            setActivePage("dashboard");
          }}
        />
      )}
    </main>
  );
}

function DashboardPage({ data, loading, error, onRefresh }) {
  if (loading && !data) {
    return <EmptyState text="Loading dashboard metrics..." />;
  }

  if (error) {
    return (
      <section className="panel">
        <ErrorBox message={error} />
        <button className="button button-primary" onClick={onRefresh}>
          Retry dashboard
        </button>
      </section>
    );
  }

  if (!data) {
    return <EmptyState text="No dashboard data loaded yet." />;
  }

  return (
    <section className="dashboard-stack">
      <section className="story-kpi-grid">
        <KpiStoryCard
          label="Posts analyzed"
          value={formatNumber(data.total_posts)}
          helper="Stored social posts"
        />
        <KpiStoryCard
          label="Average sentiment"
          value={sentimentLabel(data.average_sentiment)}
          helper="From sentiment_analysis"
        />
        <KpiStoryCard
          label="Predicted reach"
          value={formatCompact(data.predicted_reach)}
          helper="Likes + shares"
        />
        <KpiStoryCard
          label="Trending platform"
          value={capitalize(data.trending_platform)}
          helper="Highest post volume"
        />
        <KpiStoryCard
          label="Top hashtag"
          value={data.top_hashtag || "-"}
          helper="Most frequent tag"
        />
      </section>

      <section className="dashboard-story-grid">
        <ChartPanel
          title="Sentiment trend"
          subtitle="Is audience tone improving?"
        >
          <SentimentTrendChart data={data.sentiment_trend} />
        </ChartPanel>

        <ChartPanel
          title="Sentiment distribution"
          subtitle="Positive vs neutral vs negative"
        >
          <SentimentDonut data={data.sentiment_counts} />
        </ChartPanel>
      </section>

      <section className="dashboard-story-grid">
        <ChartPanel
          title="Engagement analytics"
          subtitle="Which platform performs best?"
        >
          <EngagementBars data={data.avg_engagement_by_platform} />
        </ChartPanel>

        <ChartPanel
          title="Trending hashtags"
          subtitle="What conversations are rising?"
        >
          <BarList data={data.top_hashtags} prefix="#" />
        </ChartPanel>
      </section>

      <section className="chart-grid">
        <ChartPanel
          title="Geographic distribution"
          subtitle="Where conversations come from"
        >
          <BarList
            data={
              data.country_distribution.length
                ? data.country_distribution
                : [{ label: "country not captured yet", value: 0 }]
            }
          />
        </ChartPanel>

        <ChartPanel
          title="Language distribution"
          subtitle="Language feature coverage"
        >
          <SentimentDonut
            data={
              data.language_distribution.length
                ? data.language_distribution
                : [{ label: "language not captured yet", value: 0 }]
            }
          />
        </ChartPanel>
      </section>

      <section className="dashboard-story-grid">
        <ChartPanel
          title="Posting time heatmap"
          subtitle="When posts are entering the system"
        >
          <TimeHeatmap data={data.posting_hours} />
        </ChartPanel>

        <ChartPanel
          title="Recommendation engine"
          subtitle="Apriori rules by platform"
        >
          <BarList data={data.recommendation_rule_counts} />
        </ChartPanel>
      </section>

      <section className="panel viral-panel">
        <PanelHeader title="Top viral posts" subtitle="Highest likes + shares" />
        <ViralPostTable data={data.top_viral_posts} />
      </section>
    </section>
  );
}

function AnalyzePage({
  form,
  result,
  loading,
  error,
  onChange,
  onSubmit,
  onLoadSample
}) {
  return (
    <section className="workspace-grid">
      <form className="panel" onSubmit={onSubmit}>
        <PanelHeader
          title="Analyze campaign post"
          subtitle="Sentiment + engagement + hashtag suggestions"
        />

        <label className="field field-full">
          <span>Post text</span>
          <textarea
            value={form.raw_text}
            onChange={(event) => onChange("raw_text", event.target.value)}
            rows={7}
            placeholder="Write or paste a social media post..."
          />
        </label>

        <div className="form-grid">
          <SelectField
            label="Platform"
            value={form.platform}
            onChange={(value) => onChange("platform", value)}
            options={["twitter", "linkedin", "reddit"]}
          />
          <InputField
            label="Language"
            value={form.language}
            onChange={(value) => onChange("language", value)}
          />
          <InputField
            label="Country"
            value={form.country}
            onChange={(value) => onChange("country", value)}
          />
          <InputField
            label="Followers"
            type="number"
            value={form.author_followers}
            onChange={(value) => onChange("author_followers", value)}
          />
          <InputField
            label="Latitude"
            type="number"
            value={form.latitude}
            onChange={(value) => onChange("latitude", value)}
          />
          <InputField
            label="Longitude"
            type="number"
            value={form.longitude}
            onChange={(value) => onChange("longitude", value)}
          />
        </div>

        {error && <ErrorBox message={error} />}

        <div className="action-row">
          <button className="button button-primary" disabled={loading}>
            {loading ? "Analyzing..." : "Analyze post"}
          </button>
          <button
            className="button button-ghost"
            type="button"
            onClick={onLoadSample}
          >
            Load sample
          </button>
        </div>
      </form>

      <section className="panel result-panel">
        <PanelHeader
          title="Prediction result"
          subtitle="Compact response for campaign users"
        />

        {result ? (
          <AnalysisResult result={result} />
        ) : (
          <EmptyState text="Run analysis to see predictions here." />
        )}
      </section>
    </section>
  );
}

function HashtagPage({
  form,
  parsedHashtags,
  result,
  loading,
  error,
  setForm,
  onSubmit
}) {
  return (
    <section className="workspace-grid">
      <form className="panel" onSubmit={onSubmit}>
        <PanelHeader
          title="Hashtag recommender"
          subtitle="Platform-specific rules from historical hashtags"
        />

        <SelectField
          label="Platform"
          value={form.platform}
          onChange={(value) =>
            setForm((current) => ({
              ...current,
              platform: value
            }))
          }
          options={["twitter", "linkedin", "reddit"]}
        />

        <label className="field field-full">
          <span>Current hashtags</span>
          <input
            value={form.current_hashtags}
            onChange={(event) =>
              setForm((current) => ({
                ...current,
                current_hashtags: event.target.value
              }))
            }
            placeholder="ai, chatgpt"
          />
        </label>

        <InputField
          label="Limit"
          type="number"
          value={form.limit}
          onChange={(value) =>
            setForm((current) => ({
              ...current,
              limit: value
            }))
          }
        />

        <div className="chip-row">
          {parsedHashtags.map((hashtag) => (
            <span className="chip" key={hashtag}>
              #{hashtag}
            </span>
          ))}
        </div>

        {error && <ErrorBox message={error} />}

        <button className="button button-primary" disabled={loading}>
          {loading ? "Finding..." : "Recommend hashtags"}
        </button>
      </form>

      <section className="panel result-panel">
        <PanelHeader
          title="Recommended hashtags"
          subtitle="Confidence-first rule lookup"
        />

        {result ? (
          <HashtagResult result={result} />
        ) : (
          <EmptyState text="Enter hashtags to discover related tags." />
        )}
      </section>
    </section>
  );
}

function AuthPage({ mode, onModeChange, onAuth }) {
  const isRegister = mode === "register";
  const [form, setForm] = useState({
    name: "",
    email: "",
    password: ""
  });
  const [error, setError] = useState("");

  function updateField(field, value) {
    setForm((current) => ({
      ...current,
      [field]: value
    }));
  }

  function handleSubmit(event) {
    event.preventDefault();
    setError("");

    if (!form.email.trim() || !form.password.trim()) {
      setError("Email and password are required.");
      return;
    }

    if (isRegister && !form.name.trim()) {
      setError("Name is required for registration.");
      return;
    }

    onAuth({
      name: form.name.trim() || form.email.split("@")[0],
      email: form.email.trim()
    });
  }

  return (
    <section className="auth-shell">
      <form className="panel auth-card" onSubmit={handleSubmit}>
        <PanelHeader
          title={isRegister ? "Create account" : "Login"}
          subtitle="Frontend demo auth. Backend JWT auth can be added in the next phase."
        />

        {isRegister && (
          <InputField
            label="Name"
            value={form.name}
            onChange={(value) => updateField("name", value)}
          />
        )}

        <InputField
          label="Email"
          type="email"
          value={form.email}
          onChange={(value) => updateField("email", value)}
        />

        <InputField
          label="Password"
          type="password"
          value={form.password}
          onChange={(value) => updateField("password", value)}
        />

        {error && <ErrorBox message={error} />}

        <button className="button button-primary">
          {isRegister ? "Create account" : "Login"}
        </button>

        <p className="auth-switch">
          {isRegister ? "Already have an account?" : "New here?"}{" "}
          <button
            type="button"
            onClick={() => onModeChange(isRegister ? "login" : "register")}
          >
            {isRegister ? "Login" : "Register"}
          </button>
        </p>
      </form>
    </section>
  );
}

function SummaryCard({ label, value, helper }) {
  return (
    <article className="summary-card">
      <span>{label}</span>
      <strong>{value ?? "-"}</strong>
      <small>{helper}</small>
    </article>
  );
}

function KpiStoryCard({ label, value, helper }) {
  return (
    <article className="kpi-story-card">
      <span>{label}</span>
      <strong>{value || "-"}</strong>
      <small>{helper}</small>
    </article>
  );
}

function TabButton({ active, children, onClick }) {
  return (
    <button
      className={`tab-button ${active ? "tab-button-active" : ""}`}
      onClick={onClick}
      type="button"
    >
      {children}
    </button>
  );
}

function PanelHeader({ title, subtitle }) {
  return (
    <header className="panel-header">
      <h2>{title}</h2>
      <p>{subtitle}</p>
    </header>
  );
}

function InputField({ label, value, onChange, type = "text" }) {
  return (
    <label className="field">
      <span>{label}</span>
      <input
        type={type}
        value={value ?? ""}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}

function SelectField({ label, value, onChange, options }) {
  return (
    <label className="field">
      <span>{label}</span>
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {options.map((option) => (
          <option key={option} value={option}>
            {option}
          </option>
        ))}
      </select>
    </label>
  );
}

function AnalysisResult({ result }) {
  return (
    <div className="result-stack">
      <div>
        <h3>Cleaned text</h3>
        <p className="cleaned-text">{result.cleaned_text}</p>
      </div>

      <div className="result-grid">
        <ResultTile
          label="Sentiment"
          value={capitalize(result.sentiment.label)}
          helper={`${Math.round(result.sentiment.confidence * 100)}% confidence`}
        />
        <ResultTile
          label="Likes"
          value={formatNumber(result.engagement.predicted_likes)}
          helper="Predicted"
        />
        <ResultTile
          label="Shares"
          value={formatNumber(result.engagement.predicted_shares)}
          helper="Predicted"
        />
      </div>

      <div>
        <h3>Recommended hashtags</h3>
        <ChipList
          items={result.recommended_hashtags}
          emptyText="No high-confidence recommendations yet."
        />
      </div>
    </div>
  );
}

function HashtagResult({ result }) {
  return (
    <div className="result-stack">
      <div>
        <h3>Current hashtags</h3>
        <ChipList items={result.current_hashtags} emptyText="No input hashtags." />
      </div>
      <div>
        <h3>Recommendations</h3>
        <ChipList
          items={result.recommended_hashtags}
          emptyText="No recommendations found for this platform/tag pair."
        />
      </div>
    </div>
  );
}

function ResultTile({ label, value, helper }) {
  return (
    <article className="result-tile">
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{helper}</small>
    </article>
  );
}

function ChartPanel({ title, subtitle, children }) {
  return (
    <section className="panel chart-panel">
      <PanelHeader title={title} subtitle={subtitle} />
      {children}
    </section>
  );
}

function SentimentTrendChart({ data }) {
  if (!data.length) {
    return (
      <EmptyChart
        title="No sentiment trend yet"
        text="Run sentiment backfill later to unlock this trend."
      />
    );
  }

  const maxValue = Math.max(
    ...data.flatMap((item) => [item.positive, item.neutral, item.negative]),
    1
  );

  return (
    <div className="trend-chart">
      {data.map((item) => (
        <div className="trend-column" key={item.date}>
          <div className="trend-bars">
            <span
              className="trend-bar trend-positive"
              style={{ height: `${Math.max((item.positive / maxValue) * 100, 6)}%` }}
            />
            <span
              className="trend-bar trend-neutral"
              style={{ height: `${Math.max((item.neutral / maxValue) * 100, 6)}%` }}
            />
            <span
              className="trend-bar trend-negative"
              style={{ height: `${Math.max((item.negative / maxValue) * 100, 6)}%` }}
            />
          </div>
          <small>{item.date}</small>
        </div>
      ))}
    </div>
  );
}

function SentimentDonut({ data }) {
  const total = data.reduce((sum, item) => sum + Number(item.value), 0);

  if (!total) {
    return (
      <EmptyChart
        title="No distribution yet"
        text="This fills once sentiment/language rows exist."
      />
    );
  }

  const colors = ["#16a34a", "#f59e0b", "#dc2626", "#4f46e5", "#06b6d4"];
  let currentDegree = 0;
  const gradientParts = data.map((item, index) => {
    const start = currentDegree;
    const degrees = (Number(item.value) / total) * 360;
    currentDegree += degrees;
    return `${colors[index % colors.length]} ${start}deg ${currentDegree}deg`;
  });

  return (
    <div className="donut-layout">
      <div
        className="donut-chart"
        style={{ background: `conic-gradient(${gradientParts.join(", ")})` }}
      >
        <span>{formatNumber(total)}</span>
      </div>

      <div className="donut-legend">
        {data.map((item, index) => (
          <div className="legend-row" key={item.label}>
            <span
              className="legend-dot"
              style={{ background: colors[index % colors.length] }}
            />
            <strong>{item.label}</strong>
            <small>{Math.round((Number(item.value) / total) * 100)}%</small>
          </div>
        ))}
      </div>
    </div>
  );
}

function BarList({ data, prefix = "" }) {
  const maxValue = Math.max(...data.map((item) => Number(item.value)), 1);

  if (!data.length) {
    return <p className="muted">No chart data yet.</p>;
  }

  return (
    <div className="bar-list">
      {data.map((item) => {
        const width = `${Math.max((Number(item.value) / maxValue) * 100, 4)}%`;

        return (
          <div className="bar-row" key={item.label}>
            <div className="bar-row-meta">
              <span>{prefix}{item.label}</span>
              <strong>{formatNumber(item.value)}</strong>
            </div>
            <div className="bar-track">
              <div className="bar-fill" style={{ width }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

function TimeHeatmap({ data }) {
  if (!data.length) {
    return <EmptyChart title="No time data yet" text="Post timestamps will appear here." />;
  }

  const maxValue = Math.max(...data.map((item) => Number(item.value)), 1);
  const hourMap = new Map(data.map((item) => [item.label, Number(item.value)]));
  const hours = Array.from({ length: 24 }, (_, index) => `${String(index).padStart(2, "0")}:00`);

  return (
    <div className="heatmap-grid">
      {hours.map((hour) => {
        const value = hourMap.get(hour) || 0;
        const intensity = value / maxValue;

        return (
          <div
            className="heatmap-cell"
            key={hour}
            title={`${hour}: ${value} posts`}
            style={{ opacity: Math.max(intensity, 0.14) }}
          >
            <span>{hour.slice(0, 2)}</span>
            <strong>{value}</strong>
          </div>
        );
      })}
    </div>
  );
}

function EngagementBars({ data }) {
  if (!data.length) {
    return <p className="muted">No engagement metrics yet.</p>;
  }

  const maxValue = Math.max(
    ...data.flatMap((item) => [item.avg_likes, item.avg_shares]),
    1
  );

  return (
    <div className="engagement-bars">
      {data.map((item) => (
        <div className="engagement-row" key={item.platform}>
          <strong>{capitalize(item.platform)}</strong>
          <div className="dual-bars">
            <MetricBar
              label="Likes"
              value={item.avg_likes}
              maxValue={maxValue}
            />
            <MetricBar
              label="Shares"
              value={item.avg_shares}
              maxValue={maxValue}
            />
          </div>
        </div>
      ))}
    </div>
  );
}

function ViralPostTable({ data }) {
  if (!data.length) {
    return <EmptyState text="No viral posts available yet." />;
  }

  return (
    <div className="table-wrap">
      <table className="viral-table">
        <thead>
          <tr>
            <th>Post</th>
            <th>Platform</th>
            <th>Likes</th>
            <th>Shares</th>
            <th>Sentiment</th>
          </tr>
        </thead>
        <tbody>
          {data.map((post) => (
            <tr key={post.post_id}>
              <td>{truncate(post.raw_text, 86)}</td>
              <td>{capitalize(post.platform)}</td>
              <td>{formatNumber(post.likes)}</td>
              <td>{formatNumber(post.shares)}</td>
              <td>{post.sentiment || "not analyzed"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function EmptyChart({ title, text }) {
  return (
    <div className="empty-chart">
      <strong>{title}</strong>
      <span>{text}</span>
    </div>
  );
}

function MetricBar({ label, value, maxValue }) {
  return (
    <div className="metric-bar">
      <span>{label}</span>
      <div className="bar-track">
        <div
          className="bar-fill bar-fill-alt"
          style={{ width: `${Math.max((value / maxValue) * 100, 4)}%` }}
        />
      </div>
      <strong>{formatNumber(Math.round(value))}</strong>
    </div>
  );
}

function ChipList({ items, emptyText }) {
  if (!items?.length) {
    return <p className="muted">{emptyText}</p>;
  }

  return (
    <div className="chip-row">
      {items.map((item) => (
        <span className="chip" key={item}>
          #{String(item).replace(/^#/, "")}
        </span>
      ))}
    </div>
  );
}

function EmptyState({ text }) {
  return <div className="empty-state">{text}</div>;
}

function ErrorBox({ message }) {
  return <div className="error-box">{message}</div>;
}

function normalizeAnalysisPayload(form) {
  return {
    raw_text: form.raw_text,
    platform: form.platform,
    language: form.language || "en",
    country: form.country || "unknown",
    author_followers: toOptionalNumber(form.author_followers),
    latitude: toOptionalNumber(form.latitude),
    longitude: toOptionalNumber(form.longitude)
  };
}

function toOptionalNumber(value) {
  if (value === "" || value === null || value === undefined) {
    return null;
  }

  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function formatNumber(value) {
  if (value === null || value === undefined || value === "-") {
    return "-";
  }

  return new Intl.NumberFormat("en-IN").format(value);
}

function formatCompact(value) {
  if (value === null || value === undefined) {
    return "-";
  }

  return new Intl.NumberFormat("en-IN", {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(value);
}

function capitalize(value) {
  if (!value) {
    return "-";
  }

  return value.charAt(0).toUpperCase() + value.slice(1);
}

function sentimentLabel(value) {
  if (!value || value === "not analyzed") {
    return "Pending";
  }

  const iconMap = {
    positive: "Positive",
    neutral: "Neutral",
    negative: "Negative",
  };

  return iconMap[value] || capitalize(value);
}

function truncate(value, maxLength) {
  if (!value) {
    return "";
  }

  return value.length > maxLength
    ? `${value.slice(0, maxLength).trim()}...`
    : value;
}

function loadStoredUser() {
  try {
    const stored = localStorage.getItem("social-dashboard-user");
    return stored ? JSON.parse(stored) : null;
  } catch {
    return null;
  }
}

function saveStoredUser(user) {
  localStorage.setItem("social-dashboard-user", JSON.stringify(user));
}

export default App;
