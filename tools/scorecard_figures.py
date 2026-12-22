#!/usr/bin/env python3
"""Reads the seed logs written by tools/redteam_seeds.sh and prints the ranges the scorecard quotes, so the numbers
come from the runs and are not copied by hand. Usage: scorecard_figures.py DIR"""
import glob
import os
import re
import sys

d = sys.argv[1] if len(sys.argv) > 1 else "."
spam, regs, seeds = [], [], 0
for f in sorted(glob.glob(os.path.join(d, "seed*.log"))):
    m = re.search(r"(?:PASS|FAIL): ([\d.]+)% of spam stopped.*?([\d.]+)% of regulars", open(f, errors="replace").read())
    if m:
        seeds += 1
        spam.append(float(m.group(1)))
        regs.append(float(m.group(2)))
if not seeds:
    sys.exit("no seed logs found")
print(f"seeds run: {seeds}")
print(f"spam stopped: {min(spam):.1f} to {max(spam):.1f} percent")
print(f"regulars wrongly stopped: {min(regs):.1f} to {max(regs):.1f} percent")
