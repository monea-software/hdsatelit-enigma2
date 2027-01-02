"""Run with lib/python on PYTHONPATH. No services or live locks are touched."""
import importlib.util
import threading
import time
import types
import unittest
from Components import HdsAdaptorModule, HdsPazaScripturi


def private(module):
    spec = importlib.util.spec_from_file_location("private_" + module.__name__, module.__file__)
    copy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(copy)
    return copy


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.guard = private(HdsPazaScripturi)
        self.adapter = private(HdsAdaptorModule)
        self.adapter._paza = lambda: self.guard
        self.system = types.SimpleNamespace(radacina="/tmp", cale=lambda p: p)
        self.plan = dict(versiune=1, fel="adaptor", radacina="/tmp", identitate=1,
                         generatie=7, semne=[], operatii=[], garzi=[])
        self.adapter.pregateste_plan = lambda system: self.plan
        self.obj = self.adapter.aplica_plan(self.system, self.plan, 1, 7)
        self.adapter.aplica_plan = lambda *args: self.obj

    def contention(self, delay):
        ready = threading.Event()
        def owner():
            with self.guard._lacat:
                ready.set()
                time.sleep(delay)
        holder = threading.Thread(target=owner)
        holder.start()
        self.assertTrue(ready.wait(2))
        start, cpu = time.monotonic(), time.thread_time()
        self.assertEqual(self.adapter._sincronizeaza(self.system), [])
        cpu, wall = time.thread_time()-cpu, time.monotonic()-start
        holder.join(2)
        self.assertTrue(self.obj.gata and self.obj.reusit)
        return wall*1000, cpu*1000

    def test_worker(self):
        result = []
        worker = threading.Thread(target=lambda: result.append(self.contention(.25)), daemon=True)
        worker.start()
        worker.join(4)
        self.assertEqual(len(result), 1)
        wall, cpu = result[0]
        self.assertGreater(wall, 200)
        self.assertLess(cpu, 50)

    def test_gui_and_retry(self):
        calls = []
        class Busy:
            def acquire(self, blocking=True, timeout=-1):
                calls.append((blocking,timeout))
                return False
        lock = self.guard._lacat
        self.guard._lacat = Busy()
        self.assertTrue(self.obj.pas(7))
        self.assertTrue(self.obj.pas(7, asteapta=True))
        self.assertEqual(calls, [(True,0),(True,.020)])
        self.assertFalse(self.obj._validat or self.obj.gata)
        self.guard._lacat = lock
        with self.assertRaisesRegex(ValueError, "anulat"):
            self.obj.pas(8, asteapta=True)
        self.assertFalse(self.obj.reusit)

    def test_stale_after_wait(self):
        self.plan.update(semne=[("/example", None)], garzi=["/example"])
        obj = self.guard.AplicarePlan(self.system,self.plan,"adaptor",1,7,None)
        self.guard._semn = lambda path: None
        self.assertTrue(obj.pas(7))
        self.guard._semn = lambda path: [1,2,3,4,5,6]
        self.assertTrue(obj.pas(7))
        with self.assertRaisesRegex(ValueError, "invechit"):
            obj.pas(7, asteapta=True)
        self.assertFalse(obj.reusit)


    def test_one_operation_after_timeout(self):
        calls = []
        self.plan.update(semne=[("/example", None)], garzi=["/example"],
                         operatii=[dict(cale="/example", surse=[], fapte=[("ok", "once")])])
        self.guard._semn = lambda path: None
        self.guard.opkg_lucreaza = lambda system: False
        obj = self.guard.AplicarePlan(self.system, self.plan, "adaptor", 1, 7,
                                       lambda system, op: calls.append(op["cale"]))
        self.assertTrue(obj.pas(7))
        self.assertTrue(obj.pas(7))
        with self.guard._lacat:
            thread = threading.Thread(target=lambda: obj.pas(7, asteapta=True), daemon=True)
            thread.start()
            thread.join(1)
            self.assertFalse(thread.is_alive())
            self.assertEqual(calls, [])
        for _ in range(5):
            if not obj.pas(7):
                break
        self.assertTrue(obj.reusit)
        self.assertEqual(calls, ["/example"])
        self.assertEqual(obj.facute, [("ok", "once")])



if __name__ == "__main__":
    unittest.main()
