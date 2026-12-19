"""추천 로직 모듈

1) 손 길이와 그립으로 '적정 마우스 길이'를 계산한다. (ideal_length 함수)
2) 사용자가 고른 조건(예산·모양·무게·기능)과 왼손 여부로 후보를 거른다.
   → 고른 조건에 안 맞는 마우스는 추천에 절대 나오지 않는다.
3) 남은 후보를 아래 순서로 정렬한다. (앞 기준이 같을 때만 다음 기준을 본다)
   ① 크기 구간  : 적정 길이 ±3mm(잘 맞음) → ±7mm(조금 차이) → 그 밖(많이 차이)
      (크기가 '잘 맞음' 구간이 아니면 여기서 적정 길이에 가까운 순을 먼저 본다.
       맞는 크기가 없을 때는 성능보다 크기 차이를 줄이는 게 더 중요하기 때문)
   ② 성능 우선  : 폴링레이트 높은 순 → 센서 최대 IPS 높은 순 → 상위(가격 높은) 모델 순
      가성비 우선: 가격 낮은 순
   ③ 마지막으로 적정 길이에 더 가까운 순

※ 적정 길이 공식은 게이밍 커뮤니티에서 흔히 쓰는 '손 크기·그립별 권장 크기' 경험칙을
   단순화한 것이다. 보고서에 한계로 적어 둔다.
※ '성능'은 직접 측정한 반응 속도가 아니라 제조사가 공개한 스펙(폴링레이트, 센서 최대 IPS)이다.
"""

# 적정 길이 계산 기준
#   보통 손(18.25cm) + 클로 그립일 때 122mm 를 기준으로,
#   손이 1cm 커질 때마다 3.5mm 길게, 그립에 따라 팜 +4mm / 핑거팁 -5mm 보정한다.
BASE_HAND_CM = 18.25
BASE_LENGTH_MM = 122
MM_PER_CM = 3.5
GRIP_OFFSET = {
    "palm": 4,        # 팜: 손바닥 전체를 얹으므로 마우스가 길어야 편함
    "claw": 0,        # 클로: 손바닥 아랫부분만 닿음 (기준)
    "fingertip": -5,  # 핑거팁: 손끝으로만 잡으므로 짧은 마우스가 유리
}
GRIP_LABEL = {"palm": "팜 그립", "claw": "클로 그립", "fingertip": "핑거팁 그립"}

# 무게 선호 구간 (g)
WEIGHT_RANGE = {
    "ultralight": (0, 50, "초경량(50g 미만)"),
    "light": (50, 60, "경량(50~60g)"),
    "normal": (60, 200, "보통 이상(60g 이상)"),
    "any": (0, 200, "상관없음"),
}

# '작은 편/보통/큰 편'을 고른 경우 계산에 쓰는 대표 손 길이(cm)
HAND_PRESET = {"small": 16.5, "medium": 18.25, "large": 20.0}

# 사용자가 고를 수 있는 특수 기능
FEATURES = ["햅틱 클릭"]

PRIORITY_LABEL = {"perf": "성능 우선", "value": "가성비 우선"}

GOOD_MM = 3   # 적정 길이 ±3mm → '잘 맞는 범위'
NEAR_MM = 7   # ±7mm 까지 → '조금 차이'


def ideal_length(hand_cm, grip):
    """손 길이(cm)와 그립으로 적정 마우스 길이(mm)를 계산"""
    return round(BASE_LENGTH_MM + (hand_cm - BASE_HAND_CM) * MM_PER_CM + GRIP_OFFSET[grip], 1)


def size_label(hand_cm):
    if hand_cm < 17:
        return "작은 손"
    if hand_cm <= 19.5:
        return "보통 손"
    return "큰 손"


def fit_label(diff):
    """적정 길이와의 차이(mm)를 사람이 읽기 쉬운 적합도로 바꾼다."""
    if abs(diff) <= 1:
        return "매우 잘 맞음", "great"
    if abs(diff) <= GOOD_MM:
        return "잘 맞음", "good"
    if diff > 0:
        return ("조금 커요", "near") if diff <= NEAR_MM else ("커요", "far")
    return ("조금 작아요", "near") if diff >= -NEAR_MM else ("작아요", "far")


def size_band(diff):
    """정렬 1순위: 0 = 잘 맞음(±3mm), 1 = 조금 차이(±7mm), 2 = 많이 차이"""
    if abs(diff) <= GOOD_MM:
        return 0
    return 1 if abs(diff) <= NEAR_MM else 2


def evaluate(m, ideal, shape_pref, weight_pref, want_feature):
    """마우스 한 개를 평가해서 크기 적합도와 추천 이유를 돌려준다."""
    reasons = []
    diff = round(m["length_mm"] - ideal, 1)

    # 1. 크기
    if abs(diff) <= 1:
        reasons.append(f"길이 {m['length_mm']:g}mm로 적정 길이({ideal:g}mm)와 거의 같아요")
    elif abs(diff) <= GOOD_MM:
        reasons.append(f"길이 {m['length_mm']:g}mm로 적정 범위(±{GOOD_MM}mm) 안에 있어요")
    elif diff > 0:
        reasons.append(f"적정 길이보다 {diff:.1f}mm 길어요")
    else:
        reasons.append(f"적정 길이보다 {abs(diff):.1f}mm 짧아요")

    # 2. 고른 조건 (필터를 통과했으므로 모두 맞는 상태 → 확인 문장만 붙인다)
    if shape_pref != "any":
        reasons.append(f"원하시는 {m['shape']}형이에요")
    if weight_pref != "any":
        reasons.append(f"{m['weight_g']:g}g으로 {WEIGHT_RANGE[weight_pref][2]}에 해당해요")
    if want_feature:
        reasons.append(f"원하시는 {want_feature} 기능이 있어요")

    # 4. 성능 스펙 요약 (정렬에 쓰는 값을 그대로 보여 줌)
    spec = []
    if m["polling_hz"]:
        spec.append(f"{m['polling_hz']:,}Hz")
    if m["ips"]:
        spec.append(f"최대 {m['ips']}IPS")
    if spec:
        reasons.append("성능: " + " · ".join(spec) + (f" ({m['sensor']} 센서)" if m["sensor"] else ""))

    label_text, level = fit_label(diff)
    return {
        "fit": label_text,
        "fit_level": level,
        "diff": diff,
        "band": size_band(diff),
        "reasons": reasons,
    }


def sort_key(c, priority):
    """정렬 기준 (작은 값이 앞). 맨 위 설명의 ①~③ 순서와 같다."""
    e = c["score"]
    head = (e["band"], abs(e["diff"]) if e["band"] > 0 else 0)
    if priority == "value":
        tail = (c["price"] if c["price"] is not None else 10**9,)
    else:  # perf
        tail = (-(c["polling_hz"] or 0), -(c["ips"] or 0), -(c["price"] or 0))
    return head + tail + (abs(e["diff"]),)


def recommend(mice, hand_cm, grip, hand, budget, shape_pref, weight_pref,
              want_feature="", priority="perf", top_n=5):
    """조건으로 거른 뒤 정렬해 상위 top_n 개를 돌려준다."""
    ideal = ideal_length(hand_cm, grip)

    candidates = []
    excluded = {"budget": 0, "lefty": 0, "shape": 0, "weight": 0, "feature": 0}
    lo, hi, _ = WEIGHT_RANGE[weight_pref]
    for m in mice:
        # 꼭 지켜야 하는 조건 1: 예산 (가격 미확인 모델은 예산을 지정하면 제외)
        if budget and (m["price"] is None or m["price"] > budget):
            excluded["budget"] += 1
            continue
        # 꼭 지켜야 하는 조건 2: 왼손잡이는 오른손용 비대칭 마우스를 쓸 수 없음
        if hand == "left" and m["shape"] == "비대칭":
            excluded["lefty"] += 1
            continue
        # 사용자가 고른 모양·무게·기능도 꼭 지킨다
        if shape_pref != "any" and m["shape"] != shape_pref:
            excluded["shape"] += 1
            continue
        if not lo <= m["weight_g"] < hi:
            excluded["weight"] += 1
            continue
        if want_feature and want_feature not in (m["features"] or ""):
            excluded["feature"] += 1
            continue
        candidates.append({**m, "score": evaluate(m, ideal, shape_pref, weight_pref, want_feature)})

    candidates.sort(key=lambda c: sort_key(c, priority))
    return {
        "ideal": ideal,
        "range": (round(ideal - GOOD_MM, 1), round(ideal + GOOD_MM, 1)),
        "results": candidates[:top_n],
        "candidate_count": len(candidates),
        "excluded": excluded,
    }
