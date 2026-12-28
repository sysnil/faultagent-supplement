"""Solver.1.4 isolated offline release utilities; no executor, network or cluster imports."""
import sys
sys.dont_write_bytecode=True
import collections,copy,csv,hashlib,importlib.util,itertools,json,pathlib,time
def digest(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
