#!/usr/bin/env Rscript
# Rscript external_reanalysis/run_binary_targeting.R
# Reanalysis of the targeting section of run_external_analysis.R.
# Expects public external datasets downloaded via download_external_data.sh into this directory
# (or set EXTERNAL_DATA_DIR to a directory containing vendor/ and data/raw/williams_ceci/).
suppressPackageStartupMessages({
  library(dplyr)
  library(ranger)
  library(jsonlite)
})
script <- grep("^--file=", commandArgs(FALSE), value = TRUE)
stopifnot(length(script) == 1L)
out <- dirname(normalizePath(sub("^--file=", "", script)))
archive <- normalizePath(Sys.getenv("EXTERNAL_DATA_DIR", out), mustWork = FALSE)
hack_file <- file.path(archive, "vendor/hackenburg_science/data_and_analysis_code",
                       "study_1/output/data_prepared.rds")
wc_file <- file.path(archive, "data/raw/williams_ceci/experiment2_fullsample_anonymizedIDs.csv")
archived <- function(file) {
  p <- file.path(out, "output/results", file)
  if (!file.exists(p)) p <- file.path(archive, "output/results", file)
  p
}
required_raw <- c(hack_file, wc_file)
missing_raw <- required_raw[!file.exists(required_raw)]
if (length(missing_raw) > 0) {
  stop("Missing external datasets. Run external_reanalysis/download_external_data.sh first.\nMissing:\n",
       paste(missing_raw, collapse = "\n"))
}
required_baseline <- c(
  "targeting_policy_value.csv",
  "targeting_predictions_hackenburg.csv",
  "targeting_predictions_williams.csv",
  "targeting_issue_holdout.csv",
  "targeting_predictions_issue_holdout.csv"
)
missing_baseline <- required_baseline[!vapply(required_baseline, function(f) file.exists(archived(f)), logical(1))]
if (length(missing_baseline) > 0) {
  stop("Missing point-targeting baseline outputs. Run Rscript external_reanalysis/run_external_analysis.R first.\nMissing:\n",
       paste(missing_baseline, collapse = "\n"))
}
save_table <- function(x, file) write.csv(x, file.path(out, file), row.names = FALSE, na = "")
invisible(Sys.setlocale("LC_COLLATE", "C"))
seed <- 20260713L
budgets <- c(.25, .50)
# Each fit uses the original two threads. Parallelize independent fits, never trees
# within a fit beyond those two. Set TARGET_WORKERS=1 for serial operation.
workers <- as.integer(Sys.getenv("TARGET_WORKERS", if (.Platform$OS.type == "unix") "4" else "1"))
stopifnot(workers >= 1)
map_fits <- function(xs, fun) {
  z <- parallel::mclapply(xs, fun, mc.cores = workers, mc.set.seed = FALSE)
  if (any(vapply(z, inherits, logical(1), "try-error"))) stop("A forest fit failed.")
  z
}

# Pre-treatment design and endpoints. Do not pass outcomes or flags to predictors.
impute_x <- function(x) {
  for (v in names(x)) {
    a <- x[[v]]
    if (is.numeric(a)) {
      m <- median(a, na.rm = TRUE)
      a[is.na(a)] <- if (is.finite(m)) m else 0
    } else {
      a <- as.character(a)
      a[is.na(a) | a == ""] <- "Missing"
      a <- factor(a)
    }
    x[[v]] <- a
  }
  as.data.frame(x)
}
h <- readRDS(hack_file) |>
  filter(d1.condition %in% c("treat_dialogue", "control_dialogue"),
         !is.na(d1.pre_average), !is.na(d1.post_average_imputed_with_pre), d1.pre_average < 50)
missing_h <- is.na(h$d1.post_average)
stopifnot(nrow(h) == 10300L, n_distinct(h$ResponseId) == 10300L,
          n_distinct(h$d1.issue_id) == 10L, all(missing_h == (h$d1.post_missing == "post_missing")),
          sum(missing_h & h$d1.condition == "treat_dialogue") == 301L,
          sum(missing_h & h$d1.condition == "control_dialogue") == 48L,
          all(h$d1.post_average_imputed_with_pre == ifelse(missing_h, h$d1.pre_average, h$d1.post_average)),
          all(h$d1.pre_average == (h$d1.pre_1_1 + 100 - h$d1.pre_2_1 + h$d1.pre_3_1) / 3))
hack <- h |>
  transmute(post = d1.post_average_imputed_with_pre, t = as.integer(d1.condition == "treat_dialogue"),
            pre = d1.pre_average, issue = factor(d1.issue_id),
            confidence = d1.pre_conf_1, importance = d1.pre_impor_1, age,
            gender = factor(gender), education = factor(education), ai_trust = ai_trust_1,
            ideology = factor(ideology), party = factor(party), party_strength = factor(party_strength),
            political_knowledge = pk_sum, target_direction = factor(d1.right_issue),
            row_id = row_number())
stopifnot(all(tapply(hack$target_direction, hack$issue, n_distinct) == 1L))
wc <- read.csv(wc_file, stringsAsFactors = FALSE) |>
  filter(condition %in% c("AI_normal", "control")) |>
  transmute(post = (as.numeric(standardized_post_score) - 1) * 25, t = as.integer(condition == "AI_normal"),
            pre = (as.numeric(standardized_pre_score) - 1) * 25, issue = factor(topic),
            age = factor(dem_age), gender = factor(dem_gender), education = factor(dem_education),
            political_identity = factor(dem_polit), prior_ai_use = factor(ai_knowledge),
            white = as.integer(!is.na(dem_race_1)), black = as.integer(!is.na(dem_race_2)),
            hispanic = as.integer(!is.na(dem_race_3)), asian = as.integer(!is.na(dem_race_4))) |>
  filter(pre < 50) |> mutate(row_id = row_number())
stopifnot(nrow(wc) == 336L, n_distinct(wc$issue) == 4L, !anyNA(wc$post))

stratified_folds <- function(x, t, rr) {
  set.seed(seed + 1000L * rr)
  f <- integer(length(t))
  s <- interaction(x$issue, t, drop = TRUE)
  for (group in levels(s)) {
    idx <- which(s == group)
    f[idx] <- sample(rep(1:5, length.out = length(idx)))
  }
  f
}
prepare <- function(data, sample) {
  x <- impute_x(select(data, -post, -t, -row_id))
  t <- data$t
  repeats <- if (sample == "williams_ceci") 20L else 5L
  y <- data.frame(points = data$post, ge50 = as.integer(data$post >= 50),
                  gt50 = as.integer(data$post > 50))
  e <- ave(t, x$issue, FUN = mean)
  stopifnot(all(e > 0 & e < 1), !anyNA(x), !anyNA(y), all(y$gt50 <= y$ge50))
  folds <- lapply(seq_len(repeats), function(rr) stratified_folds(x, t, rr))
  list(x = x, y = y, t = t, id = data$row_id, sample = sample, e = e, folds = folds)
}
main <- prepare(hack, "imputed")
cc <- prepare(hack[!missing_h, ], "complete")
w <- prepare(wc, "williams_ceci")

# Two regression forests for each training outcome, including numeric 0/1 outcomes.
# Folds, seeds, predictor order and node sizes match the original pipeline.
fit_rule <- function(d, outcome, scope = "full", transport = FALSE) {
  x <- d$x
  if (scope != "full") {
    keep <- c("pre", "issue", "confidence", "importance")
    if (scope == "issue_direction") keep <- c(keep, "target_direction")
    x <- x[intersect(keep, names(x))]
  }
  if (transport) x$issue <- NULL
  y <- d$y[[outcome]]
  folds <- if (transport) list(as.integer(d$x$issue)) else d$folds
  mu1 <- mu0 <- matrix(NA_real_, nrow(x), length(folds))
  for (rr in seq_along(folds)) {
    fold <- folds[[rr]]
    for (k in seq_len(max(fold))) {
      test <- which(fold == k)
      fit_arm <- function(arm) {
        train <- which(fold != k & d$t == arm)
        s <- seed + (2L - arm) * (if (transport) 1000L else 10000L * rr) + k
        forest <- ranger(y ~ ., data = data.frame(y = y[train], x[train, , drop = FALSE]),
                         num.trees = 500, mtry = max(2L, floor(sqrt(ncol(x)))),
                         min.node.size = if (nrow(x) > 2000) 25 else 8,
                         seed = s, num.threads = 2)
        predict(forest, x[test, , drop = FALSE], num.threads = 2)$predictions
      }
      mu1[test, rr] <- fit_arm(1L)
      mu0[test, rr] <- fit_arm(0L)
    }
  }
  stopifnot(all(is.finite(mu1)), all(is.finite(mu0)))
  list(mu1 = mu1, mu0 = mu0)
}
specs <- data.frame(
  name = c("points_full", "ge50_full", "gt50_full", "ge50_issue", "gt50_issue",
           "ge50_issue_direction", "gt50_issue_direction"),
  outcome = c("points", rep(c("ge50", "gt50"), 3)),
  scope = c(rep("full", 3), rep("issue", 2), rep("issue_direction", 2)))
fit_set <- function(d, transport = FALSE, point_fit = NULL, parallelize = TRUE) {
  models <- specs
  if (transport || d$sample == "williams_ceci") models <- head(models, 5)
  if (!is.null(point_fit)) models <- models[-1, ]
  fit <- function(i) fit_rule(d, models$outcome[i], models$scope[i], transport)
  mapper <- if (parallelize) map_fits else lapply
  result <- setNames(mapper(seq_len(nrow(models)), fit), models$name)
  if (!is.null(point_fit)) result <- c(list(points_full = point_fit), result)
  result
}

# Use one common full-model AIPW score per evaluation outcome across all rankings.
# This gives paired contrasts, including when a point ranking is scored on crossing.
scores <- function(d, fits, split = NULL) {
  collapse <- function(m) if (is.null(split)) rowMeans(m) else m[, split]
  ranks <- list(nearest = d$x$pre, most_opposed = -d$x$pre)
  psi <- list()
  for (name in names(fits)) {
    fit <- fits[[name]]
    m1 <- collapse(fit$mu1)
    m0 <- collapse(fit$mu0)
    ranks[[name]] <- m1 - m0
    if (endsWith(name, "_full")) {
      endpoint <- sub("_full$", "", name)
      y <- d$y[[endpoint]]
      scale <- if (endpoint == "points") 1 else 100
      psi[[endpoint]] <- scale * (m1 - m0 + d$t / d$e * (y - m1) -
                                   (1 - d$t) / (1 - d$e) * (y - m0))
    }
  }
  list(rank = ranks, psi = psi)
}
select_rule <- function(score, id, groups, reach) {
  chosen <- integer(length(id))
  for (idx in groups) {
    k <- max(1L, min(length(idx), round(reach * length(idx))))
    chosen[idx[order(-score[idx], id[idx])[seq_len(k)]]] <- 1L
  }
  chosen
}
weights <- function(d, score, reach) {
  groups <- split(seq_along(d$id), d$x$issue)
  pick <- vapply(score$rank, select_rule, integer(length(d$id)), d$id, groups, reach)
  quota <- ave(pick[, 1], d$x$issue, FUN = mean)
  sizes <- rowsum(pick, d$x$issue)
  stopifnot(all(sizes == sizes[, 1]), all(sizes[, 1] == round(lengths(groups) * reach)))
  cbind(random = quota, pick)
}
# Intercept-only fixest CR1 covariance with a G-1 t critical value. For the
# four-topic Williams-Ceci check use HC1 and a normal critical value, as archived.
inference <- function(z, issue, cluster) {
  n <- nrow(z)
  b <- colMeans(z)
  residual <- sweep(z, 2, b, "-")
  totals <- if (cluster) rowsum(residual, issue) else residual
  g <- nrow(totals)
  se <- sqrt(g / (g - 1) * colSums(totals^2)) / n
  crit <- if (cluster) qt(.975, g - 1) else qnorm(.975)
  data.frame(estimate = unname(b), se = unname(se), low = unname(b - crit * se),
             high = unname(b + crit * se))
}

# Gate the extension on exact replication of the continuous result, including
# original prediction columns and confidence limits where supplied by the archive.
message("Fitting original point model and verifying the archive")
base_fit <- fit_rule(main, "points")
verify <- function(d, fit, file, reference) {
  s <- scores(d, list(points_full = fit))
  if (file.exists(archived(file))) {
    p <- read.csv(archived(file))
    stopifnot(all(d$id == p$row_id), all(as.character(d$x$issue) == p$issue),
              all(d$t == p$treatment), max(abs(d$y$points - p$outcome)) < 1e-10,
              max(abs(rowMeans(fit$mu1) - p$mu1), abs(rowMeans(fit$mu0) - p$mu0),
                  abs(s$psi$points - p$aipw_score)) < 1e-9)
  }
  bind_rows(lapply(budgets, function(reach) {
    a <- weights(d, s, reach)
    v <- a / mean(a[, "random"]) * s$psi$points
    z <- cbind(v[, "random"], v[, "points_full"], v[, "points_full"] - v[, "random"],
               v[, "points_full"] - v[, "nearest"])
    stat <- inference(z, d$x$issue, d$sample != "williams_ceci")
    observed <- c(random_value = stat$estimate[1], learned_value = stat$estimate[2],
                  learned_gain = stat$estimate[3], learned_gain_low = stat$low[3],
                  learned_gain_high = stat$high[3], learned_over_baseline = stat$estimate[4])
    ref <- reference[reference$budget == reach, names(observed)]
    err <- max(abs(observed - as.numeric(ref)))
    if (err > 1e-9) stop("Archived points differ by ", err, ". Check R and ranger versions.")
    data.frame(sample = d$sample, reach, as.list(observed), max_abs_error = err)
  }))
}
reference <- read.csv(archived("targeting_policy_value.csv"))
verified <- verify(main, base_fit, "targeting_predictions_hackenburg.csv", subset(reference, n == 10300))
headline <- unlist(verified[1, c("random_value", "learned_value", "learned_gain")])
stopifnot(all(round(headline, 2) == c(11.57, 17.23, 5.65)))
print(verified, digits = 12)

# Paired scores on the same observations and nuisance predictions, at equal cost.
# Also compare the two heuristics directly on every endpoint.
pairs_for <- function(endpoint, rules) {
  focal <- paste0(endpoint, "_full")
  vs <- intersect(c("random", "nearest", "most_opposed", paste0(endpoint, "_issue"),
                    paste0(endpoint, "_issue_direction"), "points_full"), rules)
  bind_rows(data.frame(rule = focal, comparator = setdiff(vs, focal)),
            data.frame(rule = setdiff(rules, "random"), comparator = "random"),
            data.frame(rule = "nearest", comparator = "most_opposed")) |> distinct()
}
evaluate <- function(d, fits, design = "within", split_id = NULL, only_diffs = FALSE) {
  score <- scores(d, fits, split_id)
  cluster <- d$sample != "williams_ceci"
  issue <- d$x$issue
  vals <- diffs <- by_issue <- list()
  for (reach in budgets) {
    a <- weights(d, score, reach)
    k <- sum(a[, "nearest"])
    share <- k / length(issue)
    for (endpoint in names(score$psi)) {
      j <- length(diffs) + 1
      meta <- data.frame(sample = d$sample, design, n = length(issue), reach, contacts = k,
                         endpoint, unit = if (endpoint == "points") "points" else "pp")
      v <- a / share * score$psi[[endpoint]]
      pairs <- pairs_for(endpoint, colnames(v))
      delta <- v[, pairs$rule, drop = FALSE] - v[, pairs$comparator, drop = FALSE]
      diffs[[j]] <- cbind(meta, pairs, inference(delta, issue, cluster))
      if (only_diffs) next
      policy <- data.frame(rule = colnames(v), inference(v, issue, cluster))
      r <- policy$estimate[1]
      # A nonpositive yield does not define a positive contact requirement.
      policy$savings_pct <- ifelse(r > 0 & policy$estimate > 0, 100 * (1 - r / policy$estimate), NA_real_)
      vals[[j]] <- cbind(meta, policy)
      total <- rowsum(a * score$psi[[endpoint]], issue)
      contacts <- rowsum(a[, "nearest", drop = FALSE], issue)[, 1]
      value <- total / contacts
      by_issue[[j]] <- data.frame(sample = d$sample, design, reach, endpoint, unit = meta$unit,
                                  issue = rownames(value), n = as.integer(table(issue)), contacts,
                                  value, nearest_minus_most = value[, "nearest"] - value[, "most_opposed"],
                                  row.names = NULL)
    }
  }
  list(values = bind_rows(vals), contrasts = bind_rows(diffs), issues = bind_rows(by_issue))
}
run_design <- function(d, transport = FALSE, base = NULL) {
  design <- if (transport) "transport" else "within"
  message("Running ", d$sample, " / ", design)
  fits <- fit_set(d, transport, base)
  result <- evaluate(d, fits, design)
  if (!transport) {
    result$splits <- bind_rows(lapply(seq_along(d$folds), function(i) {
      z <- evaluate(d, fits, design, i, TRUE)$contrasts
      mutate(z, split_id = i)
    }))
  }
  if (d$sample == "williams_ceci") {
    result$verified <- verify(d, fits$points_full, "targeting_predictions_williams.csv",
                              subset(reference, n == 336))
  } else if (d$sample == "imputed" && transport) {
    result$verified <- verify(d, fits$points_full, "targeting_predictions_issue_holdout.csv",
                              read.csv(archived("targeting_issue_holdout.csv")))
  } else if (d$sample == "imputed") result$verified <- verified
  if (!is.null(result$verified)) result$verified$design <- design
  result
}
runs <- list(run_design(main, base = base_fit), run_design(main, TRUE),
             run_design(cc), run_design(cc, TRUE), run_design(w))
collect_run <- function(name) bind_rows(lapply(runs, "[[", name))
values <- collect_run("values")
contrasts <- collect_run("contrasts")
issues <- collect_run("issues")
checks <- collect_run("verified")
splits <- collect_run("splits")
save_table(checks, "replication.csv")
save_table(values, "policy_values.csv")
save_table(issues, "issue_values.csv")
save_table(splits, "split_contrasts.csv")
save_table(contrasts, "contrasts.csv")

# Delete-one-issue jackknife for main within-issue values and paired contrasts.
# Unlike transport, all evaluation and training take place on the nine remaining
# issues. Keep their original folds fixed. Refit all forests and reselect at both
# quotas, including the point and both versions of the small binary model.
delete_one <- function(omitted) {
  message("Refitting without ", omitted)
  keep <- main$x$issue != omitted
  d <- prepare(hack[keep, ], "imputed")
  d$folds <- lapply(main$folds, function(f) f[keep])
  est <- evaluate(d, fit_set(d, parallelize = FALSE), only_diffs = TRUE)$contrasts
  select(est, reach, endpoint, rule, comparator, estimate) |> mutate(omitted = omitted)
}
deletions <- bind_rows(map_fits(levels(main$x$issue), delete_one))
save_table(deletions, "delete_issue_contrasts.csv")
keys <- c("reach", "endpoint", "rule", "comparator")
jack <- deletions |>
  group_by(across(all_of(keys))) |>
  summarise(g = n(), jk_se = sqrt((g - 1) / g * sum((estimate - mean(estimate))^2)),
            .groups = "drop") |>
  mutate(sample = "imputed", design = "within")
stopifnot(all(jack$g == 10L))
contrasts <- contrasts |>
  left_join(jack, by = c("sample", "design", keys)) |>
  mutate(jk_low = estimate - qt(.975, 9) * jk_se, jk_high = estimate + qt(.975, 9) * jk_se) |>
  select(-g)
stopifnot(sum(!is.na(contrasts$jk_se)) == nrow(jack), all(is.finite(contrasts$estimate)))
save_table(contrasts, "contrasts.csv")

# Test the direction of both heuristic comparisons jointly in each issue.
heuristics <- issues |>
  filter(sample == "imputed", design == "within") |>
  select(reach, issue, n, contacts, endpoint, nearest_minus_most)
by_endpoint <- function(y) {
  z <- subset(heuristics, endpoint == y, select = -endpoint)
  names(z)[names(z) == "nearest_minus_most"] <- y
  z
}
reversals <- Reduce(function(a, b) merge(a, b, by = c("reach", "issue", "n", "contacts")),
                    lapply(names(main$y), by_endpoint)) |>
  mutate(reversal_ge50 = points < 0 & ge50 > 0, reversal_gt50 = points < 0 & gt50 > 0)
stopifnot(nrow(reversals) == 20L)
save_table(reversals, "heuristic_reversals.csv")
arm_counts <- function(d) {
  data.frame(sample = d$sample, arm = ifelse(d$t == 1, "treated", "control"),
             at50 = d$y$points == 50, ge50 = d$y$ge50, gt50 = d$y$gt50) |>
    group_by(sample, arm) |>
    summarise(n = n(), at50 = sum(at50), ge50 = sum(ge50), gt50 = sum(gt50), .groups = "drop")
}
counts <- bind_rows(lapply(list(main, cc, w), arm_counts))
payload <- list(
  seed = seed, trees = 500, folds = 5, repeats = list(hackenburg = 5, williams_ceci = 20),
  R = R.version.string, packages = lapply(setNames(c("dplyr", "ranger", "jsonlite"),
    c("dplyr", "ranger", "jsonlite")), function(p) as.character(packageVersion(p))),
  input_md5 = as.list(setNames(unname(tools::md5sum(c(hack_file, wc_file))), c("hackenburg", "williams_ceci"))),
  counts = counts, missing_post = list(treated = 301, control = 48),
  full_predictors = names(main$x), issue_predictors = c("pre", "issue", "confidence", "importance"),
  unit = "Treatment minus control per contact. Binary outcomes in percentage points.",
  savings = "100 * (1 - random / targeted) when both effects are positive.",
  intervals = list(hackenburg = "Issue-clustered CR1 t(9), pointwise 95%",
                   williams_ceci = "HC1 normal, pointwise 95%",
                   jackknife = "Delete one issue, refitting rankings, t(9), main sample only"),
  replication = checks, heuristic_differences = reversals,
  policy_values = values, paired_contrasts = contrasts)
write_json(payload, file.path(out, "summary.json"), pretty = TRUE, auto_unbox = TRUE, digits = 15, na = "null")
message("All analyses completed.")
