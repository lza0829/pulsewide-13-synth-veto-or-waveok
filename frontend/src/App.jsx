import React, { useCallback, useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";

async function api(path, opts) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.summary || (typeof data.detail === "string" ? data.detail : res.statusText));
  return data;
}

// 底栏字链：避开串帧顶栏芯片 / 场序右侧索引 / 纹深左栏 / 热格顶栏步骤
const NAV = [
  ["/", "脉册开场"],
  ["/period", "周期刻度"],
  ["/duty", "占空对照"],
  ["/edges", "高低边沿"],
  ["/dead", "死区空隙"],
  ["/mid", "中途改册"],
  ["/neighbor", "双路旁听"],
  ["/batch", "合装名册"],
  ["/wave", "波形巡检"],
  ["/synth", "综合晒单"],
  ["/suite", "终局并读"],
  ["/guide", "入门导读"],
];

const SEVERITY_TEXT = {
  none: "全绿",
  light: "锁存·轻",
  heavy: "锁存·重",
  incomplete: "晒单钩残缺",
  unknown: "缺晒单",
};

function Panel({ title, data, err, busy, onRefresh, extra }) {
  return (
    <section className="panel">
      <div className="panel-tools">
        {onRefresh && (
          <button type="button" disabled={busy} onClick={onRefresh}>
            {busy ? "处理中…" : "刷新"}
          </button>
        )}
        {extra}
      </div>
      {err && <p className="err">{err}</p>}
      {data?.ok === true && <span className="chip ok">本项过关</span>}
      {data?.ok === false && <span className="chip bad">本项未过</span>}
      <h2>{data?.title || title}</h2>
      <p className="summary">{data?.summary || (busy ? "读取中…" : "暂无数据")}</p>
      {!!data?.lines?.length && (
        <ol className="facts">
          {data.lines
            .filter((line) => {
              if (typeof line !== "string") return false;
              const t = line.trim();
              return t && !t.startsWith("{") && !t.startsWith("[");
            })
            .map((line, i) => (
              <li key={i}>{line}</li>
            ))}
        </ol>
      )}
      {typeof data?.report === "string" && data.report && (
        <pre className="memo">{data.report}</pre>
      )}
      {data?.table?.headers && (
        <table>
          <thead>
            <tr>
              {data.table.headers.map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(data.table.rows || []).map((row, i) => (
              <tr key={i}>
                {row.map((cell, j) => (
                  <td key={j}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function useUi(path, method = "GET") {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    setBusy(true);
    setErr("");
    try {
      const d = await api(path, method === "POST" ? { method: "POST", body: "{}" } : undefined);
      setData(d);
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }, [path, method]);
  useEffect(() => {
    if (method === "GET") load();
  }, [load, method]);
  return { data, err, busy, load };
}

function Page({ title, path, method = "GET", runLabel }) {
  const { data, err, busy, load } = useUi(path, method);
  return (
    <Panel
      title={title}
      data={data}
      err={err}
      busy={busy}
      onRefresh={method === "GET" ? load : undefined}
      extra={
        method === "POST" ? (
          <button type="button" disabled={busy} onClick={load}>
            {busy ? "处理中…" : runLabel || "跑一次"}
          </button>
        ) : null
      }
    />
  );
}

function VerdictChip({ verdict, size = "" }) {
  if (!verdict) return null;
  const green = verdict.pass === true;
  return (
    <span
      className={`verdict-chip ${green ? "is-green" : "is-off"} ${size}`}
      title={(verdict.reasons || []).join("；")}
    >
      <span className="lamp-dot" aria-hidden="true" />
      {verdict.light_label || (green ? "亮绿" : "判灭")}
    </span>
  );
}

function CheckCell({ ok, detail, okText = "通过", badText = "未过" }) {
  return (
    <span className={`check-cell ${ok ? "is-ok" : "is-bad"}`} title={detail || ""}>
      {ok ? "✓ " : "✗ "}
      {ok ? okText : badText}
      {detail ? <small>{detail}</small> : null}
    </span>
  );
}

// 双路旁听页：两盏灯各自绑定本路私有标记，独立亮灭
function Lamp({ light }) {
  return (
    <div className={`lamp-card ${light.on ? "is-on" : "is-off"}`} role="status" aria-live="polite">
      <span className="lamp-dot lamp-dot-lg" aria-hidden="true" />
      <div className="lamp-copy">
        <p className="lamp-label">{light.label}</p>
        <p className="lamp-state">{light.on ? "通关灯亮" : "通关灯灭"}</p>
        <p className="lamp-detail">{light.detail}</p>
      </div>
    </div>
  );
}

function LampPanel() {
  const [lights, setLights] = useState([]);
  const [note, setNote] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    setErr("");
    try {
      const d = await api("/api/neighbor/lights");
      setLights(d.lights || []);
      setNote(d.summary || "");
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <section className="panel lamp-panel">
      <div className="panel-tools">
        <button type="button" disabled={busy} onClick={load}>
          {busy ? "双线程取样中…" : "双线程并发取灯"}
        </button>
      </div>
      <h2>旁路通关灯 · 甲乙各自独立</h2>
      {err && <p className="err">{err}</p>}
      <p className="summary">{note || (busy ? "读取中…" : "暂无灯态")}</p>
      <div className="lamp-row">
        {lights.map((light) => (
          <Lamp key={light.key} light={light} />
        ))}
      </div>
      <p className="hint">
        每盏灯只由本路私有标记（甲路 A_HIGH / 乙路 B_HIGH）结算；并发取样后互不串灭，
        本路终局裁决也不会改写邻路灯态。
      </p>
    </section>
  );
}

// 综合晒单页上的同源表述条：与终局并读共用 /api/verdict 的 wording
function VerdictWording() {
  const [wording, setWording] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    api("/api/verdict")
      .then((d) => setWording(d.board?.wording || null))
      .catch((e) => setErr(String(e.message || e)));
  }, []);
  if (err) {
    return (
      <section className="panel">
        <p className="err">{err}</p>
      </section>
    );
  }
  if (!wording) {
    return (
      <section className="panel">
        <p className="summary">终局裁决表述读取中…</p>
      </section>
    );
  }
  const green = wording.light === "green";
  return (
    <section className="panel wording-strip" aria-live="polite">
      <h2>晒单页 ↔ 终局并读 · 同句对拍</h2>
      <p className={`verdict-banner ${green ? "light-green" : "light-off"}`}>
        <span className="lamp-dot" aria-hidden="true" />
        {wording.verdict_text}
      </p>
      <p className="summary">{wording.risk_text}</p>
      <ol className="facts">
        <li>{wording.verdict_detail}</li>
      </ol>
      <p className="hint">当前口径：{wording.mode_label}；本块与终局并读页来自同一份裁决快照，表述一致。</p>
    </section>
  );
}

function AcceptanceReport({ report, busy, onRun }) {
  return (
    <section className="panel acceptance-panel">
      <div className="panel-tools">
        <button type="button" disabled={busy} onClick={onRun}>
          {busy ? "两道检查运行中（含冷启动探针）…" : "运行交付双检"}
        </button>
      </div>
      <h2>交付验收 · 两道独立检查</h2>
      {!report && <p className="summary">点击按钮运行：检查一裁决对齐、检查二波形可核验与页面表述一致，另含邻路隔离与冷启动持久化。</p>}
      {report && (
        <>
          <span className={`chip ${report.ok ? "ok" : "bad"}`}>{report.summary}</span>
          <p className="hint">验收前口径 {report.start_mode}；验收后口径 {report.final_mode}（检查结束自动恢复原口径）。</p>
          <div className="check-groups">
            {report.groups.map((g) => (
              <div key={g.id} className={`check-group ${g.passed ? "group-pass" : "group-fail"}`}>
                <p className="check-group-title">
                  {g.passed ? "✓" : "✗"} {g.title}
                </p>
                <ul>
                  {g.items.map((it, i) => (
                    <li key={i} className={it.passed ? "item-pass" : "item-fail"}>
                      <span className="item-mark">{it.passed ? "✓" : "✗"}</span>
                      <span className="item-name">{it.name}</span>
                      {it.detail && <span className="item-detail">{it.detail}</span>}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  );
}

function VerdictBoard() {
  const [view, setView] = useState(null);
  const [err, setErr] = useState("");
  const [switching, setSwitching] = useState("");
  const [acceptance, setAcceptance] = useState(null);
  const [accBusy, setAccBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setView(await api("/api/verdict"));
      setErr("");
    } catch (e) {
      setErr(String(e.message || e));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const switchMode = async (mode) => {
    setSwitching(mode);
    setErr("");
    try {
      const d = await api("/api/verdict/policy", {
        method: "POST",
        body: JSON.stringify({ mode }),
      });
      setView(d);
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setSwitching("");
    }
  };

  const runAcceptance = async () => {
    setAccBusy(true);
    setErr("");
    try {
      const d = await api("/api/verdict/acceptance", { method: "POST", body: "{}" });
      setAcceptance(d.acceptance || null);
      if (d.board) setView(d);
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setAccBusy(false);
    }
  };

  const board = view?.board;
  const policy = view?.policy || board?.policy;
  const cases = board?.cases || [];
  const wording = board?.wording;
  const activeMode = policy?.mode;

  return (
    <section className="panel verdict-board">
      <div className="panel-tools">
        <button type="button" onClick={load} disabled={!view}>刷新样本板</button>
      </div>
      {err && <p className="err">{err}</p>}
      <h2>裁决口径 · 样本终局板</h2>
      <p className="summary">
        同一份带风险样本在两种口径下结论必须相反；全绿对照两口径皆绿；两组单项损坏负样本两口径皆灭。
      </p>

      <div className="mode-switch" role="radiogroup" aria-label="终局裁决口径">
        {(policy?.modes || []).map((m) => {
          const active = m.key === activeMode;
          return (
            <button
              key={m.key}
              type="button"
              role="radio"
              aria-checked={active}
              className={`mode-card ${active ? "active" : ""}`}
              disabled={switching !== ""}
              onClick={() => switchMode(m.key)}
            >
              <span className="mode-card-head">
                <span className="mode-name">{m.label}</span>
                {active && <span className="chip ok">当前口径</span>}
                {switching === m.key && <span className="mode-busy">切换中…</span>}
              </span>
              <span className="mode-short">{m.short}</span>
              <span className="mode-rule">{m.rule}</span>
              <span className="mode-axis">轴锚 {m.axis}</span>
            </button>
          );
        })}
      </div>
      {policy?.state_file && (
        <p className="hint">
          口径已原子落盘 <code>{policy.state_file}</code>
          {policy.updated_at ? `（最近切换 ${policy.updated_at}${policy.updated_by ? ` · ${policy.updated_by}` : ""}）` : ""}
          ；冷启动新进程后通关灯仍遵循同一口径。
        </p>
      )}

      {wording && (
        <p className={`verdict-banner ${wording.light === "green" ? "light-green" : "light-off"}`}>
          <span className="lamp-dot" aria-hidden="true" />
          <span>{wording.verdict_text}　|　{wording.risk_text}</span>
        </p>
      )}

      <div className="table-scroll">
        <table className="matrix-table">
          <thead>
            <tr>
              <th>样本</th>
              <th>波形巡检</th>
              <th>占空对照</th>
              <th>综合晒单风险</th>
              <th>风险一票否决</th>
              <th>只认波形与占空</th>
              <th>当前口径灯</th>
            </tr>
          </thead>
          <tbody>
            {cases.map((c) => {
              const sev = c.report?.severity;
              const riskLabel = c.report?.risk
                ? SEVERITY_TEXT[sev] || "有风险"
                : "全绿";
              return (
                <tr key={c.id} className={c.focus ? "row-focus" : ""}>
                  <td className="case-name">
                    <strong>{c.name}</strong>
                    <small>{c.category_label}{c.focus ? " · 主样本" : ""}</small>
                  </td>
                  <td>
                    <CheckCell ok={c.wave?.ok} detail={c.wave?.detail} />
                  </td>
                  <td>
                    <CheckCell ok={c.duty?.ok} detail={c.duty?.detail} />
                  </td>
                  <td>
                    <span className={`risk-tag risk-${sev || "none"}`} title={c.report?.detail || ""}>
                      {riskLabel}
                    </span>
                  </td>
                  <td>
                    <VerdictChip verdict={c.verdicts?.synth_veto} />
                  </td>
                  <td>
                    <VerdictChip verdict={c.verdicts?.synth_waveok} />
                  </td>
                  <td>
                    <VerdictChip verdict={c.verdict} />
                    <small className="cell-reason" title={(c.verdict?.reasons || []).join("；")}>
                      {(c.verdict?.reasons || [])[0] || ""}
                    </small>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {board?.counts && (
        <p className="hint">
          样本 {board.counts.total} 套；带风险 {board.counts.risk_cases}（重险 {board.counts.heavy_risk}）；
          波形可交付 {board.counts.wave_pass}/{board.counts.total}；占空可交付 {board.counts.duty_pass}/{board.counts.total}；
          当前口径亮绿 {board.counts.current_green} 套。
        </p>
      )}

      <AcceptanceReport report={acceptance} busy={accBusy} onRun={runAcceptance} />
    </section>
  );
}

export default function App() {
  return (
    <div className="shell">
      <aside className="brandrail" aria-label="品牌">
        <div className="brandmark">脉宽</div>
        <p>周期 · 占空 · 死区</p>
      </aside>
      <div className="maincol">
        <header className="hero">
          <h1>脉宽</h1>
          <p>把周期刻度、占空高低和死区空隙摊开核对。不是片选移位，也不是起止位成帧。</p>
        </header>
        <main>
          <Routes>
            <Route path="/" element={<Page title="脉册开场" path="/api/catalog" />} />
            <Route path="/period" element={<Page title="周期刻度" path="/api/period" />} />
            <Route path="/duty" element={<Page title="占空对照" path="/api/duty" method="POST" runLabel="跑占空" />} />
            <Route path="/edges" element={<Page title="高低边沿" path="/api/edges" />} />
            <Route path="/dead" element={<Page title="死区空隙" path="/api/dead" method="POST" runLabel="跑死区" />} />
            <Route path="/mid" element={<Page title="中途改册" path="/api/mid" method="POST" runLabel="跑改册" />} />
            <Route
              path="/neighbor"
              element={
                <>
                  <Page title="双路旁听" path="/api/neighbor" method="POST" runLabel="跑旁听" />
                  <LampPanel />
                </>
              }
            />
            <Route path="/batch" element={<Page title="合装名册" path="/api/batch" method="POST" runLabel="跑合装" />} />
            <Route path="/wave" element={<Page title="波形巡检" path="/api/wave" method="POST" runLabel="跑波形" />} />
            <Route
              path="/synth"
              element={
                <>
                  <Page title="综合晒单" path="/api/synth" method="POST" runLabel="跑综合" />
                  <VerdictWording />
                </>
              }
            />
            <Route
              path="/suite"
              element={
                <>
                  <Page title="终局并读" path="/api/suite" method="POST" runLabel="跑终局合取" />
                  <VerdictBoard />
                </>
              }
            />
            <Route path="/guide" element={<Page title="入门导读" path="/api/guide" />} />
          </Routes>
        </main>
        <nav className="bottomnav">
          {NAV.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/"}>
              {label}
            </NavLink>
          ))}
        </nav>
      </div>
    </div>
  );
}
