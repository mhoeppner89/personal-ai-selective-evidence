#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
VENDOR="$ROOT/vendor"
RAW="$ROOT/data/raw"
mkdir -p "$VENDOR" "$RAW/williams_ceci"

clone_at_commit() {
  url=$1
  destination=$2
  commit=$3
  if [ ! -d "$destination/.git" ]; then
    git clone --depth 1 "$url" "$destination"
  fi
  actual=$(git -C "$destination" rev-parse HEAD)
  if [ "$actual" != "$commit" ]; then
    git -C "$destination" fetch --depth 1 origin "$commit"
    git -C "$destination" checkout --detach "$commit"
  fi
}

# 1. Hackenburg et al. (2025) Science replication archive (Study 1 data_prepared.rds)
clone_at_commit \
  "https://github.com/kobihackenburg/scaling-conversational-AI.git" \
  "$VENDOR/hackenburg_science" \
  "8c940f64fab49e9a071447237cd71b713b4e1de8"

# 2. Williams-Ceci et al. (2026) Zenodo anonymized datasets (Experiments 1 & 2)
ZIP_PATH="$RAW/williams_ceci_anonymized_datasets.zip"
if [ ! -f "$RAW/williams_ceci/experiment1_fullsample_anonymizedIDs.csv" ] || \
   [ ! -f "$RAW/williams_ceci/experiment2_fullsample_anonymizedIDs.csv" ]; then
  curl -L --fail --retry 3 \
    -o "$ZIP_PATH" \
    "https://zenodo.org/records/18048643/files/anonymized_datasets.zip?download=1"
  unzip -o "$ZIP_PATH" -d "$RAW/williams_ceci"
fi

printf '%s\n' \
  "5d35deac56ded4babfc01191426a20900c44573d84a943f02e55d758f9d4e150  $VENDOR/hackenburg_science/data_and_analysis_code/study_1/output/data_prepared.rds" \
  "cd2e59a4b3ee3d67221e1bdff3340a8040d4610611c7fef46bc65a8ca0d92092  $RAW/williams_ceci/experiment1_fullsample_anonymizedIDs.csv" \
  "77c4c3ba80428a2e72cafc54b15319ac6e72349784f0c774da5eb39af1b8c8bb  $RAW/williams_ceci/experiment2_fullsample_anonymizedIDs.csv" \
  | shasum -a 256 -c -

echo "External public replication archives (Hackenburg et al. and Williams-Ceci et al.) downloaded and verified."
