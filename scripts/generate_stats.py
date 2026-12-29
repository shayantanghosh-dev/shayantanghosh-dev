"""Render theme-aware GitHub profile cards from public repository and contribution data."""
import argparse
import json
import os
import urllib.request
from collections import Counter
from datetime import date, timedelta
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGIN = "shayantanghosh-dev"
THEMES = {
    "light": ("#ffffff", "#d0d7de", "#1f2328", "#57606a", "#0969da", ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"]),
    "dark": ("#0d1117", "#30363d", "#e6edf3", "#8b949e", "#58a6ff", ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]),
}
COLORS = {"Python":"#3572A5", "TypeScript":"#3178c6", "JavaScript":"#f1e05a", "Java":"#b07219", "HTML":"#e34c26"}
QUERY = """
query($login:String!, $cursor:String) {
  user(login:$login) {
    followers { totalCount }
    repositories(ownerAffiliations:OWNER,privacy:PUBLIC,isFork:false,first:100,after:$cursor) {
      nodes { stargazerCount primaryLanguage { name color } }
      pageInfo { hasNextPage endCursor }
    }
    contributionsCollection { contributionCalendar { totalContributions weeks { contributionDays { date contributionCount color } } } }
  }
}
"""
def fetch():
    cursor = None
    repos = []
    while True:
        data = json.dumps({"query":QUERY,"variables":{"login":LOGIN,"cursor":cursor}}).encode()
        req=urllib.request.Request("https://api.github.com/graphql",data=data,headers={
            "Authorization":"Bearer "+os.environ["GITHUB_TOKEN"],"Content-Type":"application/json",
            "User-Agent":"profile-stats-generator"})
        with urllib.request.urlopen(req,timeout=30) as response:
            result=json.load(response)
        if result.get("errors") or not result.get("data",{}).get("user"):
            raise RuntimeError("GitHub API did not provide a complete public profile; retaining previous cards.")
        u=result["data"]["user"]
        re=u["repositories"]; repos.extend(re["nodes"])
        if not re["pageInfo"]["hasNextPage"]:
            break
        cursor=re["pageInfo"]["endCursor"]
    days=[d for w in u["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    return {"repos":repos,"followers":u["followers"]["totalCount"],"days":days}

def label(x,y,value,t,*,size=14,weight=400,anchor="start",color=None):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" fill="{color or t[2]}">{escape(str(value))}</text>'

def card(w,h,title,inner,t):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)}" font-family="Arial, Helvetica, sans-serif">'
            f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="10" fill="{t[0]}" stroke="{t[1]}"/>'
            +label(24,35,title,t,size=17,weight=600)+inner+"</svg>\n")

def overview(data,t):
    days=data["days"]; repos=data["repos"]
    rows=[("Public original repositories",len(repos)),("Stars earned",sum(r["stargazerCount"] for r in repos)),
          ("Contributions (last year)",sum(d["contributionCount"] for d in days)),
          ("Active days (last year)",sum(d["contributionCount"]>0 for d in days)),("Followers",data["followers"])]
    inner=""
    for idx,(name,value) in enumerate(rows):
        y=74+idx*30
        inner+=f'<circle cx="30" cy="{y-4}" r="4" fill="{t[4]}"/>'+label(44,y,name,t,color=t[3])+label(375,y,f"{value:,}",t,weight=600,anchor="end")
    return card(400,220,"GitHub at a glance",inner,t)

def languages(data,t):
    counts=Counter(r["primaryLanguage"]["name"] for r in data["repos"] if r.get("primaryLanguage"))
    colors={r["primaryLanguage"]["name"]:r["primaryLanguage"].get("color") for r in data["repos"] if r.get("primaryLanguage")}
    items=counts.most_common(6)
    if len(counts)>6: items[-1]=("Other",sum(counts.values())-sum(c for _,c in items[:-1]))
    total=sum(counts.values()) or 1
    inner=""; x=24
    for i,(name,count) in enumerate(items):
        color=colors.get(name) or COLORS.get(name,"#8b949e")
        width=352*count/total
        inner+=f'<rect x="{x:.2f}" y="56" width="{width:.2f}" height="10" fill="{color}"/>'
        x+=width; cx=30+180*(i%2);cy=97+28*(i//2)
        inner+=f'<circle cx="{cx}" cy="{cy-5}" r="5" fill="{color}"/>'+label(cx+12,cy,f"{name} · {count}",t,size=13)
    inner+=label(24,195,"Primary languages of public original repositories",t,size=11,color=t[3])
    return card(400,220,"Languages by repository",inner,t)

def activity(data,t):
    days=sorted(data["days"],key=lambda d:d["date"])
    start=date.fromisoformat(days[0]["date"]);start-=timedelta(days=(start.weekday()+1)%7)
    peak=max(d["contributionCount"] for d in days) or 1
    inner=""; run=longest=0
    for day in days:
        dt=date.fromisoformat(day["date"]); idx=(dt-start).days; n=day["contributionCount"]
        level=0 if n==0 else min(4,1+int(3*n/peak))
        x=24+(idx//7)*15; y=56+(idx%7)*15
        inner+=f'<rect x="{x}" y="{y}" width="12" height="12" rx="2" fill="{t[5][level]}"><title>{dt}: {n} contributions</title></rect>'
        run=run+1 if n else 0;longest=max(longest,run)
    current=0
    for day in reversed(days[:-1] if days[-1]["contributionCount"]==0 else days):
        if not day["contributionCount"]:break
        current+=1
    total=sum(d["contributionCount"] for d in days);active=sum(d["contributionCount"]>0 for d in days)
    inner+=label(24,182,f"{total:,} contributions  ·  {active} active days  ·  current streak {current} {'day' if current == 1 else 'days'}  ·  longest streak {longest} {'day' if longest == 1 else 'days'}",t,size=13,color=t[3])
    width=max(840,24+((date.fromisoformat(days[-1]["date"])-start).days//7+1)*15+21)
    return card(width,202,"Contribution activity, last 12 months",inner,t)

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--snapshot",type=Path,help="Render from independently captured GitHub data");args=parser.parse_args()
    data=json.loads(args.snapshot.read_text()) if args.snapshot else fetch()
    if not data["days"]: raise RuntimeError("No contribution calendar; refusing to overwrite cards.")
    out=ROOT/"assets";out.mkdir(exist_ok=True)
    for theme,t in THEMES.items():
        for name,func in (("overview",overview),("languages",languages),("activity",activity)):
            (out/f"{name}-{theme}.svg").write_text(func(data,t),encoding="utf-8")

if __name__=="__main__":main()
