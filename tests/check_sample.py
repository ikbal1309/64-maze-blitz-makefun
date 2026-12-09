import sys

expected = "8\n-1".splitlines()
actual = [l.rstrip() for l in sys.stdin.read().splitlines() if l.strip() != ""]
assert actual == expected, f"Expected {expected!r}, got {actual!r}"
print("Sample passed.")
