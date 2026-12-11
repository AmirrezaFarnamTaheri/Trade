# Margin survivors after the first actual patch pass

Count: 238. Results preserved; these changes require independent semantic/oracle review.

## 2781 — market_rule (source line 26)

```diff
-    if type(row) is not dict or not set(RULE_FIELDS) <= row.keys():
+    if type(row) is not dict and not set(RULE_FIELDS) <= row.keys():
```

## 2789 — market_rule (source line 29)

```diff
-        if type(row[key]) is not str or not re.fullmatch(r"[A-Z0-9]{1,24}", row[key]):
+        if type(row[key]) is not str and not re.fullmatch(r"[A-Z0-9]{1,24}", row[key]):
```

## 2793 — market_rule (source line 31)

```diff
-    if row["quote"] not in ("TMN", "USDT") or row["symbol"] != row["base"] + row["quote"]:
+    if row["quote"] not in ("XXTMNXX", "USDT") or row["symbol"] != row["base"] + row["quote"]:
```

## 2800 — market_rule (source line 31)

```diff
-    if row["quote"] not in ("TMN", "USDT") or row["symbol"] != row["base"] + row["quote"]:
+    if row["quote"] not in ("TMN", "USDT") and row["symbol"] != row["base"] + row["quote"]:
```

## 2807 — market_rule (source line 34)

```diff
-    if lo > hi or (hi - lo) / step > 10000:
+    if lo >= hi or (hi - lo) / step > 10000:
```

## 2808 — market_rule (source line 34)

```diff
-    if lo > hi or (hi - lo) / step > 10000:
+    if lo > hi or (hi + lo) / step > 10000:
```

## 2809 — market_rule (source line 34)

```diff
-    if lo > hi or (hi - lo) / step > 10000:
+    if lo > hi or (hi - lo) * step > 10000:
```

## 2810 — market_rule (source line 34)

```diff
-    if lo > hi or (hi - lo) / step > 10000:
+    if lo > hi or (hi - lo) / step >= 10000:
```

## 2811 — market_rule (source line 34)

```diff
-    if lo > hi or (hi - lo) / step > 10000:
+    if lo > hi or (hi - lo) / step > 10001:
```

## 2812 — market_rule (source line 34)

```diff
-    if lo > hi or (hi - lo) / step > 10000:
+    if lo > hi and (hi - lo) / step > 10000:
```

## 2815 — market_rule (source line 36)

```diff
-    rate(row["liquidity_margin"], "liquidity_margin")
+    rate(row["liquidity_margin"], "XXliquidity_marginXX")
```

## 2817 — market_rule (source line 37)

```diff
-    seconds(row["max_age"], "max_age")
+    seconds(row["max_age"], "XXmax_ageXX")
```

## 2824 — margin_request (source line 44)

```diff
-    if type(value) is not dict or not REQUEST_FIELDS <= value.keys() or value.keys() - REQUEST_FIELDS - OPTIONAL_FIELDS:
+    if type(value) is not dict and not REQUEST_FIELDS <= value.keys() or value.keys() - REQUEST_FIELDS - OPTIONAL_FIELDS:
```

## 2840 — margin_request (source line 49)

```diff
-        decimal(value[name], name, positive=True)
+        decimal(value[name], name, positive=False)
```

## 2841 — margin_request (source line 51)

```diff
-        context.prec = 160
+        context.prec = 161
```

## 2850 — margin_request (source line 54)

```diff
-        if not lo <= risk <= hi or (risk - lo) % step:
+        if not lo < risk <= hi or (risk - lo) % step:
```

## 2851 — margin_request (source line 54)

```diff
-        if not lo <= risk <= hi or (risk - lo) % step:
+        if not lo <= risk < hi or (risk - lo) % step:
```

## 2852 — margin_request (source line 54)

```diff
-        if not lo <= risk <= hi or (risk - lo) % step:
+        if not lo <= risk <= hi or (risk + lo) % step:
```

## 2868 — margin_request (source line 60)

```diff
-        if not (level < price if below else level > price):
+        if not (level <= price if below else level > price):
```

## 2869 — margin_request (source line 60)

```diff
-        if not (level < price if below else level > price):
+        if not (level < price if below else level >= price):
```

## 2884 — preview_terms (source line 69)

```diff
-    if type(value) is not dict or not required <= value.keys():
+    if type(value) is not dict and not required <= value.keys():
```

## 2892 — preview_terms (source line 75)

```diff
-        if decimal(value[name], name, positive=True) != decimal(request[name]):
+        if decimal(value[name], name, positive=False) != decimal(request[name]):
```

## 2909 — preview_terms (source line 79)

```diff
-        if type(money) is not dict or set(money) != {"currency", "value"} or money["currency"] not in (rule["base"], rule["quote"]):
+        if type(money) is not dict and set(money) != {"currency", "value"} or money["currency"] not in (rule["base"], rule["quote"]):
```

## 2913 — preview_terms (source line 81)

```diff
-        decimal(money["value"], key, positive=key in ("collateral", "loan"))
+        decimal(money["value"], key, positive=key in ("XXcollateralXX", "loan"))
```

## 2914 — preview_terms (source line 81)

```diff
-        decimal(money["value"], key, positive=key in ("collateral", "loan"))
+        decimal(money["value"], key, positive=key in ("collateral", "XXloanXX"))
```

## 2923 — preview_terms (source line 82)

```diff
-    if value["collateral"]["currency"] != rule["quote"] or decimal(value["collateral"]["value"]) != decimal(request["collateral"]):
+    if value["collateral"]["currency"] != rule["quote"] and decimal(value["collateral"]["value"]) != decimal(request["collateral"]):
```

## 2935 — preview_terms (source line 87)

```diff
-        if (key in request and decimal(value.get(key), key, positive=True) != decimal(request[key])
+        if (key in request and decimal(value.get(key), key, positive=False) != decimal(request[key])
```

## 2940 — preview_terms (source line 88)

```diff
-                or key not in request and value.get(key) not in (None, "")):
+                or key not in request and value.get(key) not in (None, "XXXX")):
```

## 2942 — preview_terms (source line 88)

```diff
-        if (key in request and decimal(value.get(key), key, positive=True) != decimal(request[key])
-                or key not in request and value.get(key) not in (None, "")):
+        if (key in request and decimal(value.get(key), key, positive=True) != decimal(request[key]) and key not in request and value.get(key) not in (None, "")):
```

## 2945 — preview_terms (source line 90)

```diff
-    seconds(value["extend_time"], "extend_time")
+    seconds(value["extend_time"], "XXextend_timeXX")
```

## 2947 — preview_terms (source line 91)

```diff
-    if seconds(value["max_age"], "max_age") > rule["max_age"]:
+    if seconds(value["max_age"], "XXmax_ageXX") > rule["max_age"]:
```

## 2952 — preview_terms (source line 93)

```diff
-    price = decimal(value["open_price"], positive=True)
+    price = decimal(value["open_price"], positive=False)
```

## 2954 — preview_terms (source line 94)

```diff
-    call, liquidation = (decimal(value[key], key, positive=True) for key in ("call_price", "liquidity_price"))
+    call, liquidation = (decimal(value[key], key, positive=False) for key in ("call_price", "liquidity_price"))
```

## 2959 — preview_terms (source line 95)

```diff
-    if not (liquidation < call < price if request["side"] == "long" else price < call < liquidation):
+    if not (liquidation <= call < price if request["side"] == "long" else price < call < liquidation):
```

## 2960 — preview_terms (source line 95)

```diff
-    if not (liquidation < call < price if request["side"] == "long" else price < call < liquidation):
+    if not (liquidation < call <= price if request["side"] == "long" else price < call < liquidation):
```

## 2964 — preview_terms (source line 95)

```diff
-    if not (liquidation < call < price if request["side"] == "long" else price < call < liquidation):
+    if not (liquidation < call < price if request["side"] == "long" else price <= call < liquidation):
```

## 2965 — preview_terms (source line 95)

```diff
-    if not (liquidation < call < price if request["side"] == "long" else price < call < liquidation):
+    if not (liquidation < call < price if request["side"] == "long" else price < call <= liquidation):
```

## 2972 — _depth_liquidation_mark (source line 107)

```diff
-    report = {"status": status, "required_base": str(quantity),
+    report = {"status": status, "XXrequired_baseXX": str(quantity),
```

## 2973 — _depth_liquidation_mark (source line 108)

```diff
-              "liquidation_value_quote": None, "mid_value_quote": None,
+              "XXliquidation_value_quoteXX": None, "mid_value_quote": None,
```

## 2974 — _depth_liquidation_mark (source line 108)

```diff
-              "liquidation_value_quote": None, "mid_value_quote": None,
+              "liquidation_value_quote": None, "XXmid_value_quoteXX": None,
```

## 2975 — _depth_liquidation_mark (source line 109)

```diff
-              "gap_to_mid_quote": None, "walked_notional_quote": None,
+              "XXgap_to_mid_quoteXX": None, "walked_notional_quote": None,
```

## 2976 — _depth_liquidation_mark (source line 109)

```diff
-              "gap_to_mid_quote": None, "walked_notional_quote": None,
+              "gap_to_mid_quote": None, "XXwalked_notional_quoteXX": None,
```

## 2977 — _depth_liquidation_mark (source line 110)

```diff
-              "modeled_exit_fee_quote": None}
+              "XXmodeled_exit_fee_quoteXX": None}
```

## 2994 — _depth_liquidation_mark (source line 116)

```diff
-    if type(levels) not in (list, tuple) or not 1 <= len(levels) <= 50:
+    if type(levels) not in (list, tuple) or not 1 <= len(levels) < 50:
```

## 3002 — _depth_liquidation_mark (source line 120)

```diff
-    previous, remaining, notional = None, quantity, Decimal(0)
+    previous, remaining, notional = None, quantity, Decimal(1)
```

## 3009 — _depth_liquidation_mark (source line 123)

```diff
-                or any(type(v) is not Decimal or not v.is_finite() or v <= 0 for v in level)):
+                or any(type(v) is not Decimal or not v.is_finite() or v < 0 for v in level)):
```

## 3012 — _depth_liquidation_mark (source line 123)

```diff
-        if (type(level) not in (list, tuple) or len(level) != 2
+        if (type(level) not in (list, tuple) and len(level) != 2
```

## 3023 — _depth_liquidation_mark (source line 127)

```diff
-                or (previous is not None and (price >= previous if long else price <= previous))):
+                or (previous is not None and (price > previous if long else price <= previous))):
```

## 3024 — _depth_liquidation_mark (source line 127)

```diff
-                or (previous is not None and (price >= previous if long else price <= previous))):
+                or (previous is not None and (price >= previous if long else price < previous))):
```

## 3033 — _depth_liquidation_mark (source line 130)

```diff
-        notional += price * take
+        notional += price / take
```

## 3037 — _depth_liquidation_mark (source line 133)

```diff
-        if remaining <= 0:
+        if remaining < 0:
```

## 3039 — _depth_liquidation_mark (source line 134)

```diff
-            break
+            continue
```

## 3051 — _depth_liquidation_mark (source line 140)

```diff
-        liquidation = cash + notional * (1 - fee_rate) - debt_quote
+        liquidation = cash - notional * (1 - fee_rate) - debt_quote
```

## 3052 — _depth_liquidation_mark (source line 140)

```diff
-        liquidation = cash + notional * (1 - fee_rate) - debt_quote
+        liquidation = cash + notional / (1 - fee_rate) - debt_quote
```

## 3054 — _depth_liquidation_mark (source line 140)

```diff
-        liquidation = cash + notional * (1 - fee_rate) - debt_quote
+        liquidation = cash + notional * (1 + fee_rate) - debt_quote
```

## 3058 — _depth_liquidation_mark (source line 141)

```diff
-        mid_equity = cash + full_mid * (1 - fee_rate) - debt_quote
+        mid_equity = cash + full_mid / (1 - fee_rate) - debt_quote
```

## 3059 — _depth_liquidation_mark (source line 141)

```diff
-        mid_equity = cash + full_mid * (1 - fee_rate) - debt_quote
+        mid_equity = cash + full_mid * (2 - fee_rate) - debt_quote
```

## 3060 — _depth_liquidation_mark (source line 141)

```diff
-        mid_equity = cash + full_mid * (1 - fee_rate) - debt_quote
+        mid_equity = cash + full_mid * (1 + fee_rate) - debt_quote
```

## 3061 — _depth_liquidation_mark (source line 141)

```diff
-        mid_equity = cash + full_mid * (1 - fee_rate) - debt_quote
+        mid_equity = cash + full_mid * (1 - fee_rate) + debt_quote
```

## 3064 — _depth_liquidation_mark (source line 143)

```diff
-        liquidation = cash - notional * (1 + fee_rate) - debt_quote
+        liquidation = cash - notional / (1 + fee_rate) - debt_quote
```

## 3065 — _depth_liquidation_mark (source line 143)

```diff
-        liquidation = cash - notional * (1 + fee_rate) - debt_quote
+        liquidation = cash - notional * (2 + fee_rate) - debt_quote
```

## 3066 — _depth_liquidation_mark (source line 143)

```diff
-        liquidation = cash - notional * (1 + fee_rate) - debt_quote
+        liquidation = cash - notional * (1 - fee_rate) - debt_quote
```

## 3067 — _depth_liquidation_mark (source line 143)

```diff
-        liquidation = cash - notional * (1 + fee_rate) - debt_quote
+        liquidation = cash - notional * (1 + fee_rate) + debt_quote
```

## 3069 — _depth_liquidation_mark (source line 144)

```diff
-        mid_equity = cash - full_mid * (1 + fee_rate) - debt_quote
+        mid_equity = cash + full_mid * (1 + fee_rate) - debt_quote
```

## 3070 — _depth_liquidation_mark (source line 144)

```diff
-        mid_equity = cash - full_mid * (1 + fee_rate) - debt_quote
+        mid_equity = cash - full_mid / (1 + fee_rate) - debt_quote
```

## 3072 — _depth_liquidation_mark (source line 144)

```diff
-        mid_equity = cash - full_mid * (1 + fee_rate) - debt_quote
+        mid_equity = cash - full_mid * (1 - fee_rate) - debt_quote
```

## 3073 — _depth_liquidation_mark (source line 144)

```diff
-        mid_equity = cash - full_mid * (1 + fee_rate) - debt_quote
+        mid_equity = cash - full_mid * (1 + fee_rate) + debt_quote
```

## 3077 — _depth_liquidation_mark (source line 145)

```diff
-    return {"status": "AVAILABLE", "required_base": str(quantity),
+    return {"status": "AVAILABLE", "XXrequired_baseXX": str(quantity),
```

## 3079 — _depth_liquidation_mark (source line 146)

```diff
-            "liquidation_value_quote": str(+liquidation), "mid_value_quote": str(+mid_equity),
+            "liquidation_value_quote": str(-liquidation), "mid_value_quote": str(+mid_equity),
```

## 3080 — _depth_liquidation_mark (source line 146)

```diff
-            "liquidation_value_quote": str(+liquidation), "mid_value_quote": str(+mid_equity),
+            "liquidation_value_quote": str(+liquidation), "XXmid_value_quoteXX": str(+mid_equity),
```

## 3081 — _depth_liquidation_mark (source line 146)

```diff
-            "liquidation_value_quote": str(+liquidation), "mid_value_quote": str(+mid_equity),
+            "liquidation_value_quote": str(+liquidation), "mid_value_quote": str(-mid_equity),
```

## 3084 — _depth_liquidation_mark (source line 147)

```diff
-            "gap_to_mid_quote": str(+(mid_equity - liquidation)),
+            "gap_to_mid_quote": str(+(mid_equity + liquidation)),
```

## 3085 — _depth_liquidation_mark (source line 148)

```diff
-            "walked_notional_quote": str(+notional),
+            "XXwalked_notional_quoteXX": str(+notional),
```

## 3086 — _depth_liquidation_mark (source line 148)

```diff
-            "walked_notional_quote": str(+notional),
+            "walked_notional_quote": str(-notional),
```

## 3089 — _depth_liquidation_mark (source line 149)

```diff
-            "modeled_exit_fee_quote": str(+(notional * fee_rate))}
+            "modeled_exit_fee_quote": str(+(notional / fee_rate))}
```

## 3090 — protection_edits (source line 153)

```diff
-    if type(value) is not list or not 1 <= len(value) <= 32:
+    if type(value) is  list or not 1 <= len(value) <= 32:
```

## 3091 — protection_edits (source line 153)

```diff
-    if type(value) is not list or not 1 <= len(value) <= 32:
+    if type(value) is not list or  1 <= len(value) <= 32:
```

## 3092 — protection_edits (source line 153)

```diff
-    if type(value) is not list or not 1 <= len(value) <= 32:
+    if type(value) is not list or not 2 <= len(value) <= 32:
```

## 3093 — protection_edits (source line 153)

```diff
-    if type(value) is not list or not 1 <= len(value) <= 32:
+    if type(value) is not list or not 1 < len(value) <= 32:
```

## 3094 — protection_edits (source line 153)

```diff
-    if type(value) is not list or not 1 <= len(value) <= 32:
+    if type(value) is not list or not 1 <= len(value) < 32:
```

## 3095 — protection_edits (source line 153)

```diff
-    if type(value) is not list or not 1 <= len(value) <= 32:
+    if type(value) is not list or not 1 <= len(value) <= 33:
```

## 3096 — protection_edits (source line 153)

```diff
-    if type(value) is not list or not 1 <= len(value) <= 32:
+    if type(value) is not list and not 1 <= len(value) <= 32:
```

## 3098 — protection_edits (source line 155)

```diff
-    previous = 0
+    previous = 1
```

## 3099 — protection_edits (source line 155)

```diff
-    previous = 0
+    previous = None
```

## 3100 — protection_edits (source line 157)

```diff
-        if type(edit) is not dict or set(edit) - {"after_open_seconds"} not in ({"stop_loss"}, {"take_profit"}, OPTIONAL_FIELDS):
+        if type(edit) is  dict or set(edit) - {"after_open_seconds"} not in ({"stop_loss"}, {"take_profit"}, OPTIONAL_FIELDS):
```

## 3101 — protection_edits (source line 157)

```diff
-        if type(edit) is not dict or set(edit) - {"after_open_seconds"} not in ({"stop_loss"}, {"take_profit"}, OPTIONAL_FIELDS):
+        if type(edit) is not dict or set(edit) + {"after_open_seconds"} not in ({"stop_loss"}, {"take_profit"}, OPTIONAL_FIELDS):
```

## 3102 — protection_edits (source line 157)

```diff
-        if type(edit) is not dict or set(edit) - {"after_open_seconds"} not in ({"stop_loss"}, {"take_profit"}, OPTIONAL_FIELDS):
+        if type(edit) is not dict or set(edit) - {"XXafter_open_secondsXX"} not in ({"stop_loss"}, {"take_profit"}, OPTIONAL_FIELDS):
```

## 3103 — protection_edits (source line 157)

```diff
-        if type(edit) is not dict or set(edit) - {"after_open_seconds"} not in ({"stop_loss"}, {"take_profit"}, OPTIONAL_FIELDS):
+        if type(edit) is not dict or set(edit) - {"after_open_seconds"}  in ({"stop_loss"}, {"take_profit"}, OPTIONAL_FIELDS):
```

## 3104 — protection_edits (source line 157)

```diff
-        if type(edit) is not dict or set(edit) - {"after_open_seconds"} not in ({"stop_loss"}, {"take_profit"}, OPTIONAL_FIELDS):
+        if type(edit) is not dict or set(edit) - {"after_open_seconds"} not in ({"XXstop_lossXX"}, {"take_profit"}, OPTIONAL_FIELDS):
```

## 3105 — protection_edits (source line 157)

```diff
-        if type(edit) is not dict or set(edit) - {"after_open_seconds"} not in ({"stop_loss"}, {"take_profit"}, OPTIONAL_FIELDS):
+        if type(edit) is not dict or set(edit) - {"after_open_seconds"} not in ({"stop_loss"}, {"XXtake_profitXX"}, OPTIONAL_FIELDS):
```

## 3106 — protection_edits (source line 157)

```diff
-        if type(edit) is not dict or set(edit) - {"after_open_seconds"} not in ({"stop_loss"}, {"take_profit"}, OPTIONAL_FIELDS):
+        if type(edit) is not dict and set(edit) - {"after_open_seconds"} not in ({"stop_loss"}, {"take_profit"}, OPTIONAL_FIELDS):
```

## 3108 — protection_edits (source line 159)

```diff
-        delay = seconds(edit.get("after_open_seconds"), "after_open_seconds")
+        delay = seconds(edit.get("XXafter_open_secondsXX"), "after_open_seconds")
```

## 3109 — protection_edits (source line 159)

```diff
-        delay = seconds(edit.get("after_open_seconds"), "after_open_seconds")
+        delay = seconds(edit.get("after_open_seconds"), "XXafter_open_secondsXX")
```

## 3110 — protection_edits (source line 159)

```diff
-        delay = seconds(edit.get("after_open_seconds"), "after_open_seconds")
+        delay = None
```

## 3111 — protection_edits (source line 160)

```diff
-        if delay <= previous:
+        if delay < previous:
```

## 3113 — protection_edits (source line 162)

```diff
-        previous = delay
+        previous = None
```

## 3114 — protection_edits (source line 163)

```diff
-        for key in OPTIONAL_FIELDS & edit.keys():
+        for key in OPTIONAL_FIELDS | edit.keys():
```

## 3115 — protection_edits (source line 164)

```diff
-            decimal(edit[key], key, positive=True)
+            decimal(edit[key], key, positive=False)
```

## 3116 — _apply_edits (source line 169)

```diff
-    if not pending or closed or state != "OPEN":
+    if  pending or closed or state != "OPEN":
```

## 3117 — _apply_edits (source line 169)

```diff
-    if not pending or closed or state != "OPEN":
+    if not pending or closed or state == "OPEN":
```

## 3118 — _apply_edits (source line 169)

```diff
-    if not pending or closed or state != "OPEN":
+    if not pending or closed or state != "XXOPENXX":
```

## 3119 — _apply_edits (source line 169)

```diff
-    if not pending or closed or state != "OPEN":
+    if not pending and closed or state != "OPEN":
```

## 3120 — _apply_edits (source line 171)

```diff
-    while pending and (top.ts_avail - entry_time).total_seconds() >= pending[0]["after_open_seconds"]:
+    while pending and (top.ts_avail + entry_time).total_seconds() >= pending[0]["after_open_seconds"]:
```

## 3121 — _apply_edits (source line 171)

```diff
-    while pending and (top.ts_avail - entry_time).total_seconds() >= pending[0]["after_open_seconds"]:
+    while pending and (top.ts_avail - entry_time).total_seconds() > pending[0]["after_open_seconds"]:
```

## 3122 — _apply_edits (source line 171)

```diff
-    while pending and (top.ts_avail - entry_time).total_seconds() >= pending[0]["after_open_seconds"]:
+    while pending and (top.ts_avail - entry_time).total_seconds() >= pending[1]["after_open_seconds"]:
```

## 3123 — _apply_edits (source line 171)

```diff
-    while pending and (top.ts_avail - entry_time).total_seconds() >= pending[0]["after_open_seconds"]:
+    while pending and (top.ts_avail - entry_time).total_seconds() >= pending[0]["XXafter_open_secondsXX"]:
```

## 3124 — _apply_edits (source line 171)

```diff
-    while pending and (top.ts_avail - entry_time).total_seconds() >= pending[0]["after_open_seconds"]:
+    while pending or (top.ts_avail - entry_time).total_seconds() >= pending[0]["after_open_seconds"]:
```

## 3125 — _apply_edits (source line 172)

```diff
-        edit = pending.popleft()
+        edit = None
```

## 3126 — _apply_edits (source line 173)

```diff
-        changes = {key: edit[key] for key in sorted(OPTIONAL_FIELDS & edit.keys())}
+        changes = {key: edit[key] for key in sorted(OPTIONAL_FIELDS | edit.keys())}
```

## 3127 — _apply_edits (source line 173)

```diff
-        changes = {key: edit[key] for key in sorted(OPTIONAL_FIELDS & edit.keys())}
+        changes = None
```

## 3128 — _apply_edits (source line 174)

```diff
-        invalid = any(_crossed(level, (terms["side"] == "long") == (key == "stop_loss"), mark)
+        invalid = any(_crossed(level, (terms["XXsideXX"] == "long") == (key == "stop_loss"), mark)
```

## 3129 — _apply_edits (source line 174)

```diff
-        invalid = any(_crossed(level, (terms["side"] == "long") == (key == "stop_loss"), mark)
+        invalid = any(_crossed(level, (terms["side"] != "long") == (key == "stop_loss"), mark)
```

## 3130 — _apply_edits (source line 174)

```diff
-        invalid = any(_crossed(level, (terms["side"] == "long") == (key == "stop_loss"), mark)
+        invalid = any(_crossed(level, (terms["side"] == "XXlongXX") == (key == "stop_loss"), mark)
```

## 3131 — _apply_edits (source line 174)

```diff
-        invalid = any(_crossed(level, (terms["side"] == "long") == (key == "stop_loss"), mark)
+        invalid = any(_crossed(level, (terms["side"] == "long") != (key == "stop_loss"), mark)
```

## 3132 — _apply_edits (source line 174)

```diff
-        invalid = any(_crossed(level, (terms["side"] == "long") == (key == "stop_loss"), mark)
+        invalid = any(_crossed(level, (terms["side"] == "long") == (key != "stop_loss"), mark)
```

## 3133 — _apply_edits (source line 174)

```diff
-        invalid = any(_crossed(level, (terms["side"] == "long") == (key == "stop_loss"), mark)
+        invalid = any(_crossed(level, (terms["side"] == "long") == (key == "XXstop_lossXX"), mark)
```

## 3134 — _apply_edits (source line 175)

```diff
-        invalid = any(_crossed(level, (terms["side"] == "long") == (key == "stop_loss"), mark)
-                      for key, level in changes.items())
+        invalid = None
```

## 3135 — _apply_edits (source line 176)

```diff
-        if not invalid:
+        if  invalid:
```

## 3136 — _apply_edits (source line 178)

```diff
-        events.append({"at": iso(top.ts_avail), "action": "PAPER_EDIT_REFUSED" if invalid else "PAPER_EDIT",
+        events.append({"XXatXX": iso(top.ts_avail), "action": "PAPER_EDIT_REFUSED" if invalid else "PAPER_EDIT",
```

## 3137 — _apply_edits (source line 178)

```diff
-        events.append({"at": iso(top.ts_avail), "action": "PAPER_EDIT_REFUSED" if invalid else "PAPER_EDIT",
+        events.append({"at": iso(top.ts_avail), "XXactionXX": "PAPER_EDIT_REFUSED" if invalid else "PAPER_EDIT",
```

## 3138 — _apply_edits (source line 178)

```diff
-        events.append({"at": iso(top.ts_avail), "action": "PAPER_EDIT_REFUSED" if invalid else "PAPER_EDIT",
+        events.append({"at": iso(top.ts_avail), "action": "XXPAPER_EDIT_REFUSEDXX" if invalid else "PAPER_EDIT",
```

## 3139 — _apply_edits (source line 178)

```diff
-        events.append({"at": iso(top.ts_avail), "action": "PAPER_EDIT_REFUSED" if invalid else "PAPER_EDIT",
+        events.append({"at": iso(top.ts_avail), "action": "PAPER_EDIT_REFUSED" if invalid else "XXPAPER_EDITXX",
```

## 3140 — _apply_edits (source line 179)

```diff
-                       "requested_levels": changes, "mark": str(mark)})
+                       "XXrequested_levelsXX": changes, "mark": str(mark)})
```

## 3141 — _apply_edits (source line 179)

```diff
-                       "requested_levels": changes, "mark": str(mark)})
+                       "requested_levels": changes, "XXmarkXX": str(mark)})
```

## 3146 — replay_margin (source line 187)

```diff
-    request = {key: terms[key] for key in REQUEST_FIELDS - {"collateral"}}
+    request = {key: terms[key] for key in REQUEST_FIELDS - {"XXcollateralXX"}}
```

## 3154 — replay_margin (source line 191)

```diff
-    fee_rate = rate(exit_fee_rate, "exit_fee_rate")
+    fee_rate = rate(exit_fee_rate, "XXexit_fee_rateXX")
```

## 3157 — replay_margin (source line 193)

```diff
-        seconds(holding_seconds, "holding_seconds")
+        seconds(holding_seconds, "XXholding_secondsXX")
```

## 3158 — replay_margin (source line 194)

```diff
-        if holding_seconds > terms["max_age"]:
+        if holding_seconds >= terms["max_age"]:
```

## 3161 — replay_margin (source line 196)

```diff
-    if len(points) > 10000 or any(b[0].ts_avail < a[0].ts_avail for a, b in itertools.pairwise(points)):
+    if len(points) >= 10000 or any(b[0].ts_avail < a[0].ts_avail for a, b in itertools.pairwise(points)):
```

## 3162 — replay_margin (source line 196)

```diff
-    if len(points) > 10000 or any(b[0].ts_avail < a[0].ts_avail for a, b in itertools.pairwise(points)):
+    if len(points) > 10001 or any(b[0].ts_avail < a[0].ts_avail for a, b in itertools.pairwise(points)):
```

## 3164 — replay_margin (source line 196)

```diff
-    if len(points) > 10000 or any(b[0].ts_avail < a[0].ts_avail for a, b in itertools.pairwise(points)):
+    if len(points) > 10000 or any(b[0].ts_avail <= a[0].ts_avail for a, b in itertools.pairwise(points)):
```

## 3168 — replay_margin (source line 198)

```diff
-    if any(top.ts_avail >= end or top.symbol != rule["symbol"] or type(closed) is not bool for top, closed in points):
+    if any(top.ts_avail > end or top.symbol != rule["symbol"] or type(closed) is not bool for top, closed in points):
```

## 3172 — replay_margin (source line 198)

```diff
-    if any(top.ts_avail >= end or top.symbol != rule["symbol"] or type(closed) is not bool for top, closed in points):
+    if any(top.ts_avail >= end and top.symbol != rule["symbol"] or type(closed) is not bool for top, closed in points):
```

## 3174 — replay_margin (source line 201)

```diff
-        context.prec = 160
+        context.prec = 161
```

## 3177 — replay_margin (source line 202)

```diff
-        pending = protection_edits(edits) if edits is not None else ()
+        pending = None
```

## 3179 — _publish_position (source line 209)

```diff
-    mark = None
+    mark = ""
```

## 3180 — _publish_position (source line 210)

```diff
-    if state.startswith("CLOSED") or state == "ENTRY_PENDING":
+    if state.startswith("XXCLOSEDXX") or state == "ENTRY_PENDING":
```

## 3181 — _publish_position (source line 210)

```diff
-    if state.startswith("CLOSED") or state == "ENTRY_PENDING":
+    if state.startswith("CLOSED") or state != "ENTRY_PENDING":
```

## 3182 — _publish_position (source line 210)

```diff
-    if state.startswith("CLOSED") or state == "ENTRY_PENDING":
+    if state.startswith("CLOSED") or state == "XXENTRY_PENDINGXX":
```

## 3183 — _publish_position (source line 210)

```diff
-    if state.startswith("CLOSED") or state == "ENTRY_PENDING":
+    if state.startswith("CLOSED") and state == "ENTRY_PENDING":
```

## 3184 — _publish_position (source line 211)

```diff
-        mark = cash - quote_debt
+        mark = cash + quote_debt
```

## 3185 — _publish_position (source line 211)

```diff
-        mark = cash - quote_debt
+        mark = None
```

## 3186 — _publish_position (source line 212)

```diff
-    elif not closed and qualified(top):
+    elif  closed and qualified(top):
```

## 3187 — _publish_position (source line 212)

```diff
-    elif not closed and qualified(top):
+    elif not closed or qualified(top):
```

## 3188 — _publish_position (source line 213)

```diff
-        mark = cash + units * top.bid - quote_debt - base_debt * top.ask
+        mark = cash - units * top.bid - quote_debt - base_debt * top.ask
```

## 3189 — _publish_position (source line 213)

```diff
-        mark = cash + units * top.bid - quote_debt - base_debt * top.ask
+        mark = cash + units / top.bid - quote_debt - base_debt * top.ask
```

## 3190 — _publish_position (source line 213)

```diff
-        mark = cash + units * top.bid - quote_debt - base_debt * top.ask
+        mark = cash + units * top.bid + quote_debt - base_debt * top.ask
```

## 3191 — _publish_position (source line 213)

```diff
-        mark = cash + units * top.bid - quote_debt - base_debt * top.ask
+        mark = cash + units * top.bid - quote_debt + base_debt * top.ask
```

## 3192 — _publish_position (source line 213)

```diff
-        mark = cash + units * top.bid - quote_debt - base_debt * top.ask
+        mark = cash + units * top.bid - quote_debt - base_debt / top.ask
```

## 3193 — _publish_position (source line 213)

```diff
-        mark = cash + units * top.bid - quote_debt - base_debt * top.ask
+        mark = None
```

## 3202 — _finished (source line 223)

```diff
-        nonfills["SIGNAL_ORDER_EXPIRED"] += 1
+        nonfills["SIGNAL_ORDER_EXPIRED"] = 1
```

## 3226 — _margin_close_reason (source line 236)

```diff
-        return "PAPER_EXPIRY", False
+        return "PAPER_EXPIRY", True
```

## 3231 — _margin_close_reason (source line 238)

```diff
-        return "PAPER_TIME_EXIT", False
+        return "PAPER_TIME_EXIT", True
```

## 3232 — _margin_close_reason (source line 239)

```diff
-    return current_reason, False
+    return current_reason, True
```

## 3240 — _settle_margin_close (source line 248)

```diff
-    if available is None or available < needed:
+    if available is None or available <= needed:
```

## 3241 — _settle_margin_close (source line 248)

```diff
-    if available is None or available < needed:
+    if available is None and available < needed:
```

## 3242 — _settle_margin_close (source line 249)

```diff
-        return "CLOSE_PENDING", "CLOSE_DEPTH_UNAVAILABLE", cash, units, debt_quote, debt_base
+        return "XXCLOSE_PENDINGXX", "CLOSE_DEPTH_UNAVAILABLE", cash, units, debt_quote, debt_base
```

## 3243 — _settle_margin_close (source line 249)

```diff
-        return "CLOSE_PENDING", "CLOSE_DEPTH_UNAVAILABLE", cash, units, debt_quote, debt_base
+        return "CLOSE_PENDING", "XXCLOSE_DEPTH_UNAVAILABLEXX", cash, units, debt_quote, debt_base
```

## 3249 — _settle_margin_close (source line 252)

```diff
-    fees[quote_asset] = fees.get(quote_asset, Decimal(0)) + exit_fee
+    fees[quote_asset] = fees.get(quote_asset, Decimal(1)) + exit_fee
```

## 3250 — _settle_margin_close (source line 252)

```diff
-    fees[quote_asset] = fees.get(quote_asset, Decimal(0)) + exit_fee
+    fees[quote_asset] = fees.get(quote_asset, Decimal(0)) - exit_fee
```

## 3251 — _settle_margin_close (source line 252)

```diff
-    fees[quote_asset] = fees.get(quote_asset, Decimal(0)) + exit_fee
+    fees[quote_asset] = None
```

## 3257 — _settle_margin_close (source line 254)

```diff
-    if cash < 0:
+    if cash <= 0:
```

## 3258 — _settle_margin_close (source line 254)

```diff
-    if cash < 0:
+    if cash < 1:
```

## 3261 — _settle_margin_close (source line 256)

```diff
-        cash = Decimal(0)
+        cash = Decimal(1)
```

## 3270 — _settle_margin_close (source line 260)

```diff
-    return state, reason, cash, Decimal(0), debt_quote, Decimal(0)
+    return state, reason, cash, Decimal(1), debt_quote, Decimal(0)
```

## 3272 — _depth_valuation_summary (source line 264)

```diff
-    if state.startswith("CLOSED"):
+    if state.startswith("XXCLOSEDXX"):
```

## 3273 — _depth_valuation_summary (source line 265)

```diff
-        settled = str(cash - debt_quote)
+        settled = str(cash + debt_quote)
```

## 3274 — _depth_valuation_summary (source line 265)

```diff
-        settled = str(cash - debt_quote)
+        settled = None
```

## 3275 — _depth_valuation_summary (source line 266)

```diff
-        return {"status": "SETTLED", "liquidation_value_quote": settled,
+        return {"XXstatusXX": "SETTLED", "liquidation_value_quote": settled,
```

## 3276 — _depth_valuation_summary (source line 266)

```diff
-        return {"status": "SETTLED", "liquidation_value_quote": settled,
+        return {"status": "XXSETTLEDXX", "liquidation_value_quote": settled,
```

## 3277 — _depth_valuation_summary (source line 266)

```diff
-        return {"status": "SETTLED", "liquidation_value_quote": settled,
+        return {"status": "SETTLED", "XXliquidation_value_quoteXX": settled,
```

## 3278 — _depth_valuation_summary (source line 267)

```diff
-                "mid_value_quote": None, "gap_to_mid_quote": None}, cash - debt_quote
+                "XXmid_value_quoteXX": None, "gap_to_mid_quote": None}, cash - debt_quote
```

## 3279 — _depth_valuation_summary (source line 267)

```diff
-                "mid_value_quote": None, "gap_to_mid_quote": None}, cash - debt_quote
+                "mid_value_quote": None, "XXgap_to_mid_quoteXX": None}, cash - debt_quote
```

## 3280 — _depth_valuation_summary (source line 267)

```diff
-                "mid_value_quote": None, "gap_to_mid_quote": None}, cash - debt_quote
+                "mid_value_quote": None, "gap_to_mid_quote": None}, cash + debt_quote
```

## 3283 — _depth_valuation_summary (source line 268)

```diff
-    if not fresh or entry is None:
+    if not fresh and entry is None:
```

## 3284 — _depth_valuation_summary (source line 269)

```diff
-        return {"status": "UNAVAILABLE_FRESH_BOOK",
+        return {"XXstatusXX": "UNAVAILABLE_FRESH_BOOK",
```

## 3285 — _depth_valuation_summary (source line 269)

```diff
-        return {"status": "UNAVAILABLE_FRESH_BOOK",
+        return {"status": "XXUNAVAILABLE_FRESH_BOOKXX",
```

## 3286 — _depth_valuation_summary (source line 270)

```diff
-                "liquidation_value_quote": None, "mid_value_quote": None,
+                "XXliquidation_value_quoteXX": None, "mid_value_quote": None,
```

## 3287 — _depth_valuation_summary (source line 270)

```diff
-                "liquidation_value_quote": None, "mid_value_quote": None,
+                "liquidation_value_quote": None, "XXmid_value_quoteXX": None,
```

## 3288 — _depth_valuation_summary (source line 271)

```diff
-                "gap_to_mid_quote": None}, None
+                "XXgap_to_mid_quoteXX": None}, None
```

## 3297 — _attempt_margin_entry (source line 281)

```diff
-    if closed or available is None or available < quantity or (top.ask > price if long else top.bid < price):
+    if closed or available is None or available <= quantity or (top.ask > price if long else top.bid < price):
```

## 3300 — _attempt_margin_entry (source line 281)

```diff
-    if closed or available is None or available < quantity or (top.ask > price if long else top.bid < price):
+    if closed and available is None or available < quantity or (top.ask > price if long else top.bid < price):
```

## 3301 — _attempt_margin_entry (source line 282)

```diff
-        reason = ("CLOSED_MARKET" if closed else
+        reason = ("XXCLOSED_MARKETXX" if closed else
```

## 3302 — _attempt_margin_entry (source line 283)

```diff
-                  "INSUFFICIENT_TOP_DEPTH" if available is None or available < quantity else
+                  "XXINSUFFICIENT_TOP_DEPTHXX" if available is None or available < quantity else
```

## 3303 — _attempt_margin_entry (source line 283)

```diff
-                  "INSUFFICIENT_TOP_DEPTH" if available is None or available < quantity else
+                  "INSUFFICIENT_TOP_DEPTH" if available is not None or available < quantity else
```

## 3304 — _attempt_margin_entry (source line 283)

```diff
-                  "INSUFFICIENT_TOP_DEPTH" if available is None or available < quantity else
+                  "INSUFFICIENT_TOP_DEPTH" if available is None or available <= quantity else
```

## 3305 — _attempt_margin_entry (source line 283)

```diff
-                  "INSUFFICIENT_TOP_DEPTH" if available is None or available < quantity else
+                  "INSUFFICIENT_TOP_DEPTH" if available is None and available < quantity else
```

## 3306 — _attempt_margin_entry (source line 284)

```diff
-                  "LIMIT_NOT_REACHED")
+                  "XXLIMIT_NOT_REACHEDXX")
```

## 3307 — _attempt_margin_entry (source line 284)

```diff
-        reason = ("CLOSED_MARKET" if closed else
-                  "INSUFFICIENT_TOP_DEPTH" if available is None or available < quantity else
-                  "LIMIT_NOT_REACHED")
+        reason = None
```

## 3309 — _attempt_margin_entry (source line 286)

```diff
-    units, debt_quote, debt_base = (quantity, loan, Decimal(0)) if long else (Decimal(0), Decimal(0), loan)
+    units, debt_quote, debt_base = (quantity, loan, Decimal(0)) if long else (Decimal(1), Decimal(0), loan)
```

## 3318 — _attempt_margin_entry (source line 288)

```diff
-    entry = {"at": iso(top.ts_avail), "clock": top.ts_avail, "price": str(price), "gross_base_quantity": str(quantity)}
+    entry = {"at": iso(top.ts_avail), "clock": top.ts_avail, "XXpriceXX": str(price), "gross_base_quantity": str(quantity)}
```

## 3321 — _attempt_margin_entry (source line 289)

```diff
-    event = {"at": iso(top.ts_avail), "action": "PAPER_OPEN", "price": str(price)}
+    event = {"XXatXX": iso(top.ts_avail), "action": "PAPER_OPEN", "price": str(price)}
```

## 3322 — _attempt_margin_entry (source line 289)

```diff
-    event = {"at": iso(top.ts_avail), "action": "PAPER_OPEN", "price": str(price)}
+    event = {"at": iso(top.ts_avail), "XXactionXX": "PAPER_OPEN", "price": str(price)}
```

## 3323 — _attempt_margin_entry (source line 289)

```diff
-    event = {"at": iso(top.ts_avail), "action": "PAPER_OPEN", "price": str(price)}
+    event = {"at": iso(top.ts_avail), "action": "XXPAPER_OPENXX", "price": str(price)}
```

## 3324 — _attempt_margin_entry (source line 289)

```diff
-    event = {"at": iso(top.ts_avail), "action": "PAPER_OPEN", "price": str(price)}
+    event = {"at": iso(top.ts_avail), "action": "PAPER_OPEN", "XXpriceXX": str(price)}
```

## 3325 — _attempt_margin_entry (source line 289)

```diff
-    event = {"at": iso(top.ts_avail), "action": "PAPER_OPEN", "price": str(price)}
+    event = None
```

## 3339 — _replay (source line 299)

```diff
-    cash, units, debt_quote, debt_base = decimal(terms["collateral"]["value"]), Decimal(0), Decimal(0), Decimal(0)
+    cash, units, debt_quote, debt_base = decimal(terms["collateral"]["value"]), Decimal(1), Decimal(0), Decimal(0)
```

## 3340 — _replay (source line 299)

```diff
-    cash, units, debt_quote, debt_base = decimal(terms["collateral"]["value"]), Decimal(0), Decimal(0), Decimal(0)
+    cash, units, debt_quote, debt_base = decimal(terms["collateral"]["value"]), Decimal(0), Decimal(1), Decimal(0)
```

## 3341 — _replay (source line 299)

```diff
-    cash, units, debt_quote, debt_base = decimal(terms["collateral"]["value"]), Decimal(0), Decimal(0), Decimal(0)
+    cash, units, debt_quote, debt_base = decimal(terms["collateral"]["value"]), Decimal(0), Decimal(0), Decimal(1)
```

## 3346 — _replay (source line 301)

```diff
-    nonfills, last_seen, last_closed = Counter(), None, False
+    nonfills, last_seen, last_closed = Counter(), None, True
```

## 3350 — _replay.charge (source line 306)

```diff
-        value, currency = decimal(money["value"]) * count, money["currency"]
+        value, currency = decimal(money["value"]) / count, money["currency"]
```

## 3362 — _replay.charge (source line 312)

```diff
-            if units < 0:
+            if units <= 0:
```

## 3363 — _replay.charge (source line 312)

```diff
-            if units < 0:
+            if units < 1:
```

## 3372 — _replay.accrue (source line 321)

```diff
-        if elapsed > periods:
+        if elapsed >= periods:
```

## 3376 — _replay (source line 330)

```diff
-            break
+            continue
```

## 3381 — _replay (source line 335)

```diff
-            nonfills["UNQUALIFIED_QUOTE"] += 1
+            nonfills["UNQUALIFIED_QUOTE"] = 1
```

## 3384 — _replay (source line 337)

```diff
-            continue
+            break
```

## 3389 — _replay (source line 342)

```diff
-                nonfills[nonfill] += 1
+                nonfills[nonfill] = 1
```

## 3390 — _replay (source line 342)

```diff
-                nonfills[nonfill] += 1
+                nonfills[nonfill] -= 1
```

## 3391 — _replay (source line 342)

```diff
-                nonfills[nonfill] += 1
+                nonfills[nonfill] += 2
```

## 3392 — _replay (source line 344)

```diff
-                continue
+                break
```

## 3398 — _replay (source line 349)

```diff
-            if cash < 0 or units < 0:
+            if cash <= 0 or units < 0:
```

## 3399 — _replay (source line 349)

```diff
-            if cash < 0 or units < 0:
+            if cash < 1 or units < 0:
```

## 3402 — _replay (source line 349)

```diff
-            if cash < 0 or units < 0:
+            if cash < 0 and units < 0:
```

## 3410 — _replay (source line 358)

```diff
-            close_reason = reason
+            close_reason = None
```

## 3413 — _replay (source line 362)

```diff
-            events.append({"at": iso(top.ts_avail), "action": action, "price": str(mark)})
+            events.append({"XXatXX": iso(top.ts_avail), "action": action, "price": str(mark)})
```

## 3415 — _replay (source line 362)

```diff
-            events.append({"at": iso(top.ts_avail), "action": action, "price": str(mark)})
+            events.append({"at": iso(top.ts_avail), "action": action, "XXpriceXX": str(mark)})
```

## 3417 — _replay (source line 364)

```diff
-            events.append({"at": iso(top.ts_avail), "action": "MARGIN_CALL_WARNING", "price": str(mark)})
+            events.append({"XXatXX": iso(top.ts_avail), "action": "MARGIN_CALL_WARNING", "price": str(mark)})
```

## 3418 — _replay (source line 364)

```diff
-            events.append({"at": iso(top.ts_avail), "action": "MARGIN_CALL_WARNING", "price": str(mark)})
+            events.append({"at": iso(top.ts_avail), "XXactionXX": "MARGIN_CALL_WARNING", "price": str(mark)})
```

## 3419 — _replay (source line 364)

```diff
-            events.append({"at": iso(top.ts_avail), "action": "MARGIN_CALL_WARNING", "price": str(mark)})
+            events.append({"at": iso(top.ts_avail), "action": "XXMARGIN_CALL_WARNINGXX", "price": str(mark)})
```

## 3420 — _replay (source line 364)

```diff
-            events.append({"at": iso(top.ts_avail), "action": "MARGIN_CALL_WARNING", "price": str(mark)})
+            events.append({"at": iso(top.ts_avail), "action": "MARGIN_CALL_WARNING", "XXpriceXX": str(mark)})
```

## 3429 — _replay (source line 370)

```diff
-        if age >= terms["max_age"] or holding_seconds is not None and age >= holding_seconds:
+        if age > terms["max_age"] or holding_seconds is not None and age >= holding_seconds:
```

## 3432 — _replay (source line 370)

```diff
-        if age >= terms["max_age"] or holding_seconds is not None and age >= holding_seconds:
+        if age >= terms["max_age"] or holding_seconds is not None and age > holding_seconds:
```

## 3440 — _replay (source line 372)

```diff
-    fresh = last is not None and last is last_seen and not last_closed and 0 <= (end - last.ts_avail).total_seconds() <= 30
+    fresh = last is not None and last is last_seen and not last_closed and 1 <= (end - last.ts_avail).total_seconds() <= 30
```

## 3441 — _replay (source line 372)

```diff
-    fresh = last is not None and last is last_seen and not last_closed and 0 <= (end - last.ts_avail).total_seconds() <= 30
+    fresh = last is not None and last is last_seen and not last_closed and 0 < (end - last.ts_avail).total_seconds() <= 30
```

## 3447 — _replay (source line 373)

```diff
-    equity = cash - debt_quote if state.startswith("CLOSED") else cash + units * last.bid - debt_quote - debt_base * last.ask if fresh and entry else None
+    equity = cash + debt_quote if state.startswith("CLOSED") else cash + units * last.bid - debt_quote - debt_base * last.ask if fresh and entry else None
```

## 3448 — _replay (source line 373)

```diff
-    equity = cash - debt_quote if state.startswith("CLOSED") else cash + units * last.bid - debt_quote - debt_base * last.ask if fresh and entry else None
+    equity = cash - debt_quote if state.startswith("XXCLOSEDXX") else cash + units * last.bid - debt_quote - debt_base * last.ask if fresh and entry else None
```

## 3452 — _replay (source line 373)

```diff
-    equity = cash - debt_quote if state.startswith("CLOSED") else cash + units * last.bid - debt_quote - debt_base * last.ask if fresh and entry else None
+    equity = cash - debt_quote if state.startswith("CLOSED") else cash + units * last.bid - debt_quote + debt_base * last.ask if fresh and entry else None
```

## 3453 — _replay (source line 373)

```diff
-    equity = cash - debt_quote if state.startswith("CLOSED") else cash + units * last.bid - debt_quote - debt_base * last.ask if fresh and entry else None
+    equity = cash - debt_quote if state.startswith("CLOSED") else cash + units * last.bid - debt_quote - debt_base / last.ask if fresh and entry else None
```

## 3456 — _replay (source line 374)

```diff
-    publish(end, last, not fresh)
+    publish(end, last,  fresh)
```

## 3457 — _replay (source line 375)

```diff
-    liquidation = None
+    liquidation = ""
```

## 3462 — _replay (source line 380)

```diff
-    return {"state": state, "entry": {key: value for key, value in entry.items() if key != "clock"} if entry else None,
+    return {"state": state, "entry": {key: value for key, value in entry.items() if key != "XXclockXX"} if entry else None,
```

## 3464 — _replay (source line 381)

```diff
-            "cash_quote": str(cash), "base_units": str(units), "debt_quote": str(debt_quote), "debt_base": str(debt_base),
+            "cash_quote": str(cash), "XXbase_unitsXX": str(units), "debt_quote": str(debt_quote), "debt_base": str(debt_base),
```

## 3472 — _replay (source line 384)

```diff
-            "mark": {"at": iso(last.ts_avail) if last else None,
+            "mark": {"XXatXX": iso(last.ts_avail) if last else None,
```

## 3474 — _replay (source line 385)

```diff
-                     "status": "FRESH" if fresh else "STALE" if last else "UNAVAILABLE",
+                     "status": "XXFRESHXX" if fresh else "STALE" if last else "UNAVAILABLE",
```

## 3476 — _replay (source line 385)

```diff
-                     "status": "FRESH" if fresh else "STALE" if last else "UNAVAILABLE",
+                     "status": "FRESH" if fresh else "STALE" if last else "XXUNAVAILABLEXX",
```

## 3479 — _replay (source line 386)

```diff
-                     **({"liquidation": liquidation, "valuation_model": "depth-walk-liquidation/1"}
+                     **({"liquidation": liquidation, "XXvaluation_modelXX": "depth-walk-liquidation/1"}
```

## 3480 — _replay (source line 386)

```diff
-                     **({"liquidation": liquidation, "valuation_model": "depth-walk-liquidation/1"}
+                     **({"liquidation": liquidation, "valuation_model": "XXdepth-walk-liquidation/1XX"}
```

