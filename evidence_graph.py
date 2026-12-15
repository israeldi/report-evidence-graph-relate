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
PUBLIC_HTML = ROOT / "docs/index.html"
PUBLIC_URL = "https://israeldi.github.io/report-evidence-graph-relate/"
REPOSITORY_URL = "https://github.com/israeldi/report-evidence-graph-relate"
INSPECTOR_FEED_URL = f"{REPOSITORY_URL}/commits/main/docs/index.html.atom"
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
    claims={c["id"]:c for c in data["claims"]}
    reports={r["id"]:r for r in data["reports"]}
    if len(reports)!=len(data["reports"]):
        raise ValueError("Duplicate report identity")
    for r in reports.values():
        if not r["claims"] or len(r["claims"])!=len(set(r["claims"])) or set(r["claims"])-set(claims):
            raise ValueError("Invalid report claim reference")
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

        for r in reports.values():
            db.execute("CREATE (:Report {id:$id,label:$label})", {"id":r["id"],"label":r["label"]})
            for claim in r["claims"]:
                db.execute("MATCH (r:Report {id:$report}),(c:Claim {id:$claim}) CREATE (r)-[:CONTAINS]->(c)",
                           {"report":r["id"],"claim":claim})
        db.execute("CREATE (:ExactInteger {id:'boundary',value:$value})",{"value":9007199254740993})

IMPACT_QUERY = """MATCH (r:Report)-[:CONTAINS]->(c:Claim)-[u:USES]->(s:Source {id:$source})
RETURN r.id AS report, r.label AS report_label,c.id AS claim, u.role AS role ORDER BY report,claim"""

def impact(path, source):
    with relate.connect(str(path), read_only=True) as db:
        found=db.execute("MATCH (s:Source {id:$source}) RETURN count(s) AS n",{"source":source}).single()["n"]
        if not found: return {"source":source,"state":"UNKNOWN_SOURCE","paths":[]}
        return {"source":source,"state":"KNOWN_SOURCE","paths":[dict(r) for r in db.execute(IMPACT_QUERY,{"source":source})]}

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
        exact_int=db.execute("MATCH (n:ExactInteger {id:'boundary'}) RETURN n.value AS value").single()["value"]
        if type(exact_int) is not int: raise ValueError("Native integer type lost")
        source_ids=[r["id"] for r in db.execute("MATCH (s:Source) RETURN s.id AS id ORDER BY id")]
    groups={}
    for row in rows:
        row["status"]=status(row)
        group=groups.setdefault(row["claim"],{"id":row["claim"],"title":row["claim_label"],"evidence":[]})
        group["evidence"].append(row)
    for group in groups.values():
        states=[r["status"] for r in group["evidence"] if r["role"]=="required"]
        group["status"]="NOT_BELOW" if "NOT_BELOW" in states else "UNKNOWN" if not states or any(x!="BELOW" for x in states) else "BELOW"
    return {"source_count":count,"exact_identifier":exact,"native_integer_text":str(exact_int),"claims":list(groups.values()),"impact":[impact(path,x) for x in source_ids]}

def render(result, path):
    esc=lambda s:html.escape(str(s))
    cards=[]
    for c in result["claims"]:
        rows=[]
        for r in c["evidence"]:
            rows.append(f'<li><span class="badge {esc(r["status"])}">{esc(r["status"])}</span> <strong>{esc(r["source_label"])}</strong><br/><small>{esc(r["source"])} · {esc(r["role"])} · {esc(r["clock"])}</small><p>{esc("Unknown" if r["value"] is None else r["value"])} {esc(r["unit"])} <code>{esc(r["digest"][:12])}…</code></p></li>')
        cards.append(f'<details open><summary><span class="badge {esc(c["status"])}">{esc(c["status"])}</span> {esc(c["title"])}</summary><ul>{"".join(rows)}</ul></details>')
    impacts=[]
    for i in result["impact"]:
        links="".join(f'<li><b>{esc(r["report_label"])}</b> → {esc(r["claim"])} → <span class="badge">{esc(r["role"])}</span></li>' for r in i["paths"])
        impacts.append(f'<details><summary>{esc(i["source"])} · {len(i["paths"])} paths</summary><ul>{links or "<li>No linked report claims</li>"}</ul></details>')
    title = "Report Evidence Graph"
    metadata = ""
    public_links = ""
    if Path(path).resolve() == PUBLIC_HTML:
        title = "Report Evidence Graph | Trace Claims to Source Evidence"
        description = (
            "Trace claims in a fictional report to source rows, exact values, dates, "
            "and integrity fingerprints in an interactive Relate evidence graph."
        )
        preview_url = f"{PUBLIC_URL}report-evidence-graph-preview.jpg"
        preview_alt = "Diagram of how an example report links through claims to shared synthetic source records."
        entity = {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": title,
            "url": PUBLIC_URL,
            "description": description,
            "mainEntity": {
                "@type": "SoftwareSourceCode",
                "name": "Report Evidence Graph",
                "codeRepository": REPOSITORY_URL,
                "programmingLanguage": "Python",
            },
        }
        metadata = f'''
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{PUBLIC_URL}">
<link rel="alternate" type="application/atom+xml" title="Report Evidence Graph inspector updates" href="{INSPECTOR_FEED_URL}">
<meta property="og:type" content="website">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{PUBLIC_URL}">
<meta property="og:image" content="{preview_url}">
<meta property="og:image:alt" content="{esc(preview_alt)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="{preview_url}">
<meta name="twitter:image:alt" content="{esc(preview_alt)}">
<script type="application/ld+json">{json.dumps(entity)}</script>
'''
        public_links = (
            '<p><a href="evidence.rl" download="evidence.rl">Download the sample Relate database</a> · '
            f'<a href="{REPOSITORY_URL}/blob/main/fixtures/demo.json">Browse the fictional JSON fixture</a> · '
            f'<a href="{REPOSITORY_URL}#run-the-example-locally">Reproduce the demo locally</a>.</p>'
            f'<p><a href="{REPOSITORY_URL}">Inspect the Python source and synthetic fixture</a>'
            ' or <a href="https://israeldi.github.io/products/report-evidence-graph-demo/">watch the 76-second walkthrough with its transcript</a> (<a href="demo-walkthrough.mp4">direct MP4</a>).</p>'
            f'<p><a href="{INSPECTOR_FEED_URL}">Follow changes to the browser inspector (Atom)</a>.</p>'
        )
    page=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">{metadata}<title>{esc(title)}</title><style>
    *{{box-sizing:border-box}}body{{font:16px system-ui;color:#202a3a;background:#f2f5f8;margin:0}}main{{max-width:960px;margin:auto;padding:32px 20px}}h1{{font-size:clamp(2rem,5vw,3.5rem);letter-spacing:-.05em;margin:.2em 0}}.eyebrow{{color:#126e64;font-weight:700;letter-spacing:.12em;text-transform:uppercase}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:16px}}details{{border:1px solid #c6d3db;border-radius:14px;background:white;padding:16px}}summary{{cursor:pointer;font-weight:700;line-height:1.6}}summary:focus-visible{{outline:3px solid #126e64}}ul{{list-style:none;padding-left:18px;border-left:2px solid #c6d3db}}li{{margin:14px 0;padding:12px;background:#f4f7fa;border-radius:8px}}small{{color:#48596c}}.badge{{font-size:.75rem;padding:.25em .5em;border-radius:4px;background:#e4eaf0;color:#24334a}}.BELOW{{background:#c5f4dd;color:#075438}}.UNKNOWN,.MISSING,.INCOMPATIBLE,.INVALID{{background:#ffe7a3;color:#654600}}.NOT_BELOW{{background:#ffd6d8;color:#921b27}}code{{font-family:monospace;overflow-wrap:anywhere}}footer{{margin-top:28px;font-size:.9rem;color:#48596c}}</style><main>
    <div class="eyebrow">Relate · Local evidence inspector</div><h1>Report Evidence Graph</h1><p>A fictional report can be wrong even when every number looks plausible. Expand or collapse each claim to trace its source, precise value, clock, and integrity fingerprint.</p>{public_links}<p><strong>{result["source_count"]} sources</strong> · exact identifier <code>{esc(result["exact_identifier"])}</code> preserved as text. Relate also returned the exact native integer <code>{esc(result["native_integer_text"])}</code>, serialized as text for browsers.</p><h2>Claim → source evidence</h2><div class="grid">{"".join(cards)}</div><h2>Source → claim → affected report</h2><p>Choose a source to see which reports require review if it changes. Excluded relationships are context only, not decision inputs.</p><div class="grid">{"".join(impacts)}</div><footer>Generated from a persistent Relate graph via a read-only Cypher traversal. Synthetic data only. No private data, action execution, inference, network service, or clinical claims.</footer></main></html>'''
    Path(path).write_text(page)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["build","inspect","render","impact"])
    parser.add_argument("--db",type=Path,default=ROOT/"docs/evidence.rl")
    parser.add_argument("--out",type=Path,default=PUBLIC_HTML)
    parser.add_argument("--source",default="paid-1")
    args=parser.parse_args()
    if args.action=="build": build(args.db)
    elif args.action=="inspect": print(json.dumps(inspect(args.db),indent=2))
    elif args.action=="impact": print(json.dumps(impact(args.db,args.source),indent=2))
    else: render(inspect(args.db),args.out)
if __name__=="__main__": main()
