from packages.workflow_engine.engine import WorkflowEngine
def test_topo():
    e = WorkflowEngine()
    tasks = [{"id":"a"},{"id":"b"},{"id":"c"}]
    deps = [{"task_id":"b","depends_on":"a"},{"task_id":"c","depends_on":"b"}]
    assert e.topo_sort(tasks, deps) == ["a","b","c"]
