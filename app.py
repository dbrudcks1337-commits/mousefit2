"""마우스핏(MouseFit) - 내 손에 맞는 게이밍 마우스 찾기

화면(라우트) 목록
  /           홈
  /diagnose   손 진단 입력(GET) → 추천 결과(POST)
  /mice       전체 마우스 목록 (가격대·모양 필터, 정렬)
  /compare    최대 3개 마우스 비교
  /stats      진단 기록 통계
"""
import os

from flask import Flask, redirect, render_template, request, url_for

import database as db
from recommender import (FEATURES, GRIP_LABEL, HAND_PRESET, PRIORITY_LABEL, WEIGHT_RANGE,
                         recommend, size_label)

app = Flask(__name__)
db.init_db()  # 앱이 켜질 때 CSV → DB 적재

TIERS = ["저가", "중가", "고가", "하이엔드"]
TIER_DESC = {
    "저가": "5만 원 이하",
    "중가": "5~10만 원",
    "고가": "10~20만 원",
    "하이엔드": "20만 원 이상",
}


@app.template_filter("won")
def won(value):
    """숫자를 '25,900원' 형식으로 표시"""
    return f"{value:,}원" if value else "-"


@app.route("/")
def index():
    mice = db.all_mice()
    return render_template("index.html", count=len(mice))


@app.route("/diagnose", methods=["GET", "POST"])
def diagnose():
    if request.method == "GET":
        return render_template("diagnose.html", weight_range=WEIGHT_RANGE, features=FEATURES)

    # 1) 입력값 읽기 + 검증
    form = request.form
    hand_mode = form.get("hand_mode", "exact")
    estimated = hand_mode in HAND_PRESET  # 대략적인 크기로 골랐는지
    if estimated:
        hand_cm = HAND_PRESET[hand_mode]
    else:
        try:
            hand_cm = float(form.get("hand_length", ""))
        except ValueError:
            return render_template("diagnose.html", weight_range=WEIGHT_RANGE, features=FEATURES,
                                   error="손 길이를 숫자로 입력해 주세요.")
        if not 13 <= hand_cm <= 25:
            return render_template("diagnose.html", weight_range=WEIGHT_RANGE, features=FEATURES,
                                   error="손 길이는 13~25cm 사이로 입력해 주세요.")
    grip = form.get("grip", "claw")
    hand = form.get("hand", "right")
    budget = int(form.get("budget") or 0) or None
    shape_pref = form.get("shape", "any")
    weight_pref = form.get("weight", "any")
    want_feature = form.get("feature", "")
    if want_feature not in FEATURES:
        want_feature = ""
    priority = form.get("priority", "perf")
    if priority not in PRIORITY_LABEL:
        priority = "perf"

    # 2) 추천 계산
    result = recommend(db.all_mice(), hand_cm, grip, hand, budget, shape_pref, weight_pref,
                       want_feature, priority)

    # 3) 진단 기록 저장 (통계 페이지에서 사용)
    top = result["results"][0]["id"] if result["results"] else None
    db.save_diagnosis(hand_cm, grip, hand, budget, weight_pref, priority, top)

    return render_template(
        "result.html",
        r=result,
        hand_cm=hand_cm,
        estimated=estimated,
        size_label=size_label(hand_cm),
        grip_label=GRIP_LABEL[grip],
        hand=hand,
        budget=budget,
        shape_pref=shape_pref,
        weight_label=WEIGHT_RANGE[weight_pref][2],
        want_feature=want_feature,
        priority_label=PRIORITY_LABEL[priority],
    )


@app.route("/mice")
def mice_list():
    tier = request.args.get("tier", "")
    shape = request.args.get("shape", "")
    sort = request.args.get("sort", "price")

    mice = db.all_mice()
    if tier:
        mice = [m for m in mice if m["tier"] == tier]
    if shape:
        mice = [m for m in mice if m["shape"] == shape]
    if sort == "weight":
        mice.sort(key=lambda m: m["weight_g"])
    elif sort == "length":
        mice.sort(key=lambda m: m["length_mm"])
    elif sort == "perf":  # 폴링레이트 → 센서 최대 IPS 높은 순
        mice.sort(key=lambda m: (-(m["polling_hz"] or 0), -(m["ips"] or 0)))

    return render_template("mice.html", mice=mice, tiers=TIERS, tier_desc=TIER_DESC,
                           tier=tier, shape=shape, sort=sort)


@app.route("/compare")
def compare():
    ids = [int(x) for x in request.args.getlist("id") if x.isdigit()][:3]
    selected = db.mice_by_ids(ids)
    return render_template("compare.html", selected=selected, all_mice=db.all_mice(), ids=ids)


@app.route("/stats")
def stats():
    return render_template("stats.html", s=db.diagnosis_stats(), grip_label=GRIP_LABEL)


@app.errorhandler(404)
def not_found(e):
    return redirect(url_for("index"))


if __name__ == "__main__":
    # Replit 등 배포 환경에서는 PORT 환경변수를 사용
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
