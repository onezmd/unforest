#!/usr/bin/env bash
# Exact rollback point before E16 (kept for the E16 runbook and its documentation).
exec bash "$(dirname -- "${BASH_SOURCE[0]}")/point-retour.sh" avant-E16
