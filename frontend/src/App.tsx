import { useEffect, useMemo, useRef, useState } from "react";

type Progress = { done: number; total: number; fields: string[] };
type Policy = { answer: string; source: string; disclaimer: string };
type AgentResponse = {
  reply: string;
  quick_replies?: string[];
  progress?: Progress;
  actions?: string[];
  policy?: Policy;
  completed?: boolean;
  next_field?: string;
};
type Station = {
  id: string;
  name: string;
  lat: number;
  lng: number;
  distance_km: number;
  open_quota: number;
  slots: string[];
};
type Booking = {
  id: string;
  session_id: string;
  station_id: string;
  station_name: string;
  slot_start: string;
  status: string;
};
type Screen = "consent" | "chat" | "stations" | "result" | "self";
type ChatMessage = { role: "assistant" | "user"; text: string };

const API_BASE = import.meta.env.VITE_API_BASE ?? "http://127.0.0.1:8000";
const STORAGE_KEY = "ch1807_prebuild_state_v1";
const FIELD_ORDER = [
  "name",
  "phone",
  "birth_ym",
  "area_text",
  "job_type",
  "has_ebike",
  "health_cert",
];
const FIELD_LABELS: Record<string, string> = {
  name: "姓名",
  phone: "手机号",
  birth_ym: "出生年月",
  area_text: "所在区域",
  job_type: "工作类型",
  has_ebike: "是否有电动车",
  health_cert: "健康证状态",
};
const POLICY_WORDS = ["政策", "条件", "年龄", "健康证", "要求", "怎么办"];
const CONTROL_PHRASES = ["继续报名", "继续", "查看站点", "转人工"];

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      message = body?.message ?? body?.detail?.message ?? body?.detail ?? message;
    } catch {
      /* ignore non-json */
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

function AIIdentityBanner() {
  return (
    <div className="ai-banner" role="status" aria-label="AI 身份标识">
      <span className="ai-dot" aria-hidden="true" />
      本服务由 AI 提供 · 可随时转人工
    </div>
  );
}

function ProgressBar({ progress }: { progress: Progress }) {
  const pct = Math.round((progress.done / Math.max(progress.total, 1)) * 100);
  return (
    <div className="progress-wrap" aria-label="报名进度">
      <div className="progress-meta">
        <span>
          报名进度 {progress.done}/{progress.total}
        </span>
        <span>{pct}%</span>
      </div>
      <div className="progress-track">
        <div className="progress-fill" style={{ width: `${pct}%` }} />
      </div>
      {progress.fields.length > 0 && (
        <div className="progress-fields">
          {progress.fields.map((f) => (
            <span className="chip chip-done" key={f}>
              {FIELD_LABELS[f] ?? f}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export default function App() {
  const [screen, setScreen] = useState<Screen>("consent");
  const [sessionId, setSessionId] = useState("");
  const [consentChecked, setConsentChecked] = useState(false);
  const [consentAt, setConsentAt] = useState<string | null>(null);
  const [declined, setDeclined] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [quickReplies, setQuickReplies] = useState<string[]>([]);
  const [progress, setProgress] = useState<Progress>({ done: 0, total: 7, fields: [] });
  const [fields, setFields] = useState<Record<string, string>>({});
  const [nextField, setNextField] = useState("name");
  const [input, setInput] = useState("");
  const [policy, setPolicy] = useState<Policy | null>(null);
  const [stations, setStations] = useState<Station[]>([]);
  const [selectedStation, setSelectedStation] = useState("");
  const [selectedSlot, setSelectedSlot] = useState("");
  const [booking, setBooking] = useState<Booking | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [online, setOnline] = useState(true);
  const [restored, setRestored] = useState(false);
  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const sourceChannel = useMemo(
    () => new URLSearchParams(window.location.search).get("source_channel") || "direct",
    []
  );

  useEffect(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const saved = JSON.parse(raw);
        if (saved.sessionId) {
          setSessionId(saved.sessionId);
          setScreen(saved.screen ?? "consent");
          setConsentAt(saved.consentAt ?? null);
          setConsentChecked(Boolean(saved.consentChecked));
          setFields(saved.fields ?? {});
          setProgress(saved.progress ?? { done: 0, total: 7, fields: [] });
          setMessages(saved.messages ?? []);
          setQuickReplies(saved.quickReplies ?? []);
          setNextField(saved.nextField ?? "name");
          setStations(saved.stations ?? []);
          setBooking(saved.booking ?? null);
          setRestored(true);
        }
      }
    } catch {
      /* ignore broken storage */
    }
    const onOnline = () => setOnline(true);
    const onOffline = () => setOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  useEffect(() => {
    try {
      if (!sessionId) return;
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({
          sessionId,
          screen,
          consentAt,
          consentChecked,
          fields,
          progress,
          messages,
          quickReplies,
          nextField,
          stations,
          booking,
        })
      );
    } catch {
      /* ignore quota errors */
    }
  }, [
    sessionId,
    screen,
    consentAt,
    consentChecked,
    fields,
    progress,
    messages,
    quickReplies,
    nextField,
    stations,
    booking,
  ]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  async function ensureSession(): Promise<string> {
    if (sessionId) return sessionId;
    const data = await api<{ session_id: string }>("/api/v1/agent/sessions", {
      method: "POST",
      body: JSON.stringify({ source_channel: sourceChannel }),
    });
    setSessionId(data.session_id);
    return data.session_id;
  }

  async function acceptConsent() {
    setBusy(true);
    setError("");
    try {
      const sid = await ensureSession();
      const now = new Date().toISOString();
      await api("/api/v1/consent", {
        method: "POST",
        body: JSON.stringify({
          session_id: sid,
          consent_version: "v1",
          consent_at: now,
          accepted: true,
        }),
      });
      setConsentAt(now);
      setDeclined(false);
      setScreen("chat");
      if (messages.length === 0) {
        setMessages([
          {
            role: "assistant",
            text: "您好，我是 AI 招聘助手。先请告诉我您的姓名。",
          },
        ]);
        setNextField("name");
      }
    } catch (e) {
      setError(`网络异常，已保留本地会话。${String((e as Error).message)}`);
    } finally {
      setBusy(false);
    }
  }

  async function declineConsent() {
    setBusy(true);
    setError("");
    try {
      const sid = await ensureSession();
      await api("/api/v1/consent", {
        method: "POST",
        body: JSON.stringify({ session_id: sid, consent_version: "v1", accepted: false }),
      });
    } catch {
      /* still show the exit path */
    } finally {
      setDeclined(true);
      setBusy(false);
    }
  }

  async function send(text: string) {
    const value = text.trim();
    if (!value || busy) return;
    setBusy(true);
    setError("");
    const isPolicy = POLICY_WORDS.some((k) => value.includes(k));
    const isControl = CONTROL_PHRASES.includes(value);
    try {
      const sid = await ensureSession();
      if (nextField && !isPolicy && !isControl) {
        setFields((prev) => ({ ...prev, [nextField]: value }));
      }
      setMessages((prev) => [...prev, { role: "user", text: value }]);
      setInput("");
      const data = await api<AgentResponse>(`/api/v1/agent/sessions/${sid}/messages`, {
        method: "POST",
        body: JSON.stringify({ text: value }),
      });
      setMessages((prev) => [...prev, { role: "assistant", text: data.reply }]);
      setQuickReplies(data.quick_replies ?? []);
      if (data.progress) setProgress(data.progress);
      if (data.policy) setPolicy(data.policy);
      if (data.next_field) setNextField(data.next_field);
      if (data.completed) {
        setNextField("");
        setNotice("信息已收集完成，可以查看站点并预约面试。");
      }
    } catch (e) {
      setError(`网络异常，已保留本地进度。${String((e as Error).message)}`);
    } finally {
      setBusy(false);
    }
  }

  async function loadStations() {
    if (progress.done < progress.total) {
      setNotice("请先完成 7 项报名信息，再查看站点和预约时段。");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const data = await api<{ stations: Station[] }>("/api/v1/stations");
      setStations(data.stations);
      setSelectedStation(data.stations[0]?.id ?? "");
      setSelectedSlot("");
      setScreen("stations");
    } catch (e) {
      setError(`站点加载失败。${String((e as Error).message)}`);
    } finally {
      setBusy(false);
    }
  }

  async function submitBooking() {
    if (!selectedStation || !selectedSlot) {
      setError("请选择站点和预约时段。");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const sid = await ensureSession();
      const data = await api<{ booking: Booking; notice: string }>("/api/v1/bookings", {
        method: "POST",
        body: JSON.stringify({
          session_id: sid,
          station_id: selectedStation,
          slot_start: selectedSlot,
        }),
      });
      setBooking(data.booking);
      setNotice(data.notice);
      setScreen("result");
    } catch (e) {
      setError(`预约失败。${String((e as Error).message)}`);
    } finally {
      setBusy(false);
    }
  }

  async function cancelBooking() {
    if (!booking) return;
    setBusy(true);
    try {
      const data = await api<{ booking: Booking }>(
        `/api/v1/bookings/${booking.id}/cancel`,
        { method: "POST", body: JSON.stringify({}) }
      );
      setBooking(data.booking);
      setNotice("预约已取消，可重新选择站点和时段。");
    } catch (e) {
      setError(`取消失败。${String((e as Error).message)}`);
    } finally {
      setBusy(false);
    }
  }

  async function rebook() {
    // Keep the current booking until the new one is confirmed; submitBooking
    // cancels the old active booking (the mock also auto-cancels it).
    await loadStations();
  }

  async function contactHuman() {
    setBusy(true);
    setError("");
    try {
      const sid = await ensureSession();
      const data = await api<{ message: string }>("/api/v1/handoff", {
        method: "POST",
        body: JSON.stringify({ session_id: sid, accepted: true }),
      });
      setNotice(data.message);
    } catch (e) {
      setError(`转人工失败。${String((e as Error).message)}`);
    } finally {
      setBusy(false);
    }
  }

  function downloadCopy() {
    const payload = {
      session_id: sessionId,
      source_channel: sourceChannel,
      consent_version: "v1",
      consent_at: consentAt,
      fields,
      exported_at: new Date().toISOString(),
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: "application/json;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "my-information-copy.json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    setNotice("已下载个人信息副本。");
  }

  async function saveCorrection() {
    setBusy(true);
    setError("");
    try {
      const sid = await ensureSession();
      const data = await api<{ progress: Progress }>("/api/v1/candidates/me", {
        method: "POST",
        body: JSON.stringify({ session_id: sid, fields }),
      });
      if (data.progress) setProgress(data.progress);
      setNotice("已保存更正。");
    } catch (e) {
      setError(`保存失败。${String((e as Error).message)}`);
    } finally {
      setBusy(false);
    }
  }

  async function revokeAndDelete() {
    if (!window.confirm("确认撤回授权并删除本地信息？此操作会清空本地缓存和会话。")) return;
    setBusy(true);
    setError("");
    let serverRevoked = false;
    try {
      if (sessionId) {
        await api("/api/v1/rights/revoke", {
          method: "POST",
          body: JSON.stringify({ session_id: sessionId }),
        });
        serverRevoked = true;
      } else {
        serverRevoked = true;
      }
    } catch {
      serverRevoked = false;
    }
    try {
      localStorage.removeItem(STORAGE_KEY);
      sessionStorage.clear();
    } catch {
      /* ignore */
    }
    setSessionId("");
    setConsentChecked(false);
    setConsentAt(null);
    setMessages([]);
    setQuickReplies([]);
    setProgress({ done: 0, total: 7, fields: [] });
    setFields({});
    setNextField("name");
    setInput("");
    setPolicy(null);
    setDeclined(false);
    setSelectedStation("");
    setSelectedSlot("");
    setBooking(null);
    setStations([]);
    setScreen("consent");
    if (serverRevoked) {
      setNotice("已撤回授权并清空本地缓存/会话。");
    } else {
      setNotice("已清空本地缓存/会话；服务端撤销未送达，恢复网络后请重试或联系人工。");
      setError("服务端撤销失败（可能离线）；本地已清空。");
    }
    setBusy(false);
  }

  function startVoice() {
    const SR =
      (window as unknown as { SpeechRecognition?: new () => any; webkitSpeechRecognition?: new () => any })
        .SpeechRecognition ??
      (window as unknown as { webkitSpeechRecognition?: new () => any }).webkitSpeechRecognition;
    if (!SR) {
      setNotice("当前浏览器不支持语音输入，请直接输入文字。");
      return;
    }
    try {
      const rec = new SR();
      rec.lang = "zh-CN";
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.onresult = (event: any) => {
        const transcript = event?.results?.[0]?.[0]?.transcript;
        if (transcript) setInput((prev) => `${prev}${transcript}`);
      };
      rec.onerror = () => setNotice("语音识别失败，请直接输入文字。");
      rec.start();
    } catch {
      setNotice("语音识别不可用，请直接输入文字。");
    }
  }

  const allFieldsDone = progress.done >= progress.total;
  const canStartChat = Boolean(consentAt) || screen === "chat";

  return (
    <div className="app-shell">
      <AIIdentityBanner />
      <main className="app-main">
        {restored && (
          <p className="banner-info" role="status">
            已从本地恢复上次会话与进度。
          </p>
        )}
        {!online && (
          <p className="banner-warn" role="alert">
            当前网络离线，操作会失败；本地进度已保留，恢复网络后可继续。
          </p>
        )}
        {error && (
          <p className="banner-error" role="alert">
            {error}
          </p>
        )}
        {notice && (
          <p className="banner-notice" role="status">
            {notice}
          </p>
        )}

        {screen === "consent" && (
          <section className="panel" aria-labelledby="consent-title">
            <p className="eyebrow">骑手报名 · 信息收集</p>
            <h1 id="consent-title">报名前请先阅读告知同意</h1>
            <p className="lead">
              本服务由 AI 招聘助手提供，只收集报名所需的最少信息，录用与否由招聘专员人工确认。
            </p>
            <ul className="consent-list">
              <li>收集：姓名、手机号、出生年月、所在区域、工作类型、是否有电动车、健康证状态。</li>
              <li>不收集：与报名无关的信息；不向境外大模型发送个人信息。</li>
              <li>用途：生成报名档案、安排到站面试。</li>
              <li>保存期限：报名后 90 天；您可随时查看、更正、下载副本或撤回授权并删除。</li>
              <li>您的权利：查看/更正、下载信息副本、撤回授权并删除、联系人工。</li>
            </ul>
            <label className="check-row">
              <input
                type="checkbox"
                checked={consentChecked}
                onChange={(e) => setConsentChecked(e.target.checked)}
                aria-describedby="consent-hint"
              />
              <span>我已阅读并同意《个人信息处理告知同意书》（v1）</span>
            </label>
            <p id="consent-hint" className="hint">
              同意版本号 v1；同意时间将在提交时记录并回传。
            </p>
            <div className="actions">
              <button
                type="button"
                className="btn btn-primary"
                disabled={!consentChecked || busy}
                onClick={acceptConsent}
              >
                {busy ? "提交中…" : "同意并开始报名"}
              </button>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={declineConsent}
                disabled={busy}
              >
                不同意
              </button>
            </div>
            {declined && (
              <div className="card card-warn" role="alert">
                您已拒绝授权，无法开始线上报名。如需咨询请拨打{" "}
                <a href="tel:4000000000">400-000-0000</a>。
              </div>
            )}
          </section>
        )}

        {screen === "chat" && (
          <section className="panel" aria-labelledby="chat-title">
            <div className="screen-head">
              <div>
                <p className="eyebrow">AI 招聘助手</p>
                <h1 id="chat-title">报名对话</h1>
              </div>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setScreen("self")}>
                个人信息
              </button>
            </div>
            <ProgressBar progress={progress} />
            <div className="chat-list" aria-live="polite">
              {messages.map((m, idx) => (
                <div className={`bubble ${m.role === "user" ? "bubble-user" : "bubble-ai"}`} key={idx}>
                  {m.text}
                </div>
              ))}
              <div ref={chatEndRef} />
            </div>
            {policy && (
              <div className="card policy-card">
                <h2>政策回答卡</h2>
                <p>{policy.answer}</p>
                <p className="source">出处：{policy.source}</p>
                <p className="hint">{policy.disclaimer}</p>
              </div>
            )}
            {quickReplies.length > 0 && (
              <div className="quick-replies" aria-label="快捷选项">
                {quickReplies.map((q) => (
                  <button
                    key={q}
                    type="button"
                    className="chip chip-btn"
                    onClick={() => {
                      if (q === "查看站点" && allFieldsDone) loadStations();
                      else send(q);
                    }}
                  >
                    {q}
                  </button>
                ))}
              </div>
            )}
            <form
              className="chat-form"
              onSubmit={(e) => {
                e.preventDefault();
                send(input);
              }}
            >
              <label className="sr-only" htmlFor="chat-input">
                输入消息
              </label>
              <input
                id="chat-input"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder={allFieldsDone ? "输入“查看站点”或“转人工”" : "请回答当前问题…"}
              />
              <button
                type="button"
                className="btn btn-ghost btn-sm chat-voice"
                onClick={startVoice}
                aria-label="语音输入"
              >
                语音
              </button>
              <button type="submit" className="btn btn-primary btn-sm" disabled={busy || !input.trim()}>
                发送
              </button>
            </form>
            <div className="actions">
              <button
                type="button"
                className="btn btn-primary"
                onClick={loadStations}
                disabled={busy || !allFieldsDone}
                title={allFieldsDone ? "" : "请先完成 7 项报名信息"}
              >
                查看站点 / 预约
              </button>
              <button type="button" className="btn btn-ghost" onClick={contactHuman} disabled={busy}>
                转人工
              </button>
            </div>
            {!allFieldsDone && (
              <p className="hint">完成 7 项报名信息后才能查看站点并预约面试。</p>
            )}
          </section>
        )}

        {screen === "stations" && (
          <section className="panel" aria-labelledby="stations-title">
            <div className="screen-head">
              <div>
                <p className="eyebrow">站点推荐</p>
                <h1 id="stations-title">选择站点和时段</h1>
              </div>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setScreen("chat")}>
                返回对话
              </button>
            </div>
            <div className="card-list">
              {stations.map((st) => (
                <label
                  key={st.id}
                  className={`card station-card ${selectedStation === st.id ? "card-selected" : ""}`}
                >
                  <input
                    type="radio"
                    name="station"
                    checked={selectedStation === st.id}
                    onChange={() => {
                      setSelectedStation(st.id);
                      setSelectedSlot("");
                    }}
                  />
                  <div>
                    <strong>{st.name}</strong>
                    <p className="hint">
                      距离约 {st.distance_km} km · 在招 {st.open_quota} 人
                    </p>
                    <div className="slot-row">
                      {st.slots.map((slot) => (
                        <button
                          type="button"
                          key={slot}
                          className={`chip chip-btn ${selectedStation === st.id && selectedSlot === slot ? "chip-active" : ""}`}
                          onClick={() => {
                            setSelectedStation(st.id);
                            setSelectedSlot(slot);
                          }}
                        >
                          {slot}
                        </button>
                      ))}
                    </div>
                  </div>
                </label>
              ))}
            </div>
            <div className="actions">
              <button type="button" className="btn btn-primary" onClick={submitBooking} disabled={busy}>
                {busy ? "预约中…" : "确认预约"}
              </button>
              <button type="button" className="btn btn-ghost" onClick={() => setScreen("chat")}>
                稍后再约
              </button>
            </div>
          </section>
        )}

        {screen === "result" && booking && (
          <section className="panel" aria-labelledby="result-title">
            <p className="eyebrow">预约结果</p>
            <h1 id="result-title">预约{booking.status === "cancelled" ? "已取消" : "成功"}</h1>
            <div className="card">
              <p>
                <strong>站点：</strong>
                {booking.station_name}
              </p>
              <p>
                <strong>时段：</strong>
                {booking.slot_start}
              </p>
              <p>
                <strong>状态：</strong>
                {booking.status === "booked" ? "已预约" : "已取消"}
              </p>
              <p className="hint">预约编号：{booking.id}</p>
            </div>
            <div className="card">
              <h2>到站须知</h2>
              <p>请携带身份证提前 10 分钟到站；如需改约或取消请联系站长。</p>
              {stations.find((s) => s.id === booking.station_id) && (
                <a
                  className="btn btn-ghost btn-sm"
                  href={(() => {
                    const st = stations.find((s) => s.id === booking.station_id);
                    return `https://uri.amap.com/marker?position=${st?.lng},${st?.lat}&name=${encodeURIComponent(st?.name ?? "")}`;
                  })()}
                  target="_blank"
                  rel="noreferrer"
                >
                  导航到站点
                </a>
              )}
              <a className="btn btn-ghost btn-sm" href="tel:4000000000">
                拨打站长虚拟号 400-000-0000
              </a>
            </div>
            <div className="actions">
              {booking.status === "booked" && (
                <button type="button" className="btn btn-ghost" onClick={cancelBooking} disabled={busy}>
                  取消预约
                </button>
              )}
              <button type="button" className="btn btn-primary" onClick={rebook} disabled={busy}>
                改约
              </button>
              <button type="button" className="btn btn-ghost" onClick={() => setScreen("self")}>
                个人信息
              </button>
            </div>
          </section>
        )}

        {screen === "self" && (
          <section className="panel" aria-labelledby="self-title">
            <div className="screen-head">
              <div>
                <p className="eyebrow">个人信息自助</p>
                <h1 id="self-title">我的信息</h1>
              </div>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setScreen("chat")}>
                返回
              </button>
            </div>
            <div className="form-grid">
              {FIELD_ORDER.map((f) => (
                <label key={f}>
                  <span>{FIELD_LABELS[f]}</span>
                  <input
                    value={fields[f] ?? ""}
                    onChange={(e) => setFields((prev) => ({ ...prev, [f]: e.target.value }))}
                    placeholder={FIELD_LABELS[f]}
                  />
                </label>
              ))}
            </div>
            <p className="hint">同意版本：v1；同意时间：{consentAt ?? "未同意"}</p>
            <div className="actions">
              <button type="button" className="btn btn-primary" onClick={saveCorrection} disabled={busy}>
                保存更正
              </button>
              <button type="button" className="btn btn-ghost" onClick={downloadCopy}>
                下载信息副本
              </button>
              <button type="button" className="btn btn-danger" onClick={revokeAndDelete} disabled={busy}>
                撤回授权并删除
              </button>
              <button type="button" className="btn btn-ghost" onClick={contactHuman}>
                联系人工
              </button>
            </div>
            {!canStartChat && (
              <p className="hint">当前未完成同意，部分个人信息操作不可用。</p>
            )}
          </section>
        )}
      </main>
      <footer className="footer">
        <span>来源渠道：{sourceChannel}</span>
        <span>H5 预构建原型 · 非真实交付</span>
      </footer>
    </div>
  );
}
