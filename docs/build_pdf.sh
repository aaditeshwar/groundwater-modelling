#!/bin/sh
# Typeset BALANCE_METHODOLOGY.md as BALANCE_METHODOLOGY.pdf (pandoc + XeLaTeX), from docs/.
set -e
pandoc BALANCE_METHODOLOGY.md -o BALANCE_METHODOLOGY.pdf --pdf-engine=xelatex --lua-filter=pdf_breaks.lua \
  --resource-path=. -V geometry:margin=2cm -V mainfont="DejaVu Serif" -V monofont="DejaVu Sans Mono" \
  -V colorlinks=true -V linkcolor=blue
