"""output/results.json + kb + drafts 를 web/template.html 에 넣어 web/index.html 을 만든다."""
import json
load = lambda p: json.load(open(p, encoding="utf-8"))
data = {"results": load("output/results.json"), "kb": load("kb/guides.json"), "drafts": load("drafts.json")}
html = open("web/template.html", encoding="utf-8").read().replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))
open("web/index.html", "w", encoding="utf-8").write(html)
print("web/index.html", len(html), "bytes")
