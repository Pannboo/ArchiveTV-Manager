import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, qs, type Bump, type ChannelDetail, type LineupInfo, type LiveWindow, type MediaSummary, type Paged, type Rule } from "../api";
import { Act, Chip, Field, fmtDur, fmtTime, Loading, StatusChip, useLoad, useMeta } from "../ui";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

const TABS = [["programming", "Programming"], ["settings", "Settings"], ["look", "Look & logo"], ["danger", "Danger zone"]] as const;
type Tab = (typeof TABS)[number][0];

const MODE_HELP: Record<string, string> = {
  lineup: "Always-on station: a published running order on a fixed clock, with bump breaks.",
  shuffle: "Rolling schedule: picks programmes at random, avoiding recent repeats.",
  sequential: "Rolling schedule: plays programmes in their listed order.",
  block: "Rolling schedule shaped by recurring time blocks.",
};

export default function ChannelPage() {
  const id = Number(useParams().id);
  const [params, setParams] = useSearchParams();
  const tab = (TABS.find(([k]) => k === params.get("tab"))?.[0] ?? "programming") as Tab;
  const ch = useLoad(() => api.get<ChannelDetail>(`/channels/${id}`), [id]);
  if (!ch.data) return <Loading error={ch.error} loading={ch.loading} />;
  const c = ch.data;
  const lineup = c.mode === "lineup";
  const airing = c.items.filter((i) => i.schedulable).length;
  return (
    <>
      <div className="page-head">
        <div className="title-row">
          {c.logo && <img className="logo" src={c.logo_file ? `/logos/${c.logo_file}` : c.logo} alt="" />}
          <div>
            <h1>{c.number != null && <span className="muted">{c.number} </span>}{c.name}</h1>
            <div className="sub">
              <span className={`dot ${c.enabled ? "ok" : ""}`} />{c.enabled ? "On air" : "Disabled"}
              <span>·</span><Chip cls="accent">{c.mode}</Chip>
              {c.pack_id && <Chip>pack</Chip>}
              <span>·</span><span>{airing} of {c.items.length} programmes can air</span>
              <span>·</span><code>{c.slug}</code>
            </div>
          </div>
        </div>
        <div className="row">
          <Link className="btn" to={`/schedule?channel=${c.id}`}>Schedule</Link>
          <Act run={async () => api.post<{ added: number }>(`/channels/${c.id}/schedule/generate?mode=regenerate`)}
            confirm={lineup ? "Publish a freshly shuffled lineup? It takes over when the current segment ends."
              : "Rebuild all upcoming entries? The programme on air now is kept."}
            ok={(r) => (lineup ? "Reshuffled lineup published." : `Schedule regenerated (${(r as { added: number }).added} entries).`)}>
            {lineup ? "Reshuffle lineup" : "Regenerate schedule"}</Act>
        </div>
      </div>
      {c.now_playing && <div className="now-card" style={{ marginBottom: 16 }}><span className="label">On now</span><span>{c.now_playing}</span></div>}
      <div className="tabs" role="tablist">
        {TABS.map(([k, name]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={`${tab === k ? "on" : ""}${k === "danger" ? " danger-tab" : ""}`}
            onClick={() => setParams(k === "programming" ? {} : { tab: k }, { replace: true })}>{name}</button>
        ))}
      </div>
      {tab === "programming" && <>
        {lineup && <LineupPanel c={c} onSaved={ch.reload} />}
        <ItemsPanel c={c} setC={ch.setData} />
        {!lineup && <BlocksPanel c={c} setC={ch.setData} reload={ch.reload} />}
      </>}
      {tab === "settings" && <SettingsForm c={c} onSaved={ch.reload} />}
      {tab === "look" && <div className="two"><LookPanel c={c} /><LogoPanel c={c} setC={ch.setData} /></div>}
      {tab === "danger" && <div className="two"><div><RecreatePanel c={c} onDone={ch.reload} /><DeletePanel c={c} /></div><div /></div>}
    </>
  );
}

const EDITABLE = ["name", "tvg_id", "group_title", "logo_url", "mode", "seed", "repeat_avoid_count", "playback_format", "number",
  "fallback_item_id", "catchup_days", "description", "enabled", "idents_between", "filler_pad", "catchup_enabled", "rule_ids",
  "breaks_enabled", "break_seconds", "card_theme", "break_style", "bump_every_minutes", "series_run", "ads_channel_id",
  "ad_seconds", "on_screen", "signoff", "live_windows"] as const;

const WEEK = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

function LiveWindowsField({ value, tz, onChange }: { value: LiveWindow[]; tz: string; onChange: (v: LiveWindow[]) => void }) {
  const lives = useLoad(() => api.get<{ items: { id: number; title: string; review_status: string }[] }>(
    "/catalogue?live=true&status=APPROVED&per_page=100&sort=title"), []);
  const items = lives.data?.items ?? [];
  const set = (i: number, w: Partial<LiveWindow>) => onChange(value.map((x, j) => (j === i ? { ...x, ...w } : x)));
  return (
    <fieldset>
      <legend>Live windows</legend>
      <p className="hint">At these times the channel finishes the programme on air, switches to a live stream, and picks its running
        order back up with the first programme after the window ends ({tz}). If the stream isn't broadcasting, the window is
        skipped and the lineup carries on.</p>
      {value.map((w, i) => (
        <div key={i} className="fields" style={{ alignItems: "end", marginBottom: 8 }}>
          <Field label="Live stream"><select value={w.item_id} onChange={(e) => set(i, { item_id: Number(e.target.value) })}>
            {!items.some((x) => x.id === w.item_id) && <option value={w.item_id}>#{w.item_id}</option>}
            {items.map((x) => <option key={x.id} value={x.id}>{x.title}</option>)}</select></Field>
          <Field label="From"><input type="time" value={w.start} onChange={(e) => set(i, { start: e.target.value })} /></Field>
          <Field label="Until"><input type="time" value={w.end} onChange={(e) => set(i, { end: e.target.value })} /></Field>
          <Field label="Guide title (optional)"><input type="text" value={w.title ?? ""} onChange={(e) => set(i, { title: e.target.value })} /></Field>
          <div className="checks" style={{ gridColumn: "1 / -1" }}>
            {WEEK.map((d) => (
              <label key={d} className="inline small"><input type="checkbox" checked={!w.days.length || w.days.includes(d)} onChange={(e) => {
                const on = new Set(w.days.length ? w.days : WEEK);
                if (e.target.checked) on.add(d); else on.delete(d);
                set(i, { days: on.size === 7 ? [] : WEEK.filter((x) => on.has(x)) });
              }} /> {d}</label>
            ))}
            <button type="button" className="ghost small" onClick={() => onChange(value.filter((_, j) => j !== i))}>Remove</button>
          </div>
        </div>
      ))}
      {items.length ? <button type="button" className="ghost" onClick={() => onChange([...value,
        { days: ["fri"], start: "20:00", end: "23:00", item_id: items[0].id }])}>Add a live window</button>
        : <p className="small muted">No approved live streams yet. Import a channel's /live address (for example
          https://www.youtube.com/@channel/live) and approve it first.</p>}
    </fieldset>
  );
}

function SettingsForm({ c, onSaved }: { c: ChannelDetail; onSaved: () => void }) {
  const meta = useMeta();
  const rules = useLoad(() => api.get<Rule[]>("/discovery/rules"), []);
  const others = useLoad(() => api.get<{ id: number; name: string; number: number | null }[]>("/channels"), []);
  const init = () => ({ ...c, number: c.number?.toString() ?? "", logo_url: c.logo_url ?? "", description: c.description ?? "",
    fallback_item_id: c.fallback_item_id?.toString() ?? "", card_theme: c.card_theme ?? "auto" });
  const [f, setF] = useState(init);
  useEffect(() => setF(init()), [c]);  // a fresh copy of the channel (after loading or saving) resets the form
  const txt = (k: "name" | "tvg_id" | "group_title" | "logo_url" | "seed" | "description" | "number") =>
    ({ value: f[k] as string, onChange: (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value }) });
  const chk = (k: "enabled" | "idents_between" | "filler_pad" | "catchup_enabled" | "breaks_enabled") =>
    ({ checked: f[k], onChange: (e: { target: { checked: boolean } }) => setF({ ...f, [k]: e.target.checked }) });
  const lineup = f.mode === "lineup";
  const base = init();
  const dirty = EDITABLE.some((k) => JSON.stringify(f[k]) !== JSON.stringify(base[k]));
  return (
    <div className="panel">
      <fieldset>
        <legend>Basics</legend>
        <div className="fields">
          <Field label="Name"><input type="text" {...txt("name")} /></Field>
          <Field label="Number"><input type="number" {...txt("number")} /></Field>
          <Field label="Group (IPTV category)"><input type="text" {...txt("group_title")} /></Field>
          <Field label="TVG ID (guide id)"><input type="text" {...txt("tvg_id")} /></Field>
        </div>
        <Field label="Description"><textarea rows={2} {...txt("description")} /></Field>
        <label className="inline"><input type="checkbox" {...chk("enabled")} /> Enabled: published in the M3U, XMLTV and Xtream feeds</label>
      </fieldset>

      <fieldset>
        <legend>Programming</legend>
        <p className="hint">{MODE_HELP[f.mode] ?? ""}</p>
        <div className="fields">
          <Field label="Mode"><select value={f.mode} onChange={(e) => setF({ ...f, mode: e.target.value })}>{meta.modes.map((m) => <option key={m}>{m}</option>)}</select></Field>
          {lineup ? (<>
            <Field label="Bump break after about (minutes)" hint="0 = a bump after every programme">
              <input type="number" min={0} max={240} value={f.bump_every_minutes}
                onChange={(e) => setF({ ...f, bump_every_minutes: Number(e.target.value) })} /></Field>
            <Field label="Episodes of a show in a row" hint="TV shows play in runs, like cable stripping them">
              <select value={f.series_run == null ? "auto" : String(f.series_run)}
                onChange={(e) => setF({ ...f, series_run: e.target.value === "auto" ? null : Number(e.target.value) })}>
                <option value="auto">Automatic (about two hours)</option>
                <option value="0">Off: mix episodes freely</option>
                {[2, 3, 4, 5, 6, 8, 10].map((n) => <option key={n} value={n}>{n} episodes</option>)}
              </select></Field>
            <Field label="Commercials from" hint="another channel's items become ad pods inside bump breaks">
              <select value={f.ads_channel_id ?? ""} onChange={(e) => setF({ ...f, ads_channel_id: e.target.value ? Number(e.target.value) : null,
                ad_seconds: e.target.value && !f.ad_seconds ? 120 : f.ad_seconds })}>
                <option value="">No commercials</option>
                {others.data?.filter((o) => o.id !== c.id).map((o) => <option key={o.id} value={o.id}>{o.number != null ? `${o.number} ` : ""}{o.name}</option>)}
              </select></Field>
            {f.ads_channel_id != null && <Field label="Commercial pod length (seconds)" hint="at most one pod per 20 minutes">
              <input type="number" min={15} max={600} value={f.ad_seconds} onChange={(e) => setF({ ...f, ad_seconds: Number(e.target.value) })} /></Field>}
          </>) : <>
            <Field label="Shuffle seed"><input type="text" {...txt("seed")} /></Field>
            <Field label="Avoid repeating the last N programmes"><input type="number" min={0} value={f.repeat_avoid_count}
              onChange={(e) => setF({ ...f, repeat_avoid_count: Number(e.target.value) })} /></Field>
          </>}
          <Field label="When nothing can air"><select value={f.fallback_item_id} onChange={(e) => setF({ ...f, fallback_item_id: e.target.value })}>
            <option value="">Show the generated “off air” card</option>
            {c.items.map((i) => <option key={i.id} value={i.media_item_id}>Play: {i.title?.slice(0, 60)}</option>)}</select></Field>
        </div>
        {!lineup && <div className="checks">
          <label className="inline"><input type="checkbox" {...chk("idents_between")} /> Station ident between programmes</label>
          <label className="inline"><input type="checkbox" {...chk("filler_pad")} /> Pad up to block starts with filler</label>
        </div>}
      </fieldset>

      <fieldset>
        <legend>Breaks</legend>
        <div className="fields">
          <Field label="Break style"><select value={f.break_style} onChange={(e) => setF({ ...f, break_style: e.target.value as ChannelDetail["break_style"] })}>
            <option value="auto">Automatic (from the look)</option>
            <option value="bumper">Animated “Coming up next” bumper</option>
            <option value="lineup">“Up next” lineup card</option></select></Field>
          <Field label="Break card length (seconds)"><input type="number" min={4} max={120} value={f.break_seconds}
            onChange={(e) => setF({ ...f, break_seconds: Number(e.target.value) })} /></Field>
          <Field label="Look (cards and drawn logo)"><select value={f.card_theme} onChange={(e) => setF({ ...f, card_theme: e.target.value })}>
            {meta.looks.map((l) => <option key={l.key} value={l.key}>{l.label}</option>)}</select></Field>
          <Field label="On-screen graphics" hint="drawn over programmes; they are re-encoded instead of passed through">
            <select value={f.on_screen} onChange={(e) => setF({ ...f, on_screen: e.target.value as ChannelDetail["on_screen"] })}>
              <option value="off">None</option>
              <option value="bug">Logo in the corner</option>
              <option value="bug_next">Logo, and a “next” strap in the last minute</option>
            </select></Field>
        </div>
        <label className="inline"><input type="checkbox" {...chk("breaks_enabled")} /> {lineup
          ? "“Up next” card between programmes inside a block" : "“Up next” card before each programme"}</label>
      </fieldset>

      <fieldset>
        <legend>Output and catch-up</legend>
        <div className="fields">
          <Field label="Stream output" hint="auto remuxes ready files and transcodes the rest"><select value={f.playback_format} onChange={(e) => setF({ ...f, playback_format: e.target.value })}>
            {meta.formats.map((m) => <option key={m}>{m}</option>)}</select></Field>
          <Field label="Programme history (catch-up window)"><select value={f.catchup_days} onChange={(e) => setF({ ...f, catchup_days: Number(e.target.value) })}>
            {meta.retention_choices.map((d) => <option key={d} value={d}>{d} day{d > 1 ? "s" : ""}</option>)}</select></Field>
          <Field label="Logo URL" hint="an uploaded logo takes precedence"><input type="url" {...txt("logo_url")} /></Field>
        </div>
        <label className="inline"><input type="checkbox" {...chk("catchup_enabled")} /> Catch-up and Start Over (nothing is recorded)</label>
      </fieldset>

      <fieldset>
        <legend>Overnight closedown</legend>
        <p className="hint">The channel signs off after the programme running at the start time, shows colour bars, and comes back with
          the first programme at or after the end time ({meta.timezone}).</p>
        <label className="inline"><input type="checkbox" checked={!!f.signoff}
          onChange={(e) => setF({ ...f, signoff: e.target.checked ? { start: "02:00", end: "06:00" } : null })} /> Close down overnight</label>
        {f.signoff && <div className="fields" style={{ marginTop: 8 }}>
          <Field label="Signs off from"><input type="time" value={f.signoff.start} onChange={(e) => setF({ ...f, signoff: { ...f.signoff!, start: e.target.value } })} /></Field>
          <Field label="Back on air at"><input type="time" value={f.signoff.end} onChange={(e) => setF({ ...f, signoff: { ...f.signoff!, end: e.target.value } })} /></Field>
        </div>}
      </fieldset>

      {lineup && <LiveWindowsField value={f.live_windows ?? []} tz={meta.timezone}
        onChange={(live_windows) => setF({ ...f, live_windows })} />}

      <fieldset>
        <legend>Discovery rules feeding this channel</legend>
        <p className="hint">Approved finds from these rules join the channel automatically.</p>
        <div className="checks">
          {rules.data?.map((r) => (
            <label key={r.id} className="inline small"><input type="checkbox" checked={f.rule_ids.includes(r.id)} onChange={(e) =>
              setF({ ...f, rule_ids: e.target.checked ? [...f.rule_ids, r.id] : f.rule_ids.filter((x) => x !== r.id) })} /> {r.name}</label>
          ))}
          {rules.data && !rules.data.length && <span className="small muted">No rules yet.</span>}
        </div>
      </fieldset>

      <div className="savebar">
        <Act className="primary" disabled={!dirty} run={async () => {
          await api.patch(`/channels/${c.id}`, {
            name: f.name, tvg_id: f.tvg_id, group_title: f.group_title, logo_url: f.logo_url || null, mode: f.mode, seed: f.seed,
            repeat_avoid_count: f.repeat_avoid_count, playback_format: f.playback_format, number: f.number ? Number(f.number) : null,
            fallback_item_id: f.fallback_item_id ? Number(f.fallback_item_id) : null, catchup_days: f.catchup_days, description: f.description || null,
            enabled: f.enabled, idents_between: f.idents_between, filler_pad: f.filler_pad, catchup_enabled: f.catchup_enabled, rule_ids: f.rule_ids,
            breaks_enabled: f.breaks_enabled, break_seconds: f.break_seconds, card_theme: f.card_theme, break_style: f.break_style,
            bump_every_minutes: f.bump_every_minutes, series_run: f.series_run, ads_channel_id: f.ads_channel_id,
            ad_seconds: f.ad_seconds, on_screen: f.on_screen, signoff: f.signoff ?? {}, live_windows: f.live_windows ?? [],
          });
          onSaved();
        }} ok="Channel saved.">Save changes</Act>
        {dirty ? <>
          <button type="button" className="ghost" onClick={() => setF(init())}>Discard</button>
          <span className="small muted">Unsaved changes</span>
        </> : <span className="small muted">All changes saved</span>}
      </div>
    </div>
  );
}

function ItemsPanel({ c, setC }: { c: ChannelDetail; setC: (d: ChannelDetail) => void }) {
  const meta = useMeta();
  const [q, setQ] = useState("");
  const [role, setRole] = useState("programme");
  const [pick, setPick] = useState<number[]>([]);
  const approved = useLoad(() => api.get<Paged<MediaSummary>>(`/catalogue${qs({ status: "APPROVED", q, per_page: 100, sort: "title" })}`), [q]);
  const have = new Set(c.items.map((i) => i.media_item_id));
  return (
    <div className="panel">
      <div className="panel-head"><h3>Content <span className="muted">({c.items.length})</span></h3></div>
      <div className="scroll">
        <table>
          <thead><tr><th>Pos</th><th>Item</th><th>Role</th><th>Duration</th>{c.mode === "lineup" && <th title="Skip a tape's leader or tail (seconds)">Trim in / out</th>}<th>Airs?</th><th></th></tr></thead>
          <tbody>
            {c.items.map((i) => (
              <tr key={i.id}>
                <td><input type="number" defaultValue={i.position} style={{ width: 64 }} onBlur={async (e) => {
                  if (Number(e.target.value) !== i.position) setC(await api.patch<ChannelDetail>(`/channels/${c.id}/items/${i.id}`, { position: Number(e.target.value) }));
                }} /></td>
                <td><Link to={`/items/${i.media_item_id}`}>{i.title}</Link>{i.review_status && i.review_status !== "APPROVED" && <> <StatusChip s={i.review_status} /></>}</td>
                <td><select value={i.role} onChange={async (e) => setC(await api.patch<ChannelDetail>(`/channels/${c.id}/items/${i.id}`, { role: e.target.value }))}>
                  {meta.roles.map((r) => <option key={r}>{r}</option>)}</select></td>
                <td className="small">{fmtDur(i.duration)}</td>
                {c.mode === "lineup" && <td className="row" style={{ flexWrap: "nowrap" }}>
                  {(["in_s", "out_s"] as const).map((k) => (
                    <input key={k} type="number" min={0} placeholder={k === "in_s" ? "0" : "end"} defaultValue={i[k] ?? ""} style={{ width: 70 }}
                      onBlur={async (e) => {
                        const v = e.target.value === "" ? null : Number(e.target.value);
                        if (v !== i[k]) setC(await api.patch<ChannelDetail>(`/channels/${c.id}/items/${i.id}`, { [k]: v }));
                      }} />
                  ))}</td>}
                <td>{i.schedulable ? <Chip cls="ok">eligible</Chip> : <Chip cls="warn" >not eligible</Chip>}</td>
                <td><Act className="danger" run={async () => setC(await api.del<ChannelDetail>(`/channels/${c.id}/items/${i.id}`))}>Remove</Act></td>
              </tr>
            ))}
            {!c.items.length && <tr><td colSpan={7} className="muted">No content yet. Add approved items below.</td></tr>}
          </tbody>
        </table>
      </div>
      <h3>Add approved items</h3>
      <div className="toolbar">
        <input type="text" placeholder="Filter approved items…" onKeyDown={(e) => e.key === "Enter" && setQ((e.target as HTMLInputElement).value)} />
        <select value={role} onChange={(e) => setRole(e.target.value)}>{meta.roles.map((r) => <option key={r}>{r}</option>)}</select>
        <Act className="primary" disabled={!pick.length} run={async () => {
          setC(await api.post<ChannelDetail>(`/channels/${c.id}/items`, { item_ids: pick, role }));
          setPick([]);
        }} ok="Added.">Add {pick.length} selected</Act>
      </div>
      <div style={{ maxHeight: 260, overflow: "auto" }}>
        {approved.data?.items.filter((m) => !have.has(m.id)).map((m) => (
          <label key={m.id} className="small" style={{ display: "flex", gap: 6 }}>
            <input type="checkbox" checked={pick.includes(m.id)} onChange={(e) => setPick(e.target.checked ? [...pick, m.id] : pick.filter((x) => x !== m.id))} />
            {m.title} <span className="muted">{fmtDur(m.duration)}</span> {m.schedulable ? null : <Chip cls="warn">{m.iptv_status}</Chip>}
          </label>
        ))}
      </div>
    </div>
  );
}

function LookPanel({ c }: { c: ChannelDetail }) {
  const meta = useMeta();
  const [v, setV] = useState(0);
  useEffect(() => setV((x) => x + 1), [c.look, c.name, c.number]);
  const look = meta.looks.find((l) => l.key === c.look)?.label ?? c.look;
  return (
    <div className="panel">
      <div className="spread"><h3 style={{ margin: 0 }}>{c.break_style_resolved === "bumper" ? "Coming up next bumper" : "Up next card"}</h3>
        <button type="button" onClick={() => setV(v + 1)}>Refresh</button></div>
      <img key={v} src={`/api/v1/channels/${c.id}/card-preview.png?v=${v}`} alt={`Up next card for ${c.name}`}
        style={{ width: "100%", aspectRatio: "16/9", borderRadius: 6, background: "var(--chip)", marginTop: 8 }} />
      <p className="small muted">Look: <b>{look}</b>{c.card_theme === "auto" ? " (automatic)" : ""}. The next three programmes as the card shows them now
        {c.break_style_resolved === "bumper" ? " (a still: on air the bumper animates and plays a few seconds of the next show)" : ""}.
        {c.breaks_enabled ? ` Airs for ${c.break_seconds}s before each programme.` : " Break cards are off for this channel (see Settings)."}</p>
    </div>
  );
}

function LogoPanel({ c, setC }: { c: ChannelDetail; setC: (d: ChannelDetail) => void }) {
  const [file, setFile] = useState<File | null>(null);
  const source = c.logo_file ? (c.logo_generated ? "Drawn in the channel’s look" : "Uploaded") : c.logo ? "From the logo URL" : null;
  return (
    <div className="panel">
      <h3 style={{ marginTop: 0 }}>Logo</h3>
      {c.logo ? <img src={c.logo_file ? `/logos/${c.logo_file}` : c.logo} alt={`${c.name} logo`} style={{ width: 128, height: 128, objectFit: "contain", borderRadius: 6 }} />
        : <p className="small muted">No logo yet: one is drawn on the next schedule run.</p>}
      {source && <p className="small muted">{source}. An upload wins, then a logo URL, otherwise ArchiveTV draws one.</p>}
      <div className="row" style={{ marginTop: 8 }}>
        <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        <Act disabled={!file} run={async () => {
          const fd = new FormData();
          fd.append("file", file!);
          setC(await api.post<ChannelDetail>(`/channels/${c.id}/logo`, fd));
        }} ok="Logo uploaded. Refresh the account in Dispatcharr to pick it up.">Upload</Act>
        <Act run={async () => setC(await api.post<ChannelDetail>(`/channels/${c.id}/logo/generate`))}
          confirm={c.logo_file && !c.logo_generated ? "Replace the uploaded logo with a drawn one?" : undefined}
          ok="Logo drawn in the channel’s look.">{c.logo_generated ? "Redraw" : "Draw a logo"}</Act>
        {c.logo_file && !c.logo_generated && <Act className="danger" run={async () => setC(await api.del<ChannelDetail>(`/channels/${c.id}/logo`))}
          ok="Uploaded logo removed.">Remove upload</Act>}
      </div>
      <p className="small muted">PNG, JPEG or WebP up to 1 MB. Used in the M3U, XMLTV, Xtream Codes feeds and the public guide.</p>
    </div>
  );
}

function BlocksPanel({ c, setC, reload }: { c: ChannelDetail; setC: (d: ChannelDetail) => void; reload: () => void }) {
  const [b, setB] = useState({ name: "", start_time: "08:00", end_time: "10:00", days: "0123456", tag_filter: "", mode: "shuffle" });
  return (
    <div className="panel">
      <h3 style={{ marginTop: 0 }}>Time blocks</h3>
      <p className="small muted">Recurring wall-clock blocks in the display timezone (used in block mode). Outside blocks the channel shuffles.</p>
      {c.blocks.map((x) => (
        <div key={x.id} className="spread small">
          <span><b>{x.name}</b> {x.start_time}–{x.end_time} · {x.days.split("").map((d) => DAYS[Number(d)]).join(" ")} · {x.mode}
            {x.tag_filter && <> · tags <code>{x.tag_filter}</code></>}</span>
          <Act className="danger" run={async () => { await api.del(`/blocks/${x.id}`); reload(); }}>×</Act>
        </div>
      ))}
      <div className="fields" style={{ marginTop: 8 }}>
        <Field label="Name"><input type="text" value={b.name} onChange={(e) => setB({ ...b, name: e.target.value })} placeholder="Morning cartoons" /></Field>
        <Field label="Start"><input type="time" value={b.start_time} onChange={(e) => setB({ ...b, start_time: e.target.value })} /></Field>
        <Field label="End"><input type="time" value={b.end_time} onChange={(e) => setB({ ...b, end_time: e.target.value })} /></Field>
        <Field label="Tag filter (comma)"><input type="text" value={b.tag_filter} onChange={(e) => setB({ ...b, tag_filter: e.target.value })} /></Field>
        <Field label="Order"><select value={b.mode} onChange={(e) => setB({ ...b, mode: e.target.value })}><option>shuffle</option><option>sequential</option></select></Field>
      </div>
      <div className="row small">
        {DAYS.map((d, i) => (
          <label key={d} className="inline"><input type="checkbox" checked={b.days.includes(String(i))} onChange={(e) =>
            setB({ ...b, days: e.target.checked ? [...b.days, String(i)].sort().join("") : b.days.replace(String(i), "") })} />{d}</label>
        ))}
      </div>
      <p><Act disabled={!b.name || !b.days} run={async () => {
        setC(await api.post<ChannelDetail>(`/channels/${c.id}/blocks`, { ...b, tag_filter: b.tag_filter || null }));
        setB({ ...b, name: "" });
      }} ok="Block added. Regenerate to apply it to the published schedule.">Add block</Act></p>
    </div>
  );
}

function DeletePanel({ c }: { c: ChannelDetail }) {
  const nav = useNavigate();
  const [confirm, setConfirm] = useState("");
  return (
    <div className="panel danger">
      <h3 style={{ marginTop: 0 }}>Delete channel</h3>
      <p className="small muted">Removes the channel and its schedule. Catalogue items are untouched.{c.pack_id ? " Its pack is uninstalled too, so you can install it again from Packs." : ""} Type <code>{c.slug}</code> to confirm.</p>
      <div className="row"><input type="text" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        <Act className="danger" disabled={confirm !== c.slug} run={async () => { await api.del(`/channels/${c.id}?confirm=${encodeURIComponent(confirm)}`); nav("/channels"); }}
          ok="Channel deleted.">Delete</Act></div>
    </div>
  );
}

// Bump decks are edited as text: one bump per paragraph, one slide per line.
const deckText = (deck: Bump[]) => deck.map((b) => b.slides.map((s) => s.text).join("\n")).join("\n\n");
const parseDeck = (text: string): Bump[] => text.split(/\n\s*\n/).map((p) => p.split("\n").map((l) => l.trim()).filter(Boolean))
  .filter((l) => l.length).map((l) => ({ slides: l.map((text) => ({ text })) }));

function LineupPanel({ c, onSaved }: { c: ChannelDetail; onSaved: () => void }) {
  const meta = useMeta();
  const info = useLoad(() => api.get<LineupInfo>(`/channels/${c.id}/lineup`), [c.id]);
  const [deck, setDeck] = useState(deckText(c.bumps));
  const [voice, setVoice] = useState(c.voice ?? "");
  useEffect(() => { setDeck(deckText(c.bumps)); setVoice(c.voice ?? ""); }, [c.id]);
  const d = info.data;
  return (
    <div className="panel">
      <h3 style={{ marginTop: 0 }}>Lineup</h3>
      <p className="small muted">The channel airs a published running order on a fixed clock, like an always-on station: everyone who tunes in
        lands in the same place. Changes to the content, trims or bumps publish a new version that takes over when the current segment ends.</p>
      {d && <>
        <div className="row">
          <Act run={async () => { await api.post(`/channels/${c.id}/lineup/publish`, {}); info.reload(); }} ok="Published.">Publish now</Act>
          <Act run={async () => { await api.post(`/channels/${c.id}/lineup/publish`, { reshuffle: true }); info.reload(); }}
            ok="Published a reshuffled version.">Publish reshuffled</Act>
          <span className="small muted">{d.station_bumps} station bumps · {d.block ? `bump break about every ${d.bump_every_minutes} min` : "bump after every programme"}</span>
        </div>
        <h4>Coming up</h4>
        <div className="scroll" style={{ maxHeight: 220 }}>
          <table><tbody>
            {d.segments.slice(0, 16).map((s, i) => (
              <tr key={i} className={s.kind === "video" ? "" : "muted"}>
                <td className="small">{fmtTime(s.start, meta.timezone, "time")}</td>
                <td>{s.kind === "video" ? s.title : s.kind === "ad" ? <span className="muted">Commercial: {s.title}</span>
                  : s.kind === "up-next" ? <Chip>up next</Chip>
                  : <Chip>{s.kind === "bump-open" ? "bump, then commercials" : s.kind === "bump-close" ? "back: station bump" : `bump ${s.bump?.[0] ?? ""}`}</Chip>}</td>
                <td className="small">{fmtDur(s.seconds)}</td>
              </tr>
            ))}
            {!d.segments.length && <tr><td className="muted">Nothing published yet: add eligible programmes.</td></tr>}
          </tbody></table>
        </div>
        <h4>Versions</h4>
        <div className="scroll" style={{ maxHeight: 160 }}>
          <table><thead><tr><th>v</th><th>Took over</th><th>Items</th><th>Runtime</th><th>Why</th></tr></thead><tbody>
            {[...d.versions].reverse().map((v) => (
              <tr key={v.v}><td>{v.v}</td><td className="small">{fmtTime(new Date(v.effectiveAtMs).toISOString(), meta.timezone)}</td>
                <td>{v.items}</td><td className="small">{fmtDur(v.videoSeconds)}</td><td className="small">{v.reason}</td></tr>
            ))}
          </tbody></table>
        </div>
      </>}
      <h4>Channel bumps</h4>
      <p className="small muted">One bump per paragraph, one slide per line. Each bump break plays one of these, then a station bump, then
        a closing “next” slide, over a darkened clip of the next programme and the channel's music.
        {d?.default_bumps && " This channel is using generated station-ID bumps until you write its own."}</p>
      <label className="small muted" htmlFor="voice">Channel voice: how the channel talks (guides drafted bumps)</label>
      <input id="voice" type="text" style={{ width: "100%", marginBottom: 8 }} value={voice} maxLength={600}
        placeholder="A late-night creature-feature host with a flashlight under the chin…" onChange={(e) => setVoice(e.target.value)} />
      <textarea rows={10} value={deck} onChange={(e) => setDeck(e.target.value)} placeholder={"You're watching the late show.\nStay up.\n\nDon't touch that dial."} />
      <div className="actions">
        <Act className="primary" run={async () => { await api.patch(`/channels/${c.id}`, { bumps: parseDeck(deck), voice: voice || null }); onSaved(); info.reload(); }}
          ok="Bumps saved; they take over at the next programme.">Save bumps</Act>
        <Act title="Drafts 20 more bumps in the channel's voice with your AI backend. Nothing is saved until you press Save."
          run={async () => {
            if (voice !== (c.voice ?? "")) await api.patch(`/channels/${c.id}`, { voice: voice || null });
            const r = await api.post<{ bumps: Bump[] }>(`/channels/${c.id}/bumps/draft`, { count: 20 });
            setDeck((cur) => [cur.trim(), deckText(r.bumps)].filter(Boolean).join("\n\n"));
            return r;
          }} ok={(r) => `Drafted ${(r as { bumps: Bump[] }).bumps.length} bumps below. Edit, then save.`}>Draft more with AI</Act>
        <span className="small muted">{parseDeck(deck).length} bumps</span>
      </div>
    </div>
  );
}

function RecreatePanel({ c, onDone }: { c: ChannelDetail; onDone: () => void }) {
  const [confirm, setConfirm] = useState("");
  const [clear, setClear] = useState(false);
  return (
    <div className="panel danger">
      <h3 style={{ marginTop: 0 }}>Recreate channel</h3>
      <p className="small muted">Starts the channel over from now: a new seed, the upcoming schedule{c.mode === "lineup" ? " and every lineup version" : ""} thrown
        away and a fresh timeline. Aired history stays for catch-up. Viewers reconnect onto the new timeline.
        {c.pack_id ? " This channel comes from a pack, which refills it straight away." : ""} Type <code>{c.slug}</code> to confirm.</p>
      <label className="inline small"><input type="checkbox" checked={clear} onChange={(e) => setClear(e.target.checked)} />
        {c.pack_id ? " Also drop content the pack didn't find (manual additions)" : " Also remove all content (start empty)"}</label>
      <div className="row"><input type="text" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        <Act className="danger" disabled={confirm !== c.slug} run={async () => {
          await api.post(`/channels/${c.id}/recreate${qs({ confirm, clear_items: clear })}`);
          setConfirm("");
          onDone();
        }} ok="Channel recreated.">Recreate</Act></div>
    </div>
  );
}
