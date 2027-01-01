import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SRC=Path(__file__).resolve().parents[1]/"src"
sys.path.insert(0,str(SRC))
from solve import Session
from test_plan_progress import packing,probe


class PlanStoreTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"progress.db"

    def test_process_restart(self):
        def turn(*requests):
            raw="".join(json.dumps(r)+"\n" for r in requests)
            response=subprocess.run([sys.executable,"-BS",str(SRC/"solve.py"),"--plans",str(self.path)],
                                    input=raw,capture_output=True,text=True,check=True)
            return list(map(json.loads,response.stdout.splitlines()))
        init,started=turn({"plan":{"name":"ship","create":packing()}},{"plan":{"name":"ship","begin":"Inspect"}})
        self.assertEqual(started["status"],"running")
        query,done=turn({"text":"Where did we leave off?"},
                        {"plan":{"name":"ship","complete":started["attempt"],"evidence":"log A"}})
        self.assertEqual(query["attempt"],started["attempt"])
        self.assertEqual(done["done"],1)
        stale,nxt=turn({"plan":{"name":"ship","complete":started["attempt"],"evidence":"duplicate"}},
                       {"text":"What's next for ship?"})
        self.assertIn("error",stale)
        self.assertEqual(nxt["current"],"Seal")
        self.assertEqual(nxt["remaining"],["Seal","Dispatch"])

    def test_checks_are_remeasured(self):
        s=Session(plan_db=self.path)
        s.submit({"world":{"observe":{"payments":[{"ok":True}],"scans":[{"ok":True}]}}})
        s.submit({"plan":{"name":"ship","create":packing(),"verify":{"Inspect":probe("scans")}}})
        active=s.submit({"plan":{"name":"ship","begin":"Inspect"}})["attempt"]
        restarted=Session(plan_db=self.path)
        status=restarted.submit({"plan":"ship"})
        self.assertEqual(status["checks"][0]["status"],"unknown")
        self.assertFalse(status["verification"]["fresh"])
        with self.assertRaises(ValueError):
            restarted.submit({"plan":{"name":"ship","complete":active}})
        restarted.submit({"world":{"observe":{"scans":[{"ok":True}]}}})
        done=restarted.submit({"plan":{"name":"ship","complete":active}})
        self.assertEqual(done["done"],1)
        restarted.submit({"reset":True})
        self.assertEqual(restarted.submit({"plan":"ship"})["done"],1)

    def test_concurrent_writers(self):
        first=Session(plan_db=self.path)
        first.submit({"plan":{"name":"ship","create":packing()}})
        other=Session(plan_db=self.path)
        first.submit({"plan":{"name":"ship","pause":True}})
        with self.assertRaisesRegex(ValueError,"another session"):
            other.submit({"plan":{"name":"ship","begin":"Inspect"}})
        self.assertIsNone(other.submit({"plan":"ship"})["attempt"])
        other.submit({"reset":True})
        self.assertEqual(other.submit({"plan":"ship"})["status"],"paused")

    def test_no_guessing_among_plans(self):
        first=Session()
        for key in ("packing","sales"):
            first.submit({"plan":{"name":key,"create":packing()}})
        self.assertEqual(first.submit({"text":"What is next?"})["status"],"clarify")
        self.assertEqual(first.submit({"text":"What remains for packing?"})["name"],"packing")
