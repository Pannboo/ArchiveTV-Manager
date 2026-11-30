import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, type Channel } from "../api";
import { Act, Chip, Field, Loading, useLoad, useMeta } from "../ui";

export default function Channels() {
  const meta = useMeta();
  const nav = useNavigate();
  const list = useLoad(() => api.get<Channel[]>("/channels"), []);
  const [adding, setAdding] = useState(false);
  const [f, setF] = useState({ slug: "", name: "", number: "", group_title: "ArchiveTV", mode: "lineup" });
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Channels</h1>
          <div className="sub">{list.data ? `${list.data.length} channel${list.data.length === 1 ? "" : "s"} · ${list.data.filter((c) => c.enabled).length} on air` : ""}</div>
        </div>
        <div className="row">
          <Link className="btn" to="/packs">Install a pack</Link>
          <button className="primary" onClick={() => setAdding(!adding)}>{adding ? "Cancel" : "New channel"}</button>
        </div>
      </div>
      {adding && (
        <div className="panel">
          <h3>New channel</h3>
          <div className="fields">
            <Field label="Name"><input type="text" value={f.name} autoFocus placeholder="Classic Cinema"
              onChange={(e) => setF({ ...f, name: e.target.value, slug: f.slug || "" })} /></Field>
            <Field label="Channel ID" hint="lowercase letters, digits and dashes; used in stream URLs">
              <input type="text" value={f.slug} placeholder={f.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "classic-cinema"}
                onChange={(e) => setF({ ...f, slug: e.target.value.toLowerCase() })} /></Field>
            <Field label="Number"><input type="number" value={f.number} onChange={(e) => setF({ ...f, number: e.target.value })} /></Field>
            <Field label="Group"><input type="text" value={f.group_title} onChange={(e) => setF({ ...f, group_title: e.target.value })} /></Field>
            <Field label="Mode"><select value={f.mode} onChange={(e) => setF({ ...f, mode: e.target.value })}>{meta.modes.map((m) => <option key={m}>{m}</option>)}</select></Field>
          </div>
          <div className="actions">
            <Act className="primary" disabled={!f.name} run={async () => {
              const slug = f.slug || f.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
              const c = await api.post<Channel>("/channels", { ...f, slug, number: f.number ? Number(f.number) : null });
              nav(`/channels/${c.id}`);
            }} ok="Channel created. Add approved content and it appears in the feeds.">Create channel</Act>
          </div>
        </div>
      )}
      <Loading error={list.error} loading={list.loading && !list.data} />
      {list.data && (
        <div className="panel table-panel">
          <div className="scroll">
            <table>
              <thead><tr><th className="num">#</th><th>Channel</th><th>Mode</th><th>On now</th><th className="num">Programmes</th><th>Catch-up</th></tr></thead>
              <tbody>
                {list.data.map((c) => (
                  <tr key={c.id} style={{ cursor: "pointer" }} onClick={(e) => { if (!(e.target as HTMLElement).closest("a")) nav(`/channels/${c.id}`); }}>
                    <td className="num"><b>{c.number ?? ""}</b></td>
                    <td>
                      <div className="row" style={{ gap: 8 }}>
                        <span className={`dot ${c.enabled ? "ok" : ""}`} title={c.enabled ? "On air" : "Disabled"} />
                        <Link to={`/channels/${c.id}`}><b>{c.name}</b></Link>
                        {!c.enabled && <Chip>disabled</Chip>}
                        {c.pack_id && <Chip>pack</Chip>}
                      </div>
                      <div className="small muted"><code>{c.slug}</code> · {c.group_title}</div>
                    </td>
                    <td><Chip cls={c.mode === "lineup" ? "accent" : undefined}>{c.mode}</Chip></td>
                    <td className="small">{c.now_playing ?? <span className="muted">Nothing scheduled</span>}</td>
                    <td className="num">{c.items}</td>
                    <td>{c.catchup_enabled ? <Chip cls="ok">{c.catchup_days} days</Chip> : <Chip>off</Chip>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!list.data.length && <div className="empty">No channels yet. <Link to="/packs">Install a pack</Link> to get a ready-made channel, or create one.</div>}
          </div>
        </div>
      )}
    </>
  );
}
