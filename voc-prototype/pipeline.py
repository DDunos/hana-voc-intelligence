"""VoC 인텔리전스 파이프라인 (프로토타입)
입력  : data/*.csv  (id, date, channel, app, rating, text)
처리  : 개인정보 마스킹 → 분류(주제·심각도·입문자·보안경보) → 우선순위 점수 → 참조 문서 검색(RAG의 R)
출력  : output/results.json  (대시보드가 읽는 파일)

분류기는 규칙 기반이다. 실제 도입 시 classify()만 LLM 분류로 바꾸면 나머지 단계는 그대로 쓴다.
데모 페이지의 "직접 해보기"는 같은 분류 체계를 Claude에게 맡긴 LLM 버전이다.
"""
import csv, json, math, re, sys
from collections import Counter, defaultdict
from datetime import date, timedelta

THEMES = {  # 주제: 키워드 (위에서부터 먼저 맞는 주제로 분류)
 "보안·사기 의심": ["피싱", "사칭", "사기", "해킹", "도용", "모르는 기기", "리딩방"],
 "고객지원·응대": ["고객센터", "챗봇", "상담원", "문의", "답변", "FAQ"],
 "계좌개설": ["계좌개설", "계좌 만드", "계좌 종류", "개설", "투자성향"],
 "해외주식": ["해외주식", "미국주식", "미국장", "양도세"],
 "인증·로그인": ["로그인", "인증", "OTP", "비밀번호", "지문", "Face ID", "인증서"],
 "앱 안정성·속도": ["튕", "종료", "꺼져", "멈춥", "멈춤", "렉", "느립", "지연", "깨집", "배터리", "무겁", "빨라"],
 "주문·매매": ["주문", "매수", "매도", "미수", "증거금", "지정가", "시장가", "체결됐", "호가", "미체결", "소수점"],
 "입출금·환전": ["출금", "입금", "이체", "환전"],
 "알림·시세": ["알림", "푸시", "시세"],
 "혜택·앱 분리": ["포인트", "이벤트", "수수료", "앱을 두 개", "세 개로", "워치"],
 "화면·메뉴 탐색": ["메뉴", "화면", "글씨", "다크모드", "배너", "관심종목", "보유종목", "보유 종목"],
}
SEVERITY = [  # 점수: 키워드 (높은 점수부터)
 (5, ["손실", "반대매매", "매도 못", "피싱", "사칭", "사기", "해킹", "기회를 놓쳤"]),
 (4, ["불가", "안 돼", "안 됩니다", "못 하고", "못 했", "튕", "꺼져", "종료", "막힙", "막혔", "실패", "연결이"]),
 (3, ["오류", "지연", "느립", "멈춥", "안 와", "안 울", "늦", "한 달", "반복"]),
 (2, ["불편", "어렵", "모르겠", "못 찾", "헷갈", "번거", "작아", "많아", "없어", "없습니다", "안 보", "안 나와", "안 알려"]),
]
BEGINNER = ["처음", "초보", "주린이", "입문", "사회초년생", "첫 주문", "뭐가 뭔지"]
PII = [(re.compile(r"01[016789][- ]?\d{3,4}[- ]?\d{4}"), "[전화번호]"),
       (re.compile(r"\d{3}-\d{2,6}-\d{2,8}"), "[계좌번호]"),
       (re.compile(r"\d{6}-[1-4]\d{6}"), "[주민번호]"),
       (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[이메일]")]

def mask(text):
    for rx, rep in PII: text = rx.sub(rep, text)
    return text

def classify(text, rating):
    theme = next((t for t, kws in THEMES.items() if any(k in text for k in kws)), "기타")
    sev = next((s for s, kws in SEVERITY if any(k in text for k in kws)), 1)
    positive = rating >= 4 and sev <= 2
    return {"theme": "칭찬·만족" if positive else theme, "severity": 1 if positive else sev,
            "beginner": any(k in text.replace("처음부터", "") for k in BEGINNER), "security": theme == "보안·사기 의심"}

def bigrams(s):
    s = re.sub(r"\s+", "", s); return Counter(s[i:i+2] for i in range(len(s) - 1))

def retrieve(query, docs, k=2):
    """문자 2-gram TF-IDF 코사인 유사도로 참조 문서 상위 k개를 찾는다."""
    vecs = [bigrams(d["title"] + d["text"]) for d in docs]
    df = Counter(g for v in vecs for g in v)
    idf = lambda g: math.log((1 + len(docs)) / (1 + df.get(g, 0))) + 1
    w = lambda v: {g: c * idf(g) for g, c in v.items()}
    norm = lambda v: math.sqrt(sum(x * x for x in v.values())) or 1
    q = w(bigrams(query)); out = []
    for d, v in zip(docs, vecs):
        dv = w(v); out.append((sum(q[g] * dv.get(g, 0) for g in q) / (norm(q) * norm(dv)), d))
    out.sort(key=lambda x: -x[0])
    return [{"id": d["id"], "title": d["title"], "text": d["text"], "sim": round(s, 3)} for s, d in out[:k]]

def run(paths, kb_path, out_path):
    rows = []
    for p in paths:
        with open(p, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                r["text"] = mask(r["text"]); r["rating"] = int(r["rating"]); r.update(classify(r["text"], r["rating"])); rows.append(r)
    kb = json.load(open(kb_path, encoding="utf-8"))
    end = max(date.fromisoformat(r["date"]) for r in rows)
    start = end - timedelta(days=55); cut = end - timedelta(days=27)
    weeks = [(start + timedelta(days=7 * i)).isoformat() for i in range(8)]
    groups = defaultdict(list)
    for r in rows: groups[r["theme"]].append(r)
    themes = []
    for name, g in groups.items():
        if name in ("칭찬·만족", "보안·사기 의심"): continue   # 보안은 순위와 별도로 즉시 경보
        n = len(g); s = sum(r["severity"] for r in g) / n; b = sum(r["beginner"] for r in g) / n
        recent = sum(date.fromisoformat(r["date"]) >= cut for r in g); prior = n - recent
        t = min(2.0, max(0.5, (recent + 1) / (prior + 1)))
        weekly = [0] * 8
        for r in g: weekly[min(7, (date.fromisoformat(r["date"]) - start).days // 7)] += 1
        top = sorted(g, key=lambda r: (-r["severity"], -r["beginner"], r["date"]))
        themes.append({"theme": name, "n": n, "severity": round(s, 2), "beginner_share": round(b, 2),
                       "recent": recent, "prior": prior, "trend": round(t, 2),
                       "freq": round(math.log(1 + n), 2), "score": round(math.log(1 + n) * s * (1 + b) * t, 1),
                       "weekly": weekly, "channels": dict(Counter(r["channel"] for r in g)),
                       "samples": [{k: r[k] for k in ("id", "date", "channel", "app", "rating", "text", "severity", "beginner")} for r in top[:4]],
                       "refs": retrieve(" ".join(r["text"] for r in g), kb)})
    themes.sort(key=lambda x: -x["score"])
    for i, t in enumerate(themes, 1): t["rank"] = i
    sec = [{k: r[k] for k in ("id", "date", "channel", "app", "text")} for r in groups.get("보안·사기 의심", [])]
    complaints = [r for r in rows if r["theme"] != "칭찬·만족"]
    result = {"period": [start.isoformat(), end.isoformat()], "weeks": weeks, "total": len(rows),
              "complaints": len(complaints), "avg_rating": round(sum(r["rating"] for r in rows) / len(rows), 2),
              "beginner_share": round(sum(r["beginner"] for r in complaints) / len(complaints), 2),
              "channels": dict(Counter(r["channel"] for r in rows)), "unclassified": len(groups.get("기타", [])),
              "themes": themes, "security_alerts": sec,
              "security_refs": retrieve(" ".join(r["text"] for r in groups.get("보안·사기 의심", [])) or "피싱", kb, 1),
              "taxonomy": list(THEMES)}
    json.dump(result, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return result, rows

if __name__ == "__main__":
    res, rows = run(sys.argv[1:] or ["data/sample_voc.csv"], "kb/guides.json", "output/results.json")
    print(f"총 {res['total']}건, 불편 {res['complaints']}건, 입문자 비중 {res['beginner_share']:.0%}, 보안 경보 {len(res['security_alerts'])}건, 미분류 {res['unclassified']}건")
    for t in res["themes"]:
        print(f"{t['rank']:>2}. {t['theme']:<10} 점수 {t['score']:>5}  n={t['n']:<2} 심각도 {t['severity']} 입문자 {t['beginner_share']:.0%} 추세 x{t['trend']}  참조 {[r['id'] for r in t['refs']]}")
