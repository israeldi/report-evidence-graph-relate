"""Report Evidence Graph: human-directed evidence inspection, no agent actions."""
import argparse
from decimal import Decimal, InvalidOperation
import hashlib
import html
import json
from pathlib import Path
import relate

ROOT = Path(__file__).resolve().parent
FIXTURE = ROOT / "fixtures/demo.json"
QUERY = """MATCH (c:Claim)-[r:USES]->(s:Source)
RETURN c.id AS claim, c.label AS claim_label, c.threshold AS threshold,
c.unit AS expected_unit, c.clock AS expected_clock, r.role AS role,
s.id AS source, s.label AS source_label, s.value AS value,
s.unit AS unit, s.clock AS clock, s.digest AS digest
ORDER BY claim, role, source"""

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def build(path, fixture=FIXTURE):
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite {path}; use a new path")
    data = json.loads(Path(fixture).read_text())
    sources = {s["id"]: s for s in data["sources"]}
    if len(sources) != len(data["sources"]) or len({c["id"] for c in data["claims"]}) != len(data["claims"]):
        raise ValueError("Duplicate identity")
    for c in data["claims"]:
        ids = c["required"] + c.get("excluded", [])
        if not c["required"] or len(ids) != len(set(ids)) or set(ids)-set(sources):
            raise ValueError("Incomplete, duplicate or unresolved source reference")
    with relate.connect(str(path)) as db:
        for s in sources.values():
            db.execute("CREATE (:Source {id:$id,label:$label,value:$value,unit:$unit,clock:$clock,cohort:$cohort,digest:$digest})",
                       {**s,"digest":digest(s)})
        for c in data["claims"]:
            db.execute("CREATE (:Claim {id:$id,label:$label,threshold:$threshold,unit:$unit,clock:$clock})",
                       {k:c[k] for k in ("id","label","threshold","unit","clock")})
            for role, ids in (("required",c["required"]),("excluded",c.get("excluded",[]))):
                for source in ids:
                    db.execute("MATCH (c:Claim {id:$claim}), (s:Source {id:$source}) CREATE (c)-[:USES {role:$role}]->(s)",
                               {"claim":c["id"],"source":source,"role":role})

def status(row):
    if row["role"] != "required": return "EXCLUDED"
    if row["unit"] != row["expected_unit"] or row["clock"] != row["expected_clock"]: return "INCOMPATIBLE"
    if row["value"] is None: return "MISSING"
    try:
        value, threshold = Decimal(row["value"]), Decimal(row["threshold"])
        if not value.is_finite() or not threshold.is_finite(): return "INVALID"
        return "BELOW" if value < threshold else "NOT_BELOW"
    except (InvalidOperation, ValueError, TypeError): return "INVALID"

def inspect(path):
    with relate.connect(str(path), read_only=True) as db:
        rows = [dict(r) for r in db.execute(QUERY)]
        count = db.execute("MATCH (s:Source) RETURN count(s) AS n").single()["n"]
        exact = db.execute("MATCH (s:Source {id:'exact-1'}) RETURN s.value AS value").single()["value"]
    groups={}
    for row in rows:
        row["status"]=status(row)
        group=groups.setdefault(row["claim"],{"id":row["claim"],"title":row["claim_label"],"evidence":[]})
        group["evidence"].append(row)
    for group in groups.values():
        states=[r["status"] for r in group["evidence"] if r["role"]=="required"]
        group["status"]="NOT_BELOW" if "NOT_BELOW" in states else "UNKNOWN" if not states or any(x!="BELOW" for x in states) else "BELOW"
    return {"source_count":count,"exact_identifier":exact,"claims":list(groups.values())}

def render(result, path):
    esc=lambda s:html.escape(str(s))
    cards=[]
    for c in result["claims"]:
        rows=[]
        for r in c["evidence"]:
            rows.append(f'<li><span class="badge {esc(r["status"])}">{esc(r["status"])}</span> <strong>{esc(r["source_label"])}</strong><br/><small>{esc(r["source"])} · {esc(r["role"])} · {esc(r["clock"])}</small><p>{esc("Unknown" if r["value"] is None else r["value"])} {esc(r["unit"])} <code>{esc(r["digest"][:12])}…</code></p></li>')
        cards.append(f'<details open><summary><span class="badge {esc(c["status"])}">{esc(c["status"])}</span> {esc(c["title"])}</summary><ul>{"".join(rows)}</ul></details>')
    page=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Report Evidence Graph</title><style>
    *{{box-sizing:border-box}}body{{font:16px system-ui;color:#202a3a;background:#f2f5f8;margin:0}}main{{max-width:960px;margin:auto;padding:32px 20px}}h1{{font-size:clamp(2rem,5vw,3.5rem);letter-spacing:-.05em;margin:.2em 0}}.eyebrow{{color:#126e64;font-weight:700;letter-spacing:.12em;text-transform:uppercase}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:16px}}details{{border:1px solid #c6d3db;border-radius:14px;background:white;padding:16px}}summary{{cursor:pointer;font-weight:700;line-height:1.6}}summary:focus-visible{{outline:3px solid #126e64}}ul{{list-style:none;padding-left:18px;border-left:2px solid #c6d3db}}li{{margin:14px 0;padding:12px;background:#f4f7fa;border-radius:8px}}small{{color:#48596c}}.badge{{font-size:.75rem;padding:.25em .5em;border-radius:4px;background:#e4eaf0;color:#24334a}}.BELOW{{background:#c5f4dd;color:#075438}}.UNKNOWN,.MISSING,.INCOMPATIBLE,.INVALID{{background:#ffe7a3;color:#654600}}.NOT_BELOW{{background:#ffd6d8;color:#921b27}}code{{font-family:monospace;overflow-wrap:anywhere}}footer{{margin-top:28px;font-size:.9rem;color:#48596c}}</style><main>
    <div class="eyebrow">Relate · Local evidence inspector</div><h1>Report Evidence Graph</h1><p>A fictional report can be wrong even when every number looks plausible. Expand or collapse each claim to trace its source, precise value, clock, and integrity fingerprint.</p><p><strong>{result["source_count"]} sources</strong> · exact identifier <code>{esc(result["exact_identifier"])}</code> preserved as text.</p><div class="grid">{"".join(cards)}</div><footer>Generated from a persistent Relate graph via a read-only Cypher traversal. Synthetic data only. No private data, action execution, inference, network service, or clinical claims.</footer></main></html>'''
    Path(path).write_text(page)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["build","inspect","render"])
    parser.add_argument("--db",type=Path,default=ROOT/"docs/evidence.rl")
    parser.add_argument("--out",type=Path,default=ROOT/"docs/index.html")
    args=parser.parse_args()
    if args.action=="build": build(args.db)
    elif args.action=="inspect": print(json.dumps(inspect(args.db),indent=2))
    else: render(inspect(args.db),args.out)
if __name__=="__main__": main()
