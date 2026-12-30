import unittest
import test_conversations
from backend.core import Core, CoreError
from backend.server import Invalid

class TerminalInputTests(unittest.TestCase):
    setUp=test_conversations.ConversationTests.setUp
    call=test_conversations.ConversationTests.call
    def test_key_is_explicit_and_not_a_prompt(self):
        self.call("bind",address="t1")
        self.core.rows[0]["status"]="blocked"
        self.call("key",conversation="t1",key="down")
        self.assertEqual(self.core.key_presses,[("t1","down")])
        self.assertEqual(self.core.sent,[])
        self.call("key",conversation="t1",key="enter")
        self.assertEqual(self.core.key_presses,[("t1","down"),("t1","enter")])
    def test_reject_unbound_invalid_and_wrong_scope(self):
        self.call("bind",address="t1")
        for params in ({"key":"enter"},{"conversation":"t1","key":"enter down"},{"conversation":"t1","key":[]},{"conversation":"t1","key":"enter","worker":1}):
            with self.assertRaises(Invalid):self.call("key",**params)
        self.core.rows[0]["cwd"]="/wrong"
        with self.assertRaises(Invalid):self.call("key",conversation="t1",key="enter")
        self.assertEqual(self.core.key_presses,[])
    def test_execution_opt_in_for_keys(self):
        self.call("bind",address="t1")
        self.app.enabled=False
        with self.assertRaises(Invalid):self.call("key",conversation="t1",key="enter")
        with self.assertRaises(Invalid):self.call("answer",conversation="t1",answer="yes")
    def test_blocked_prompt_and_mission(self):
        self.call("bind",address="t1")
        self.core.rows[0]["status"]="blocked"
        with self.assertRaises(Invalid):self.call("send",conversation="t1",prompt="Check tests")
        m=self.app.mission({**self.q,"action":"create","title":"Review","prompt":"Check tests"})
        with self.assertRaises(Invalid):self.app.mission({"action":"dispatch","id":m["id"]})
        self.assertEqual(self.store.mission(m["id"])["status"],"queued")
        self.assertEqual(self.core.sent,[])
    def test_raw_text_answer_only_when_blocked(self):
        self.call("bind",address="t1")
        with self.assertRaises(Invalid):self.call("answer",conversation="t1",answer="yes")
        self.core.rows[0]["status"]="blocked"
        with self.assertRaises(Invalid):self.call("answer",conversation="t1",answer="yes\nno")
        self.call("answer",conversation="t1",answer="option 2")
        self.assertEqual(self.core.sent,[("t1","option 2")])
    def test_core_single_key_argv(self):
        calls=[]
        core=Core("hc",lambda argv:calls.append(argv) or "")
        for k in ("up","down","left","right","enter","esc","tab","ctrl+c"):core.keys("t1",k)
        self.assertEqual(calls[1],["hc","keys","t1","down"])
        self.assertEqual(len(calls),8)
        with self.assertRaises(CoreError):core.keys("t1","down enter")
        with self.assertRaises(CoreError):core.keys("-bad","enter")
