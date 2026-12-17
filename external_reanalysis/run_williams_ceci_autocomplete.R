#!/usr/bin/env Rscript
# Reproduces the Williams-Ceci et al. (2026) Experiment 1 biased-autocomplete
# contrast reported in Section 4.1 and Appendix C of the manuscript.
#
# Expects data/raw/williams_ceci/experiment1_fullsample_anonymizedIDs.csv in
# this directory (fetched via download_external_data.sh) or under EXTERNAL_DATA_DIR.

suppressPackageStartupMessages({
  library(dplyr)
  library(fixest)
  library(jsonlite)
})

argv <- commandArgs(trailingOnly = FALSE)
script_arg <- argv[grepl("^--file=", argv)]
if (length(script_arg) != 1) stop("Run this file with Rscript.")
out_dir <- dirname(normalizePath(sub("^--file=", "", script_arg)))
data_root <- normalizePath(Sys.getenv("EXTERNAL_DATA_DIR", out_dir), mustWork = FALSE)
e1_path <- file.path(data_root, "data", "raw", "williams_ceci",
                     "experiment1_fullsample_anonymizedIDs.csv")

if (!file.exists(e1_path)) {
  stop("Missing Williams-Ceci Experiment 1 CSV. Run external_reanalysis/download_external_data.sh first.\nExpected: ", e1_path)
}

d1_full <- read.csv(e1_path, stringsAsFactors = FALSE) |>
  mutate(post = as.numeric(numeric_opinion))

d1_clean <- d1_full |>
  filter(technical_issues_coded == 0)

stopifnot(nrow(d1_full) == 1496L, nrow(d1_clean) == 1485L)

assigned_counts <- as.list(table(d1_full$condition))
complete_counts <- as.list(table(d1_full$condition[!is.na(d1_full$post)]))
missing_post <- sum(is.na(d1_full$post))

pair_row <- function(data, treated, reference, label, sample_label) {
  dd <- data |>
    filter(condition %in% c(treated, reference)) |>
    mutate(treat = as.integer(condition == treated))
  m <- feols(post ~ treat, data = dd, vcov = "hetero")
  b <- unname(coef(m)["treat"])
  se <- sqrt(vcov(m)["treat", "treat"])
  data.frame(
    contrast = label,
    sample = sample_label,
    estimate = b,
    std_error = se,
    conf_low = b - 1.96 * se,
    conf_high = b + 1.96 * se,
    p_value = 2 * pnorm(abs(b / se), lower.tail = FALSE),
    n = nobs(m),
    stringsAsFactors = FALSE
  )
}

res <- bind_rows(
  pair_row(d1_full, "AI suggestions", "Control",
           "Biased autocomplete vs. no assistance", "Released full sample"),
  pair_row(d1_full, "Static Text Suggestions", "Control",
           "Fixed biased arguments vs. no assistance", "Released full sample"),
  pair_row(d1_full, "AI suggestions", "Static Text Suggestions",
           "Biased autocomplete vs. fixed biased arguments", "Released full sample"),
  pair_row(d1_clean, "AI suggestions", "Static Text Suggestions",
           "Biased autocomplete vs. fixed biased arguments", "Excluding 11 technical flags")
)

write.csv(res, file.path(out_dir, "williams_ceci_exp1_autocomplete.csv"), row.names = FALSE)

summary_obj <- list(
  n_assigned = nrow(d1_full),
  n_complete_post = sum(!is.na(d1_full$post)),
  n_missing_post = missing_post,
  n_excluded_technical_flags = nrow(d1_full) - nrow(d1_clean),
  assigned_by_condition = assigned_counts,
  complete_by_condition = complete_counts,
  contrasts = res
)
write_json(summary_obj, file.path(out_dir, "williams_ceci_exp1_autocomplete.json"),
           auto_unbox = TRUE, pretty = TRUE, digits = 6)

cat("Williams-Ceci Experiment 1 autocomplete contrasts:\n")
print(res, digits = 4, row.names = FALSE)
