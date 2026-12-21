from agent_core import Tool, execute, tokens, require_rows, number
from pathlib import Path
import argparse, json


import sqlite3
QUERIES={"region":"SELECT region, SUM(amount) AS revenue, COUNT(*) AS orders FROM orders GROUP BY region ORDER BY revenue DESC, region","total":"SELECT SUM(amount) AS revenue, COUNT(*) AS orders FROM orders"}
def intent(s):
    q=tokens(s["input"]["question"]);return "region" if "region" in q else "total" if q & {"total","sales","revenue"} else "unsupported"
def validate(s):
    rows=require_rows(s["input"],"orders",["region","amount"]);return [{"region":str(r["region"]),"amount":number(r["amount"])} for r in rows]
def query(s):
    key=s["intent"]
    if key not in QUERIES:return {"sql":None,"rows":[],"abstained":True}
    db=sqlite3.connect(":memory:");db.row_factory=sqlite3.Row
    try:
        db.execute("CREATE TABLE orders(region TEXT,amount REAL)")
        db.executemany("INSERT INTO orders VALUES (?,?)",[(r["region"],r["amount"]) for r in s["validate"]]);db.execute("PRAGMA query_only=ON")
        return {"sql":QUERIES[key],"rows":[dict(r) for r in db.execute(QUERIES[key])],"abstained":False}
    finally:db.close()
def reconcile(s):
    expected=sum(r["amount"] for r in s["validate"]);q=s["query"]
    actual=sum(r["revenue"] for r in q["rows"]);return {"expected":expected,"actual":actual,"pass":not q["abstained"] and abs(expected-actual)<1e-6}
def explain(s):
    return {"result":s["query"],"validated":s["reconcile"]["pass"],"note":"Only approved aggregate templates are executed; no arbitrary SQL."}
TOOLS=[Tool("intent","Map intent to permitted query",("input",),intent),Tool("validate","Validate source rows",("input",),validate),Tool("query","Execute read-only SQL template",("intent","validate"),query),Tool("reconcile","Reconcile reported totals",("query","validate"),reconcile),Tool("explain","Produce audited query result",("query","reconcile"),explain)]

GOAL='Translate an analytical intent into allowlisted SQL, execute in a read-only sandbox, reconcile and explain results.'

ROOT=Path(__file__).resolve().parent
DEMO=json.loads((ROOT/"demo.json").read_text())
def run(case=DEMO,model=None,budget=12,planner=None):
    return execute(case,TOOLS,GOAL,model,budget,planner)
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=GOAL)
    parser.add_argument("--input",type=Path)
    parser.add_argument("--model",help="Optional installed local Ollama model; no cloud calls")
    parser.add_argument("--budget",type=int,default=12)
    parser.add_argument("--out",type=Path,default=Path("output/result.json"))
    args=parser.parse_args()
    result=run(json.loads(args.input.read_text()) if args.input else DEMO,args.model,args.budget)
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf-8")
    print(result["status"],"—",len(result["trace"]),"tool calls")
    raise SystemExit(0 if result["status"]=="complete" else 1)
