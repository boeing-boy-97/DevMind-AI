"""Workflow engine: DAG execution, parallel/sequential, checkpoints, retries."""
from collections import defaultdict
class WorkflowEngine:
    def __init__(self):
        self.state = "CREATED"; self.checkpoints = []
    def transition(self, to: str):
        self.state = to; self.checkpoints.append(to)
    def topo_sort(self, tasks: list, deps: list) -> list:
        # Kahn's algorithm
        indeg = {t["id"]: 0 for t in tasks}
        adj = defaultdict(list)
        for d in deps:
            adj[d["depends_on"]].append(d["task_id"]); indeg[d["task_id"]] += 1
        q = [k for k,v in indeg.items() if v==0]; out=[]
        while q:
            n=q.pop(0); out.append(n)
            for m in adj[n]:
                indeg[m]-=1
                if indeg[m]==0: q.append(m)
        return out
engine = WorkflowEngine()
