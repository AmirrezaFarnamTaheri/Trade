2121 PortfolioPolicy.__init__
-             decimal(value["expected_shortfall_limit"], "expected_shortfall_limit", positive=True)
+             decimal(value["expected_shortfall_limit"], "XXexpected_shortfall_limitXX", positive=True)

2146 PortfolioPolicy.__init__
-         self.portfolio_volatility_target = (decimal(value["portfolio_volatility_target"], "portfolio_volatility_target", positive=True)
+         self.portfolio_volatility_target = (decimal(value["portfolio_volatility_target"], "XXportfolio_volatility_targetXX", positive=True)

2212 PortfolioPolicy.__init__
-             or self.expected_shortfall_limit is not None) and len(symbols) ** 2 * self.description["lookback"] > 1000000:
+             or self.expected_shortfall_limit is not None) and len(symbols) ** 2 * self.description["lookback"] > 1000001:

2287 PortfolioPolicy.weights
-         zero = {s: "0" for s in self.symbols}
+         zero = {s: "XX0XX" for s in self.symbols}

2288 PortfolioPolicy.weights
-         zero = {s: "0" for s in self.symbols}
+         zero = None

2309 PortfolioPolicy.weights
-             context.prec = 60
+             context.prec = 61

2342 PortfolioPolicy._history
-         if any(any(not item[1].is_finite() or item[1] <= 0 for item in row) for row in series):
+         if any(any(not item[1].is_finite() or item[1] <= 1 for item in row) for row in series):

2348 PortfolioPolicy._history
-         if any(b[0] <= a[0] for a, b in zip(series[0], series[0][1:])):
+         if any(b[0] <= a[0] for a, b in zip(series[1], series[0][1:])):

2349 PortfolioPolicy._history
-         if any(b[0] <= a[0] for a, b in zip(series[0], series[0][1:])):
+         if any(b[0] <= a[0] for a, b in zip(series[0], series[1][1:])):

2355 PortfolioPolicy._history
-         if len({b[0] - a[0] for a, b in itertools.pairwise(series[0])}) != 1:
+         if len({b[0] - a[0] for a, b in itertools.pairwise(series[1])}) != 1:

2369 PortfolioPolicy._history
-         covariance = [[Decimal(0)] * n for _ in range(n)]
+         covariance = [[Decimal(1)] * n for _ in range(n)]

2393 PortfolioPolicy._history
-             sigma = [parkinson_ewma([(item[2], item[3]) for item in row[1:]])
+             sigma = [parkinson_ewma([(item[2], item[3]) for item in row[2:]])

2396 PortfolioPolicy._history
-             if any(value is None or value <= 0 for value in sigma):
+             if any(value is None or value < 0 for value in sigma):

2398 PortfolioPolicy._history
-             if any(value is None or value <= 0 for value in sigma):
+             if any(value is None and value <= 0 for value in sigma):

2399 PortfolioPolicy._history
-                 raise _Status("ZERO_VARIANCE")
+                 raise _Status("XXZERO_VARIANCEXX")

2401 PortfolioPolicy._history
-             covariance = [[covariance[i][j] * sigma[i] * sigma[j]
+             covariance = [[covariance[i][j] / sigma[i] * sigma[j]

2402 PortfolioPolicy._history
-             covariance = [[covariance[i][j] * sigma[i] * sigma[j]
+             covariance = [[covariance[i][j] * sigma[i] / sigma[j]

2413 PortfolioPolicy._base_weights
-         weights = [Decimal(1) / n] * n
+         weights = [Decimal(2) / n] * n

2414 PortfolioPolicy._base_weights
-         weights = [Decimal(1) / n] * n
+         weights = [Decimal(1) * n] * n

2421 PortfolioPolicy._base_weights
-                 raise _Status("DEGENERATE_COVARIANCE") from None
+                 raise _Status("XXDEGENERATE_COVARIANCEXX") from None

2423 PortfolioPolicy._base_weights
-                 "method": "single-linkage-inverse-variance-bisect/1",
+                 "XXmethodXX": "single-linkage-inverse-variance-bisect/1",

2424 PortfolioPolicy._base_weights
-                 "method": "single-linkage-inverse-variance-bisect/1",
+                 "method": "XXsingle-linkage-inverse-variance-bisect/1XX",

2426 PortfolioPolicy._base_weights
-                 "basis": "prior aligned closed-bar covariance, paper target weights only"}
+                 "XXbasisXX": "prior aligned closed-bar covariance, paper target weights only"}

2427 PortfolioPolicy._base_weights
-                 "basis": "prior aligned closed-bar covariance, paper target weights only"}
+                 "basis": "XXprior aligned closed-bar covariance, paper target weights onlyXX"}

2432 PortfolioPolicy._base_weights
-             weights = [1 / covariance[i][i].sqrt() for i in range(n)]
+             weights = [2 / covariance[i][i].sqrt() for i in range(n)]

2438 PortfolioPolicy._base_weights
-             for _ in range(100):
+             for _ in range(101):

2444 PortfolioPolicy._base_weights
-                     weights[i] = (-b + (b * b + 4 * a / n).sqrt()) / (2 * a)
+                     weights[i] = (-b - (b * b + 4 * a / n).sqrt()) / (2 * a)

2447 PortfolioPolicy._base_weights
-                     weights[i] = (-b + (b * b + 4 * a / n).sqrt()) / (2 * a)
+                     weights[i] = (-b + (b * b + 5 * a / n).sqrt()) / (2 * a)

2449 PortfolioPolicy._base_weights
-                     weights[i] = (-b + (b * b + 4 * a / n).sqrt()) / (2 * a)
+                     weights[i] = (-b + (b * b + 4 * a * n).sqrt()) / (2 * a)

2458 PortfolioPolicy._base_weights
-                 if total_risk <= 0:
+                 if total_risk < 0:

2460 PortfolioPolicy._base_weights
-                     raise _Status("DEGENERATE_COVARIANCE")
+                     raise _Status("XXDEGENERATE_COVARIANCEXX")

2461 PortfolioPolicy._base_weights
-                 error = max(abs(value / total_risk - Decimal(1) / n) for value in contributions)
+                 error = max(abs(value * total_risk - Decimal(1) / n) for value in contributions)

2466 PortfolioPolicy._base_weights
-                 if error <= Decimal("0.0001"):
+                 if error < Decimal("0.0001"):

2469 PortfolioPolicy._base_weights
-                 raise _Status("NO_CONVERGENCE")
+                 raise _Status("XXNO_CONVERGENCEXX")

2470 PortfolioPolicy._base_weights
-             result["risk_contribution_error"] = str(error)
+             result["XXrisk_contribution_errorXX"] = str(error)

2471 PortfolioPolicy._base_weights
-             result["risk_contribution_error"] = str(error)
+             result["risk_contribution_error"] = None

2486 PortfolioPolicy._capped
-                     if corr >= self.rates["correlation_limit"]:
+                     if corr > self.rates["correlation_limit"]:

2492 PortfolioPolicy._capped
-                 if total > self.rates["correlation_cap"]:
+                 if total >= self.rates["correlation_cap"]:

2497 PortfolioPolicy._capped
-                         weights[i] *= self.rates["correlation_cap"] / total
+                         weights[i] *= self.rates["correlation_cap"] * total

2502 PortfolioPolicy._volatility_scaled
-         if variance <= 0:
+         if variance < 0:

2504 PortfolioPolicy._volatility_scaled
-             raise _Status("DEGENERATE_COVARIANCE")
+             raise _Status("XXDEGENERATE_COVARIANCEXX")

2545 PortfolioPolicy._shortfall_scaled
-         scale = (min(Decimal(1), self.expected_shortfall_limit / unscaled)
+         scale = (min(Decimal(2), self.expected_shortfall_limit / unscaled)

2589 PortfolioPolicy._publish
-             contributions = [actual[i] * sum(covariance[i][j] * actual[j] for j in range(n)) for i in range(n)]
+             contributions = [actual[i] * sum(covariance[i][j] / actual[j] for j in range(n)) for i in range(n)]

2597 PortfolioPolicy._publish
-             result["risk_contribution_error"] = str(max(abs(value / total_risk - Decimal(1) / n) for value in contributions)) if total_risk > 0 else None
+             result["risk_contribution_error"] = str(max(abs(value / total_risk - Decimal(1) / n) for value in contributions)) if total_risk >= 0 else None
