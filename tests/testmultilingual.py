# Text comparison across writing systems: the same message written with different case, spacing, invisible
# characters or punctuation compares equal; messages that differ only in a vowel or sound mark do not; words are
# not cut at their vowel signs; Latin accents are still dropped. Made-up sentences only.
import sys, logging, unicodedata
from harness import *
logging.disable(logging.CRITICAL)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
N=sg.normalise
S={"hindi":"नमस्ते दोस्तों, आज मौसम बहुत अच्छा है","tamil":"வணக்கம் நண்பர்களே இன்று வானிலை நன்றாக உள்ளது","bengali":"নমস্কার বন্ধুরা আজ আবহাওয়া ভালো",
   "thai":"สวัสดีครับทุกคน วันนี้อากาศดีมาก","japanese":"こんにちは、みなさん。今日は天気がいいですね","katakana":"コンニチハ ミナサン テスト デス",
   "korean":"안녕하세요 여러분 오늘 날씨가 좋네요","chinese":"大家好，今天天气很好","arabic":"مرحبا بكم اليوم الطقس جميل","hebrew":"שלום לכולם היום מזג האוויר יפה",
   "greek":"Καλημέρα σε όλους, ο καιρός είναι ωραίος","russian":"Всем привет, сегодня хорошая погода","polish":"Dzień dobry wszystkim, pogoda jest piękna","french":"Bonjour à tous, il fait très beau aujourd'hui"}
for k,t in S.items():
    n=N(t)
    check(n and N(n)==n,"%s: comparing twice gives the same result: %r"%(k,n))
    check(len(sg.shingles(n))>0,"%s: there is something to compare"%k)
    check(N(t.upper())==n or k in ("thai","hindi","tamil","bengali","japanese","katakana","korean","chinese","arabic","hebrew"),"%s: case does not matter"%k)
    check(N(t+"   ")==n and N("  "+t)==n,"%s: spacing at the ends does not matter"%k)
    check(N("​".join([t[:3],t[3:]]))==n or k in ("hindi","tamil","bengali","thai"),"%s: a hidden character inside a word is ignored"%k)
# marks are part of the letters in these scripts: messages that differ only by one stay different
check(N("が")!=N("か") and N("ぱ")!=N("は") and N("ガ")!=N("カ"),"Japanese voiced and plain kana differ")
check(N("कि")!=N("की") and N("कु")!=N("कू"),"Hindi vowel signs differ")
check(N("ก่า")!=N("ก้า") and N("ผม")!=N("ผ"),"Thai tone marks differ")
check(N("வணக்கம்")!=N("வணக்கும்"),"Tamil vowel signs differ")
# words are not cut at vowel signs
check(len(N(S["hindi"]).split())==7,"Hindi: 7 words stay 7 words: %r"%N(S["hindi"]))
check(len(N(S["tamil"]).split())==6 and len(N(S["thai"]).split())==2,"Tamil and Thai words stay whole")
check(N("नमस्ते,दोस्तों")==N("नमस्ते दोस्तों") and N("こんにちは。みなさん")==N("こんにちは みなさん"),"punctuation still separates words")
# Latin, Greek and Cyrillic accents are still dropped, so look-alike tricks with them still compare equal
check(N("café crème brûlée")=="cafe creme brulee" and N("café")=="cafe","Latin accents dropped")
check(N("Καλημέρα")==N("Καλημερα") and N("ёлка")==N("елка"),"Greek and Cyrillic accents dropped")
check(N("Quarry notice! Free prize")=="quarry notice free prize","plain Latin unchanged")
# mixed script
check(N("Free हिंदी prize")=="free हिंदी prize","a mixed message keeps the marks in one part and drops accents in the other: %r"%N("Free हिंदी prize"))
check(N("Café हिंदी")=="cafe हिंदी","accents dropped on the Latin word only: %r"%N("Café हिंदी"))
# different messages stay different
for a,b in (("hindi","tamil"),("japanese","katakana"),("korean","chinese"),("arabic","hebrew")):
    check(N(S[a])!=N(S[b]),"%s and %s differ"%(a,b))
# mixed scripts, combining marks, emoji and punctuation in one message
mixed=[("Hello नमस्ते world","hello नमस्ते world"),("नमस्ते 🎉 prize!!!","नमस्ते prize"),("สวัสดี!!! ฟรี… รางวัล","สวัสดี ฟรี รางวัล"),
       ("Cafe\u0301 नमस्ते","cafe नमस्ते"),("ドリーム ✨ キャンペーン!","ドリーム キャンペーン"),("க்\u200dஷ ok","க்ஷ ok"),
       ("Ａｌｌ ＦＲＥＥ नमस्ते","all free नमस्ते"),("👨\u200d👩\u200d👧 नमस्ते 👍🏽 ok","नमस्ते ok"),("Ñandú नमस्ते","nandu नमस्ते"),
       ("हिंदी, ไทย, 日本語 mixed","हिंदी ไทย 日本語 mixed")]
for t,want in mixed:
    check(N(t)==want,"mixed: %r gives %r, wanted %r"%(t,N(t),want))
check(N("が")!=N("か") and N("ぱ")!=N("は"),"a kana sound mark still makes a different word")
check(N("नमस्ते 🎉 prize")==N("नमस्ते prize!!") and N("स्वागत")!=N("सवागत"),"emoji and punctuation do not matter, a vowel sign does")
check(N("\U0001F389\U0001F389")=="" ,"a message of only emoji has nothing left to compare")
print(f"{ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
