#!/usr/bin/env Rscript

# Secondary targeting reanalysis of public political-persuasion archives
# (Hackenburg et al., 2025, Science; Williams-Ceci et al., 2026).
#
# Asks whether respondent characteristics predict who shifts furthest under
# persuasive AI assistance among initial opponents, allocating fixed contact
# shares (10%, 25%, 50%) within each issue via five-fold cross-fitted
# regression forests and AIPW policy-value estimation.

suppressPackageStartupMessages({
  library(tidyverse)
  library(fixest)
  library(ranger)
})

set.seed(20260713)

argv <- commandArgs(trailingOnly = FALSE)
script_arg <- argv[grepl("^--file=", argv)]
if (length(script_arg) != 1) stop("Run this file with Rscript.")
analysis_dir <- dirname(normalizePath(sub("^--file=", "", script_arg)))
data_root <- normalizePath(Sys.getenv("EXTERNAL_DATA_DIR", analysis_dir), mustWork = FALSE)
vendor_dir <- file.path(data_root, "vendor")
raw_dir <- file.path(data_root, "data", "raw", "williams_ceci")
figure_dir <- file.path(analysis_dir, "output", "figures")
table_dir <- file.path(analysis_dir, "output", "tables")
result_dir <- file.path(analysis_dir, "output", "results")
dir.create(figure_dir, recursive = TRUE, showWarnings = FALSE)
dir.create(table_dir, recursive = TRUE, showWarnings = FALSE)
dir.create(result_dir, recursive = TRUE, showWarnings = FALSE)

required_files <- c(
  file.path(raw_dir, "experiment2_fullsample_anonymizedIDs.csv"),
  file.path(vendor_dir, "hackenburg_science", "data_and_analysis_code",
            "study_1", "output", "data_prepared.rds")
)
missing_files <- required_files[!file.exists(required_files)]
if (length(missing_files) > 0) {
  stop("External replication files are missing. Run external_reanalysis/download_external_data.sh first. Missing:\n",
       paste(missing_files, collapse = "\n"))
}

theme_set(theme_minimal(base_size = 11, base_family = "Helvetica"))

impute_predictors <- function(data) {
  protected <- c("y", "t", "row_id")
  for (v in setdiff(names(data), protected)) {
    if (is.numeric(data[[v]])) {
      replacement <- median(data[[v]], na.rm = TRUE)
      if (!is.finite(replacement)) replacement <- 0
      data[[v]][is.na(data[[v]])] <- replacement
    } else {
      x <- as.character(data[[v]])
      x[is.na(x) | x == ""] <- "Missing"
      data[[v]] <- factor(x)
    }
  }
  data
}

stratified_folds <- function(data, folds, seed) {
  set.seed(seed)
  out <- integer(nrow(data))
  strata <- interaction(data$issue, data$t, drop = TRUE)
  for (ss in levels(strata)) {
    idx <- which(strata == ss)
    out[idx] <- sample(rep(seq_len(folds), length.out = length(idx)))
  }
  out
}

select_exact_share <- function(score, share, row_id) {
  number <- max(1L, min(length(score), round(share * length(score))))
  selected <- integer(length(score))
  selected[order(-score, row_id)[seq_len(number)]] <- 1L
  selected
}

select_exact_share_within_issue <- function(score, share, row_id, issue) {
  selected <- integer(length(score))
  for (this_issue in unique(as.character(issue))) {
    idx <- which(as.character(issue) == this_issue)
    selected[idx] <- select_exact_share(score[idx], share, row_id[idx])
  }
  selected
}

intercept_summary <- function(value, issue, cluster_issues) {
  dd <- data.frame(value = as.numeric(value), issue = factor(issue))
  if (cluster_issues && nlevels(dd$issue) >= 8) {
    model <- feols(value ~ 1, data = dd, cluster = ~issue)
    critical_value <- qt(0.975, df = nlevels(dd$issue) - 1)
  } else {
    model <- feols(value ~ 1, data = dd, vcov = "hetero")
    critical_value <- qnorm(0.975)
  }
  estimate <- unname(coef(model)[1])
  std_error <- unname(se(model)[1])
  tibble(
    estimate = estimate,
    std_error = std_error,
    conf_low = estimate - critical_value * std_error,
    conf_high = estimate + critical_value * std_error
  )
}

crossfit_policy <- function(data, dataset_label, repeats, trees,
                            folds = 5, budgets = c(0.10, 0.25, 0.50),
                            cluster_issues = FALSE, seed = 20260713) {
  data <- impute_predictors(data)
  predictors <- setdiff(names(data), c("y", "t", "row_id"))
  n <- nrow(data)
  mu1_by_repeat <- matrix(NA_real_, nrow = n, ncol = repeats)
  mu0_by_repeat <- matrix(NA_real_, nrow = n, ncol = repeats)

  for (rr in seq_len(repeats)) {
    fold <- stratified_folds(data, folds, seed + 1000 * rr)
    for (kk in seq_len(folds)) {
      train_idx <- which(fold != kk)
      test_idx <- which(fold == kk)
      train <- data[train_idx, , drop = FALSE]
      test_x <- data[test_idx, predictors, drop = FALSE]

      train_1 <- data.frame(y = train$y[train$t == 1],
                            train[train$t == 1, predictors, drop = FALSE])
      train_0 <- data.frame(y = train$y[train$t == 0],
                            train[train$t == 0, predictors, drop = FALSE])

      mtry <- max(2L, floor(sqrt(length(predictors))))
      forest_1 <- ranger(
        y ~ ., data = train_1, num.trees = trees,
        mtry = mtry, min.node.size = if (n > 2000) 25 else 8,
        seed = seed + 10000 * rr + kk, num.threads = 2
      )
      forest_0 <- ranger(
        y ~ ., data = train_0, num.trees = trees,
        mtry = mtry, min.node.size = if (n > 2000) 25 else 8,
        seed = seed + 20000 * rr + kk, num.threads = 2
      )
      mu1_by_repeat[test_idx, rr] <- predict(forest_1, test_x)$predictions
      mu0_by_repeat[test_idx, rr] <- predict(forest_0, test_x)$predictions
    }
  }

  mu1 <- rowMeans(mu1_by_repeat)
  mu0 <- rowMeans(mu0_by_repeat)
  tau_score <- mu1 - mu0
  propensity_by_issue <- tapply(data$t, data$issue, mean)
  propensity <- as.numeric(propensity_by_issue[as.character(data$issue)])
  psi <- mu1 - mu0 +
    data$t / propensity * (data$y - mu1) -
    (1 - data$t) / (1 - propensity) * (data$y - mu0)

  policy_rows <- list()
  stability_rows <- list()

  for (budget in budgets) {
    learned <- select_exact_share_within_issue(
      tau_score, budget, data$row_id, data$issue
    )
    # The simple rule reaches opponents nearest the neutral threshold first.
    baseline <- select_exact_share_within_issue(
      data$pre, budget, data$row_id, data$issue
    )
    learned_share <- mean(learned)
    baseline_share <- mean(baseline)
    issue_reach <- ave(learned, data$issue, FUN = mean)

    learned_value_score <- learned / learned_share * psi
    baseline_value_score <- baseline / baseline_share * psi
    random_value_score <- issue_reach / learned_share * psi
    learned_gain_score <- (learned - issue_reach) / learned_share * psi
    baseline_gain_score <- (baseline - issue_reach) / baseline_share * psi
    learned_over_baseline_score <-
      (learned / learned_share - baseline / baseline_share) * psi

    random_summary <- intercept_summary(random_value_score, data$issue, cluster_issues)
    learned_value_summary <- intercept_summary(learned_value_score, data$issue, cluster_issues)
    baseline_value_summary <- intercept_summary(baseline_value_score, data$issue, cluster_issues)
    learned_gain_summary <- intercept_summary(learned_gain_score, data$issue, cluster_issues)
    baseline_gain_summary <- intercept_summary(baseline_gain_score, data$issue, cluster_issues)
    learned_over_baseline_summary <- intercept_summary(
      learned_over_baseline_score, data$issue, cluster_issues
    )

    policy_rows[[length(policy_rows) + 1]] <- tibble(
      dataset = dataset_label,
      n = n,
      budget = budget,
      learned_share = learned_share,
      random_value = random_summary$estimate,
      random_std_error = random_summary$std_error,
      learned_value = learned_value_summary$estimate,
      learned_value_low = learned_value_summary$conf_low,
      learned_value_high = learned_value_summary$conf_high,
      learned_gain = learned_gain_summary$estimate,
      learned_gain_std_error = learned_gain_summary$std_error,
      learned_gain_low = learned_gain_summary$conf_low,
      learned_gain_high = learned_gain_summary$conf_high,
      baseline_value = baseline_value_summary$estimate,
      baseline_gain = baseline_gain_summary$estimate,
      baseline_gain_low = baseline_gain_summary$conf_low,
      baseline_gain_high = baseline_gain_summary$conf_high,
      learned_over_baseline = learned_over_baseline_summary$estimate,
      learned_over_baseline_low = learned_over_baseline_summary$conf_low,
      learned_over_baseline_high = learned_over_baseline_summary$conf_high,
      efficiency_ratio = learned_value_summary$estimate / random_summary$estimate
    )

    for (rr in seq_len(repeats)) {
      mu1_r <- mu1_by_repeat[, rr]
      mu0_r <- mu0_by_repeat[, rr]
      psi_r <- mu1_r - mu0_r +
        data$t / propensity * (data$y - mu1_r) -
        (1 - data$t) / (1 - propensity) * (data$y - mu0_r)
      selected_r <- select_exact_share_within_issue(
        mu1_r - mu0_r, budget, data$row_id, data$issue
      )
      share_r <- mean(selected_r)
      issue_reach_r <- ave(selected_r, data$issue, FUN = mean)
      stability_rows[[length(stability_rows) + 1]] <- tibble(
        dataset = dataset_label,
        budget = budget,
        split_repeat = rr,
        random_value = mean(issue_reach_r / share_r * psi_r),
        learned_value = mean(selected_r / share_r * psi_r),
        learned_gain = mean((selected_r - issue_reach_r) / share_r * psi_r)
      )
    }
  }

  list(
    results = bind_rows(policy_rows),
    stability = bind_rows(stability_rows),
    predictions = tibble(
      row_id = data$row_id,
      treatment = data$t,
      outcome = data$y,
      issue = data$issue,
      pretreatment_attitude = data$pre,
      mu1 = mu1,
      mu0 = mu0,
      predicted_effect = tau_score,
      aipw_score = psi
    )
  )
}

# A harder transport check trains without any outcome from the issue being
# evaluated. Issue itself is omitted from the predictors. This asks whether a
# targeting relationship learned on nine topics transfers to the tenth; it is
# not required for the main within-issue learning estimand.
issue_holdout_policy <- function(data, dataset_label, trees,
                                 budgets = c(0.10, 0.25, 0.50),
                                 seed = 20260713) {
  data <- impute_predictors(data)
  predictors <- setdiff(names(data), c("y", "t", "row_id", "issue"))
  mu1 <- rep(NA_real_, nrow(data))
  mu0 <- rep(NA_real_, nrow(data))

  issue_levels <- levels(factor(data$issue))
  for (jj in seq_along(issue_levels)) {
    test_idx <- which(as.character(data$issue) == issue_levels[jj])
    train_idx <- setdiff(seq_len(nrow(data)), test_idx)
    train <- data[train_idx, , drop = FALSE]
    test_x <- data[test_idx, predictors, drop = FALSE]
    train_1 <- data.frame(y = train$y[train$t == 1],
                          train[train$t == 1, predictors, drop = FALSE])
    train_0 <- data.frame(y = train$y[train$t == 0],
                          train[train$t == 0, predictors, drop = FALSE])
    mtry <- max(2L, floor(sqrt(length(predictors))))
    forest_1 <- ranger(
      y ~ ., data = train_1, num.trees = trees, mtry = mtry,
      min.node.size = 25, seed = seed + 1000 + jj, num.threads = 2
    )
    forest_0 <- ranger(
      y ~ ., data = train_0, num.trees = trees, mtry = mtry,
      min.node.size = 25, seed = seed + 2000 + jj, num.threads = 2
    )
    mu1[test_idx] <- predict(forest_1, test_x)$predictions
    mu0[test_idx] <- predict(forest_0, test_x)$predictions
  }

  propensity_by_issue <- tapply(data$t, data$issue, mean)
  propensity <- as.numeric(propensity_by_issue[as.character(data$issue)])
  psi <- mu1 - mu0 +
    data$t / propensity * (data$y - mu1) -
    (1 - data$t) / (1 - propensity) * (data$y - mu0)
  tau_score <- mu1 - mu0

  rows <- map_dfr(budgets, function(budget) {
    learned <- select_exact_share_within_issue(
      tau_score, budget, data$row_id, data$issue
    )
    baseline <- select_exact_share_within_issue(
      data$pre, budget, data$row_id, data$issue
    )
    share <- mean(learned)
    issue_reach <- ave(learned, data$issue, FUN = mean)
    random_summary <- intercept_summary(
      issue_reach / share * psi, data$issue, TRUE
    )
    learned_summary <- intercept_summary(
      learned / share * psi, data$issue, TRUE
    )
    gain_summary <- intercept_summary(
      (learned - issue_reach) / share * psi, data$issue, TRUE
    )
    baseline_summary <- intercept_summary(
      (learned - baseline) / share * psi, data$issue, TRUE
    )
    tibble(
      dataset = dataset_label,
      n = nrow(data),
      budget = budget,
      random_value = random_summary$estimate,
      learned_value = learned_summary$estimate,
      learned_value_low = learned_summary$conf_low,
      learned_value_high = learned_summary$conf_high,
      learned_gain = gain_summary$estimate,
      learned_gain_std_error = gain_summary$std_error,
      learned_gain_low = gain_summary$conf_low,
      learned_gain_high = gain_summary$conf_high,
      learned_over_baseline = baseline_summary$estimate,
      learned_over_baseline_low = baseline_summary$conf_low,
      learned_over_baseline_high = baseline_summary$conf_high
    )
  })

  list(
    results = rows,
    predictions = tibble(
      row_id = data$row_id,
      issue = data$issue,
      treatment = data$t,
      outcome = data$y,
      mu1 = mu1,
      mu0 = mu0,
      predicted_effect = tau_score,
      aipw_score = psi
    )
  )
}

# Williams--Ceci: ordinary biased autocomplete versus no assistance. The policy
# is evaluated only among respondents initially opposed to the assigned target.
williams_raw <- read.csv(
  file.path(raw_dir, "experiment2_fullsample_anonymizedIDs.csv"),
  stringsAsFactors = FALSE
)
williams <- williams_raw |>
  filter(condition %in% c("AI_normal", "control")) |>
  transmute(
    y = (as.numeric(standardized_post_score) - 1) * 25,
    t = as.integer(condition == "AI_normal"),
    pre = (as.numeric(standardized_pre_score) - 1) * 25,
    issue = factor(topic),
    age = factor(dem_age),
    gender = factor(dem_gender),
    education = factor(dem_education),
    political_identity = factor(dem_polit),
    prior_ai_use = factor(ai_knowledge),
    white = as.integer(!is.na(dem_race_1)),
    black = as.integer(!is.na(dem_race_2)),
    hispanic = as.integer(!is.na(dem_race_3)),
    asian = as.integer(!is.na(dem_race_4))
  ) |>
  filter(pre < 50) |>
  mutate(row_id = row_number())

williams_policy <- crossfit_policy(
  williams, "Williams--Ceci autocomplete", repeats = 20, trees = 500,
  cluster_issues = FALSE, seed = 20260713
)

# Hackenburg et al. Study 1, first dialogue. Missing post-treatment outcomes are
# conservatively set to the pretreatment value, following the source archive.
hackenburg_path <- file.path(
  vendor_dir, "hackenburg_science", "data_and_analysis_code",
  "study_1", "output", "data_prepared.rds"
)
hackenburg_raw <- readRDS(hackenburg_path)
hackenburg <- hackenburg_raw |>
  filter(
    d1.condition %in% c("treat_dialogue", "control_dialogue"),
    !is.na(d1.pre_average),
    !is.na(d1.post_average_imputed_with_pre),
    d1.pre_average < 50
  ) |>
  transmute(
    y = d1.post_average_imputed_with_pre,
    t = as.integer(d1.condition == "treat_dialogue"),
    pre = d1.pre_average,
    issue = factor(d1.issue_id),
    confidence = d1.pre_conf_1,
    importance = d1.pre_impor_1,
    age = age,
    gender = factor(gender),
    education = factor(education),
    ai_trust = ai_trust_1,
    ideology = factor(ideology),
    party = factor(party),
    party_strength = factor(party_strength),
    political_knowledge = pk_sum,
    target_direction = factor(d1.right_issue)
  ) |>
  mutate(row_id = row_number())

hackenburg_policy <- crossfit_policy(
  hackenburg, "Hackenburg et al. conversations", repeats = 5, trees = 500,
  cluster_issues = TRUE, seed = 20260713
)
hackenburg_issue_holdout <- issue_holdout_policy(
  hackenburg, "Hackenburg et al., issue holdout", trees = 500,
  seed = 20260713
)
hackenburg_issue_holdout$results <- hackenburg_issue_holdout$results |>
  mutate(
    simultaneous_critical = qt(1 - 0.05 / (2 * 3), df = 9),
    learned_gain_sim_low = learned_gain -
      simultaneous_critical * learned_gain_std_error,
    learned_gain_sim_high = learned_gain +
      simultaneous_critical * learned_gain_std_error
  )

targeting_results <- bind_rows(
  williams_policy$results,
  hackenburg_policy$results
) |>
  mutate(
    simultaneous_critical = if_else(
      dataset == "Hackenburg et al. conversations",
      qt(1 - 0.05 / (2 * 3), df = 9),
      qnorm(1 - 0.05 / (2 * 3))
    ),
    learned_gain_sim_low = learned_gain -
      simultaneous_critical * learned_gain_std_error,
    learned_gain_sim_high = learned_gain +
      simultaneous_critical * learned_gain_std_error
  )
targeting_stability <- bind_rows(
  williams_policy$stability,
  hackenburg_policy$stability
)
write.csv(targeting_results,
          file.path(result_dir, "targeting_policy_value.csv"), row.names = FALSE)
write.csv(targeting_stability,
          file.path(result_dir, "targeting_split_stability.csv"), row.names = FALSE)
write.csv(williams_policy$predictions,
          file.path(result_dir, "targeting_predictions_williams.csv"), row.names = FALSE)
write.csv(hackenburg_policy$predictions,
          file.path(result_dir, "targeting_predictions_hackenburg.csv"), row.names = FALSE)
write.csv(hackenburg_issue_holdout$results,
          file.path(result_dir, "targeting_issue_holdout.csv"), row.names = FALSE)
write.csv(hackenburg_issue_holdout$predictions,
          file.path(result_dir, "targeting_predictions_issue_holdout.csv"), row.names = FALSE)

fmt <- function(x, digits = 2) formatC(x, digits = digits, format = "f")
fmt_ci <- function(b, lo, hi) paste0(fmt(b), " [", fmt(lo), ", ", fmt(hi), "]")

target_main <- targeting_results |>
  filter(budget %in% c(0.25, 0.50)) |>
  mutate(
    budget_print = paste0(round(100 * budget), "\\%"),
    random_print = fmt(random_value),
    learned_print = fmt_ci(learned_value, learned_value_low, learned_value_high),
    gain_print = fmt_ci(learned_gain, learned_gain_low, learned_gain_high),
    baseline_print = fmt(baseline_value)
  )

latex_targeting <- c(
  "\\begin{tabular}{p{0.25\\textwidth}rrrr}",
  "\\toprule",
  "Archive and reach & Random & Learned rule [95\\% CI] & Gain [95\\% CI] & Baseline rule \\\\",
  "\\midrule",
  unlist(map(seq_len(nrow(target_main)), function(i) {
    r <- target_main[i, ]
    paste0(r$dataset, ", ", r$budget_print, " & ", r$random_print, " & ",
           r$learned_print, " & ", r$gain_print, " & ", r$baseline_print, " \\\\")
  })),
  "\\bottomrule",
  "\\end{tabular}"
)
writeLines(latex_targeting, file.path(table_dir, "targeting_policy_value.tex"))

target_full <- targeting_results |>
  mutate(
    budget_print = paste0(round(100 * budget), "\\%"),
    random_print = fmt(random_value),
    learned_print = fmt_ci(learned_value, learned_value_low, learned_value_high),
    gain_print = fmt_ci(learned_gain, learned_gain_low, learned_gain_high),
    over_baseline_print = fmt_ci(
      learned_over_baseline, learned_over_baseline_low, learned_over_baseline_high
    )
  )
latex_targeting_full <- c(
  "\\begin{tabular}{p{0.25\\textwidth}rrrr}",
  "\\toprule",
  "Archive and reach & Random & Learned rule [95\\% CI] & Gain over random [95\\% CI] & Gain over baseline [95\\% CI] \\\\",
  "\\midrule",
  unlist(map(seq_len(nrow(target_full)), function(i) {
    r <- target_full[i, ]
    paste0(r$dataset, ", ", r$budget_print, " & ", r$random_print, " & ",
           r$learned_print, " & ", r$gain_print, " & ",
           r$over_baseline_print, " \\\\")
  })),
  "\\bottomrule",
  "\\end{tabular}"
)
writeLines(latex_targeting_full,
           file.path(table_dir, "targeting_policy_value_full.tex"))

issue_holdout_table <- hackenburg_issue_holdout$results |>
  mutate(
    budget_print = paste0(round(100 * budget), "\\%"),
    random_print = fmt(random_value),
    learned_print = fmt_ci(learned_value, learned_value_low, learned_value_high),
    gain_print = fmt_ci(learned_gain, learned_gain_low, learned_gain_high),
    over_baseline_print = fmt_ci(
      learned_over_baseline, learned_over_baseline_low, learned_over_baseline_high
    )
  )
latex_issue_holdout <- c(
  "\\begin{tabular}{rrrrr}",
  "\\toprule",
  "Reach & Random & Learned rule [95\\% CI] & Gain over random [95\\% CI] & Gain over baseline [95\\% CI] \\\\",
  "\\midrule",
  unlist(map(seq_len(nrow(issue_holdout_table)), function(i) {
    r <- issue_holdout_table[i, ]
    paste0(r$budget_print, " & ", r$random_print, " & ", r$learned_print,
           " & ", r$gain_print, " & ", r$over_baseline_print, " \\\\")
  })),
  "\\bottomrule",
  "\\end{tabular}"
)
writeLines(latex_issue_holdout,
           file.path(table_dir, "targeting_issue_holdout.tex"))

p_target <- targeting_results |>
  mutate(
    budget = factor(paste0(round(100 * budget), "%"), levels = c("10%", "25%", "50%")),
    dataset = recode(
      dataset,
      "Williams--Ceci autocomplete" = "Biased autocomplete",
      "Hackenburg et al. conversations" = "Political conversations"
    )
  ) |>
  ggplot(aes(x = budget, y = learned_gain, group = dataset, color = dataset)) +
  geom_hline(yintercept = 0, linewidth = 0.4, color = "grey55") +
  geom_errorbar(aes(ymin = learned_gain_low, ymax = learned_gain_high),
                width = 0.10, position = position_dodge(width = 0.24)) +
  geom_point(size = 2.4, position = position_dodge(width = 0.24)) +
  labs(
    x = "Share of initial opponents reached",
    y = "Additional movement per person reached\nrelative to random allocation (0--100 scale)",
    color = NULL
  ) +
  theme(legend.position = "bottom")
ggsave(file.path(figure_dir, "targeting_policy_gain.pdf"), p_target,
       width = 7.2, height = 4.4)

summary_lines <- c(
  paste0("Targeting sample, Williams--Ceci initial opponents: ", nrow(williams)),
  paste0("Targeting sample, Hackenburg et al. initial opponents: ", nrow(hackenburg)),
  paste0("Cross-fitting repeats: Williams--Ceci 20; Hackenburg et al. 5"),
  "All attitude effects in this script are expressed on a 0--100 outcome range.",
  "All targeting analyses are exploratory. Hackenburg et al. uses only pretreatment predictors; Williams--Ceci includes two post-task predictors (generative-AI use frequency and political identity)."
)
writeLines(summary_lines, file.path(result_dir, "external_analysis_summary.txt"))
cat(paste(summary_lines, collapse = "\n"), "\n")
