# VoC 인텔리전스 프로토타입

하나증권 아이디어 공모전(주제 01 더 편리한 금융) 제안용 시연 코드입니다.

## 실행

```
python3 make_sample.py          # 시연용 합성 데이터 76건 생성 → data/sample_voc.csv
python3 pipeline.py             # 마스킹 → 분류 → 우선순위 → 참조 문서 검색 → output/results.json
python3 build_web.py            # 결과를 대시보드에 넣기 → web/index.html
```

파이썬 표준 라이브러리만 씁니다. 실제 데이터를 쓰려면 같은 열(id, date, channel, app, rating, text)의 CSV를
`python3 pipeline.py 내파일.csv`로 넘기면 됩니다. 자사 앱 리뷰는 Google Play Developer API와
App Store Connect API(앱 소유자용 공식 API)에서 내려받는 것을 전제로 합니다.

## 구성

| 파일 | 역할 |
| --- | --- |
| make_sample.py | 합성 VoC 생성. App Store 공개 리뷰에서 확인한 주제를 본떠 작성했고 실제 손님의 글이 아닙니다 |
| pipeline.py | 개인정보 마스킹, 규칙 기반 분류(주제 11종, 심각도, 입문자, 보안 경보), 점수 계산, 2-gram TF-IDF 검색 |
| kb/guides.json | 검색 대상 참조 문서 13건. 예시로 작성한 것이며 하나증권의 실제 내부 문서가 아닙니다 |
| drafts.json | 1~3위 주제의 개선안 초안. Claude가 미리 생성했습니다 |
| web/template.html | 대시보드 화면. 게시된 페이지에서는 Claude를 호출해 분류와 초안 작성을 실시간으로 시연합니다 |

## 점수식

우선순위 = ln(1+건수) × 평균 심각도(1~5) × (1+입문자 비중) × 추세(최근 4주÷직전 4주, 0.5~2.0)

보안·사기 의심 건은 순위에 넣지 않고 즉시 경보로 분리합니다.

## 한계

- 데이터와 참조 문서가 합성이므로 순위 자체는 실제 하나증권 MTS의 상태를 말해 주지 않습니다.
- 일괄 분류는 키워드 규칙이라 문맥을 놓칩니다(예: "매도했는데 출금이 안 돼요"를 주문으로 분류). 실제 도입 시 `classify()`를 LLM 분류로 교체합니다.
- 승인 버튼은 화면 시연이며 티켓이나 배포와 연결되어 있지 않습니다.
