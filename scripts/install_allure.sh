#!/usr/bin/env bash
# Installs a JRE (if missing) and the official Allure 2 CLI release tarball into /opt.
set -euo pipefail
VERSION="${ALLURE_VERSION:-2.46.1}"
if ! command -v java >/dev/null; then
  sudo apt-get update && sudo apt-get install -y openjdk-21-jre-headless
fi
if ! command -v allure >/dev/null; then
  curl -fsSL -o /tmp/allure.tgz "https://github.com/allure-framework/allure2/releases/download/${VERSION}/allure-${VERSION}.tgz"
  sudo tar xzf /tmp/allure.tgz -C /opt
  sudo ln -sf "/opt/allure-${VERSION}/bin/allure" /usr/local/bin/allure
fi
allure --version
