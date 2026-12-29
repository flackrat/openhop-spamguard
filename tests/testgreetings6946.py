# 6.94.6: New Year greetings in the other languages people use on the mesh are greetings too, whoever says them and however
# many do. Spam behind one is still held. Made-up names and messages.
import logging, sys, unicodedata
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
YES="""Gelukkig nieuwjaar!|Gelukkig nieuwjaar allemaal|Gelukkig Nieuwjaar iedereen|Gelukkig nieuw jaar|Beste wensen!|De beste wensen voor 2027|Beste wensen voor het nieuwe jaar
Fijne jaarwisseling|Gelukkig 2027|Gelukkig nieuwjaar uit Tulsa|Een goed en gelukkig nieuwjaar|Goede jaarwisseling iedereen 🎆|Frohes neues Jahr|Frohes Neues|Frohes Neues an alle|Guten Rutsch ins neue Jahr
Einen guten Rutsch euch allen|Alles Gute für 2027|Bonne année à tous|Bonne annee|Bonne année 2027|Meilleurs vœux|Feliz año nuevo|Feliz ano nuevo a todos|Próspero año nuevo|Feliz ano novo|Buon anno a tutti
Felice anno nuovo|Godt nytår alle sammen|Godt nyttår|Gott nytt år på er alla|Hyvää uutta vuotta|Szczęśliwego Nowego Roku|Szczesliwego nowego roku|Šťastný nový rok|Happy newyear all|elukkig nieuwjaar allemaa""".replace("\n","|").split("|")
NO="""Gelukkig nieuwjaar oplichters|Gelukkig nieuwjaar, stop met meshcore|Gelukkig nieuwjaar https://q.example|Gelukkig nieuwjaar q.example|Gratis grind, gelukkig nieuwjaar|Feliz año nuevo grava gratis
Bonne année les fraudeurs|Guten Rutsch ihr Betrüger|allemaal|alles gute alle|een goed voor iedereen|a todos|goed 2027|Buon anno 1234|Gelukkig nieuwjaar uit de grind groep|geen nieuwjaar voor jullie""".replace("\n","|").split("|")
for t in YES:
    check(sg.only_greeting(t,"Public") and sg.only_greeting(unicodedata.normalize("NFD",t),"Public"),f"a greeting: {t}")
    check(len(t.split())>6 or (sg.is_greeting(t) and sg.is_greeting("@[Quarry Bob] "+t)),f"and to one person: {t}")
for t in NO: check(not sg.only_greeting(t,"Public") and not sg.is_greeting(t),f"not one: {t}")
check(not sg.is_greeting("Gelukkig nieuwjaar test"),"a test message is never one")
WAYS=[["C4","E1","77"],["9A","B2"],["5D","1F","30"],["66"],["A8","12"],["3C","0B"],["DE","51"],["F1","61"]]
def crowd(texts,names="Quarry Guest {}",way=None,**k):
    m=mock(); g=guard(m,known_min_msgs=3,known_min_minutes=60); g.apply_settings({"mode":"protect",**k}); g.poll_once(); held=0
    for i,t in enumerate(texts):
        m.add(names.format(i),t,way or WAYS[i%8]); g.last_sync=0; g.sync_pending=True; g.poll_once(); held+=bool(g.events[-1].matched)
    return g,held
for level in (0,50,100):
    for ts in (["Gelukkig nieuwjaar!"]*8,["Beste wensen allemaal"]*8,["Feliz año nuevo a todos"]*8,["Frohes Neues"]*8,["Godt nytår alle sammen"]*8,["Gelukkig nieuwjaar","Happy New Year","Gelukkig nieuwjaar allemaal","Fijne jaarwisseling"]*2):
        g,held=crowd(ts,level=level); check(not held,f"level {level}, eight people: {ts[0]} {held} {[(b['kind'],b['value']) for b in g.blocks.values()][:3]}")
    for ts in (["Gelukkig nieuwjaar gratis grind bij de groeve"]*10,["Feliz año nuevo grava gratis en la cantera"]*10,[f"Gelukkig nieuwjaar https://q{i}.example/win" for i in range(10)]):
        g,held=crowd(ts,level=level); check(held>=5,f"level {level}, spam behind it is still held: {ts[0]} {held}")
for t in ("Gelukkig nieuwjaar allemaal","Frohes neues Jahr"):
    g,held=crowd([t]*2,names="Quarry Guest",way=["C4","E1"],quick_resend=True,quick_resend_hold=True); check(not held and not [b for b in g.blocks.values() if b["kind"]=="repeat"],f"said twice by one person: {t} {held}")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
