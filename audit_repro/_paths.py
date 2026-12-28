# -*- coding: utf-8 -*-
"""Shared input/output path resolution for the independent verification suite."""
from __future__ import annotations

import os
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("MEDDRA_DATA_DIR", os.getcwd())).expanduser().resolve()
OUT_DIR = Path(os.environ.get("MEDDRA_AUDIT_OUTPUT_DIR", HERE)).expanduser().resolve()
