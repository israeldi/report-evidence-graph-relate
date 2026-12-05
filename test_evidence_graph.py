import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from evidence_graph import build, inspect, status, render, impact, FIXTURE
import json

class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.db=self.root/"test.rl"
        build(self.db)
    def tearDown(self): self.tmp.cleanup()
    def test_persisted_graph(self):
        result=inspect(self.db)
        self.assertEqual(result["source_count"],6)
        self.assertEqual(result["exact_identifier"],"9007199254740993")
        self.assertEqual({c["id"]:c["status"] for c in result["claims"]},
                         {"paid":"BELOW","all":"UNKNOWN","free":"UNKNOWN","historical":"NOT_BELOW"})
    def test_excluded_incompatible(self):
        group=next(c for c in inspect(self.db)["claims"] if c["id"]=="all")
        self.assertEqual({r["source"] for r in group["evidence"] if r["status"]=="EXCLUDED"},{"old-1","units-1"})
    def test_boundary_and_units(self):
        r={"role":"required","expected_unit":"ms","unit":"ms","clock":"a","expected_clock":"a","threshold":"10000","value":"10000"}
        self.assertEqual(status(r),"NOT_BELOW")
        self.assertEqual(status({**r,"unit":"s"}),"INCOMPATIBLE")
        self.assertEqual(status({**r,"clock":"b"}),"INCOMPATIBLE")
        self.assertEqual(status({**r,"value":None}),"MISSING")
        self.assertEqual(status({**r,"value":"0"}),"BELOW")
        self.assertEqual(status({**r,"value":"NaN"}),"INVALID")
    def test_no_overwrite(self):
        with self.assertRaises(FileExistsError): build(self.db)
    def test_missing_reference(self):
        d=json.loads(FIXTURE.read_text());d["claims"][0]["required"].append("not-present")
        f=self.root/"bad.json"; f.write_text(json.dumps(d))
        with self.assertRaises(ValueError): build(self.root/"bad.rl",f)
    def test_native_integer_readback(self):
        self.assertEqual(inspect(self.db)["native_integer_text"],"9007199254740993")
    def test_reverse_impact(self):
        paths=impact(self.db,"paid-1")["paths"]
        self.assertEqual({(p["report"],p["claim"],p["role"]) for p in paths},{
            ("quality-history","paid","required"),("release-readiness","all","required"),
            ("release-readiness","paid","required")})
        old=impact(self.db,"old-1")["paths"]
        self.assertIn(("release-readiness","all","excluded"),{(p["report"],p["claim"],p["role"]) for p in old})
        self.assertEqual(impact(self.db,"not-a-source")["state"],"UNKNOWN_SOURCE")
        self.assertEqual(impact(self.db,"exact-1")["paths"],[])
    def test_html(self):
        p=self.root/"index.html";render(inspect(self.db),p)
        t=p.read_text()
        self.assertIn("9007199254740993",t)
        self.assertIn("UNKNOWN",t)
        self.assertIn('Synthetic data only',t)
if __name__=="__main__":unittest.main()
