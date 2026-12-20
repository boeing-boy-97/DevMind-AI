from packages.policy_engine.policy import check
def test_l1(): assert check("read",1)["allowed"] is True
def test_l3(): assert check("deploy",3,approved=False)["requires_approval"] is True
