#!/bin/sh
# Typeset a methodology document as PDF (pandoc + XeLaTeX), from docs/.
# Usage: sh build_pdf.sh [NAME]   NAME without .md; default BALANCE_METHODOLOGY (BALANCE_METHODOLOGY_V2 for version 2).
set -e
N=${1:-BALANCE_METHODOLOGY}
python3 number_figures.py $N.md .$N.numbered.md
pandoc .$N.numbered.md -o $N.pdf --pdf-engine=xelatex --lua-filter=pdf_breaks.lua \
  --resource-path=. -V geometry:margin=2cm -V mainfont="DejaVu Serif" -V monofont="DejaVu Sans Mono" \
  -V colorlinks=true -V linkcolor=blue
