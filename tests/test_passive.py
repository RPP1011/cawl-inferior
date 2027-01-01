import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


TOOL={"type":"function","function":{"name":"try_scan","parameters":{"type":"object",
      "properties":{"item":{"type":"string"}},"required":["item"]}}}
ACTIONS={"scan":{"tool":"try_scan","parameters":[{"name":"item","from":"items","field":"id"}]}}
WATCH={"scan":{"from":"items","fields":["available","scanned"],"outcome":"accepted"}}


def item(name="lamp",ready=True,done=False,**extra):
    return dict(id=name,available=ready,scanned=done,**extra)


class PassiveTests(unittest.TestCase):
    def setUp(self):
        self.s=Session()
        self.s.submit({"world":{"actions":ACTIONS,"watch":WATCH}})

    def observe(self,*items):
        self.s.submit({"world":{"observe":{"items":list(items)}}})

    def start(self,name="lamp",collection="items"):
        req=dict(tools=[TOOL],text='/call try_scan '+json.dumps(dict(item=name)))
        if collection:
            req["remember"]=collection
        return self.s.submit(req)["tool_calls"][0]["id"]

    def reply(self,call,**data):
        return self.s.submit(dict(role="tool",tool_call_id=call,**data))

    def test_learn_across_regular_tool_results(self):
        self.observe(item())
        self.assertEqual(self.s.submit({"procedure":{"use_actions":["scan"],"goal":["scanned lamp"]}})["status"],
                         "clarify")
        call=self.start()
        with self.assertRaises(ValueError):
            self.reply("not-this-call",content=item(accepted=True))
        reply=self.reply(call,content=item(ready=False,done=True,accepted=True))
        self.assertEqual(reply["learning"]["model"],"needs_data")
        self.assertEqual(self.s.submit({"world":{"hypotheses":"scan"}})["count"],2)
        with self.assertRaises(ValueError):
            self.reply(call,content=item(accepted=True))
        self.observe(item("crate"))
        self.reply(self.start("crate"),content=item("crate",ready=False,done=True,accepted=True))
        self.observe(item(ready=False))
        rejected=self.start()
        reply=self.reply(rejected,content=item(ready=False,accepted=False))
        self.assertEqual(reply["learning"]["model"],"learned")
        self.assertEqual(self.s.submit({"text":"Count action_evidence"})["answer"],3)
        model=self.s.submit({"world":{"action_model":"scan"}})
        self.assertEqual(model["witnesses"]["requires"]["available $item"],[rejected])
        self.observe(item("folder"))
        result=self.s.submit({"procedure":{"use_actions":["scan"],"initial":["available folder"],
                                          "goal":["scanned folder"]}})
        self.assertEqual(result["answer"],["scan folder"])
        self.assertIsNone(self.s.tools.pending)
        self.assertEqual(self.s.submit({"world":{"predict_action":{"action":"scan","arguments":{"item":"folder"},
                                                                  "before":["available folder"]}}})["after"],
                         ["scanned folder"])

    def test_incomplete_mismatched_or_changed_rejection_is_not_a_sample(self):
        for after in (item(),item(accepted=0),item("other",accepted=True),
                      item(ready=False,accepted=False),item(ready=None,accepted=True),
                      [item(accepted=True),item(accepted=True)]):
            self.observe(item())
            self.assertEqual(self.reply(self.start(),content=after)["learning"]["status"],"skipped")
        self.assertFalse(self.s.world.transitions)

    def test_tool_error_requires_resynchronization(self):
        self.observe(item())
        self.assertEqual(self.reply(self.start(),error="timeout")["learning"]["status"],"skipped")
        after=item(ready=False,done=True,accepted=True)
        self.assertEqual(self.reply(self.start(),content=after)["learning"]["status"],"skipped")
        self.assertFalse(self.s.world.transitions)
        self.observe(item())
        self.assertEqual(self.reply(self.start(),content=after)["learning"]["status"],"recorded")

    def test_matching_collection_and_opt_in_required(self):
        self.observe(item())
        for name in (None,"unrelated"):
            self.assertNotIn("learning",self.reply(self.start(collection=name),content=item(accepted=True)))
        self.assertFalse(self.s.world.transitions)
        self.s.submit({"world":{"watch":{}}})
        self.assertNotIn("learning",self.reply(self.start(),content=item(accepted=True)))
        self.assertFalse(self.s.world.transitions)

    def test_untracked_side_effect_breaks_the_observation_pair(self):
        for name in (None,"other"):
            self.observe(item())
            self.reply(self.start(collection=name),content=item(ready=False,done=True,accepted=True))
            later=self.reply(self.start(),content=item(ready=False,done=True,accepted=True))
            self.assertEqual(later["learning"]["status"],"skipped")
            self.assertIn("fresh baseline",later["learning"]["reason"])
            self.assertFalse(self.s.world.transitions)
        self.observe(item())
        self.assertFalse(self.s.stale_observations)
        self.assertEqual(self.reply(self.start(),content=item(accepted=True))["learning"]["status"],"recorded")

    def test_configuration_atomic_isolated_and_reset(self):
        old=self.s.world
        for change in ({"fields":["accepted"]},{"outcome":"id"},{"from":"other"},{"fields":[]},{"extra":"bad"}):
            with self.assertRaises(ValueError):
                self.s.submit({"world":{"watch":{"scan":dict(WATCH["scan"],**change)}}})
            self.assertIs(self.s.world,old)
        self.observe(item())
        self.reply(self.start(),content=item(ready=False,done=True,accepted=True))
        self.assertFalse(Session().world.transitions)
        self.s.submit({"reset":True})
        self.assertEqual((self.s.world.watches,self.s.world.transitions),({},{}))

    def test_learned_scope_uses_the_matched_receipts(self):
        actions={"scan":dict(ACTIONS["scan"],scope="learned")}
        self.s.submit({"world":{"actions":actions,"watch":WATCH}})
        self.observe(item())
        success=self.start()
        self.reply(success,content=item(ready=False,done=True,accepted=True))
        self.observe(item(ready=False))
        rejected=self.start()
        self.reply(rejected,content=item(ready=False,accepted=False))
        scope=self.s.submit({"world":{"action_scope":"scan"}})
        self.assertEqual(scope["reads"]["required"]["available $item"],[rejected])
        self.assertEqual(scope["writes"]["adds"]["scanned $item"],[success])
        self.assertEqual(scope["status"],"needs_data")
