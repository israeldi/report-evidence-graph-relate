# Report Evidence Graph

Trace a report claim back to its exact evidence before trusting the conclusion.

[Open the interactive Report Evidence Graph](https://israeldi.github.io/report-evidence-graph-relate/) to explore the fictional report and its source records in your browser.

[Follow changes to the browser inspector (Atom)](https://github.com/israeldi/report-evidence-graph-relate/commits/main/docs/index.html.atom). Your feed reader can subscribe to updates to the example page.

## Use case

A report can be numerically plausible yet wrong: a required cohort is missing, unrelated measurements are pooled, an identifier loses precision, or a threshold is applied to the wrong measurement clock. This new standalone demonstration uses a fictional rendering-service report. It never reads personal, customer, clinical or existing application data.

## How and why it uses Relate

- **Mode:** single-file embedded Relate database at `docs/evidence.rl`.
- **Graph:** Report nodes connect to Claim nodes via `CONTAINS`; Claim nodes link to Source nodes with `USES` relationships explicitly marking required or excluded evidence. Multiple claims share the same source nodes rather than duplicate their values.
- **Why a graph:** walking a claim's relationships makes missing sources and scope boundaries inspectable. A single source can support multiple conclusions without silently making unrelated evidence eligible.
- **Readback:** the inspector opens the persistent store read-only and runs parameterized writes only during initial creation. The actual Cypher traversal returns source values, roles, units, clocks and SHA-256 source fingerprints. A deterministic Decimal check classifies compatible required values against explicit thresholds. An absent measurement is unknown, not zero. Excluded evidence is shown but not used in the decision.
- **Boundary:** this is a human-directed report inspector, not an autonomous agent or model. No keys, API calls, network service, or paid services are needed at runtime; no inferred provenance or automated repair.

## Run the example locally

Open `docs/index.html` from a checkout for the pre-rendered browser inspector. It contains the results of the same Relate queries and runs without a server.

To rerun the queries, use Python 3.9+ and [the pinned `relate-db` wheel from PyPI](https://pypi.org/project/relate-db/1.5.0/). The package is `relate-db` and its Python import is `relate`. Version 1.5.0 has wheels for Intel and Apple silicon Macs, glibc Linux on x86-64 and ARM64, and Windows x86-64.

```sh
git clone https://github.com/israeldi/report-evidence-graph-relate.git
cd report-evidence-graph-relate
python3 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r requirements.txt
.venv/bin/python evidence_graph.py inspect
.venv/bin/python evidence_graph.py impact --source paid-1
.venv/bin/python evidence_graph.py render --out evidence-demo.html
.venv/bin/python -m unittest -v
```

On Windows, use `py -3 -m venv .venv` to create the virtual environment and `.\.venv\Scripts\python.exe` in place of `.venv/bin/python` for the remaining commands. Open `evidence-demo.html` in a browser.

To build a fresh database from the fictional fixture, run:

```sh
.venv/bin/python evidence_graph.py build --db evidence-new.rl
.venv/bin/python evidence_graph.py inspect --db evidence-new.rl
.venv/bin/python evidence_graph.py render --db evidence-new.rl --out evidence-new.html
```

The build refuses to overwrite an existing store. Tests use only temporary databases.

## Expected results

| Claim | Expected conclusion |
|---|---|
| Calibrated paid cold-start | BELOW |
| Required free-device cold-start | UNKNOWN |
| Both required cohorts | UNKNOWN |
| Historical warm-start | NOT_BELOW |

The exact identifier `9007199254740993` is stored as text; an additional native Relate integer node is read back by Python as an exact integer and serialized as a string at the browser boundary. The reverse traversal `Report → Claim → Source` identifies affected reports by role, including explicitly excluded paths. The synthetic source input is `fixtures/demo.json`. The repository contains the persistent `docs/evidence.rl` database and the browser inspector. A fingerprint identifies the input bytes of the canonicalized source object; it does not establish real-world truth.

## Originality and AI disclosure

New standalone project started December 4, 2026, inside the hackathon period. Implementation, documentation, and synthetic fixture authored with significant OpenAI ChatGPT coding assistance for Israel Diego Guerra. No existing proprietary project code, private records, or third-party images were copied. Relate is the sole runtime dependency; see its upstream license at https://github.com/relatedb/relate. Upstream components retain their own licenses. Public repository access does not grant additional licensing rights.

## Demo walkthrough

[76-second visual walkthrough with transcript](https://israeldi.github.io/products/report-evidence-graph-demo/) ([direct MP4](https://israeldi.github.io/report-evidence-graph-relate/demo-walkthrough.mp4)), based on the executed Relate query results. No third-party audio or media.
