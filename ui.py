import json
import os
import re
import signal
import subprocess
from datetime import datetime

import streamlit as st

LAB_NAME = os.getenv("CIL_LAB_NAME", "Cancer Insight Lab")
LAB_TAGLINE = os.getenv("CIL_LAB_TAGLINE", "Autonomous Discovery Infrastructure")
DISCOVERY_LEDGER_PATH = os.getenv("CIL_DISCOVERY_LEDGER_PATH", "discovery-ledger.jsonl")
BREAKTHROUGH_LEDGER_PATH = os.getenv("CIL_BREAKTHROUGH_LEDGER_PATH", "breakthrough-ledger.jsonl")
WATCHTOWER_PID_FILE = os.getenv("CIL_WATCHTOWER_PID_FILE", ".watchtower.pid")
WATCHTOWER_STOP_FILE = os.getenv("CIL_WATCHTOWER_STOP_FILE", ".watchtower.stop")

st.set_page_config(page_title=LAB_NAME, page_icon="🧬", layout="wide")


def parse_journal_entries() -> list[dict]:
    if not os.path.exists("researcher-journal.md"):
        return []

    with open("researcher-journal.md", "r", encoding="utf-8") as f:
        content = f.read()

    chunks = content.split("\n# Cancer Insight Lab | ")[1:]
    rows = []
    for chunk in chunks:
        try:
            lines = chunk.strip().split("\n")
            ts = lines[0].split(" | ")[0].strip()
            row = {
                "timestamp": ts,
                "datetime": datetime.strptime(ts, "%Y-%m-%d %H:%M"),
                "question": "",
                "hypothesis": "",
                "refined": "",
                "confidence": None,
                "critique": "",
                "meta": "",
                "total_score": None,
            }
            for i, line in enumerate(lines):
                nxt = lines[i + 1] if i + 1 < len(lines) else ""
                if line.startswith("## Question") and nxt.startswith("> "):
                    row["question"] = nxt[2:]
                elif line.startswith("## Initial Hypothesis") and nxt.startswith("> "):
                    row["hypothesis"] = nxt[2:]
                elif line.startswith("## Refined Hypothesis") and nxt.startswith("> "):
                    row["refined"] = nxt[2:]
                elif line.startswith("**Confidence**"):
                    m = re.search(r"(\d+\.\d+)", line)
                    row["confidence"] = float(m.group(1)) if m else None
                elif line.startswith("## Critique") and nxt.startswith("> "):
                    row["critique"] = nxt[2:]
                elif line.startswith("## Meta-Reflection") and nxt.startswith("> "):
                    row["meta"] = nxt[2:]
                elif line.startswith("- **Total Score**"):
                    m = re.search(r"(\d+\.\d+)", line)
                    row["total_score"] = float(m.group(1)) if m else None
            rows.append(row)
        except Exception:
            continue
    rows.sort(key=lambda x: x["datetime"], reverse=True)
    return rows


def load_discovery_events() -> list[dict]:
    if not os.path.exists(DISCOVERY_LEDGER_PATH):
        return []
    events = []
    with open(DISCOVERY_LEDGER_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except Exception:
                continue
    events.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    return events




def load_breakthrough_events() -> list[dict]:
    if not os.path.exists(BREAKTHROUGH_LEDGER_PATH):
        return []
    events = []
    with open(BREAKTHROUGH_LEDGER_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except Exception:
                continue
    events.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    return events

def read_pid() -> int | None:
    if not os.path.exists(WATCHTOWER_PID_FILE):
        return None
    try:
        return int(open(WATCHTOWER_PID_FILE, "r", encoding="utf-8").read().strip())
    except Exception:
        return None


def pid_running(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def watchtower_status() -> tuple[str, int | None]:
    pid = read_pid()
    return ("RUNNING", pid) if pid and pid_running(pid) else ("STOPPED", None)


def start_watchtower() -> str:
    status, _ = watchtower_status()
    if status == "RUNNING":
        return "Watchtower is already running"
    if os.path.exists(WATCHTOWER_STOP_FILE):
        os.remove(WATCHTOWER_STOP_FILE)
    proc = subprocess.Popen(["python", "watchtower.py", "--loop"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with open(WATCHTOWER_PID_FILE, "w", encoding="utf-8") as f:
        f.write(str(proc.pid))
    return f"Watchtower started (PID={proc.pid})"


def stop_watchtower() -> str:
    pid = read_pid()
    with open(WATCHTOWER_STOP_FILE, "w", encoding="utf-8") as f:
        f.write(datetime.now().isoformat())
    if pid and pid_running(pid):
        try:
            os.kill(pid, signal.SIGTERM)
            return f"Stop signal sent to PID={pid}"
        except Exception:
            return "Stop-file created; process will stop on next check"
    return "Stop-file created; no active process"


def matches(entry: dict, query: str) -> bool:
    if not query:
        return True
    blob = " ".join([
        entry.get("question", ""),
        entry.get("hypothesis", ""),
        entry.get("refined", ""),
        entry.get("critique", ""),
        entry.get("meta", ""),
    ]).lower()
    return query.lower() in blob


entries = parse_journal_entries()
events = load_discovery_events()
breakthroughs = load_breakthrough_events()
status, pid = watchtower_status()

st.title(LAB_NAME)
st.caption(LAB_TAGLINE)

# Control row
c1, c2, c3, c4 = st.columns([1, 1, 1, 2])
if c1.button("Start Watchtower", use_container_width=True):
    st.success(start_watchtower())
if c2.button("Stop Watchtower", use_container_width=True):
    st.warning(stop_watchtower())
if c3.button("Refresh", use_container_width=True):
    st.info("Refreshed")
c4.info(f"Watchtower: {status}{f' (PID {pid})' if pid else ''}")

with st.expander("Runtime details"):
    st.code("\n".join([
        f"PID file: {WATCHTOWER_PID_FILE}",
        f"Stop file: {WATCHTOWER_STOP_FILE}",
        f"Discovery ledger: {DISCOVERY_LEDGER_PATH}",
        "Manual run: python watchtower.py --loop",
    ]))

# Filters
st.subheader("Research Ledger")
f1, f2, f3, f4, f5 = st.columns([2, 1, 1, 1, 1])
query = f1.text_input("Search", placeholder="gene, pathway, mechanism, PMID...")
min_score = f2.slider("Min Score", 0.0, 1.0, 0.0, 0.01)
only_refined = f3.toggle("Refined only", False)
only_meta = f4.toggle("Meta only", False)
sort_mode = f5.selectbox("Sort", ["Newest", "Score", "Confidence"])

filtered = [e for e in entries if matches(e, query)]
filtered = [e for e in filtered if (e.get("total_score") or 0.0) >= min_score]
if only_refined:
    filtered = [e for e in filtered if e.get("refined")]
if only_meta:
    filtered = [e for e in filtered if e.get("meta")]

if sort_mode == "Score":
    filtered.sort(key=lambda x: x.get("total_score") or 0.0, reverse=True)
elif sort_mode == "Confidence":
    filtered.sort(key=lambda x: x.get("confidence") or 0.0, reverse=True)

scores = [e["total_score"] for e in filtered if e.get("total_score") is not None]
confs = [e["confidence"] for e in filtered if e.get("confidence") is not None]
valid_events = [e for e in events if e.get("validated")]
status_counts = {}
for e in events:
    stt = e.get("status", "candidate")
    status_counts[stt] = status_counts.get(stt, 0) + 1

k1, k2, k3, k4, k5, k6, k7 = st.columns(7)
k1.metric("Entries", len(entries))
k2.metric("Filtered", len(filtered))
k3.metric("Avg Score", f"{(sum(scores)/len(scores)):.3f}" if scores else "N/A")
k4.metric("Avg Confidence", f"{(sum(confs)/len(confs)):.3f}" if confs else "N/A")
k5.metric("Validated Events", len(valid_events))
k6.metric("Validated Status", status_counts.get("validated", 0))
k7.metric("Breakthroughs", len(breakthroughs))

tab1, tab2, tab3, tab4 = st.tabs(["Hypotheses", "Validation Events", "Dynamics", "Breakthroughs"])

with tab1:
    table = []
    for e in filtered[:300]:
        table.append({
            "Time": e["timestamp"],
            "Score": e.get("total_score"),
            "Confidence": e.get("confidence"),
            "Question": e.get("question", "")[:130],
            "Hypothesis": (e.get("refined") or e.get("hypothesis", ""))[:180],
            "Meta": bool(e.get("meta")),
        })
    st.dataframe(table, width="stretch", hide_index=True)

with tab2:
    ev_table = []
    for e in events[:400]:
        v = e.get("validation", {}) or {}
        ev_table.append({
            "Time": e.get("timestamp", ""),
            "Domain": e.get("domain", ""),
            "Status": e.get("status", "candidate"),
            "Validated": e.get("validated", False),
            "Gene1": v.get("gene1", ""),
            "Gene2": v.get("gene2", ""),
            "Cancer": v.get("cancer_type", ""),
            "r": v.get("correlation", ""),
            "p": v.get("p_value", ""),
            "Model": (e.get("llm", {}) or {}).get("model", ""),
            "Question": str(e.get("question", ""))[:110],
        })
    st.dataframe(ev_table, width="stretch", hide_index=True)

with tab3:
    if not filtered:
        st.info("No data for dynamics")
    else:
        series = [{"time": e["datetime"], "score": e.get("total_score") or 0.0, "confidence": e.get("confidence") or 0.0}
                  for e in sorted(filtered, key=lambda x: x["datetime"])]
        st.line_chart(series, x="time", y=["score", "confidence"], width="stretch")

st.download_button(
    "Export filtered hypotheses (JSON)",
    data=json.dumps(filtered, ensure_ascii=False, indent=2, default=str),
    file_name="hypotheses_filtered.json",
    mime="application/json",
)


with tab4:
    st.subheader("Validated Breakthroughs")
    if not breakthroughs:
        st.info("No validated breakthroughs yet.")
    else:
        bt_rows = []
        for e in breakthroughs[:300]:
            v = e.get("validation", {}) or {}
            bt_rows.append({
                "Time": e.get("timestamp", ""),
                "Discovery ID": e.get("discovery_id", ""),
                "Domain": e.get("domain", ""),
                "Score": (e.get("scores", {}) or {}).get("total", ""),
                "Confidence": e.get("confidence", ""),
                "Gene1": v.get("gene1", ""),
                "Gene2": v.get("gene2", ""),
                "Cancer": v.get("cancer_type", ""),
                "Question": str(e.get("question", ""))[:120],
            })
        st.dataframe(bt_rows, width="stretch", hide_index=True)

        st.download_button(
            "Export validated breakthroughs (JSON)",
            data=json.dumps(breakthroughs, ensure_ascii=False, indent=2, default=str),
            file_name="validated_breakthroughs.json",
            mime="application/json",
        )
