from importlib import import_module

m = import_module("05_ask")
cases = [
    ("订单 202611280001 我要退款，还没拆封", "u1"),
    ("202611280002 能退吗", "u1"),
    ("202611200003 退一下", "u1"),
]
for q, uid in cases:
    print("Q:", q)
    print("A:", m.ask(q, uid))
    print("-" * 40)