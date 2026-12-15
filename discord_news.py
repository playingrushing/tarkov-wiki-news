"""Copy the newest posts from YOUR Discord news channel (the one following BSG's announcements)
into Template:Latest news on the wiki.
Secrets: env vars DISCORD_TOKEN, DISCORD_CHANNEL, WIKI_USER, WIKI_PASS (GitHub Actions), or local discord_token.txt / creds.txt (2 lines each).
Run:   py discord_news.py [--dry]
The bot only needs 'View Channel' + 'Read Message History' on that one channel, and the
'Message Content Intent' switched on in the Discord developer portal."""
import os, re, sys, time, datetime, requests, mwclient
UA="TarkovWikiImageImporter/1.0 (wiki admin Qirushing; discord news bridge)"
KEEP=2
def _pair(env1, env2, path):
    """Secrets come from environment variables (GitHub Actions) or a local 2-line file."""
    if os.environ.get(env1) and os.environ.get(env2): return os.environ[env1].strip(), os.environ[env2].strip()
    return [l.strip() for l in open(path, encoding="utf-8-sig")][:2]
tok, chan = _pair("DISCORD_TOKEN", "DISCORD_CHANNEL", "discord_token.txt")

def esc(t): return t.replace("{","&#123;").replace("}","&#125;").replace("|","&#124;").replace("[","&#91;").replace("]","&#93;").replace("<","&lt;").replace(">","&gt;")
def md(t):
    t=re.sub(r"<@[&!]?\d+>|<#\d+>","",t); t=re.sub(r"@(everyone|here|News)\b","",t)       # mentions
    t=re.sub(r"<a?:\w+:\d+>","",t)                                                         # custom emoji
    t=re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)",lambda m:"\x01"+m.group(2)+"\x02"+m.group(1)+"\x03",t)
    t=re.sub(r"(?<![\x01\x02])(https?://\S+)",lambda m:"\x01"+m.group(1)+"\x02link\x03",t)
    t=esc(t)
    t=re.sub(r"\x01(.*?)\x02(.*?)\x03",lambda m:f"[{m.group(1)} {m.group(2)}]",t)
    t=re.sub(r"\*\*(.+?)\*\*",r"<b>\1</b>",t); t=re.sub(r"__(.+?)__",r"<u>\1</u>",t); t=re.sub(r"(?<!\*)\*(?!\*)(.+?)\*",r"<i>\1</i>",t)
    return re.sub(r"[ \t]+"," ",t).strip()

r=requests.get(f"https://discord.com/api/v10/channels/{chan}/messages",params={"limit":15},headers={"Authorization":"Bot "+tok,"User-Agent":UA},timeout=30)
if r.status_code!=200: sys.exit(f"Discord said {r.status_code}: {r.text[:200]}")
posts=[]
for m in r.json():                                    # newest first
    body=m.get("content","") or ""
    for e in m.get("embeds",[]): body+="\n"+(e.get("title","") or "")+"\n"+(e.get("description","") or "")
    if m.get("message_snapshots"):                     # followed/forwarded announcements arrive as snapshots
        for sn in m["message_snapshots"]: body+="\n"+sn.get("message",{}).get("content","")
    body=body.strip()
    if len(re.sub(r"#\w+|<@[&!]?\d+>|@\w+|https?://\S+","",body).strip())<25: continue   # skip hashtag/image-only promo posts
    ts=datetime.datetime.fromisoformat(m["timestamp"]).astimezone(datetime.timezone.utc)
    posts.append((ts,body))
posts=posts[:KEEP]
def block(ts,body):
    lines=[l for l in body.splitlines() if md(l)]
    if lines and re.match(r"(dear|hello|hi|attention|greetings)\b",md(lines[0]),re.I) and len(lines)>1: lines=lines[1:]   # drop greeting line
    first=md(lines[0]) if lines else ""
    rest=" ".join(md(l) for l in lines[1:])
    if len(lines)>=1 and (len(first)>90 or len(lines)>1 and first.endswith(".")):                              # headline = first sentence
        sent=re.split(r"(?<=[.!?])\s+",first,maxsplit=1)
        if len(sent)==2: first,rest=sent[0],(sent[1]+" "+rest).strip()
    first=first.rstrip(".")
    if len(first)>110 and not rest: first,rest=first[:110].rsplit(" ",1)[0]+"…",first
    rest=(rest[:330].rsplit(" ",1)[0]+"…") if len(rest)>330 else rest
    return f'<div class="eft-news"><span class="eft-badge alt">{ts:%d %b %Y}</span> <b>{first}</b><div class="eft-newsbody">{rest}</div></div>'
text='<div class="eft-h">Latest news</div>\n{{News alert}}\n'+"\n".join(block(*p) for p in posts)
text+='\n<div style="margin-top:8px;font-size:.85em;">Source: Battlestate Games official announcements &middot; [https://www.escapefromtarkov.com/news Official news]</div>'
if "--dry" in sys.argv: print(text); sys.exit()

def push():
    u,p=_pair("WIKI_USER","WIKI_PASS","creds.txt")
    s=mwclient.Site("escapefromtarkov.miraheze.org",path="/w/",scheme="https",do_init=False)
    s.connection.headers["User-Agent"]=UA; s.site_init(); s.login(u,p)
    al=s.pages["Template:News alert"]
    if not al.exists: al.save("<noinclude>Edit to show an urgent red notice above the news list; leave empty for none.</noinclude>",summary="Create manual news alert slot")
    t=s.pages["Template:Latest news"]
    if not t.exists or t.text().strip()!=text.strip(): t.save(text,summary="Update latest news from Discord announcements"); print("news updated")
    else: print("no change")
push()
