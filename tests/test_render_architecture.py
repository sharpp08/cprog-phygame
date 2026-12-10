"""Tests for bounded resource caching and modular render orchestration."""
import unittest
from engine.resource_cache import LRUCache
from graphics.render_pipeline import RenderPipeline

class TestLRUCache(unittest.TestCase):
    def test_evicts_least_recently_used_entry(self):
        cache=LRUCache(max_entries=2)
        cache["a"]=1
        cache["b"]=2
        self.assertEqual(cache.get("a"),1)
        cache["c"]=3
        self.assertNotIn("b",cache)
        self.assertEqual(cache.get("a"),1)
        self.assertEqual(cache.stats()["evictions"],1)
    def test_capacity_remains_bounded(self):
        cache=LRUCache(max_entries=3)
        for value in range(100):
            cache[value]=value
        self.assertEqual(len(cache),3)
        self.assertEqual(cache.stats()["capacity"],3)

class TestRenderPipeline(unittest.TestCase):
    def test_passes_run_in_registration_order(self):
        pipeline=RenderPipeline()
        calls=[]
        pipeline.register("first",lambda ctx:calls.append(("first",ctx["v"])))
        pipeline.register("second",lambda ctx:calls.append(("second",ctx["v"])))
        pipeline.run({"v":7})
        self.assertEqual(calls,[("first",7),("second",7)])
        self.assertEqual(pipeline.pass_names(),("first","second"))
    def test_duplicate_names_are_rejected(self):
        pipeline=RenderPipeline()
        pipeline.register("ground",lambda ctx:None)
        with self.assertRaises(ValueError):
            pipeline.register("ground",lambda ctx:None)
    def test_unregister(self):
        pipeline=RenderPipeline()
        pipeline.register("ground",lambda ctx:None)
        self.assertTrue(pipeline.unregister("ground"))
        self.assertFalse(pipeline.unregister("ground"))
    def test_profiling_records_pass_timings(self):
        pipeline=RenderPipeline()
        pipeline.register("lighting",lambda ctx:None)
        pipeline.profiling_enabled=True
        pipeline.run({})
        self.assertIn("lighting",pipeline.last_timings)
        self.assertGreaterEqual(pipeline.last_timings["lighting"],0.0)
        self.assertEqual(pipeline.timing_summary()[0][0],"lighting")

if __name__=="__main__":
    unittest.main()
